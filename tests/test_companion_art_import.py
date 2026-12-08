"""Check standalone StoneUI art import with no client installation or network."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest


class CompanionArtImportTests(unittest.TestCase):
    def test_import_switch_recovery_and_rollbacks(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        package = 'io/github/russianranger/trasc'
        src = root / 'app/src/main/java' / package
        compiler = ['javac'] if shutil.which('javac') else ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main']
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(compiler + ['-d', work, src / 'CompanionStoneArt.java',
                            src / 'CompanionArtImport.java', root / 'tests/java' / package / 'CompanionArtImportHostTest.java'],
                           check=True, timeout=60)
            subprocess.run(['java', '-Xmx36m', '-cp', work, package.replace('/', '.') + '.CompanionArtImportHostTest', work],
                           check=True, timeout=40)
