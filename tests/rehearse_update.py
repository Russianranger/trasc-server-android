"""Never run on a live profile. Uses synthetic x86 PE fixture and a disposable ARM64 world."""
import sys
import hashlib
import json
import shutil
from pathlib import Path

sys.path.insert(0, '/opt/trasc')
from engine import Engine
import content_baseline
import client_spellbook
from test_client_spellbook import synthetic
import world_update
import world_sql
import bots
import secrets
import world_checkpoint as cp
import world_target as target
import verify_fresh_matched_install as fresh

work = Path('/fresh/work')
def prepare():
    e = Engine(work)
    try:
        e.config.update(workers=1, jobs=4)
        e.save()
        e.import_source({'url':target.matched_release.TRIPTYCH_REPOSITORY,'ref':target.COMMIT})
        shutil.copyfile('/fresh/maps.zip',work/'incoming/maps.zip')
        e.import_maps({'file':'maps.zip'})
    finally:
        e.shutdown()

def bot_rule(e):
    e.ensure_db(existing_only=True)
    return e.mysql("SELECT rule_value FROM rule_values JOIN rule_sets "
                   "ON rule_values.ruleset_id=rule_sets.ruleset_id "
                   "WHERE rule_sets.name='default' AND rule_name='Bots:Enabled';").splitlines()[1:]


def previous():
    assert {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
    fresh.main(seed_sha=fresh.sha(Path('/fresh/seed.zip')), expected_initial='9332\t0\t536')
    e=Engine(work)
    try:
        client=work/'client/current'
        cp.write(work,'client/current/trasc-client.json',dict(executable='eqgame.exe',imported=True,imported_at=12345))
        (client/'eqhost.txt').write_bytes(b'[LoginServer]\r\nHost=127.0.0.1:5999\r\n')
        raw=synthetic(True)
        (client/'eqgame.exe').write_bytes(raw)
        # Only the dummy client fingerprint differs from a real installation.
        client_spellbook.BASE_SHA256=hashlib.sha256(raw).hexdigest()
        client_spellbook.mutate(e,'client_spellbook_apply',{'confirm_apply':True, 'revision':client_spellbook.BASE_SHA256})
        assert client_spellbook.status(e)['patched']
        # Match the failure on an existing versioned world with bot tables,
        # two bots, a disabled rule, older maps and no merchant stock cache.
        assert work == Path('/fresh/work') and bot_rule(e)==['true']
        assert e.mysql('SELECT COUNT(*) FROM bot_data WHERE owner_id=890003;').splitlines()[1:]==['2']
        e.mysql("UPDATE rule_values SET rule_value='false' WHERE rule_name='Bots:Enabled';")
        e.mysql("DROP TABLE IF EXISTS merchantlist_temp;")
        (work/'maps'/content_baseline.MAPS_MARKER).unlink(missing_ok=True)
        assert bot_rule(e)==['false']
        r=e.dispatch('world_update', {'native_dinput8':True})
        assert r['status'] in ('verified','review') and len(r['sql'])==8
        assert bot_rule(e)==['false']
        assert e.mysql("SELECT COUNT(*) FROM pets;").splitlines()[1:]==['0']
        print('PASS: installed the actual 0.13.1 world with empty pets',flush=True)
    finally:
        e.shutdown()


def offline():
    assert {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
    client_spellbook.BASE_SHA256=hashlib.sha256(synthetic(True)).hexdigest()
    e=Engine(work)
    try:
        assert bot_rule(e)==['false']
        assert cp.active(e)['source_commit']==target.PREVIOUS
        assert e.start({})['endpoint'].startswith('127.0.0.1:')
        assert e.stop({})['clean_shutdown'] and bot_rule(e)==['false']
        print('PASS: previous revision works offline with new launcher', flush=True)
        def staged(repo, ref, dest):
            assert repo==target.matched_release.TRIPTYCH_REPOSITORY and ref==target.COMMIT
            Path('/fresh/next.zip').rename(dest)
            return dict(repo=repo,ref=ref,commit=ref)
        e.github_download=staged
        r=e.dispatch('world_update', {'native_dinput8':True})
        print('Updated',r['status'],r['build'],r['startup'],len(r['nms']),len(r['sql']),r['bots'],flush=True)
        assert r['status'] in ('verified','review') and len(r['nms'])==44 and set(r['sql'])==set(world_sql.REPAIRS) and r['exported']==8
        assert r['startup']=='zone registered' and r['build']=='built'
        assert r['merchant_cache']=='existing table retained'
        assert bot_rule(e)==['false']
        log=(work/'logs/world.log').read_text(errors='replace')
        assert 'Bot tables found but rule not enabled, enabling' not in log
        assert 'merchantlist_temp' not in log and 'ApplyForkDataFixes' not in log
        for name in ('2026_12_21_pet_definitions.sql','2026_12_22_swarm_pet_definitions.sql'):
            assert r['sql'][name]['applied'] and r['sql'][name]['verified'], r['sql'][name]
        print('PASS: both pet repairs applied to the versioned database',flush=True)
        repeat=e.dispatch('world_update', {'native_dinput8': True})
        assert repeat['status'] in ('current','review') and ('rebuild' in repeat['message'] or 'Up to date' in repeat['message'])
        def compare(level):
            e.ensure_db(existing_only=True)
            assert e.mysql('SELECT level FROM character_data WHERE id=890003;').splitlines()[1:]==[str(level)]
            assert len(e.mysql('SELECT bot_id FROM bot_data WHERE owner_id=890003;').splitlines())==3
        def restore():
            point=world_update.status(e)['previous']
            assert e.dispatch('world_restore',dict(confirmed=True, checkpoint=point))['status']=='restored'
        compare(35)
        assert e.start({})['endpoint'].startswith('127.0.0.1:')
        assert e.stop({})['clean_shutdown']
        assert bot_rule(e)==['false']
        print('PASS: normal offline Play retained the saved bot setting',flush=True)
        e.mysql('UPDATE character_data SET level=36 WHERE id=890003;')
        restore()
        compare(35)
        assert cp.active(e)['source_commit']==target.PREVIOUS
        world_update.guard_start(e)
        world_update.check_database(e,cp.active(e))
        assert e.mysql("SELECT COUNT(*) FROM pets;").splitlines()[1:]==['0']
        restore()
        compare(36)
        world_update.guard_start(e)
        assert cp.active(e)['source_commit']==target.COMMIT
        exercise_bots(e)
        print('PASS: versioned update, no-op, recovery and newer character progress',flush=True)
    finally:
        e.shutdown()

def exercise_bots(e):
    # Deliberately enable creation in this disposable copy only. Fail the
    # second bot inside native Bot::Save and prove the first was never committed.
    from verify_modern_bot_bridge import draft
    e.mysql("UPDATE rule_values SET rule_value='true' WHERE rule_name='Bots:Enabled';")
    names=('Fixtureone','Fixturetwo')
    def batch():
        ctx=bots.context(e)
        args=dict(identity=ctx['identity'],owner_id=890003,request_id=secrets.token_hex(16),
                  drafts=[draft(n) for n in names])
        args['preview_hash']=bots.preview(e,args)['preview_hash']
        return args
    def count():
        return int(e.mysql("SELECT COUNT(*) FROM bot_data WHERE owner_id=890003;").splitlines()[1])
    args=batch()
    e.mysql("CREATE TRIGGER fail_second BEFORE INSERT ON bot_data FOR EACH ROW "
            "SET NEW.name=IF(NEW.name='Fixturetwo',NULL,NEW.name);")
    try:
        try:
            bots.generate(e,args)
        except ValueError:
            pass
        else:
            raise AssertionError('expected the second bot insert to fail')
        assert count()==2
        assert e.mysql("SELECT COUNT(*) FROM trasc_bot_creation_receipts WHERE request_id='"+
                       args['request_id']+"';").splitlines()[1:]==['0']
    finally:
        e.mysql("DROP TRIGGER fail_second;")
    args=batch()
    assert len(bots.generate(e,args)['bots'])==2 and count()==4
    assert bots.generate(e,args)['idempotent'] and count()==4
    print('PASS: failed second save rolls back batch and retry creates exactly two bots', flush=True)


if __name__=='__main__':
    try:
        if sys.argv[1]=='prepare': prepare()
        elif sys.argv[1]=='previous': previous()
        else: offline()
    except Exception:
        for name in ['operation.log','server-build.log','world-build.log','world-migration.log','world.log']:
            path=work/'logs'/name
            if path.is_file():
                print(name,path.read_text(errors='replace')[-1800:],flush=True)
        raise
