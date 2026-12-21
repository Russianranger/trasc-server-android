"""Optional disposable integration. Set TRASC_DB_BASE and TRASC_SERVER_SOURCE.

Uses MariaDB bootstrap mode with a new private data directory and no socket.
Pass the reviewed Release-NMS-Server directory, never a database directory.
"""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import re
import subprocess
import tempfile
import unittest

import world_sql as sql

BASE = os.environ.get('TRASC_DB_BASE')
SERVER = os.environ.get('TRASC_SERVER_SOURCE')


@unittest.skipUnless(BASE and SERVER, 'needs MariaDB tools and reviewed Triptych checkout')
class MariaDB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.server = Path(SERVER)
        cls.opts = ['--no-defaults', '--basedir='+BASE, '--datadir='+str(cls.root/'db'),
                    '--innodb-use-native-aio=0', '--skip-networking']
        subprocess.run(['mariadb-install-db', *cls.opts, '--force', '--skip-test-db',
                        '--auth-root-authentication-method=normal'], check=True,
                       capture_output=True, timeout=60)
        cls.execute('CREATE DATABASE test_world;')

    @classmethod
    def execute(cls, command):
        proc = subprocess.run(['mariadbd', *cls.opts, '--bootstrap'], input=command+'\n',
                              capture_output=True, text=True, timeout=60)
        if proc.returncode:
            raise ValueError(proc.stderr[-800:])

    def mysql(self, query, timeout=120):
        output = self.root/'result'
        output.unlink(missing_ok=True)
        command = 'USE test_world;\n'
        query = re.sub(r'^--.*$', '', query, flags=re.M)
        select = query.lstrip().upper().startswith('SELECT')
        if select:
            # Only read back data from our own temporary server.
            command += query.strip().rstrip(';') + " INTO OUTFILE '" + str(output) + "';"
        else:
            command += query
        self.execute(command)
        return 'header\n' + output.read_text() if select else ''

    def test_versioned_bot_repair_and_actual_checks(self):
        data = (self.server/sql.MANIFEST).read_bytes()
        if sql.digest(data) == sql.ORIGINAL:
            data = sql.fix_manifest(data)
        self.assertEqual(sql.digest(data), sql.CORRECTED)
        self.mysql("""CREATE TABLE db_version(version int,bots_version int,custom_version int);
INSERT INTO db_version VALUES(9333,9054,536);
CREATE TABLE bot_data(bot_id int, name varchar(64),archery_setting int);
INSERT INTO bot_data VALUES(7,'keeper',0);""")
        with self.assertRaisesRegex(ValueError, '9037'):
            sql.audit_bots(self)
        self.assertEqual(sql.audit_bots(self, repair=True)['9037'], 'index created and verified')
        self.assertEqual(sql.audit_bots(self, repair=True)['9037'], 'already present')
        self.assertEqual(sql.rows(self,'SELECT name FROM bot_data;'), ['keeper'])
        # Run all three literal SHOW statements on MariaDB, including the old 1064.
        for n in (9037,9038,9039):
            stmt = re.search(r'\.version = '+str(n)+r',.*?\.check = "([^"]+)"',data.decode(),re.S)[1]
            self.mysql(stmt+';')
        with self.assertRaisesRegex(ValueError, '1064'):
            self.mysql("show index from bot_data WHERE key_name = 'name;")

    def test_absent_merchant_stock_cache_and_idempotent_retry(self):
        self.assertEqual(sql.ensure_merchant_cache(self), 'missing table created and verified')
        self.mysql("INSERT INTO merchantlist_temp (npcid,slot,zone_id,instance_id,itemid) "
                   "VALUES (1,275,15,0,9999),(1,275,15,1,9998);")
        self.assertEqual(sql.ensure_merchant_cache(self), 'existing table retained')
        self.assertEqual(sql.rows(self, 'SELECT itemid,charges FROM merchantlist_temp ORDER BY instance_id;'),
                         ['9999\t1','9998\t1'])

    def test_all_eight_fork_repairs(self):
        items = sql.checks(self.server)
        mobs = '|'.join(map(str, range(1500200040,1500200072)))
        self.mysql(f"""CREATE TABLE items(id int,Name text,scriptfileid int,charmfile text);
INSERT INTO items VALUES(37950,'test',6782,'');
CREATE TABLE doors(id int,zone text,version int,name text,doorid int);
INSERT INTO doors VALUES(1,'mechanotus',0,'OBJ_MANSION_DOOR',300);
CREATE TABLE npc_types(id int,name text,qglobal int);
INSERT INTO npc_types VALUES(21043,'keeper',0);
CREATE TABLE data_buckets(`key` text,`value` text,expires int,character_id int default 0,bot_id int default 0,npc_id int default 0,account_id int default 0,zone_id int default 0,instance_id int default 0);
CREATE TABLE spawnentry(spawngroupID int,npcID int);
INSERT INTO spawnentry VALUES(1520009212,1120002509),(1520009213,1120002510);
CREATE TABLE spawn2(spawngroupID int,zone text,version int,x float,y float,z float,heading int,respawntime int,variance int,pathgrid int);
CREATE TABLE task_activities(taskid int,activityid int,activitytype int,step int,goalmethod int,goalcount int,req_activity_id int,npc_match_list text,item_id_list text,zones text,description_override text,target_name text);
INSERT INTO task_activities VALUES(3666,19,1,20,0,1,-1,'','58734','','',''),(600262,0,0,0,0,0,0,'','','425','',''),(620015,0,0,0,0,0,0,'','{mobs}','25|85|84|94|397|422|399|443','',''),(302000,19,3,0,0,0,0,'','36636','','',''),(302000,20,1,0,0,0,0,'443155','36636','','','');""")
        before = sql.probe(self, self.server)
        self.assertEqual(len(before), 8)
        self.assertTrue(all(r['exceptions'] for r in before.values()), before)
        fixes = []
        for name, sha, _ in items:
            raw = (self.server/'utils/sql/fork'/name).read_text()
            self.assertEqual(sql.digest(raw.encode()), sha)
            fixes.append(raw.split('-- VERIFY')[0])
        # Actual SQL with a simulated successful native progress log.
        log = '\n'.join('Fork data fix ['+name+'] in place' for name in before)
        self.mysql('\n'.join(fixes))
        result = sql.verify(self, self.server, before, log)
        self.assertTrue(all(r['result']=='applied and verified' for r in result.values()), result)
        self.mysql('\n'.join(fixes))
        result = sql.verify(self, self.server, result, log)
        self.assertTrue(all(r['result']=='already verified' for r in result.values()))
        self.mysql("UPDATE items SET scriptfileid=999 WHERE id=37950;\n"+fixes[0])
        self.assertEqual(sql.rows(self,'SELECT scriptfileid FROM items;'), ['999'])

    def test_cold_database_rollback_restore_and_restore_newer_progress(self):
        # Bootstrap starts and closes MariaDB for each call. Every checkpoint
        # therefore contains a genuinely closed InnoDB data directory.
        import shutil
        from engine import Engine
        import world_checkpoint as cp
        import world_update as update

        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            class ColdDB(MariaDB):
                root = work
                opts = [opt if not opt.startswith('--datadir=') else '--datadir='+str(work/'database')
                        for opt in self.opts]
            db = ColdDB('runTest')
            shutil.copytree(self.root/'db',work/'database')
            e = Engine(work)
            e.config['database_imported'] = True
            e.save()
            e.write_config()
            (work/'server/bin').mkdir()
            (work/'server/bin/world').write_text('original')
            (work/'client/current').mkdir()
            e.mysql = db.mysql
            e.ensure_db = lambda existing_only: db.mysql('SELECT 1;')
            db.mysql("""CREATE TABLE IF NOT EXISTS db_version(version int,bots_version int,custom_version int);
DELETE FROM db_version;
INSERT INTO db_version VALUES(9333,9054,536);
CREATE TABLE fixture_chars(id int PRIMARY KEY,level int);
INSERT INTO fixture_chars VALUES(1,18);
CREATE TABLE fixture_bots(id int PRIMARY KEY,owner_id int);
INSERT INTO fixture_bots VALUES(44,1);
CREATE TABLE fixture_rules(keyname varchar(32),value int);
INSERT INTO fixture_rules VALUES('local',42);""")
            def state():
                return sql.rows(db,'SELECT level,owner_id,value FROM fixture_chars,fixture_bots,fixture_rules;')
            def fail(_):
                db.mysql("""UPDATE fixture_chars SET level=0;
DELETE FROM fixture_bots;
UPDATE fixture_rules SET value=0;""")
                raise ValueError('simulated deployment failure')
            with self.assertRaisesRegex(ValueError,'restored and verified'):
                update._transaction(e,fail,'update')
            self.assertEqual(state(),['18\t1\t42'])
            def change(_):
                db.mysql('UPDATE fixture_chars SET level=21;')
                return {'status':'verified'}
            update._transaction(e,change,'update')
            self.assertEqual(state(),['21\t1\t42'])
            for level in (18,21):
                key = cp.read(work,cp.PREVIOUS)['id']
                update.restore(e,{'confirmed':True,'checkpoint':key})
                self.assertEqual(state(),[str(level)+'\t1\t42'])
