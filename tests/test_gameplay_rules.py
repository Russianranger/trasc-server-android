"""Saved rule recovery must survive failures and repeated migration attempts."""
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
import gameplay_rules as rules


class GameplayRulesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.values = {(1, b'Custom:StarvationDeath'): b'false', (7, b'Custom:AbsolutePetLimit'): b'9',
                       (7, b'Custom:Text'): b"tab\tline\nquote'\\"}
        self.before = dict(self.values)
        self.fail = False
        self.engine = SimpleNamespace(work=Path(self.temp.name), profile='custom', config={'database': 'peq'},
            mysql=self.mysql, run=self.migrate, server_running=lambda: False)

    def mysql(self, query, **kwargs):
        if query.startswith('SELECT ruleset_id FROM rule_sets'):
            return 'ruleset_id\n1\n'
        if "VALUES (1,'Bots:Enabled','true')" in query:
            self.values[1,b'Bots:Enabled'] = b'true'
            return
        if query.startswith('DELETE FROM rule_values'):
            self.values.pop((1,b'Bots:Enabled'), None)
            return
        if query.startswith('SELECT'):
            return 'id\tname\tvalue\n' + ''.join(f'{i}\t{n.hex().upper()}\t{v.hex().upper()}\n'
                                               for (i, n), v in sorted(self.values.items()))
        for number, name, value in re.findall(r"\((\d+),UNHEX\('([0-9A-F]+)'\),UNHEX\('([0-9A-F]*)'\)\)", query):
            self.values[int(number), bytes.fromhex(name)] = bytes.fromhex(value)

    def migrate(self, *args, **kwargs):
        self.assertEqual(args[0][:2], ['env', 'FORCE_INTERACTIVE=1'])
        for key in self.values:
            self.values[key] = b'upstream override'
        self.values[1, b'Custom:NewFeature'] = b'true'
        if self.fail:
            raise RuntimeError('migration interrupted')

    def test_all_rulesets_restored_new_upstream_rules_retained(self):
        result = rules.migrate(self.engine)
        self.assertEqual(result['preserved_rules'], 3)
        self.assertTrue(all(self.values[k] == v for k, v in self.before.items()))
        self.assertEqual(self.values[1, b'Custom:NewFeature'], b'true')
        self.assertFalse(rules._path(self.engine).exists())

    def test_failed_migration_retains_original_journal_for_next_attempt(self):
        self.fail = True
        with self.assertRaisesRegex(RuntimeError, 'interrupted'):
            rules.migrate(self.engine)
        original = rules._path(self.engine).read_bytes()
        self.values[1, b'Custom:StarvationDeath'] = b'partially migrated'
        self.assertEqual(rules.snapshot(self.engine)['rules'][0][2], b'false'.hex().upper())
        self.assertEqual(rules._path(self.engine).read_bytes(), original)
        self.fail = False; rules.migrate(self.engine)
        self.assertTrue(all(self.values[k] == v for k, v in self.before.items()))

    def test_journal_cannot_cross_databases(self):
        rules.snapshot(self.engine)
        self.engine.config['database'] = 'other'
        with self.assertRaisesRegex(ValueError, 'another database'):
            rules.snapshot(self.engine)

    def test_bot_migrations_restore_disabled_rule_on_success_and_failure(self):
        self.values[1,b'Bots:Enabled'] = b'false'
        original = self.engine.run
        def native(*args, **kwargs):
            self.assertEqual(self.values[1,b'Bots:Enabled'], b'true')
            return original(*args, **kwargs)
        self.engine.run = native
        for failure in (False, True):
            self.fail = failure
            if failure:
                with self.assertRaises(RuntimeError): rules.migrate(self.engine, include_bots=True)
            else:
                rules.migrate(self.engine, include_bots=True)
            self.assertEqual(self.values[1,b'Bots:Enabled'], b'false')

    def test_absent_bot_rule_stays_absent_after_temporary_override(self):
        rules.migrate(self.engine, include_bots=True)
        self.assertNotIn((1,b'Bots:Enabled'), self.values)

    def test_interrupted_temporary_override_is_removed_on_ordinary_start(self):
        record = rules.snapshot(self.engine)
        record['bot_migration_default_ruleset'] = 1
        rules.deployment.atomic(self.engine, rules._path(self.engine), record)
        self.values[1,b'Bots:Enabled'] = b'true'
        rules.migrate(self.engine)
        self.assertNotIn((1,b'Bots:Enabled'), self.values)


if __name__ == '__main__':
    unittest.main()
