"""Keep saved gameplay choices across native Custom database migrations.

The journal survives an interrupted update. New upstream rules are retained,
while every previously saved ruleset/value is restored before services start.
This is not a replacement for the full pre-migration database backup.
"""
import json
import re
import time

import custom_deployment as deployment


def _path(engine):
    return engine.work / 'backups/gameplay-rules-pending.json'


def _rows(engine):
    result = engine.mysql('SELECT ruleset_id,HEX(rule_name),HEX(rule_value) '
                          'FROM rule_values ORDER BY ruleset_id,rule_name;', timeout=120)
    rows = [line.split('\t') for line in result.splitlines()[1:]]
    for row in rows:
        if (len(row) != 3 or not re.fullmatch(r'\d+', row[0])
                or not re.fullmatch(r'(?:[0-9A-F]{2})+', row[1])
                or not re.fullmatch(r'(?:[0-9A-F]{2})*', row[2])):
            raise ValueError('Cannot snapshot the saved gameplay rules')
    return rows


def snapshot(engine):
    deployment.require_custom(engine)
    path = _path(engine)
    deployment.confined(engine, path)
    if path.exists():
        record = deployment.read(engine, path)
        if record.get('format') != 1 or record.get('database') != engine.config['database']:
            raise ValueError('The unfinished gameplay-rule snapshot belongs to another database')
        return record
    record = {'format': 1, 'database': engine.config['database'],
              'created': time.time_ns(), 'rules': _rows(engine)}
    deployment.atomic(engine, path, record)
    path.chmod(0o600)
    return record


def restore(engine, record):
    # Validate the durable journal before constructing SQL. Hex literals avoid
    # SQL-mode dependent string escaping and preserve tabs/newlines exactly.
    rows = record.get('rules')
    if not isinstance(rows, list) or len(rows) > 100000:
        raise ValueError('Invalid saved gameplay-rule journal')
    for row in rows:
        if (not isinstance(row, list) or len(row) != 3
                or not all(isinstance(value, str) for value in row)
                or not re.fullmatch(r'\d+', row[0])
                or not re.fullmatch(r'(?:[0-9A-F]{2})+', row[1])
                or not re.fullmatch(r'(?:[0-9A-F]{2})*', row[2])):
            raise ValueError('Invalid saved gameplay-rule entry')
    for offset in range(0, len(rows), 250):
        values = ','.join("(%s,UNHEX('%s'),UNHEX('%s'))" % tuple(row)
                          for row in rows[offset:offset + 250])
        engine.mysql('INSERT INTO rule_values (ruleset_id,rule_name,rule_value) VALUES '
                     + values + ' ON DUPLICATE KEY UPDATE rule_value=VALUES(rule_value);', timeout=120)
    default = record.get('bot_migration_default_ruleset')
    if default is not None:
        if type(default) is not int or not 0 <= default <= 65535:
            raise ValueError('Invalid temporary bot migration ruleset')
        original = any(int(row[0]) == default and bytes.fromhex(row[1]).lower() == b'bots:enabled'
                       for row in rows)
        if not original:
            # Preserve an absent rule as well as an explicit false value. This
            # also recovers a process killed after the temporary INSERT.
            engine.mysql("DELETE FROM rule_values WHERE ruleset_id=" + str(default)
                         + " AND rule_name='Bots:Enabled';")
    actual = {(row[0], row[1]): row[2] for row in _rows(engine)}
    if any(actual.get((row[0], row[1])) != row[2] for row in rows):
        raise ValueError('Saved gameplay rules were not restored; server startup stopped')


def migrate(engine, include_bots=False):
    """Run the real migrator while stopped; never erase the journal on failure."""
    deployment.require_stopped(engine)
    record = snapshot(engine)
    runtime = engine.work / 'server'
    try:
        if include_bots:
            # The native CLI skips bot migrations when this rule is disabled.
            # Record the temporary override before writing it, then restore
            # the saved value (or absence) even on error or resumed startup.
            result = engine.mysql("SELECT ruleset_id FROM rule_sets WHERE name='default';").splitlines()[1:]
            if len(result) != 1 or not result[0].isdigit() or not 0 <= int(result[0]) <= 65535:
                raise ValueError('Cannot identify the default ruleset for bot migrations')
            default = int(result[0])
            record['bot_migration_default_ruleset'] = default
            deployment.atomic(engine, _path(engine), record)
            _path(engine).chmod(0o600)
            engine.mysql("INSERT INTO rule_values (ruleset_id,rule_name,rule_value) VALUES ("
                         + str(default) + ",'Bots:Enabled','true') ON DUPLICATE KEY UPDATE rule_value='true';")
        # The launcher has already backed up the database and the user selected
        # the update. Its child has no terminal, so explicitly authorize the
        # migrator's interactive entries without mutating the process environment.
        engine.run(['env', 'FORCE_INTERACTIVE=1', runtime / 'bin/world', 'database:updates', '--skip-backup'],
                   cwd=runtime, timeout=1800)
    finally:
        # Also runs on migration error/cancellation. An abrupt process death is
        # recovered using the same pending snapshot on the next start.
        restore(engine, record)
    archive = engine.work / ('backups/gameplay-rules-' + str(record['created']) + '.json')
    deployment.confined(engine, archive)
    _path(engine).replace(archive)
    return {'preserved_rules': len(record['rules']), 'journal': str(archive.relative_to(engine.work))}
