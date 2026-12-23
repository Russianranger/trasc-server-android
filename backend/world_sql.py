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
PREVIOUS_REPAIRS = {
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


PREVIOUS_VERIFIER = 'ba52ac6605e9d00072cc7c646f8ce0d29f035b09af36baae52ed113730149f64'
PET_VERIFIER = '8e980e252b0089010670e392b6826687b2c007ff8b1dab2c5ec448afc1944fb8'
PET_REPAIRS = {
    '2026_12_16_item_script_ids.sql': (
        'c284246a0c9ca66426324f9bb9d61d491de0a39d5f9a5499da53fc372033a80d',
        PREVIOUS_REPAIRS['2026_12_16_item_script_ids.sql'][1]),
    '2026_12_16_mechanotus_mansion_door_id.sql': (
        '1547eb8dd9f3c3d1547b31a8b54452aa2cf2c104bf5b167be56bcdbad8ea11dc',
        PREVIOUS_REPAIRS['2026_12_16_mechanotus_mansion_door_id.sql'][1]),
    '2026_12_16_perl_npc_qglobals.sql': (
        '1a35efc0fc6634688af7d246dc76b0f4b251fd0587f01a80d3d664cfc497d253',
        PREVIOUS_REPAIRS['2026_12_16_perl_npc_qglobals.sql'][1]),
    '2026_12_17_charm_of_lore_task.sql': (
        'e66e6a8acaae495c555927e60fad96d580091b7386f3c4f4d7a17126f8389770',
        PREVIOUS_REPAIRS['2026_12_17_charm_of_lore_task.sql'][1]),
    '2026_12_17_drakkin_heritage_tasks.sql': (
        '2a0d5557b7ebae7dc52c67144d0d13dde770818560ca89533b7cb5e1e03e2be7',
        PREVIOUS_REPAIRS['2026_12_17_drakkin_heritage_tasks.sql'][1]),
    '2026_12_17_illis_taberish_task.sql': (
        'f2f1991192926336f2d428b2815ea810cc84e95ebef57954814adbf573e9c281',
        PREVIOUS_REPAIRS['2026_12_17_illis_taberish_task.sql'][1]),
    '2026_12_17_loping_vrald_task.sql': (
        'faafee55d50c3740ceeeb52995d6aadbc54f7f6014e451966455f17fea8a69fb',
        PREVIOUS_REPAIRS['2026_12_17_loping_vrald_task.sql'][1]),
    '2026_12_17_soke_icecore_spawns.sql': (
        '81cd71352cc9de2e759257c015e7cdc68498b3a326a00553a359e3c7626ea6d3',
        PREVIOUS_REPAIRS['2026_12_17_soke_icecore_spawns.sql'][1]),
    '2026_12_19_utenka_trial.sql': (
        '159dcd1c02713361f3dbe282bc22a8b6556f469ee94648da2ca7dc7d412589bb',
        'task_activities WHERE taskid=600272 AND activityid IN (0,1)'),
    '2026_12_21_pet_definitions.sql': (
        '483eee9e756958781790853ed27efe59ffb55dcb75585f50bb5bdaf9dff9d712',
        "pets p JOIN npc_types n ON n.id=p.npcID WHERE p.petpower<=0 AND p.type IN ('Animation3','skel_pet_1_','SpiritWolf230')"),
    '2026_12_22_armor_part_drops.sql': (
        '5673690f5111e30398f6cc1fd3ca02fc15215485874cc73f8e3274d388848131',
        'npc_types WHERE id IN (1120002073,1120002074,1120002075)'),
    '2026_12_22_crafting_ingredients.sql': (
        'b2db0357cd5299757170272227a16f84eaf61e5cd46d5f7affdf5779157f13d0',
        'items WHERE id IN (33299,33439,35069,35070)'),
    '2026_12_22_crystallos_raid_chests.sql': (
        '60667f9b15f7ccc6f8a2f4f86c75b404fd783fada8a2063a8a603ad370b8b035',
        'npc_types WHERE id BETWEEN 446260 AND 446269'),
    '2026_12_22_missing_spell_vendors.sql': (
        'a656fb82fa644b00bb447b5cc2a079d4436f73f0b2244d54baf3fc585e939b9e',
        'items WHERE id IN (17794,17795,78414,78423,78426)'),
    '2026_12_22_recipe_containers.sql': (
        'bb3641509796f301518344967802563517de6d3e61cb6c41bb473acc4761e901',
        'tradeskill_recipe WHERE id BETWEEN 927881 AND 928477'),
    '2026_12_22_seeds_armor_recipes.sql': (
        'a64b26dbefb84b42176460e85fdfab00c3532c26f1fd08bf77ac306dd6fb56ce',
        'items WHERE id BETWEEN 103328 AND 104335'),
    '2026_12_22_seeds_raid_chests.sql': (
        '11be6536ab2e3767f7a9e6f96a97d951bd03df25c4bdedc64cfc5dd74f597858',
        'npc_types WHERE id BETWEEN 478740 AND 478749 OR id BETWEEN 478800 AND 478809'),
    '2026_12_22_swarm_pet_definitions.sql': (
        'ddb6cb73c6443e3ce46d4e7ed5f4e24bd095dd7aab5fd472d1d55148faf6cdcd',
        "pets p JOIN npc_types n ON n.id=p.npcID WHERE p.petpower<=0 AND p.type IN ('BardSwarmRk1','BestialAid2','BLMSumSpirit')"),
    '2026_12_22_underfoot_armor_recipes.sql': (
        '47c6a4f4e0f0799da9732fdb55f5bcbde9dc3f931d498d7129eee196433e822d',
        'items WHERE id BETWEEN 109080 AND 109195'),
    '2026_12_22_underfoot_raid_chests.sql': (
        'd4c87f88967523c60353a9567ca9d29c5eef8f9b8c77fcccadcac637c7f91eda',
        'npc_types WHERE id IN (480250,481260,482460,483150,485260,485261)'),
}

VERIFIER = '2a8478f5268e1bdeb4ebdd2c03358b88af0902bea470fec390919531ab910720'
REPAIRS = {
    **PET_REPAIRS,
    '2026_12_22_unused_task_copies.sql': (
        '17f7ab41b544c7c935eacf31401e298742365bf195ee54aaf95db34c7779a57a',
        'tasks WHERE id IN (920175,920181,920221)'),
}


def _manifest(revision):
    import world_target
    if revision is None or revision == world_target.COMMIT:
        return REPAIRS, VERIFIER
    if revision == world_target.PET_RELEASE:
        return PET_REPAIRS, PET_VERIFIER
    if revision == world_target.PREVIOUS:
        return PREVIOUS_REPAIRS, PREVIOUS_VERIFIER
    raise ValueError('Unknown SQL deployment revision')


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


def needs_bot_setup(engine):
    """Allow F156 only for a clean seed. Never infer an empty roster from a failed read."""
    versions = rows(engine, 'SELECT bots_version FROM db_version;')
    if len(versions) != 1 or not versions[0].isdigit():
        raise ValueError('Cannot establish the bot schema version')
    # Version 1 is the native bootstrap-in-progress marker. Reentering that
    # path could drop partially initialized tables before the roster audit.
    if int(versions[0]) == 1:
        raise ValueError('Interrupted bot setup. Recover the complete database before updating.')
    tables = set(rows(engine, "SELECT table_name FROM information_schema.tables "
                         "WHERE table_schema=DATABASE() AND LEFT(table_name,4)='bot_';"))
    if 'bot_data' in tables:
        return False
    if tables or int(versions[0]) != 0:
        raise ValueError('Incomplete bot schema. A missing roster cannot be treated as empty.')
    return True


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


def checks(server, *, revision=None):
    manifest, verifier = _manifest(revision)
    # The complete target digest binds fork_verify.sql to the embedded C++ include.
    root = server / 'utils/sql'
    if digest((root/'fork_verify.sql').read_bytes()) != verifier:
        raise ValueError('The reviewed read-only SQL checks have changed')
    fields = re.split(r'^-- (2026_[a-z0-9_]+\.sql)\s*$', (root/'fork_verify.sql').read_text(), flags=re.M)
    items = list(zip(fields[1::2], fields[2::2]))
    if [x[0] for x in items] != sorted(p.name for p in (root/'fork').glob('*.sql')) or [name for name, _ in items] != sorted(manifest):
        raise ValueError('Incomplete SQL verification manifest')
    result = []
    for name, sql in items:
        actual = digest((root/'fork'/name).read_bytes())
        if actual != manifest[name][0]:
            raise ValueError('Repair source differs from the deployed target: ' + name)
        result.append((name, actual, sql))
    return result


def probe(engine, server, *, revision=None):
    manifest, _ = _manifest(revision)
    entries = checks(server, revision=revision)
    query = 'SELECT ' + ','.join('EXISTS(SELECT 1 FROM ' + manifest[k][1] + ')' for k, _, _ in entries)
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
    import world_target
    revision = record.get('source_commit')
    if revision not in world_target.PLAYABLE:
        raise ValueError('Unknown SQL deployment revision')
    actual = probe(engine, confined(engine.work, 'server/.trasc-repairs'),
                   revision=revision)
    if (actual.keys() != record['checks'].keys() or
            any(any(record['checks'][name].get(k) != value for k, value in row.items())
                for name, row in actual.items())):
        raise ValueError('Live repair results differ from this deployment. Review Update World.')
    return actual


def verify(engine, server, before, output):
    if re.search(r'MySQL Erro|\|\s*Error\s*\||Fork (?:data fix|schema fix|schema check|check) .*failed|Required database update failed',
                 output, re.I):
        raise ValueError('Migration reported a SQL error. See world-migration.log')
    result = probe(engine, server)
    for name, item in result.items():
        # Require a terminal result for this exact file from the pinned World.
        # Exceptions are legitimate for customized data, never evidence of success.
        matches = re.findall(r'Fork data fix \[' + re.escape(name) +
            r'\] (in place|verified, changed \[(\d+)\] rows|'
            r'skipped missing or customized content, \[(\d+)\] unresolved rows)\s*$', output, re.M)
        if (before.get(name, {}).get('sha256') != item['sha256'] or len(matches) != 1):
            raise ValueError('Missing migration evidence for ' + name)
        outcome, count, unresolved = matches[0]
        if int(unresolved or 0) != item['exceptions']:
            raise ValueError('Migration verification disagrees with live rows for ' + name)
        item['before'] = before[name]['exceptions']
        if before[name].get('target_present') and not item.get('target_present'):
            raise ValueError('Migration removed all target rows for ' + name)
        item['verified'] = item['exceptions'] == 0 and item['target_present']
        item['changed_rows'] = None if unresolved else int(count or 0)
        item['applied'] = bool(count and int(count) > 0)
        item['migration_logged'] = True
        item['result'] = ('no matching data' if not item['target_present'] else
                          'local exception' if not item['verified'] else
                          'applied and verified' if item['applied'] else 'already verified')
    return result


def migration_summary(results, output):
    """Cross-check the pinned native run against the independent per-file probes."""
    counts = re.findall(r'Checked \[(\d+)\] fork data fixes\. Files with exceptions \[(\d+)\]\s*$', output, re.M)
    exceptions = sum(row['exceptions'] > 0 for row in results.values())
    files = re.findall(r'Fork data fix \[([^\]\n]+)\]', output)
    if (sorted(files) != sorted(REPAIRS) or set(results) != set(REPAIRS)
            or counts != [(str(len(REPAIRS)), str(exceptions))]):
        raise ValueError('Native repair totals do not match the verified SQL files. See world-migration.log')
    schema = {}
    tables = ('merchantlist_temp', 'spell_buckets', 'npc_types')
    if sorted(re.findall(r'Fork schema fix \[([^\]\n]+)\]', output)) != sorted(tables):
        raise ValueError('Unexpected or missing schema results. See world-migration.log')
    for table in tables:
        # Native console output has trailing padding. Accept whitespace at
        # the line ending, but never a partial result such as "applied ...".
        states = re.findall(r'Fork schema fix \[' + table +
            r'\] (applied|in place|left alone, the table has rows in its old layout\. See F154 in FORK_FIXES\.md)[ \t\r]*$', output, re.M)
        if len(states) != 1:
            raise ValueError('Missing schema check for ' + table + '. See world-migration.log')
        schema[table] = 'local layout retained' if states[0].startswith('left alone') else states[0]
    return dict(checked=len(results), exceptions=exceptions, schema=schema)
