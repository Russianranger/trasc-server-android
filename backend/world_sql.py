"""Pinned Triptych data repair evidence. Only reviewed SQL is ever submitted."""
import hashlib
import re
import shutil
import inventory_bridge

ORIGINAL = '8c6bf63e655ff1856f0163803312d7ee7bfd47e442aa207bf7f2a13aa8817956'
CORRECTED = '42b85ee248c4edc39ed4d4cc4f3e3adb3872eb57ba1ab8da0e740f86b99607df'
MANIFEST = 'common/database/database_update_manifest_bots.cpp'
INDEX = ("SELECT COLUMN_NAME FROM information_schema.statistics WHERE table_schema=DATABASE() "
         "AND table_name='bot_data' AND index_name='name' ORDER BY seq_in_index;")
VERSIONS = [9333, 9054, 536]
# Pin the individual files as well as the verifier. Absence of every affected
# row is not proof of a successful fix. A customized seed may omit content.
REPAIRS = {
    '2026_12_16_item_script_ids.sql': (
        '6b21e819d8c0d7d4083516d0a718ca5077b0a01fb4e085018cb4f8d3a1647155',
        'items WHERE id IN (37950,37951,37952,37953,87185,87292,88283)'),
    '2026_12_16_mechanotus_mansion_door_id.sql': (
        'e03f2b03acc6a554fae59e906ad8a4da3ec51ed5ac811b318aa27d0872396ea6',
        "doors WHERE zone='mechanotus' AND version=0 AND name='OBJ_MANSION_DOOR'"),
    '2026_12_16_perl_npc_qglobals.sql': (
        'd5ecbf614afe2fe9d958aca716622e126ebdf423ded563ca0184f4959e49b31d',
        'npc_types WHERE id IN (21043,85153,216048,277082,279039,279256,294615,294637,294638,294639,294640,392025,392087,393030,393041,394227,401052,408022,408027,408152,408158,409139,413060,414089,416062,448171,705005,999213,2000431,1120001400,1500200076,1500200077,1500200078)'),
    '2026_12_17_charm_of_lore_task.sql': (
        '5b9325c4703051b9bb204f5567f71f6d126d29ff06d3e09e6e39cb25c1c14f85',
        'task_activities WHERE taskid=3666 AND activityid=19'),
    '2026_12_17_drakkin_heritage_tasks.sql': (
        '8f73cffa18b92b76e1f7c2cce673789925b6feeedd293be17b5f1a484732cd99',
        'task_activities WHERE taskid IN (600262,600263,600264,600265) AND activityid IN (0,1)'),
    '2026_12_17_illis_taberish_task.sql': (
        'e65fb73d82612bae8225545bbfbb0d3648f2be71aafd36fb1c644c1488a28840',
        'task_activities WHERE taskid=620015 AND activityid=0'),
    '2026_12_17_loping_vrald_task.sql': (
        'c9bca427165f256a1cba7f723046aab13eea5f2ad9b1ce869b8585fe32ae8f2e',
        'task_activities WHERE taskid=302000 AND activityid=19'),
    '2026_12_17_soke_icecore_spawns.sql': (
        'd1de4073cddea8c05b1d16e03b646c62e41b902205f4ec0992a8774a115849a6',
        'spawnentry WHERE spawngroupID IN (1520009212,1520009213)'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fix_manifest(data):
    """Correct the three swapped predicate fields without accepting arbitrary forks."""
    if digest(data) != ORIGINAL:
        raise ValueError('Triptych bot manifest is not the reviewed input')
    data = data.replace(b"key_name = 'name`", b"key_name = 'name'")
    for cond in (b'empty', b'not_empty'):
        data = data.replace(b'.condition = "",\n\t\t.match = "' + cond + b'"',
                            b'.condition = "' + cond + b'",\n\t\t.match = ""')
    return data


def prepare(server):
    path = server / MANIFEST
    if path.is_symlink():
        raise ValueError('Unexpected linked bot manifest')
    data = path.read_bytes()
    if digest(data) == ORIGINAL:
        data = fix_manifest(data)
        inventory_bridge._replace(path, data)
    if digest(data) != CORRECTED:
        raise ValueError('Unverified bot migration checks')


def rows(engine, sql):
    return engine.mysql(sql, timeout=120).splitlines()[1:]


def audit_bots(engine, repair=False):
    # Only forward repair a missing, non-unique lookup index. Never replay
    # historical DDL on a versioned database (9046 retires caster_range).
    versions = rows(engine, 'SELECT version,bots_version,custom_version FROM db_version;')
    if versions != ['\t'.join(map(str, VERSIONS))]:
        raise ValueError('Database must reach the compatible schema versions before verification')
    found = rows(engine, INDEX)
    outcome = 'already present'
    if not found and repair:
        engine.mysql('CREATE INDEX `name` ON `bot_data` (`name`);')
        found = rows(engine, INDEX)
        outcome = 'index created and verified'
    if found != ['name']:
        raise ValueError('9037 bot name index missing or nonstandard')
    retired = rows(engine, "SELECT TABLE_NAME FROM information_schema.tables WHERE table_schema=DATABASE() "
                   "AND table_name IN ('bot_groups','bot_group_members') UNION ALL "
                   "SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema=DATABASE() "
                   "AND table_name='bot_data' AND column_name='caster_range';")
    return {'9037': outcome, '9038': 'legacy column preserved' if 'caster_range' in retired else 'retired by 9046',
            '9039': 'legacy groups preserved' if any(t.startswith('bot_group') for t in retired) else 'retired group tables',
            'preserved_legacy_objects': retired}


def ensure_merchant_cache(engine):
    """Repair only an absent temporary stock table on the checked Triptych schema.

    DDL from release-peq.zip at 8f6ca079. The native boot path unconditionally
    tries to truncate this table when World:ClearTempMerchantlist is on.
    Only called after the cold checkpoint and version/bot audit.
    """
    lookup = ("SELECT TABLE_NAME,TABLE_TYPE FROM information_schema.tables "
              "WHERE table_schema=DATABASE() AND LOWER(table_name)='merchantlist_temp';")
    existing = rows(engine, lookup)
    if existing:
        if existing != ['merchantlist_temp\tBASE TABLE']:
            raise ValueError('Unexpected merchantlist_temp object. Preserving it for review.')
        return 'existing table retained'
    engine.mysql("""CREATE TABLE `merchantlist_temp` (
        `npcid` int(10) unsigned NOT NULL DEFAULT 0,
        `slot` int(11) unsigned NOT NULL DEFAULT 0,
        `zone_id` int(11) NOT NULL DEFAULT 0,
        `instance_id` int(11) NOT NULL DEFAULT 0,
        `itemid` int(10) unsigned NOT NULL DEFAULT 0,
        `charges` int(10) unsigned NOT NULL DEFAULT 1,
        PRIMARY KEY (`npcid`,`slot`,`zone_id`,`instance_id`),
        KEY `npcid_2` (`npcid`,`itemid`)
    ) ENGINE=InnoDB DEFAULT CHARSET=latin1 COLLATE=latin1_swedish_ci;""")
    keys = rows(engine, "SELECT COLUMN_NAME FROM information_schema.statistics "
                "WHERE table_schema=DATABASE() AND table_name='merchantlist_temp' "
                "AND index_name='PRIMARY' ORDER BY seq_in_index;")
    if (rows(engine, lookup) != ['merchantlist_temp\tBASE TABLE']
            or keys != ['npcid', 'slot', 'zone_id', 'instance_id']
            or rows(engine, 'SELECT npcid,slot,zone_id,instance_id,itemid,charges FROM merchantlist_temp LIMIT 1;')):
        raise ValueError('Temporary merchant table failed verification')
    return 'missing table created and verified'


def protect_groups(engine):
    # Refuse a historical table drop if a player has any saved group records.
    versions = rows(engine, 'SELECT version,bots_version,custom_version FROM db_version;')
    fields = versions[0].split('\t') if len(versions) == 1 else []
    if len(fields) != 3 or not all(v.isdigit() for v in fields):
        raise ValueError('Cannot establish the current database versions')
    if any(int(v) > supported for v, supported in zip(fields, VERSIONS)):
        raise ValueError('The installed database is newer than this server. Downgrade refused.')
    if int(fields[1]) < 9039:
        tables = set(rows(engine, 'SHOW TABLES;'))
        for name in ('bot_groups', 'bot_group_members'):
            if name in tables and rows(engine, f'SELECT 1 FROM `{name}` LIMIT 1;'):
                raise ValueError('Preserve legacy bot groups before migrating ' + name)


def checks(server):
    # The complete target digest binds fork_verify.sql to the embedded C++ include.
    root = server / 'utils/sql'
    if digest((root/'fork_verify.sql').read_bytes()) != 'ba52ac6605e9d00072cc7c646f8ce0d29f035b09af36baae52ed113730149f64':
        raise ValueError('The reviewed read-only SQL checks have changed')
    fields = re.split(r'^-- (2026_[a-z0-9_]+\.sql)\s*$', (root/'fork_verify.sql').read_text(), flags=re.M)
    items = list(zip(fields[1::2], fields[2::2]))
    if [x[0] for x in items] != sorted(p.name for p in (root/'fork').glob('*.sql')) or len(items) != 8:
        raise ValueError('Incomplete SQL verification manifest')
    result = []
    for name, sql in items:
        actual = digest((root/'fork'/name).read_bytes())
        if actual != REPAIRS[name][0]:
            raise ValueError('Repair source differs from the deployed target: ' + name)
        result.append((name, actual, sql))
    return result


def probe(engine, server):
    entries = checks(server)
    query = 'SELECT ' + ','.join('EXISTS(SELECT 1 FROM ' + REPAIRS[k][1] + ')' for k, _, _ in entries)
    presence = rows(engine, query + ';')
    if len(presence) != 1 or len(presence[0].split('\t')) != len(entries):
        raise ValueError('Incomplete target row evidence')
    report = {}
    for (name, sha, sql), found in zip(entries, presence[0].split('\t')):
        exceptions = rows(engine, sql)
        report[name] = dict(sha256=sha, included=True, target_present=found=='1',
                            exceptions=len(exceptions), evidence=digest('\n'.join(sorted(exceptions)).encode()))
    return report


def install_checks(engine):
    # Play must be able to check the installed world offline, even when the
    # optional compiler checkout was removed or advanced to another revision.
    from world_checkpoint import confined
    src = engine.source_root()/'Release-NMS-Server'
    checks(src)
    dest = confined(engine.work, 'server/.trasc-repairs')
    names = ['utils/sql/fork_verify.sql', *('utils/sql/fork/'+name for name in REPAIRS)]
    for name in names:
        path = confined(dest, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src/name, path)
    checks(dest)


def verify_record(engine, record):
    from world_checkpoint import confined
    actual = probe(engine, confined(engine.work, 'server/.trasc-repairs'))
    if (actual.keys() != record['checks'].keys() or
            any(any(record['checks'][name].get(k) != value for k, value in row.items())
                for name, row in actual.items())):
        raise ValueError('Live repair results differ from this deployment. Review Update World.')
    return actual


def verify(engine, server, before, output):
    if re.search(r'MySQL Erro|\|\s*Error\s*\||Fork data fix .*failed|Required database update failed',
                 output, re.I):
        raise ValueError('Migration reported a SQL error. See world-migration.log')
    result = probe(engine, server)
    for name, item in result.items():
        if (before[name]['sha256'] != item['sha256'] or
                not re.search(r'Fork data fix \[' + re.escape(name) + r'\] (?:in place|left )', output)):
            raise ValueError('Missing migration evidence for ' + name)
        item['before'] = before[name]['exceptions']
        if before[name].get('target_present') and not item.get('target_present'):
            raise ValueError('Migration removed all target rows for ' + name)
        item['verified'] = item['exceptions'] == 0 and item['target_present']
        item['applied'] = item['verified'] and item['before'] > 0
        item['migration_logged'] = True
        item['result'] = ('no matching data' if not item['target_present'] else
                          'local exception' if not item['verified'] else
                          'applied and verified' if item['before'] else 'already verified')
    return result
