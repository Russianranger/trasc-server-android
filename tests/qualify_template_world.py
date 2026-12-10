"""Exercise the v2 PEQ template and a representative fork on ARM64.

The fork fixture is the pinned Traditional tree plus an actual C++ include.
Staging runs online, then a second container opens the installed named world
with only loopback. No game client or copyrighted client data is required.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

from engine import Engine
from integration_traditional_runtime import make_assets
import source_updates


FIXTURES = Path('/fixtures')
WORLD = Path('/work')
SOURCE_UNIT = 'eqlaunch/eqlaunch.cpp'
DEPENDENCY = 'submodules/fixturedep'
HEADER = 'include/qualification.hpp'
HEADER_BYTES = b'#pragma once\nconstexpr int qualification_version = 120;\n'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixture_archives(recipe):
    # Prepare the original server using the launcher's repository importer, so
    # the fixture also includes the exact websocketpp required by Traditional.
    upstream = Engine('/fixture-upstream', 'traditional')
    try:
        upstream.import_source({'url': recipe['repo'], 'ref': recipe['ref']})
        source = upstream.source_root()
        fork = FIXTURES/'qualification-fork.zip'
        include = (f'#include "../{DEPENDENCY}/{HEADER}"\n'
                   'static_assert(qualification_version == 120, "Wrong template dependency");\n').encode()
        entries = source_updates.inventory(source)
        assert SOURCE_UNIT in entries
        assert not any(name.startswith(DEPENDENCY + '/') for name in entries)
        with zipfile.ZipFile(fork, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for name in sorted(entries):
                if name == SOURCE_UNIT:
                    archive.writestr(name, include + (source/name).read_bytes())
                else:
                    archive.write(source/name, name)
        shutil.copyfile(upstream.work/'incoming'/make_assets(upstream), FIXTURES/'assets.zip')
    finally:
        upstream.shutdown()

    with zipfile.ZipFile(FIXTURES/'dependency.zip', 'w') as archive:
        archive.writestr('fixturedep/' + HEADER, HEADER_BYTES)
    for kind, name in [('maps', 'maps.zip'), ('assets', 'assets.zip'), ('dependency', 'dependency.zip')]:
        item = dict(id=kind, kind=kind, label='Qualification ' + kind,
                    filename=name, sha256=sha(FIXTURES/name))
        if kind == 'dependency':
            item.update(target=DEPENDENCY, stripRoot='fixturedep')
        recipe['requirements']['files'].append(item)
    recipe['name'] = 'Cold template qualification'
    (FIXTURES/'qualification-template.json').write_text(json.dumps(recipe, indent=2) + '\n')


def project(work, recipe):
    # The Android service projects this validated requirements object into the
    # selected world's run directory before starting the Python engine.
    path = work/'run/template-requirements.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recipe['requirements']))
    return Engine(work, recipe['family'], instance='world1' if work == WORLD else 'world2',
                  client_kind=recipe['client'], source_repo=recipe['repo'], source_ref=recipe['ref'],
                  template_requirements=str(path))


def status(engine):
    report = engine.dispatch('template_inputs_status', {})
    return {row['id']: row for row in report['inputs']}


def import_archive(engine, path, operation, **options):
    target = engine.work/'incoming'/path.name
    shutil.copyfile(path, target)
    try:
        return engine.dispatch(operation, dict(file=target.name, **options))
    finally:
        target.unlink(missing_ok=True)


def acquire(engine, recipe):
    assert all(row['state'] == 'missing' for row in status(engine).values())
    import_archive(engine, FIXTURES/'qualification-fork.zip', 'import_source')
    for item in recipe['requirements']['files']:
        if item.get('url'):
            print('Downloading and verifying ' + item['id'], flush=True)
            engine.dispatch('template_input_download', {'id': item['id']})
        else:
            import_archive(engine, FIXTURES/item['filename'], 'template_input_import', id=item['id'])
    rows = status(engine)
    assert all(row['state'] == 'available' for row in rows.values()), rows
    assert len(rows['peq-seed']['database_choices']) == 1, rows['peq-seed']
    client = engine.dispatch('template_inputs_status', {})['client']
    assert client['state'] == 'missing' and client['builds'] == recipe['requirements']['client_builds'], client
    assert not engine.config['database_imported']
    assert not (engine.source_root()/DEPENDENCY/HEADER).exists()
    assert not engine.server_running()


def verify_transfer(engine, recipe):
    exported = engine.dispatch('offline_source_export', {})
    bundle = engine.work/exported['file']
    sibling = project(Path('/independent-world'), recipe)
    try:
        rows = status(sibling)
        assert all(row['state'] == 'missing' for row in rows.values()), rows
        import_archive(sibling, bundle, 'import_source')
        assert (sibling.source_root()/DEPENDENCY/HEADER).read_bytes() == HEADER_BYTES
        rows = status(sibling)
        assert rows['dependency']['state'] in ('available', 'applied'), rows
        assert rows['peq-seed']['state'] == 'missing' and rows['peq-quests']['state'] == 'missing', rows
        assert not sibling.config['database_imported']
        # Simulate a local-file picker on a device with no external interface.
        import_archive(sibling, FIXTURES/'maps.zip', 'template_input_import', id='maps')
        assert status(sibling)['maps']['state'] == 'available'
    finally:
        sibling.shutdown()


def offline(engine, recipe):
    assert set(Path('/sys/class/net').iterdir()) == {Path('/sys/class/net/lo')}
    assert not list((engine.work/'builds').iterdir()), 'Expected an empty compiler cache'
    rows = status(engine)
    assert all(row['state'] == 'available' for row in rows.values()), rows
    # A mismatched picker file must leave the verified local copy usable.
    try:
        import_archive(engine, FIXTURES/'maps.zip', 'template_input_import', id='dependency')
    except ValueError:
        assert status(engine)['dependency']['state'] == 'available'
    else:
        raise AssertionError('Accepted a ZIP with the wrong declared SHA-256')
    readiness = engine.dispatch('offline_build_status', {})
    assert not readiness['ready'] and not readiness['can_build'], readiness
    engine.dispatch('template_input_apply', {'id': 'dependency', 'confirm': True})
    assert (engine.source_root()/DEPENDENCY/HEADER).read_bytes() == HEADER_BYTES
    readiness = engine.dispatch('offline_build_status', {})
    assert not readiness['ready'] and readiness['can_build'], readiness
    for item in recipe['requirements']['files']:
        if item['kind'] != 'dependency':
            print('Applying pinned ' + item['id'], flush=True)
            engine.dispatch('template_input_apply', {'id': item['id'], 'confirm': True})
    rows = status(engine)
    assert all(row['state'] == 'applied' for row in rows.values()), rows
    assert engine.config['database_imported']

    engine.config['workers'] = 1
    engine.save()
    print('Compiling the fork with its declared header, disconnected', flush=True)
    engine.dispatch('offline_verify_build', {'jobs': 2})
    readiness = engine.dispatch('offline_build_status', {})
    assert readiness['ready'], readiness
    verify_transfer(engine, recipe)
    engine.dispatch('deploy', {})
    started = engine.dispatch('start', {})
    assert engine.server_running() and started['endpoint'].startswith('127.0.0.1:'), started
    result = dict(family=engine.profile, instance=engine.instance, base_revision=recipe['ref'],
                  fixture_source_unit=SOURCE_UNIT, compiled_header=DEPENDENCY + '/' + HEADER,
                  downloaded=[r['id'] for r in recipe['requirements']['files'] if 'url' in r],
                  applied_inputs={key: row['state'] for key, row in rows.items()},
                  verified_portable_source=True, isolated_worlds=True, clean_build=True,
                  deployed=True, started=True, network='loopback only', endpoint=started['endpoint'])
    print(json.dumps(result), flush=True)
    Path('/evidence/result.json').write_text(json.dumps(result, indent=2) + '\n')


def qualify(mode):
    if mode == 'prepare':
        recipe = json.loads((FIXTURES/'template.json').read_text())
        fixture_archives(recipe)
    else:
        recipe = json.loads((FIXTURES/'qualification-template.json').read_text())
    engine = project(WORLD, recipe)
    try:
        (acquire if mode == 'prepare' else offline)(engine, recipe)
    except Exception:
        for path in sorted((engine.work/'logs').glob('*.log')):
            if path.is_file() and path.stat().st_size:
                with path.open('rb') as stream:
                    stream.seek(max(0, path.stat().st_size - 2800))
                    print(path.name, stream.read().decode(errors='replace'), file=sys.stderr, flush=True)
        raise
    finally:
        engine.shutdown()
