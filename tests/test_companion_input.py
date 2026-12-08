"""Exercise the companion touch transform and shared input channel without an Android SDK."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest


class CompanionInputTests(unittest.TestCase):
    def test_companion_control_and_viewport(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        package = 'io/github/russianranger/trasc'
        java = root / 'app/src/main/java' / package
        compiler = ['javac'] if shutil.which('javac') else ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main']
        with tempfile.TemporaryDirectory() as classes:
            subprocess.run(compiler + ['-d', classes, java / 'DisplayInput.java', java / 'CompanionControl.java',
                java / 'CompanionViewport.java', root / 'tests/java' / package / 'CompanionInputHostTest.java'],
                check=True, timeout=60)
            subprocess.run(['java', '-cp', classes, package.replace('/', '.') + '.CompanionInputHostTest'],
                check=True, timeout=20)
