"""Never run on a live profile. Uses synthetic x86 PE fixture and a disposable ARM64 world."""
import sys
import hashlib
import json
import shutil
from pathlib import Path
import time
sys.path.insert(0, '/opt/trasc')
from engine import Engine
import client_spellbook
from test_client_spellbook import synthetic
import world_update
import world_checkpoint as cp
import world_target as target
import verify_fresh_matched_install as fresh

work = Path('/fresh/work')
def prepare():
    e = Engine(work)
    try:
        e.config.update(workers=1, jobs=2)
        e.save()
        e.import_source({'url':target.matched_release.TRIPTYCH_REPOSITORY,'ref':target.COMMIT})
        shutil.copyfile('/fresh/maps.zip',work/'incoming/maps.zip')
        e.import_maps({'file':'maps.zip'})
    finally:
        e.shutdown()

def offline():
    assert {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
    fresh.main()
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
        print('Starting offline update', flush=True)
        r=e.dispatch('world_update', {'native_dinput8':True})
        print('Updated',r['status'],r['build'],r['startup'],len(r['nms']),len(r['sql']),r['bots'],flush=True)
        assert r['status'] in ('verified','review') and len(r['nms'])==44 and len(r['sql'])==8 and r['exported']==8
        assert r['startup']=='zone registered'
        repeat=e.dispatch('world_update', {'native_dinput8': True})
        assert repeat['status'] in ('current','review') and 'rebuild' in repeat['message'] or 'Up to date' in repeat['message']
        def compare(level):
            e.ensure_db(existing_only=True)
            assert e.mysql('SELECT level FROM character_data WHERE id=890003;').splitlines()[1:]==[str(level)]
            assert len(e.mysql('SELECT bot_id FROM bot_data WHERE owner_id=890003;').splitlines())==3
        def restore():
            point=world_update.status(e)['previous']
            assert e.dispatch('world_restore',dict(confirmed=True, checkpoint=point))['status']=='restored'
        compare(35)
        e.mysql('UPDATE character_data SET level=36 WHERE id=890003;')
        restore()
        compare(35)
        assert not cp.active(e)
        restore()
        compare(36)
        world_update.guard_start(e)
        assert cp.active(e)['source_commit']==target.COMMIT
        print('PASS: versioned update, no-op, recovery and newer character progress',flush=True)
    finally:
        e.shutdown()

if __name__=='__main__':
    try:
        if sys.argv[1]=='prepare': prepare()
        else: offline()
    except Exception:
        for name in ['operation.log','server-build.log','world-build.log','world-migration.log','world.log']:
            path=work/'logs'/name
            if path.is_file():
                print(name,path.read_text(errors='replace')[-1800:],flush=True)
        raise
