import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
import matched_release

class MatchedBootstrapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.sql = Path(temp.name)/'bots.sql'
        self.sql.write_text('CREATE TABLE `bot_data` (id INT);\n'+''.join(
            'CREATE TABLE `bot_'+chr(97+i)+'` (id INT);\n' for i in range(17)))
        expected = hashlib.sha256(self.sql.read_bytes()).hexdigest()
        p = patch.object(matched_release, 'BOT_BOOTSTRAP_SHA256', expected)
        p.start(); self.addCleanup(p.stop)
        self.engine = Mock(mysql_options=Path(temp.name)/'mysql.cnf', config={'database': 'test'})

    def test_empty_bot_schema_is_initialized_from_local_file(self):
        self.engine.mysql.side_effect = ['Tables\ncharacter_data\n', 'bots_version\n0\n']
        self.assertTrue(matched_release.bootstrap_bots(self.engine, self.sql))
        self.assertEqual(self.engine.run.call_args.kwargs['input_file'], self.sql)

    def test_existing_roster_is_never_bootstrapped(self):
        self.engine.mysql.return_value = 'Tables\nbot_data\n'
        self.assertFalse(matched_release.bootstrap_bots(self.engine, self.sql))
        self.engine.run.assert_not_called()

    def test_partial_schema_is_not_dropped(self):
        self.engine.mysql.side_effect = ['Tables\nbot_a\n', 'bots_version\n0\n']
        with self.assertRaisesRegex(ValueError, 'Incomplete bot schema'):
            matched_release.bootstrap_bots(self.engine, self.sql)
        self.engine.run.assert_not_called()

    def test_missing_roster_with_nonzero_version_is_not_reinitialized(self):
        self.engine.mysql.side_effect = ['Tables\ncharacter_data\n', 'bots_version\n9054\n']
        with self.assertRaisesRegex(ValueError, 'Incomplete bot schema'):
            matched_release.bootstrap_bots(self.engine, self.sql)
        self.engine.run.assert_not_called()

    def test_changed_bootstrap_is_rejected_before_sql(self):
        self.sql.write_text('DROP TABLE character_data;')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            matched_release.bootstrap_bots(self.engine, self.sql)
        self.engine.mysql.assert_not_called()
