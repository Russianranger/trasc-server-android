"""Layout safety and calibration for live EQ hotbars and spell gems."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class CompanionActionTests(unittest.TestCase):
    def test_live_slot_calibration(self):
        repo = Path(__file__).resolve().parents[1]
        package = 'io/github/russianranger/trasc'
        compiler = ['javac'] if shutil.which('javac') else ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main']
        with tempfile.TemporaryDirectory() as out:
            subprocess.run(compiler + ['-d', out,
                repo / 'app/src/main/java' / package / 'CompanionActionLayout.java',
                repo / 'tests/java' / package / 'CompanionActionLayoutHostTest.java'],
                check=True, timeout=60)
            subprocess.run(['java', '-cp', out, package.replace('/', '.') + '.CompanionActionLayoutHostTest'],
                           check=True, timeout=20)
