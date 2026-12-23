"""Compile the Android-adapted Triptych save and DBcore methods with the pinned fork fixtures."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import modern_bot_bridge as bridge

SERVER = os.getenv('TRASC_SERVER_SOURCE')


@unittest.skipUnless(SERVER and shutil.which('g++'), 'needs Triptych and g++')
class BotTransactions(unittest.TestCase):
    def test_atomic_save_and_shared_connection(self):
        root = Path(SERVER)
        fixtures = root.parent/'tools/fork_fixtures'
        extract = runpy.run_path(str(fixtures/'run_fixtures.py'))['extract']
        output = bridge.output_files(root, 'custom')
        # F158's deletion must retain its own strict transaction byte for byte.
        method = b'bool Bot::DeleteBot()'
        self.assertIn(method, output['zone/bot.cpp'])
        self.assertEqual(output['zone/bot.cpp'].split(method,1)[1],
                         (root/'zone/bot.cpp').read_bytes().split(method,1)[1])
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            for path, data in output.items():
                (out/path).parent.mkdir(exist_ok=True, parents=True)
                (out/path).write_bytes(data)

            def compile_and_run(name, source):
                cpp = out/(name+'.cpp')
                cpp.write_text(source)
                subprocess.run(['g++', '-std=c++20', str(cpp), '-o', str(out/name)], check=True)
                subprocess.run([str(out/name)], check=True, stdout=subprocess.PIPE, timeout=30)

            # Compile the real save, using the fork's store and failing each half
            # of the contract independently. There must be no inner commit.
            base = (fixtures/'cpp/test_persistence.cpp').read_text()
            test = base[:base.index('} database;')]+'} database;\n'
            test = test.replace('struct Database {', '''struct Database {
                bool batch=false;
                bool TrascAtomicBatch() const { return batch; }''')
            test += extract(out/'zone/bot.cpp', r'bool Bot::Save\(\)')
            test += '''
#include <cassert>
int main() {
    auto& store = database.botdb;
    store.committed = 42;
    Bot first{0}, second{0};
    database.batch = true;
    assert(!first.Save());
    database.TransactionBeginStrict();
    assert(first.Save() && first.id && database.active && store.committed == 42);
    store.reject = 3;
    assert(!second.Save() && second.id == 0 && database.active && database.failed);
    assert(!first.Save());
    database.TransactionRollbackStrict();
    assert(store.committed == 42);
    store.reject = -1;
    database.failed = false;
    database.TransactionBeginStrict();
    assert(first.Save() && second.Save() && database.active && store.committed == 42);
    database.TransactionCommitStrict();
    assert(store.committed == 63);
    database.batch = false;
    store.committed = 42;
    store.reject = 2;
    assert(!first.Save() && !database.active && store.committed == 42);
    store.reject = -1;
    assert(first.Save() && !database.active && store.committed == 63);
}
'''
            compile_and_run('bot_save',test)
            hdr, cpp = out/'common/dbcore.h', out/'common/dbcore.cpp'
            guard = extract(hdr, r'bool TrascAtomicBatch\(',r'DBcore\(\);')
            (out/'dbcore_setmysql.inc').write_text(extract(hdr,r'void SetMySQL\(const DBcore &o\)'))
            methods = [r'DBcore::DBcore\(',r'MySQLRequestResult DBcore::QueryDatabase\(const char',
                       r'bool DBcore::Open\(uint32',r'MySQLRequestResult DBcore::TransactionBeginStrict\(',
                       r'MySQLRequestResult DBcore::TransactionCommitStrict\(',
                       r'void DBcore::TransactionRollbackStrict\(',r'bool DBcore::TransactionStrictFailed\(']
            (out/'dbcore_strict.inc').write_text('\n'.join(extract(cpp,m) for m in methods))
            test = (fixtures/'cpp/test_dbcore_strict.cpp').read_text()
            test = '#include <set>\n#include <regex>\n#include <cassert>\n'+test.replace('class DBcore {\npublic:', 'class DBcore {\npublic:\n'+guard)
            test = test.replace('int main()\n{','''int main()
{
    {
        DBcore owner, borrower;
        owner.pHost = "fixture";
        assert(owner.Open());
        borrower.SetMySQL(owner);
        assert(owner.TransactionBeginStrict().Success());
        owner.SetTrascAtomicBatch(true);
        borrower.SetTrascAtomicBatch(true);
        assert(borrower.QueryDatabase("SELECT 1").Success());
        assert(borrower.GetTrascQueryFailures()==0);
        for (DBcore* connection : {&owner, &borrower}) {
            connection->pStatus = Error;
            bool rejected=false;
            try { connection->QueryDatabase("SELECT 2"); }
            catch (const std::runtime_error&) { rejected=true; }
            assert(rejected && connection->GetTrascQueryFailures()==1);
        }
    }
''')
            compile_and_run('shared_db',test)
