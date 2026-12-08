"""Exercise the read-only StoneUI importer using synthetic pixels, without a client install."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest


class CompanionStoneArtTests(unittest.TestCase):
    def test_all_frames_timings_and_bounds(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        package = 'io/github/russianranger/trasc'
        compiler = ['javac'] if shutil.which('javac') else ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main']
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(compiler + ['-d', work, root / 'app/src/main/java' / package / 'CompanionStoneArt.java',
                root / 'tests/java' / package / 'CompanionStoneArtHostTest.java'], check=True, timeout=60)
            subprocess.run(['java', '-cp', work, package.replace('/', '.') + '.CompanionStoneArtHostTest', work],
                           check=True, timeout=20)
