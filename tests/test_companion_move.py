"""End-to-end launcher path with a simulated zone and read-only inventory."""
from pathlib import Path
import os
import secrets
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
import companion_move as move
from engine import Engine
from test_companion import ENTRY, LOGOUT, running
import test_companion_items as saved


class CompanionMoveTests(unittest.TestCase):
    def setUp(self):
        fixture = saved.SavedPanelTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.game = g = fixture.game
        (g.work/'run').mkdir()
        g.log = lambda _: None
        g.processes['eqlaunch'] = running()
        g.companion = fixture.panel
        self.directory = Path(move.launch_environment(g, lambda _: True)['TRASC_MOVE_DIR'])
        self.items = fixture.inventory
        self.items.append(saved.item(4011, id=47, charges=8, stackable=1))
        self.items.append(saved.item(24, **saved.BAG))
        self.items.sort(key=lambda x:x['slot'])
        self.args = self.selection()

    def selection(self):
        snapshot = self.fixture.read('inventory')
        request = {k:snapshot[k] for k in ('profile','character','move_session','inventory_key')}
        request.update(from_slot=4010,to_slot=4212,request_id=secrets.token_hex(16))
        return request

    def submit(self, **values):
        request = dict(self.args, **values)
        return Engine.dispatch(self.game, 'companion_move', request)['message']

    def respond(self, target, *, result='ok', save=True, wrong_nonce=False):
        # Claim a complete request just as the live zone does. The C++ side
        # is tested separately against its own inventory/packet fixtures.
        self.received = []
        def worker():
            path = self.directory/'718.req'
            end = time.monotonic() + 2
            while not path.exists() and time.monotonic() < end:
                time.sleep(.005)
            if not path.exists():
                return
            claimed = path.with_suffix('.processing')
            path.rename(claimed)
            fields = claimed.read_text().split()
            self.received.append(fields)
            _, nonce, _, *values = fields
            if save and result == 'ok':
                for row in self.items:
                    if row['slot'] in (4010, target):
                        row['slot'] = target if row['slot'] == 4010 else 4010
                self.items.sort(key=lambda x:x['slot'])
            reply = self.directory/f'718.{nonce}.result'
            temp = reply.with_suffix('.tmp')
            temp.write_text('TRASC1 '+('0'*32 if wrong_nonce else nonce)+' '+result+'\n')
            temp.replace(reply)
            claimed.unlink()
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        message = self.submit(to_slot=target)
        thread.join()
        self.assertEqual(len(self.received),1)
        fields = self.received[0]
        self.assertEqual(fields[0],'TRASC1')
        self.assertEqual(len(fields),13)
        self.assertTrue(int(fields[2]) > time.time()*1000)
        self.assertEqual(fields[3:8],['718','151','4010','4610','7'])
        self.assertFalse(list(self.directory.glob('*.result')))
        return message

    def test_bag_to_empty_other_pack_and_immediate_refresh(self):
        self.assertEqual(self.respond(4212),'Moved full stack.')
        self.assertEqual(self.received[0][8:],['4212','0','0','623','624'])
        self.assertNotEqual(self.selection()['inventory_key'],self.args['inventory_key'])
        self.assertEqual(self.submit(),move.UNCERTAIN)

    def test_whole_swap_same_bag_and_replay_guard(self):
        self.assertEqual(self.respond(4011),'Swapped items.')
        self.assertEqual(self.received[0][8:],['4011','47','8','623','623'])
        self.assertEqual(self.submit(to_slot=4011),move.UNCERTAIN)
        self.assertEqual(self.submit(to_slot=4011,request_id=secrets.token_hex(16)),move.STALE)

    def test_zone_failure_is_never_reported_as_saved(self):
        self.assertEqual(self.respond(4011,save=False),move.UNCERTAIN)

    def test_cursor_rejection_keeps_all_items(self):
        self.assertIn('cursor',self.respond(4011,result='cursor'))
        self.assertEqual(self.selection()['inventory_key'],self.args['inventory_key'])

    def test_unmatched_response_is_not_a_confirmation(self):
        self.assertEqual(self.respond(4212,wrong_nonce=True),move.UNCERTAIN)

    def test_stale_character_zone_and_count_cannot_submit(self):
        self.assertEqual(self.submit(character='Other'),move.SESSION)
        self.assertEqual(self.submit(move_session='wrong'),move.SESSION)
        self.items[2]['charges'] -= 1
        self.assertEqual(self.submit(),move.STALE)
        self.fixture.log.write_text(ENTRY+LOGOUT)
        self.assertEqual(self.submit(),move.SESSION)
        self.assertEqual(list(self.directory.iterdir()),[])

    def test_only_full_valid_personal_slots(self):
        cases = [dict(quantity=1),dict(count=3),dict(number_in_stack=0),dict(to_slot=True),
                 dict(to_slot=4010),dict(to_slot=33),dict(to_slot=4020),
                 dict(from_slot=23,to_slot=4010),dict(from_slot=25),dict(to_slot=2021)]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(self.submit(**case,request_id=secrets.token_hex(16)),move.MESSAGES['invalid'])
        self.assertEqual(list(self.directory.iterdir()),[])

    def test_launch_isolation_and_old_binaries(self):
        marker = self.directory/('718.'+'0'*32+'.used')
        marker.touch()
        move.shutdown(self.game)
        self.assertFalse(self.directory.exists())
        with patch.dict(os.environ,{'TRASC_MOVE_DIR':'/wrong/world'}):
            self.assertNotIn('TRASC_MOVE_DIR',move.launch_environment(self.game,lambda _:False))
        self.assertIn('build',self.fixture.read('inventory')['move_detail'])
        self.assertEqual(self.submit(),move.SETUP)
        self.game.profile='takp'
        self.assertNotIn('move_supported',self.fixture.panel.moves.describe(self.game))

    def test_unfinished_exchange_blocks_second_request(self):
        (self.directory/'718.processing').touch()
        self.assertEqual(self.submit(),move.MESSAGES['busy'])
        self.assertFalse((self.directory/'718.req').exists())
