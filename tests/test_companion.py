"""The second display reads session evidence, never changes a world or player."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import companion
import engine
import test_era_rules_mariadb as isolated


ENTRY = ' World |    Info    | EnterWorld (Arwen) [Zoning from character select] [bazaar] (Zone ID [151:] Instance ID: [0)]  \n'
LOGOUT = ' World | Client Log | SetOnline Online status [player] (1) status [Offline] (1) \n'
LOCATION = '[Mon Dec 07 20:11:09 2026] Your Location is 120.5, -45.75, 3.25\n'


def running():
    return types.SimpleNamespace(poll=lambda: None)


class CompanionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.client = self.root / 'client/current'
        self.client.mkdir(parents=True)
        self.log = self.root/'logs/world.log'
        self.log.parent.mkdir()
        self.log.write_text(ENTRY)
        self.row = {'name':'Arwen', 'class':11, 'level':8, 'zone_id':151, 'long_name':'The Bazaar',
                    'x':-138, 'y':-553, 'z':5, 'heading':431.75, 'saved':int(time.time())-62}
        self.game = types.SimpleNamespace(work=self.root, profile='custom',
            processes={'world':running()}, db=running(), companion=companion.Companion(),
            mysql=Mock(side_effect=lambda *args,**kwargs:'row\n'+json.dumps(self.row)+'\n'),
            _local_client=Mock(return_value=self.client))
        self.maps = self.client/'MaPs'
        self.maps.mkdir()

    def request(self, **kwargs):
        return engine.Engine.dispatch(self.game, 'companion_status', kwargs)

    def test_active_world_only_and_command_is_read_only(self):
        self.game.processes.clear()
        self.assertNotIn('character', self.request(map=True))
        self.game.processes['world'] = running()
        self.log.write_text(' World |    Info    | Client connected\n')
        self.assertNotIn('character', self.request())
        self.log.write_text(ENTRY + LOGOUT)
        self.assertNotIn('character', self.request())
        self.log.write_text(ENTRY + LOGOUT.replace('Offline','CharSelect'))
        self.assertNotIn('character', self.request())
        self.game.mysql.assert_not_called()
        self.game._local_client.assert_not_called()
        with self.assertRaises(ValueError):
            self.request(__profile='traditional')
        self.log.write_text(ENTRY)
        result = self.request()
        self.assertEqual((result['profile'], result['character'], result['class_id'], result['level']),
                         ('custom','Arwen',11,8))
        self.assertEqual((result['zone'],result['zone_name'],result['position_source']),
                         ('bazaar','The Bazaar','save'))
        self.assertEqual(result['heading'],431.75)
        self.assertGreaterEqual(result['age_seconds'],62)
        for _ in range(4):
            self.assertEqual(self.request()['character'],'Arwen')
        self.game.mysql.assert_called_once()
        query = self.game.mysql.call_args.args[0]
        self.assertTrue(query.startswith('SELECT '))
        self.assertEqual(query.count(';'),1)
        self.assertIn('c.`class`',query)
        self.assertNotIn('GestaltClasses',query)
        self.assertNotIn('Arwen',query)
        self.assertIn('c.deleted_at IS NULL',query)
        self.game._local_client.assert_not_called()

    def test_unsupported_or_forged_log_input_never_selects_another_character(self):
        for text in [ENTRY.replace('Arwen',"Arwen' --"), ENTRY.replace('bazaar','../../client'),
                     ENTRY.replace(' World',' Chat'), ENTRY.rstrip()]:
            self.log.write_text(text)
            self.assertNotIn('character',self.request())
        self.game.mysql.assert_not_called()
        self.log.write_text(ENTRY)
        self.row['name']='Other'
        self.assertNotIn('class_id',self.request())

    def test_transition_does_not_reuse_position_from_another_zone_or_session(self):
        (self.maps/'bazaar.txt').write_text('L 1,2,3, 4,5,6, 0,0,0\n')
        first = self.request(map=True)
        self.assertIn('x',first)
        self.log.write_text(ENTRY + ENTRY.replace('bazaar','neriakc').replace('[151:]', '[42:]')
                            .replace('from character select', 'to'))
        next_zone = self.request(map=True,map_key=first['map_key'])
        self.assertNotIn('x',next_zone)
        self.assertNotIn('map',next_zone)
        self.assertNotIn('map_key', next_zone)
        self.assertEqual(next_zone['zone'],'neriakc')
        self.assertEqual(self.game.mysql.call_count,2)
        self.log.write_text(ENTRY+LOGOUT)
        self.assertNotIn('character', self.request())
        self.row['class']=6
        self.log.write_text(ENTRY+LOGOUT+ENTRY)
        self.assertEqual(self.request()['class_id'],6)

    def test_takp_and_traditional_session_formats(self):
        for profile in ('takp','traditional'):
            self.game.profile = profile
            self.game.processes['world'] = running()
            self.log.write_text('[12-04-2026 19:41:35] [World] [Info] (Arwen) [Zoning to] [bazaar] (Zone ID [151]) \n')
            r = self.request()
            self.assertEqual(r['profile'],profile)
            self.assertEqual(r['character'],'Arwen')
            condition = 'c.is_deleted=0' if profile == 'takp' else 'c.deleted_at IS NULL'
            self.assertIn(condition,self.game.mysql.call_args.args[0])

    def test_missing_db_never_starts_it_and_hung_query_does_not_hide_chart(self):
        self.game.db = None
        (self.maps/'bazaar.txt').write_text('L 0,0,0,2,0,0,255,255,255\n')
        r = self.request(map=True)
        self.assertIn('map',r)
        self.assertNotIn('x',r)
        self.game.mysql.assert_not_called()
        self.game.db = running()
        self.game.mysql.side_effect = subprocess.TimeoutExpired('mariadb',2)
        self.assertIn('map',self.request(map=True))
        self.assertEqual(self.game.mysql.call_args.kwargs['timeout'],2)

    def test_map_packs_and_layers_preserve_eq_coordinates_and_use_cache_token(self):
        (self.maps/'bazaar.txt').write_text('L 7,8,9,10,11,12,0,0,0\n')
        pack = self.maps / 'Brewall'
        pack.mkdir()
        (pack/'BAZAAR.txt').write_bytes(b'\xef\xbb\xbfL -1.5, 2, 3, -4, 5, 6, 256, 1, 5\r\n'
                                       b'L inf,0,0,1,2,3,0,0,0\nL NaN,0,0,1,2,3,0,0,0\n')
        (pack/'Bazaar_1.TXT').write_bytes(b'P 3, 2, 9, 100, 50, 1, 2, Banc_\xe9tage,_east\r\n')
        (pack/'bazaar_3.txt').write_text('L 11,10,9,8,7,6,4,5,6\n')
        (pack/'bazaar_4.txt').write_text('L 1,2,3,4,5,6,7,8,9\n')
        chart = self.request(map=True)
        value = chart['map']
        self.assertEqual(value['key'],chart['map_key'])
        self.assertEqual(value['folder'],'Brewall')
        self.assertEqual(value['layers'],[0,1,3])
        self.assertEqual(value['labels'],[[3,2,9,'Banc étage, east']])
        self.assertEqual(value['lines'],[[-1.5,2,3,-4,5,6,255,1,5],[11,10,9,8,7,6,4,5,6]])
        self.assertFalse(value['truncated'])
        with patch.object(companion,'_map_data',side_effect=AssertionError('unnecessary map parsing')):
            same = self.request(map=True,map_key=chart['map_key'])
            self.assertEqual(same['map_key'],chart['map_key'])
            self.assertNotIn('map',same)
            self.assertNotIn('map_key',self.request())
        self.assertIn('map',self.request(map=True,map_key='different'))
        (pack/'bazaar_2.txt').write_text('P 2,2,2,0,0,0,1,Boat\n')
        self.game.companion.map_check = 0
        edited = self.request(map=True,map_key=chart['map_key'])
        self.assertNotEqual(edited['map_key'],chart['map_key'])
        self.assertEqual(len(edited['map']['labels']),2)

    def test_untrusted_map_limits_and_symlinks(self):
        hidden = self.root/'other'
        hidden.mkdir()
        (hidden/'bazaar.txt').write_text('P 1,2,3,4,5,6,7,secret\n')
        (self.maps/'external').symlink_to(hidden, target_is_directory=True)
        (self.maps/'bazaar.txt').symlink_to(hidden/'bazaar.txt')
        self.assertNotIn('map',self.request(map=True))
        (self.maps/'bazaar.txt').unlink()
        (self.maps/'bazaar.txt').write_text('L 1,2,3,4,5,6,7,8,9\n'*8 + 'P 1,2,3,4,5,6,7,port\n'*5)
        self.game.companion.map_check = 0
        with patch.object(companion,'MAX_LINES',3),patch.object(companion,'MAX_LABELS',2):
            r = self.request(map=True)
        self.assertTrue(r['map']['truncated'])
        self.assertIn('map_detail',r)
        self.assertEqual(len(r['map']['lines']),3)
        self.assertEqual(len(r['map']['labels']),2)
        self.assertNotIn('secret',json.dumps(r))

    def test_location_consumes_only_fresh_eq_log_lines_and_clears_across_zones(self):
        logs = self.client/'Logs'
        logs.mkdir()
        log = logs / 'eqlog_Arwen_Server.txt'
        log.write_text(LOCATION)
        self.assertEqual(self.request(map=True)['position_source'],'save')
        with log.open('a') as stream:
            stream.write("[Tue Dec 08 01:22:50 2026] Someone says, 'Your Location is 1,2,3'\n")
        self.assertEqual(self.request(map=True)['position_source'],'save')
        with log.open('a') as stream:
            stream.write(LOCATION)
        loc = self.request(map=True)
        self.assertEqual((loc['x'],loc['y'],loc['z']),(-45.75,120.5,3.25))
        self.assertEqual(loc['position_source'],'loc')
        self.assertNotIn('heading',loc)
        self.log.write_text(ENTRY+ENTRY)
        self.assertEqual(self.request(map=True)['position_source'],'save')

    def test_newly_enabled_client_log(self):
        self.request(map=True)
        logs = self.client/'Logs'
        logs.mkdir()
        (logs/'EQLOG_ARWEN_Example.TXT').write_text(LOCATION)
        self.game.companion.log_check=0.1
        self.assertEqual(self.request(map=True)['position_source'],'loc')


@unittest.skipUnless(os.environ.get('ERARULES_MARIADB')=='1','Use the isolated real database fixture')
class CompanionDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        isolated.EraMariaDBTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        isolated.EraMariaDBTests.tearDownClass.__func__(cls)

    def test_real_sql_selects_only_named_primary_class_and_current_zone(self):
        self.work = self.root/'world'
        game = isolated.FixtureEngine(self)
        game.mysql('CREATE DATABASE peq CHARACTER SET utf8mb4;', database=False)
        game.mysql("""
            CREATE TABLE character_data(id INT PRIMARY KEY,name VARCHAR(64),`class` INT, `level` INT,
                zone_id INT, x FLOAT, y FLOAT, z FLOAT, heading FLOAT, last_login INT,
                deleted_at DATETIME DEFAULT NULL, is_deleted INT DEFAULT 0);
            CREATE TABLE zone(zoneidnumber INT, short_name VARCHAR(64), long_name VARCHAR(128));
            INSERT INTO zone VALUES(151, 'bazaar', 'The Bazaar');
            INSERT INTO character_data VALUES(1,'Arwen',11,8,151,-123.25,75,6,270.5,1000,NULL,0),
                (2,'Other',1,20,151,1,2,3,4,2000,NULL,0);
        """)
        for profile in ('traditional','takp','custom'):
            game.profile=profile
            result=companion._player(game,(0,1,'Arwen','bazaar',151))
            self.assertEqual(result['class_id'],11)
            self.assertEqual(result['x'],-123.25)
            self.assertEqual(result['zone_name'],'The Bazaar')
            self.assertNotIn('x',companion._player(game,(0,1,'Arwen','qeynos',1)))
