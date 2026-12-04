"""Run the published 0.7.1 importer, matched installer and bot path on the repaired seed."""
import json
from pathlib import Path
from verify_fresh_matched_install import main

receipt = json.loads(Path('/fresh/seed.json').read_text())
main(seed_sha=receipt['output_sha256'], original_seed='/fresh/original.zip',
     expected_initial='9332\t0\t536')
