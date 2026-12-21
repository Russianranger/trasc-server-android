"""Optional heavy rehearsal, always in a new temporary directory. Allow 3 GiB and 410k inodes."""
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

import world_checkpoint as cp


def run():
    start = time.monotonic()
    def log(text):
        print(f'{time.monotonic()-start:.1f} s  {text}', flush=True)
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        engine = SimpleNamespace(work=work, server_running=lambda: False, db=None, check_cancel=lambda: None)
        cp.space(work, 3*1024**3)
        cp.write(work, 'settings.json', {'profile':'custom'})
        (work/'database/mysql').mkdir(parents=True)
        (work/'database/roster').write_bytes(b'original roster')
        (work/'server/bin').mkdir(parents=True)
        (work/'server/bin/world').write_bytes(b'original binary')
        client = work/'client/current'
        client.mkdir(parents=True)
        for i in range(200001):
            directory = client / str(i//1000)
            if i%1000 == 0:
                directory.mkdir()
            (directory/str(i)).write_bytes(str(i).encode())
        log('200001 regular client files created')
        point = cp.create(engine)
        log('Cold checkpoint passed read-back')
        cp.begin(work,point,'update')
        (client/'199/199974').unlink()
        (work/'database/roster').write_bytes(b'incomplete')
        (work/'server/bin/world').write_bytes(b'incomplete')
        assert cp.recover(work)
        assert (client/'199/199974').read_bytes()==b'199974'
        assert (work/'database/roster').read_bytes()==b'original roster'
        assert (work/'server/bin/world').read_bytes()==b'original binary'
        assert not (work/cp.PENDING).exists()
        assert cp.read(work,cp.REPORT)['status']=='recovered'
        log('PASS: recovered and verified '+str(point['inventory']['entries'])+' entries after interrupted activation')


if __name__ == '__main__':
    run()
