"""Run tile, format and invalid-input tests on synthetic assets without a client install."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest


class CompanionAtlasTests(unittest.TestCase):
    def test_local_tile_reader(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        package = 'io/github/russianranger/trasc'
        compiler = ['javac'] if shutil.which('javac') else ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main']
        with tempfile.TemporaryDirectory() as work:
            sources = root / 'app/src/main/java' / package
            subprocess.run(compiler + ['-d', work, sources / 'CompanionAtlas.java', sources / 'CompanionTexture.java',
                root / 'tests/java' / package / 'CompanionAtlasHostTest.java'], check=True, timeout=60)
            subprocess.run(['java', '-cp', work, package.replace('/', '.') + '.CompanionAtlasHostTest', work],
                           check=True, timeout=20)
