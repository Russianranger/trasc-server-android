"""Server-template routing for isolated user-created worlds."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import DEFAULT_REPO, Engine, profile_source
import matched_release
import source_updates
import traditional_build


class NamedWorldTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_slots_are_isolated_and_retain_family_on_the_daemon(self):
        repo = 'https://github.com/Example/Shard'
        first = Engine(self.root / 'first', 'custom', 'world1', 'rof2', repo, 'dev/world')
        second = Engine(self.root / 'second', 'custom', 'world2', 'hailstone')
        builtin = Engine(self.root / 'builtin')
        first_state = first.state()
        self.assertEqual((first_state['profile'], first_state['instance']), ('custom', 'world1'))
        self.assertEqual((first_state['settings']['repo'], first_state['settings']['ref']), (repo, 'dev/world'))
        self.assertEqual((second.state()['client_identity']['kind'], second.config['repo']), ('hailstone', DEFAULT_REPO))
        self.assertTrue(builtin.state()['matched_install_available'])
        self.assertFalse(first_state['matched_install_available'])
        self.assertFalse(second.state()['matched_install_available'])
        self.assertNotEqual(first.config['db_password'], second.config['db_password'])
        with self.assertRaisesRegex(ValueError, 'different world'):
            Engine(first.work, 'custom', 'world2', 'rof2')
        with self.assertRaisesRegex(ValueError, 'different world'):
            Engine(first.work, 'custom', 'world1', 'tob')
        with self.assertRaisesRegex(ValueError, 'different world'):
            Engine(first.work, 'custom')
        with self.assertRaisesRegex(ValueError, 'World profile changed'):
            first.dispatch('client_identity_status', {'__profile': 'world1'})
        self.assertEqual(second.dispatch('client_identity_status', {'__profile': 'custom'})['kind'], 'hailstone')

    def test_package_checks_must_run_before_preview_or_database_changes(self):
        world = Engine(self.root / 'named', 'custom', 'world1', 'rof2', DEFAULT_REPO, 'main')
        self.assertFalse(matched_release.eligible(world))
        with self.assertRaisesRegex(ValueError, 'Build this world'):
            world.dispatch('setup_plan', {'tasks': [{'operation': 'setup_matched_install'}]})
        for action in ('matched_release_preview', 'matched_release_apply'):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, 'Build this world'):
                world.dispatch(action, {})
        marker = world.work / 'sources/current/trasc-source.json'
        marker.parent.mkdir()
        commit = matched_release.pin()['source_commit']
        for source, eligible in [
            ({'type': 'github', 'repo': DEFAULT_REPO, 'commit': commit}, True),
            ({'type': 'github', 'repo': DEFAULT_REPO, 'commit': '0' * 40}, False),
            ({'type': 'archive'}, False),
            ({'type': 'github', 'repo': 'https://github.com/Test/Fork', 'commit': commit}, False),
        ]:
            with self.subTest(source=source):
                marker.write_text(json.dumps(source))
                self.assertEqual(matched_release.eligible(world), eligible)

    def test_shipped_092_recipe_remains_eligible_with_the_same_verifier_and_bridges(self):
        self.assertEqual(traditional_build._recipe_identity(traditional_build.V092_ADAPTER_SHA256),
                         '1de59c2caf819d216e04d466f834f9190a838ba0bcd64d82e44e78a6bbff28ad')

    def test_named_traditional_updates_use_the_configured_branch(self):
        repo = 'https://github.com/Example/Custom-EQEmu'
        world = Engine(self.root / 'world', 'traditional', 'world2', 'rof2', repo, 'release/device')
        self.assertEqual(source_updates.status(world)['target_revision'], 'release/device')
        with patch.object(world, 'github_download', side_effect=ValueError('offline')) as download:
            with self.assertRaisesRegex(ValueError, 'offline'):
                source_updates._candidate(world, world.work / 'test-fetch', {})
            self.assertEqual(download.call_args.args[:2], (repo, 'release/device'))
        stock = Engine(self.root / 'traditional', 'traditional')
        self.assertEqual(source_updates.status(stock)['target_revision'], traditional_build.REVISION)

    def test_template_contract_fails_before_writing_an_invalid_slot(self):
        target = self.root / 'invalid'
        for args in [
            ('custom', 'world4', 'rof2'), ('traditional', None, 'tob'),
            ('takp', 'world1', 'rof2'), ('custom', 'world1', 'takp'),
            ('takp', 'world1', 'takp', DEFAULT_REPO, 'main'),
            ('custom', 'world1', 'rof2', None, 'main'),
            ('custom', None, 'rof2', DEFAULT_REPO, 'main'),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                Engine(target, *args)
            self.assertFalse(target.exists())
        self.assertEqual(profile_source('https://github.com/Example/Shard.git', ''), ('https://github.com/Example/Shard', ''))
        for url, ref in [(DEFAULT_REPO + '/', 'main'), (DEFAULT_REPO, 'bad/../branch'),
                         (DEFAULT_REPO + '?ref=hi', ''), (DEFAULT_REPO, '--no-verify'),
                         ('https://github.com/Example/...git', ''), ('file:///Repository', '')]:
            with self.subTest(url=url, ref=ref), self.assertRaises(ValueError):
                profile_source(url, ref)


if __name__ == '__main__':
    unittest.main()
