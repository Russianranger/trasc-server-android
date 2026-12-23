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
        command = 'USE '+getattr(self,'schema','test_world')+';\n'
        query = re.sub(r'^--.*$', '', query, flags=re.M)
        select = query.lstrip().upper().startswith('SELECT')
        if select:
            # Only read back data from our own temporary server.
            command += "SELECT * INTO OUTFILE '" + str(output) + "' FROM (" + query.strip().rstrip(';') + ") out_rows;"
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

    def test_native_bot_setup_only_for_a_pristine_schema(self):
        self.mysql('CREATE DATABASE empty_world;')
        self.schema = 'empty_world'
        self.mysql("CREATE TABLE db_version (bots_version INT);\nINSERT INTO db_version VALUES(0);")
        self.assertTrue(sql.needs_bot_setup(self))
        self.mysql('UPDATE db_version SET bots_version=9054;')
        with self.assertRaisesRegex(ValueError,'Incomplete bot schema'):
            sql.needs_bot_setup(self)
        self.mysql('UPDATE db_version SET bots_version=0;\nCREATE TABLE bot_items (bot_id INT);')
        with self.assertRaisesRegex(ValueError,'Incomplete bot schema'):
            sql.needs_bot_setup(self)
        self.mysql('CREATE TABLE bot_data (bot_id INT);\nUPDATE db_version SET bots_version=1;')
        with self.assertRaisesRegex(ValueError,'Interrupted bot setup'):
            sql.needs_bot_setup(self)
        self.mysql('UPDATE db_version SET bots_version=9054;\nINSERT INTO bot_data VALUES(44);')
        self.assertFalse(sql.needs_bot_setup(self))
        self.assertEqual(sql.rows(self,'SELECT bot_id FROM bot_data;'),['44'])

    def test_absent_merchant_stock_cache_and_idempotent_retry(self):
        self.assertEqual(sql.ensure_merchant_cache(self), 'missing table created and verified')
        self.mysql("INSERT INTO merchantlist_temp (npcid,slot,zone_id,instance_id,itemid) "
                   "VALUES (1,275,15,0,9999),(1,275,15,1,9998);")
        self.assertEqual(sql.ensure_merchant_cache(self), 'existing table retained')
        self.assertEqual(sql.rows(self, 'SELECT itemid,charges FROM merchantlist_temp ORDER BY instance_id;'),
                         ['9999\t1','9998\t1'])

    @unittest.skipUnless(os.environ.get('TRASC_RELEASE_SQL'), 'needs disposable December release data')
    def test_all_fork_repairs(self):
        """Run the launcher's probes against the actual fork DML, including F138/F153."""
        import runpy
        from unittest.mock import patch
        items = sql.checks(self.server)
        self.assertEqual([n for n,_,_ in items], sorted(sql.REPAIRS))
        # Use the pinned server fixture's streaming table extractor. It creates
        # a separate seed schema inside this class's throwaway data directory.
        fixture = self.server.parent/'tools/test_release_repairs.py'
        with patch.object(sys, 'path', list(sys.path)):
            helper = runpy.run_path(str(fixture))
        with open(os.environ['TRASC_RELEASE_SQL'], 'rb') as dump, tempfile.TemporaryFile() as stream:
            helper['extract'](dump, stream)
            result = subprocess.run(['mariadbd', *self.opts, '--bootstrap', '--innodb-flush-log-at-trx-commit=2'],
                                    stdin=stream, capture_output=True, timeout=240)
            self.assertEqual(result.returncode, 0, result.stderr[-800:])
        self.schema = 'seed'
        try:
            before = sql.probe(self, self.server)
            self.assertEqual(len(before), len(sql.REPAIRS))
            spells = ('SELECT COUNT(DISTINCT s.id) AS resolved FROM spells_new s JOIN pets p ON '
                      'p.type=s.teleport_zone AND p.petpower<=0 JOIN npc_types n ON p.npcID=n.id '
                      'WHERE s.id IN (58,165,295,315,316,317,338,443,3377);')
            self.assertEqual(sql.rows(self, spells), ['0'])
            fixes = []
            messages = []
            for name, sha, _ in items:
                raw = (self.server/'utils/sql/fork'/name).read_text()
                self.assertEqual(sql.digest(raw.encode()), sha)
                writes, _ = helper['split_fix'](raw)
                fixes.append(writes)
                messages.append('Fork data fix ['+name+'] in place')
            self.mysql('SET NAMES utf8mb4;\nSTART TRANSACTION;\n'+'\n'.join(fixes)+'\nCOMMIT;')
            # Native log framing is simulated here. The ARM64 rehearsal
            # exercises the actual binary on a previously updated world.
            log = '\n'.join(msg.replace('in place', 'verified, changed [1] rows')
                            if before[key]['exceptions'] else msg for key,msg in zip(before,messages))
            verified = sql.verify(self, self.server, before, log)
            self.assertEqual(sql.rows(self, spells), ['9'])
            actual = sql.rows(self,spells.replace('COUNT(DISTINCT s.id) AS resolved','DISTINCT s.id AS spell, n.id AS npc'))
            expected = {(58,567),(165,547),(295,502),(315,599),(316,582),(317,552),(338,614),(443,625),(3377,550)}
            self.assertTrue(expected.issubset({tuple(map(int,row.split())) for row in actual}),actual)
            self.assertTrue(verified['2026_12_22_unused_task_copies.sql']['verified'])
            self.assertTrue(all(v['verified'] for v in verified.values()), verified)
            for key in ('2026_12_21_pet_definitions.sql','2026_12_22_swarm_pet_definitions.sql'):
                self.assertTrue(verified[key]['applied'])
            again = sql.verify(self, self.server, verified, '\n'.join(messages))
            self.assertTrue(all(v['result']=='already verified' for v in again.values()))
            self.mysql("UPDATE items SET scriptfileid=999 WHERE id=37950;\n"+fixes[0])
            self.assertEqual(sql.rows(self,'SELECT scriptfileid FROM items WHERE id=37950;'), ['999'])
        finally:
            self.schema = 'test_world'
            self.execute('DROP DATABASE seed;')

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
