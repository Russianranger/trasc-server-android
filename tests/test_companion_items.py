"""Saved bags and spell gems must follow a live character, with no writes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import companion
import companion_items as items
import test_era_rules_mariadb as isolated
from test_companion import ENTRY, LOGOUT, running


def mysql(*rows):
    return 'header\n' + ''.join(json.dumps(row)+'\n' for row in rows)


def item(slot, **values):
    base = dict(slot=slot,id=600+slot,icon=622,name='Example',charges=1,bag_slots=0)
    base.update(values)
    return base


GEM = dict(id=202,name='Courage',slot=2,new_icon=20,memicon=14,old_icon=3)
BAG = dict(item_class=1,bag_size=4,bag_slots=10)


class SavedPanelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.log = Path(temp.name)/'logs/world.log'
        self.log.parent.mkdir()
        self.log.write_text(ENTRY)
        self.inventory = [item(23,**BAG),item(4010,count=7,charges=7,stackable=1)]
        self.player = dict(id=718,name='Arwen',zone_id=151,x=10,y=5,z=1,level=6)
        self.player['class']=8
        self.game = types.SimpleNamespace(work=Path(temp.name),profile='custom',processes={'world':running()},
                db=running(),mysql=Mock(side_effect=self.query),_local_client=Mock())
        self.panel=companion.Companion()
        self.requests=[]

    def query(self, sql, timeout=None):
        self.assertTrue(sql.startswith('SELECT '))
        self.assertEqual(sql.count(';'),1)
        self.assertEqual(timeout,2)
        if 'FROM character_data c' in sql:
            return mysql(self.player)
        self.requests.append(sql)
        if 'FROM character_memmed_spells' in sql:
            self.assertIn('WHERE m.id=718',sql)
            return mysql(GEM)
        self.assertIn('WHERE v.character_id=718',sql)
        return mysql(*self.inventory)

    def read(self, panel):
        return self.panel.status(self.game,dict(panel=panel))

    def test_no_queries_for_other_views_and_independent_throttles(self):
        self.assertNotIn('_character_id',self.read('class'))
        self.assertNotIn('inventory',self.read('unknown'))
        self.assertEqual(self.requests,[])
        bags=self.read('inventory')
        self.assertEqual(bags['carried_capacity'],10)
        self.assertEqual(bags['inventory'][1]['count'],7)
        self.assertEqual(self.read('inventory')['inventory_key'],bags['inventory_key'])
        self.assertNotIn('spells',bags)
        self.assertEqual(len(self.requests),1)
        spells=self.read('spells')
        self.assertNotIn('inventory',spells)
        self.assertEqual(spells['gem_capacity'],12)
        self.assertEqual(spells['spells'],[dict(GEM,icon=20)])
        self.assertEqual(self.read('spells')['spells_key'],spells['spells_key'])
        self.assertEqual(len(self.requests),2)
        self.game._local_client.assert_not_called()
        self.inventory[1]['charges']=6
        self.panel.panels.cache.clear()
        self.assertNotEqual(bags['inventory_key'],self.read('inventory')['inventory_key'])

    def test_unverified_character_and_offline_db_never_reuse_slots(self):
        self.player['name']='Another'
        self.assertNotIn('inventory',self.read('inventory'))
        self.assertEqual(self.requests,[])
        self.player['name']='Arwen'
        self.panel.db_check=0
        self.assertIn('inventory',self.read('inventory'))
        self.game.db=None
        self.assertNotIn('inventory',self.read('inventory'))
        self.assertNotIn('spells',self.read('spells'))
        self.log.write_text(ENTRY+LOGOUT)
        self.assertNotIn('character',self.read('inventory'))

    def test_logout_during_query_discards_response(self):
        def revoke(sql,timeout):
            if 'FROM inventory' in sql:
                self.log.write_text(ENTRY+LOGOUT)
            return self.query(sql,timeout)
        self.game.mysql.side_effect=revoke
        result=self.read('inventory')
        self.assertNotIn('character',result)
        self.assertNotIn('inventory',result)

    def test_server_offsets_counts_and_worn_effect(self):
        self.inventory=[item(0),item(13,charges=32767,click_type=4,click_effect=33),
                        item(23,**BAG),item(24,click_type=4,click_effect=32),item(32,**BAG),
                        item(4010,stackable=1,charges=12),item(4019,charges=4,click_type=3,click_effect=72),
                        item(4020),item(4210),item(5811),item(6009)]
        rows=self.read('inventory')['inventory']
        self.assertEqual([r['slot'] for r in rows],[0,13,23,24,32,4010,4019,5811])
        self.assertEqual(rows[1]['slot_label'],'Primary')
        self.assertTrue(rows[1]['clickable'])
        self.assertEqual(rows[1]['charges'],-1)
        self.assertFalse(rows[3]['clickable'])
        self.assertEqual((rows[5]['kind'],rows[5]['parent'],rows[5]['index'],rows[5]['count']),('bag',23,0,12))
        self.assertEqual((rows[6]['count'],rows[6]['charges'],rows[6]['clickable']),(1,4,True))
        self.assertEqual((rows[7]['parent'],rows[7]['index']),(32,1))
        self.assertIn('v.slot_id BETWEEN 4010 AND 6009',self.requests[0])
        self.assertIn('v.slot_id BETWEEN 0 AND 32',self.requests[0])

    def test_mac_layout_and_spell_graphics(self):
        self.game.profile='takp'
        self.game.mysql.side_effect=None
        self.game.mysql.return_value=mysql(item(21),item(22,**BAG),item(29,**BAG),item(250),item(329))
        panel=items.Panels()
        result=panel.read(self.game,'inventory',9,0)
        sql=self.game.mysql.call_args.args[0]
        self.assertIn('FROM character_inventory v',sql)
        self.assertIn('v.slotid BETWEEN 1 AND 29',sql)
        self.assertIn('v.slotid BETWEEN 250 AND 329',sql)
        rows=result['inventory']
        self.assertEqual(result['carried_capacity'],8)
        self.assertEqual(rows[0]['slot_label'],'Ammo')
        self.assertEqual((rows[3]['parent'],rows[4]['index']),(22,9))
        self.game.mysql.return_value=mysql(GEM)
        spells=panel.read(self.game,'spells',9,0)
        self.assertEqual(spells['gem_capacity'],8)
        self.assertEqual(spells['spells'][0]['icon'],14)

    def test_empty_distinct_from_missing_duplicate_and_timed_out(self):
        self.game.mysql.side_effect=None
        panel=items.Panels()
        self.game.mysql.return_value=mysql()
        self.assertEqual(panel.read(self.game,'spells',1,0)['spells'],[])
        self.assertEqual(panel.read(self.game,'inventory',1,0)['inventory'],[])
        self.game.mysql.return_value=mysql(GEM,GEM)
        self.assertNotIn('spells',panel.read(self.game,'spells',1,2))
        self.game.mysql.return_value=mysql(item(23),item(23))
        self.assertNotIn('inventory',panel.read(self.game,'inventory',1,2))
        self.game.mysql.return_value=mysql(item(23))
        self.assertIn('inventory',panel.read(self.game,'inventory',1,4))
        self.game.mysql.side_effect=subprocess.TimeoutExpired('mariadb',2)
        self.assertNotIn('inventory',panel.read(self.game,'inventory',1,6))
        self.assertNotIn('inventory',panel.read(self.game,'inventory','1 OR 1=1',8))


@unittest.skipUnless(os.environ.get('ERARULES_MARIADB')=='1','Use the isolated MariaDB fixture')
class SavedPanelDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        isolated.EraMariaDBTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        isolated.EraMariaDBTests.tearDownClass.__func__(cls)

    def test_real_queries_and_raw_json_from_all_profiles(self):
        self.work = self.root/'world'
        game = isolated.FixtureEngine(self)
        game.db=running()
        game.mysql('CREATE DATABASE peq CHARACTER SET utf8mb4;', database=False)
        game.mysql("""
            CREATE TABLE items(id INT PRIMARY KEY, Name VARCHAR(128), icon INT, size INT, stackable INT,
                itemclass INT, bagslots INT, bagsize INT, clickeffect INT, clicktype INT, clicklevel INT, clicklevel2 INT);
            CREATE TABLE inventory(character_id INT, slot_id INT, item_id INT, charges INT);
            CREATE TABLE character_inventory(id INT, slotid INT, itemid INT, charges INT);
            CREATE TABLE character_memmed_spells(id INT, slot_id INT, spell_id INT);
            CREATE TABLE spells_new(id INT, name VARCHAR(128), new_icon INT, memicon INT, icon INT);
            INSERT INTO items VALUES(22,'Mage''s pack',600,2,0,1,10,4,-1,0,0,0),
                (23,'Measured item',613,2,1,0,0,0,202,3,4,8);
            INSERT INTO inventory VALUES (9,23,22,1),(9,4015,23,7),(9,33,23,5),(9,2000,23,5),(1,24,23,3);
            INSERT INTO character_inventory VALUES (9,0,23,1),(9,22,22,1),(9,255,23,7),(1,23,23,1);
            INSERT INTO character_memmed_spells VALUES(9,2,202),(9,15,202),(9,3,65535),(1,1,202);
            INSERT INTO spells_new VALUES(202,'Courage',20,14,3);
        """)
        for profile in ('traditional','takp','custom'):
            game.profile=profile
            panel=items.Panels()
            rows=panel.read(game,'inventory',9,0)['inventory']
            self.assertEqual([r['name'] for r in rows],["Mage's pack",'Measured item'])
            self.assertEqual((rows[1]['index'],rows[1]['count'],rows[1]['click_level']),(5,7,8))
            spells=panel.read(game,'spells',9,0)['spells']
            self.assertEqual(spells,[dict(GEM,icon=14 if profile=='takp' else 20)])
