"""Explicit, read-only review of an isolated world's update components.

A green row means live bytes match a known local source/receipt at scan time.
Independent content repositories, database migrations and generated client data
are never inferred current from the server revision or from folder existence.
This module does not fetch, copy, recover, start a database, or alter game files.
"""
import json
from pathlib import Path
import re
import time

import custom_deployment as deployment
import client_launch_compatibility
import content_baseline
import opcode_support
import quest_sync
import source_updates
import traditional_build
import traditional_content
import takp_build
import takp_runtime

LABELS = {'source': 'Imported server source', 'build': 'Built server',
          'deployed': 'Deployed server', 'quests': 'Quests', 'plugins': 'Perl plugins',
          'lua_modules': 'Lua modules', 'maps': 'Maps', 'assets': 'Opcodes & patches',
          'lon': 'Legends of Norrath', 'client_data': 'Generated client data',
          'database': 'Database migrations', 'compatibility': 'Client/server compatibility'}
TARGETS = {'source': 'source-update-check', 'build': 'source-update-build',
           'deployed': 'source-update-deploy', 'quests': 'quest-scan',
           'plugins': 'quest-scan', 'lua_modules': 'quest-scan', 'maps': 'maps-git',
           'assets': 'opcode-scan', 'lon': 'lon-verify', 'client_data': 'export-client',
           'database': 'load-backups', 'compatibility': 'client-spellbook-check'}
STATES = ('current', 'attention', 'review', 'not_applicable')


def _check(engine):
    method = getattr(engine, 'check_cancel', None)
    if method:
        method()


def _path(engine, relative):
    return deployment.confined(engine, Path(engine.work) / relative)


def _presence_condition(engine, relative):
    try:
        return 'review' if _path(engine, relative).exists() else 'missing'
    except (OSError, ValueError):
        return 'review'


def _json(engine, relative):
    path = _path(engine, relative)
    if not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError('Missing or oversized evidence: ' + relative)
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError('Invalid evidence: ' + relative)
    return value


def _row(key, state, detail, **extra):
    extra.setdefault('condition', state)
    return dict(id=key, label=LABELS[key], state=state, detail=detail,
                action={'target': TARGETS[key], 'section': 'manage', 'label': 'Review'}, **extra)


def _digest(engine, path):
    path = deployment.confined(engine, path)
    if not path.is_file():
        raise ValueError('Missing ordinary file: ' + str(path))
    return deployment.digest(path, lambda: _check(engine))


def _source(engine):
    root = _path(engine, 'sources/current')
    metadata = _json(engine, 'sources/current/trasc-source.json')
    revision = metadata.get('commit')
    if revision is not None and not re.fullmatch('[0-9a-fA-F]{40}', str(revision)):
        raise ValueError('The imported source revision is invalid')
    before = source_updates._stat_tree(root)
    if engine.profile == 'traditional':
        digest = traditional_build._tree_sha(traditional_build._inventory(root, lambda: _check(engine), source=True))
    else:
        digest = source_updates.identity(source_updates.inventory(root, lambda: _check(engine)))
    if before != source_updates._stat_tree(root) or metadata != _json(engine, 'sources/current/trasc-source.json'):
        raise ValueError('Source changed during inspection; scan again')
    return {'revision': revision, 'repository': metadata.get('repo'), 'ref': metadata.get('ref'),
            'tree_sha256': digest, 'metadata': metadata, 'scope': 'imported_source',
            'stat_identity': before}


def _build(engine, directory, source):
    """Verify full binary inventory and the build's actual input digest."""
    try:
        info = _json(engine, directory + '/build-info.json')
    except (OSError, ValueError) as error:
        _check(engine)
        return {'state': 'review', 'condition': _presence_condition(engine, directory),
                'revision': None, 'detail': str(error), 'available': False}
    provenance = info.get('source')
    if not isinstance(provenance, dict):
        return {'state': 'review', 'revision': None, 'detail': 'Invalid build source evidence', 'available': True}
    result = {'revision': provenance.get('commit'), 'built': info.get('built'),
              'available': True, 'state': 'review'}
    try:
        if info.get('profile', engine.profile) != engine.profile:
            raise ValueError('The build receipt belongs to a different world profile')
        if not source.get('tree_sha256'):
            raise ValueError('Import and inspect the source before verifying this build')
        expected = info.get('input_sha256') if engine.profile != 'custom' else info.get('source_tree_sha256')
        result['tree_sha256'] = expected
        if not expected:
            raise ValueError('This older build has no complete source fingerprint; build the imported source to establish evidence')
        if expected != source['tree_sha256']:
            result.update(state='attention', condition='outdated', detail='Built from different source bytes. Build and deploy the imported source after reviewing local edits.')
            return result
        # TAKP's receipt records qualified source independently of the importer.
        # Traditional also normalizes import metadata, so compare revision only.
        if source.get('revision') and result['revision'] != source['revision']:
            result.update(state='attention', condition='outdated', detail='The build revision differs from the imported source revision. Build and deploy the selected source.')
            return result
        if engine.profile == 'traditional':
            report = _json(engine, directory + '/verification.json')
            if info.get('verification_sha256') != traditional_build._digest(report):
                raise ValueError('The binary verification receipt changed')
            traditional_build._verification(report, _path(engine, directory), lambda: _check(engine))
            count = len(traditional_build.BINARIES)
        else:
            expected_names = (takp_build.BINARIES if engine.profile == 'takp' else
                              ('world', 'zone', 'loginserver', 'shared_memory', 'ucs', 'eqlaunch', 'queryserv', 'export_client_files'))
            hashes = info.get('binaries')
            if not isinstance(hashes, dict) or set(hashes) != set(expected_names):
                raise ValueError('The build receipt does not fingerprint every required binary')
            for name in expected_names:
                if _digest(engine, _path(engine, directory + '/' + name)) != hashes[name]:
                    result.update(state='attention', condition='modified', detail='Binary differs from its build receipt: ' + name + '. Rebuild or review deployment.')
                    return result
            count = len(expected_names)
        result.update(state='current', detail=str(count) + ' binary hashes and build inputs match the imported source. Runtime compatibility remains subject to the existing launch checks.')
    except (OSError, ValueError, TypeError, KeyError) as error:
        _check(engine)
        result.update(state='review', detail=str(error))
    return result


def _compare(engine, source, destination, exclude=(), previous=None):
    left = deployment.inventory(engine, source, exclude)
    right = deployment.inventory(engine, destination, exclude)
    counts = dict(new=0, changed=0, matching=0, runtime_only=0, errors=0, conflicts=0, untracked_changes=0)
    for name in set(left) | set(right):
        _check(engine)
        a, b = left.get(name), right.get(name)
        key = ('errors' if (a and a.get('error')) or (b and b.get('error')) else
               'runtime_only' if a is None else 'new' if b is None else
               'matching' if a['sha256'] == b['sha256'] else 'changed')
        counts[key] += 1
        if key == 'changed':
            baseline = (previous or {}).get(str(destination / name))
            if not isinstance(baseline, dict) or not baseline.get('sha256'):
                counts['untracked_changes'] += 1
            elif b['sha256'] != baseline['sha256']:
                counts['conflicts'] += 1
    return counts


def _comparison_row(key, counts):
    state = ('review' if counts['errors'] or not sum(counts[name] for name in ('new', 'changed', 'matching')) else
             'attention' if counts['new'] or counts['changed'] else 'current')
    detail = ('{new} new/missing, {changed} changed, {matching} matching, '
              '{runtime_only} runtime-only, {errors} unreadable. ').format(**counts)
    if 'conflicts' in counts:
        detail += str(counts['conflicts']) + ' confirmed local conflicts. '
        if counts.get('untracked_changes'):
            detail += str(counts['untracked_changes']) + ' changed files have no prior baseline; inspect them before replacement. '
    detail += ('Review differences before synchronization; existing edits and runtime-only files are preserved.' if state != 'current' else
               'All imported source files match. Runtime-only files are retained; they are not declared obsolete.')
    condition = ('review' if state == 'review' else 'modified' if counts['changed'] else
                 'missing' if counts['new'] else state)
    return _row(key, state, detail, counts=counts, condition=condition)


def _custom_scripts(engine):
    try:
        root = quest_sync._source(engine)
        manifest = deployment._manifest_path(engine, quest_sync.KIND)
        previous = deployment.read(engine, manifest).get('entries', {}) if manifest.exists() else {}
        if not isinstance(previous, dict):
            raise ValueError('Invalid previous script baseline. Inspect synchronization history.')
        grouped = {}
        for group in quest_sync._groups(engine, root):
            key = 'lua_modules' if group['name'].startswith('lua_modules') else group['name']
            counts = _compare(engine, group['source'], group['destination'], group['exclude'], previous)
            total = grouped.setdefault(key, {name: 0 for name in counts})
            for name, value in counts.items():
                total[name] += value
        return [_comparison_row(key, grouped[key]) for key in ('quests', 'plugins', 'lua_modules')]
    except (OSError, ValueError, KeyError, TypeError) as error:
        _check(engine)
        return [_row(key, 'review', str(error)) for key in ('quests', 'plugins', 'lua_modules')]


def _baseline_row(key, evidence, counts=None):
    counts = dict(evidence['counts'] if counts is None else counts)
    # These bytes differ from the recorded import, so replacing them would
    # replace a local modification. No remote comparison is implied.
    counts['conflicts'] = counts['changed']
    row = _comparison_row(key, counts)
    source = evidence['source']
    label = source.get('repo') or ('archive ' + str(source['archive_sha256'])[:12] if source.get('archive_sha256') else 'recorded component import')
    if source.get('commit'):
        label += ' at ' + str(source['commit'])[:12]
    row['detail'] += ' Compared with ' + label + '; remote freshness is not checked. Server updates do not update this independent component.'
    row['baseline'] = {'tree_sha256': evidence['tree_sha256'], 'source': source}
    return row


def _independent_content(engine):
    rows, checked = [], {}
    if engine.profile == 'traditional':
        components = traditional_content.components(engine)
        for key in ('quests', 'plugins', 'lua_modules'):
            item = components[key]
            record = item.get('source') or {}
            embedded = key == 'quests' or item.get('origin') == 'quests'
            directory = 'server/quests' if embedded else item['path']
            try:
                if directory not in checked:
                    checked[directory] = content_baseline.inspect(engine, _path(engine, directory),
                        'quests' if embedded else key, record)
                evidence = checked[directory]
                row = _baseline_row(key, evidence, evidence['groups'][key] if embedded else evidence['counts'])
            except (OSError, ValueError, TypeError, KeyError) as error:
                _check(engine)
                row = _row(key, 'review' if item.get('imported') else 'attention', str(error))
            row['action']['target'] = 'content-git'
            rows.append(row)
    else:
        try:
            record = _json(engine, 'server/quests/' + takp_runtime.MARKER)
            evidence = content_baseline.inspect(engine, _path(engine, 'server/quests'), 'quests', record)
            rows = [_baseline_row(key, evidence, evidence['groups'][key]) for key in ('quests', 'lua_modules')]
        except (OSError, ValueError, TypeError, KeyError) as error:
            _check(engine)
            rows = [_row(key, 'review', str(error)) for key in ('quests', 'lua_modules')]
        for row in rows:
            row['action']['target'] = 'takp-content-kind'
        rows.insert(1, _row('plugins', 'not_applicable', 'TAKP uses the Lua helpers supplied with its quests; this profile does not deploy the Custom/Traditional Perl plugin component.'))
    return rows


def _assets(engine):
    report = opcode_support.scan(engine, history=False)
    counts = report['counts']
    condition = ('modified' if counts['changed'] else 'missing' if counts['missing'] else report['state'])
    return _row('assets', report['state'], report['detail'], condition=condition,
                counts=dict(new=counts['missing'], changed=counts['changed'], matching=counts['matching'],
                            runtime_only=0, errors=counts['unavailable']), source_label=report['source_label'],
                watch_paths=opcode_support.watch_paths(engine, report) if report['state']=='current' else [])


def _maps(engine):
    root = _path(engine, 'maps')
    if (engine.work / 'run/maps-import-pending.json').exists():
        row = _row('maps', 'attention', 'A map import did not finish. Review the import error and explicitly retry the selected maps; the previous baseline cannot certify a partial replacement.')
    else:
        try:
            marker = takp_runtime.MARKER if engine.profile == 'takp' else content_baseline.MAPS_MARKER
            record = _json(engine, 'maps/' + marker)
            evidence = content_baseline.inspect(engine, root, 'maps', record)
            row = _baseline_row('maps', evidence)
        except (OSError, ValueError, KeyError, TypeError) as error:
            _check(engine)
            present = root.is_dir() and ((root / 'base').is_dir() if engine.profile != 'takp' else any(root.glob('*.map')))
            row = _row('maps', 'review' if present else 'attention',
                       str(error) + '. Maps have an independent source; folder presence and a server revision cannot prove matching maps. Review or explicitly import the maps to establish a per-file baseline.', condition='review' if present else 'missing')
    if engine.profile == 'takp':
        row['action']['target'] = 'takp-content-kind'
    return row


def _client_data(engine, deployed):
    import client_identity
    if client_identity.alternate(engine):
        status = client_identity.summary(engine)
        row = _row('client_data', 'current' if status['kind'] == 'hailstone' and status['assets_present'] else 'review',
                   'Hailstone game assets imported.' if status['assets_present'] else status['message'])
        row['action']['target'] = 'inspect-client'
        return row
    try:
        record = _json(engine, 'logs/client-data-sync.json')
        hashes = record.get('sha256')
        expected = ('spells_us.txt', 'SkillCaps.txt') if engine.profile == 'takp' else ('spells_us.txt', 'dbstr_us.txt', 'SkillCaps.txt', 'BaseData.txt')
        if not isinstance(hashes, dict) or set(hashes) != set(expected) or not record.get('local_client_synced'):
            raise ValueError('No complete local client-data synchronization receipt; export and sync after reviewing database updates')
        # The exporter preserves Windows filename casing on Android's
        # case-sensitive filesystem. Resolve the same paths during verification.
        from managed_content import client_file
        client = _path(engine, 'client/current')
        roots = [client] if engine.profile == 'takp' else [client, client_file(client, 'Resources')]
        for name in expected:
            for path in [_path(engine, 'server/export/' + name), *(client_file(root, name) for root in roots)]:
                if _digest(engine, path) != hashes[name]:
                    return _row('client_data', 'attention', name + ' differs from the last export. Review database changes, then export and sync client data.')
        receipt = _path(engine, 'logs/client-data-sync.json')
        if isinstance(deployed.get('built'), (int, float)) and receipt.stat().st_mtime < deployed['built']:
            return _row('client_data', 'attention', 'The client-data synchronization predates the deployed build. Review database updates, then export and sync.', local_export_matches=True)
        if _json(engine, 'logs/client-data-sync.json').get('database_fingerprint'):
            return _row('client_data', 'review', 'Files match the saved database export. Verify the live tables in Setup.', local_export_matches=True)
        return _row('client_data', 'review', 'Local client files match the last export, but the export has no database-version fingerprint. Review database edits/migrations and export again when needed; matching files do not prove database freshness.', local_export_matches=True)
    except (OSError, ValueError, TypeError) as error:
        _check(engine)
        return _row('client_data', 'review', str(error))


def _compatibility(engine, args):
    import client_identity
    if client_identity.alternate(engine):
        status = client_identity.inspect(engine)
        row = _row('compatibility', 'review' if status['program_present'] else 'attention', status['message'])
        row['action']['target'] = 'inspect-client'
        return row
    if engine.profile != 'custom':
        row = _row('compatibility', 'review', 'Review this profile’s client connection, generated data and first login. Custom spellbook checks do not apply to this client.')
        row['action']['target'] = 'client-connection-reload'
        return row
    options = (args or {}).get('client_options', {})
    if not isinstance(options, dict):
        raise ValueError('Invalid client launch options')
    result = client_launch_compatibility.preflight(engine, {
        'mode': 'client', 'native_dinput8': options.get('native_dinput8', True) is not False})
    warnings = result.get('warnings') or []
    state = 'review' if warnings else 'current' if result.get('requirements', {}).get('known_deployed') else 'review'
    detail = ' '.join(warnings) if warnings else ('The existing launch check found no mismatch with the deployed local server. Test world entry on the device.' if state == 'current' else 'Deployed server compatibility is not yet established.')
    return _row('compatibility', state, detail + ' Launch remains available with the established confirmation and per-profile warning preference.',
                requires_confirmation=bool(result.get('requires_confirmation')),
                installed_pair_verified=bool(result.get('dll_evidence') == 'verified_deployed_source_receipt'
                    and result.get('requirements', {}).get('known_deployed')
                    and not result.get('requires_confirmation')))


def scan(engine, args=None):
    if engine.profile not in ('custom', 'traditional', 'takp'):
        raise ValueError('Unknown world profile')
    if (args or {}).get('__profile', engine.profile) != engine.profile:
        raise ValueError('World profile changed. Refresh before continuing.')
    _check(engine)
    rows, source = [], {}
    try:
        source = _source(engine)
        rows.append(_row('source', 'current', 'Imported checkout fingerprinted' +
                         (' at ' + source['revision'][:12] if source.get('revision') else ' (archive without a recorded commit)') +
                         '. This scan compares local imported source; use Check source update to inspect remote changes.'))
    except (OSError, ValueError, KeyError, TypeError) as error:
        _check(engine)
        rows.append(_row('source', 'review', str(error), condition=_presence_condition(engine, 'sources/current')))
    import world_checkpoint
    active = world_checkpoint.active(engine)
    if active:
        world_checkpoint.validate_binding(engine, active)
    staged = _build(engine, 'server/bin.staged', source)
    deployed = _build(engine, 'server/bin', source)
    build = staged if staged['available'] and not active else deployed
    rows.append(_row('build', build['state'], build['detail'] + (' (Using deployed-build evidence; no separate staged build.)' if not staged['available'] else ''), condition=build.get('condition', build['state'])))
    rows.append(_row('deployed', deployed['state'], deployed['detail'], condition=deployed.get('condition', deployed['state'])))
    if engine.profile == 'custom':
        rows.extend(_custom_scripts(engine))
    else:
        try:
            rows.extend(_independent_content(engine))
        except (OSError, ValueError, KeyError, TypeError) as error:
            _check(engine)
            rows.extend(_row(key, 'review', str(error)) for key in ('quests', 'plugins', 'lua_modules'))
    for key, action in (('maps', lambda: _maps(engine)), ('assets', lambda: _assets(engine)),
                        ('client_data', lambda: _client_data(engine, deployed)),
                        ('compatibility', lambda: _compatibility(engine, args))):
        try:
            rows.append(action())
        except (OSError, ValueError, KeyError, TypeError) as error:
            _check(engine)
            rows.append(_row(key, 'review', str(error)))
    rows.append(_row('lon', 'review' if engine.profile == 'custom' else 'not_applicable',
                     'Optional Custom feature. Use Verify data & card service to resolve the active data path, validate current cards and inspect service initialization; a previous import receipt alone is insufficient.'
                     if engine.profile == 'custom' else 'Legends of Norrath deployment applies only to the Custom world.'))
    rows.append(_row('database', 'review' if engine.config.get('database_imported') else 'attention',
                     'An imported database is present. Back up before updates, then review migration/startup results for this build. This file scan does not run or certify database migrations.'
                     if engine.config.get('database_imported') else 'Prepare this profile’s database before first launch. Source/content synchronization does not import or migrate a database.'))
    if active:
        # Reuse exactly the evidence that Setup and Play consume. A file scan
        # can display migration history but cannot certify a live database.
        checks = active['checks']
        count = sum(bool(row.get('verified')) for row in checks.values())
        rows[-1] = _row('database', 'review',
                        f"{count}/{len(checks)} repairs verified at the last update. "
                        "Update details shows each result. Use Setup to recheck the live database.")
    # Detect source replacement/edits during the scan without reading it twice.
    if source.get('stat_identity'):
        try:
            changed = (source_updates._stat_tree(_path(engine, 'sources/current')) != source['stat_identity']
                       or source['metadata'] != _json(engine, 'sources/current/trasc-source.json'))
        except (OSError, ValueError):
            changed = True
        if changed:
            source['changed_during_scan'] = True
            for identity in (staged, deployed):
                if identity['state'] == 'current':
                    identity.update(state='review', detail='Imported source changed during inspection; scan again.')
            for row in rows:
                if row['state'] == 'current':
                    row.update(state='review', condition='review', detail='Imported source changed during this scan. Scan again before relying on this comparison.')
    _check(engine)
    return {'profile': engine.profile, 'scanned_at': time.time(), 'read_only': True,
            'scope': 'imported_source', 'source': source, 'staged': staged, 'deployed': deployed,
            'rows': rows, 'summary': {state: sum(row['state'] == state for row in rows) for state in STATES},
            'message': 'Snapshot of live files compared with imported source. Review independent content and database steps separately; no files were changed.'}
