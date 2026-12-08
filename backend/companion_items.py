"""Bounded, read-only saved inventory and spell gems for a proven game session."""
from dataclasses import dataclass
import hashlib
import json
import subprocess

# Server inventory locations differ from client protocol slot IDs. The pinned
# RoF2 emu_constants.h puts GENERAL_BAGS_BEGIN after WORLD_END (4009), with
# 200 slots per pack. Mac uses GENERAL_BAGS_BEGIN 250 and ten slots per pack.
@dataclass(frozen=True)
class Layout:
    first: int
    carried: int
    packs: int
    stride: int
    gems: int
    mac: bool = False

    @property
    def maximum(self):
        return self.first + self.carried + self.stride * self.carried - int(self.mac)

ROF2 = Layout(23, 10, 4010, 200, 12)
MAC = Layout(22, 8, 250, 10, 8, True)
EQUIPMENT = ('Charm', 'Left ear', 'Head', 'Face', 'Right ear', 'Neck', 'Shoulders',
             'Arms', 'Back', 'Left wrist', 'Right wrist', 'Range', 'Hands',
             'Primary', 'Secondary', 'Left finger', 'Right finger', 'Chest',
             'Legs', 'Feet', 'Waist', 'Power source', 'Ammo')
REFRESH = 1.5


def _rows(engine, query, maximum):
    # The launcher uses mariadb --raw --batch. JSON_OBJECT escapes control
    # characters inside item names and guarantees a bounded one-row record.
    output = engine.mysql(query, timeout=2)
    if len(output) > 2_500_000:
        raise ValueError('Panel result too large')
    records = output.rstrip('\n').split('\n')[1:]
    if len(records) > maximum:
        raise ValueError('Ambiguous inventory or spell slots')
    for line in records:
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError('Missing panel row')
        yield row


def _name(value, fallback):
    if not isinstance(value, str):
        return fallback
    return ' '.join(value.split())[:96] or fallback


def _spells(engine, layout, character_id):
    # character_memmed_spells.id is a character ID in all three repositories.
    # The 16-element RoF2 structure reserves the last four for non-gem uses.
    query = (
        "SELECT JSON_OBJECT('slot',m.slot_id,'id',m.spell_id,'name',LEFT(s.name,96),"
        "'new_icon',s.new_icon,'memicon',s.memicon,'old_icon',s.icon) AS gem "
        "FROM character_memmed_spells m LEFT JOIN spells_new s ON s.id=m.spell_id "
        f"WHERE m.id={character_id} AND m.slot_id BETWEEN 0 AND {layout.gems-1} "
        "AND m.spell_id BETWEEN 1 AND 65534 "
        f"ORDER BY m.slot_id LIMIT {layout.gems+1};")
    gems = {}
    for row in _rows(engine, query, layout.gems):
        slot, spell = int(row['slot']), int(row['id'])
        if slot in gems or not 0 <= slot < layout.gems or not 0 < spell < 65535:
            raise ValueError('Invalid memorized gem')
        art = {}
        for key in ('new_icon', 'memicon', 'old_icon'):
            value = row.get(key)
            art[key] = int(value) if value is not None and 0 <= int(value) <= 65535 else -1
        gems[slot] = dict(slot=slot, id=spell, name=_name(row['name'], f'Spell {spell}'),
                          icon=art['memicon' if layout.mac else 'new_icon'], **art)
    return dict(spells=list(gems.values()), gem_capacity=layout.gems)


def _location(layout, slot):
    if int(layout.mac) <= slot < layout.first:
        label = 'Ammo' if layout.mac and slot == 21 else EQUIPMENT[slot]
        return 'equipped', -1, slot, label
    if layout.first <= slot < layout.first + layout.carried:
        index = slot - layout.first
        return 'carried', -1, index, f'Pack {index+1}'
    if layout.packs <= slot < layout.packs + layout.stride * layout.carried:
        pack, index = divmod(slot-layout.packs, layout.stride)
        return 'bag', layout.first+pack, index, f'Pack {pack+1} · {index+1}'
    raise ValueError('Not a carried slot')


def _inventory(engine, layout, character_id):
    table, owner, slot_id, item_id = (('character_inventory', 'id', 'slotid', 'itemid')
                                     if layout.mac else ('inventory', 'character_id', 'slot_id', 'item_id'))
    # Cursor, bank, shared bank, trade and tradeskill windows are excluded.
    query = (
        f"SELECT JSON_OBJECT('slot',v.{slot_id},'id',v.{item_id},'charges',v.charges,"
        "'name',LEFT(i.Name,96),'icon',i.icon,'size',i.size,'stackable',i.stackable,"
        "'item_class',i.itemclass,'bag_slots',i.bagslots,'bag_size',i.bagsize,"
        "'click_effect',i.clickeffect,'click_type',i.clicktype,'click_level',i.clicklevel,"
        "'click_level2',i.clicklevel2) AS carried_item "
        f"FROM {table} v LEFT JOIN items i ON i.id=v.{item_id} "
        f"WHERE v.{owner}={character_id} AND v.{item_id}>0 AND "
        f"(v.{slot_id} BETWEEN {int(layout.mac)} AND {layout.first+layout.carried-1} "
        f"OR v.{slot_id} BETWEEN {layout.packs} AND {layout.packs+layout.stride*layout.carried-1}) "
        f"ORDER BY v.{slot_id} LIMIT {layout.maximum+1};")
    items = {}
    for row in _rows(engine, query, layout.maximum):
        slot, item = int(row['slot']), int(row['id'])
        if slot in items or item <= 0:
            raise ValueError('Ambiguous inventory row')
        kind, parent, index, label = _location(layout, slot)
        # Old bag rows can survive a container swap until the next save.
        # Only list children with a present parent and a valid slot in it.
        if kind == 'bag' and (parent not in items or index >= items[parent]['bag_slots']):
            continue
        size = max(0, int(row.get('size') or 0))
        bag = int(row.get('item_class') or 0) == 1
        slots = min(layout.stride, max(0, int(row.get('bag_slots') or 0))) if bag else 0
        stackable = int(row.get('stackable') or 0) == 1
        charges = int(row.get('charges') or 0)
        if charges in (32767, 65535):
            charges = -1  # negative/unlimited charges in both shared databases
        click_type = int(row.get('click_type') or 0)
        effect = int(row.get('click_effect') or 0)
        if click_type not in (1, 3, 4, 5) or not 0 < effect < 65535:
            effect = 0
        level = int(row.get('click_level2') or 0) or int(row.get('click_level') or 0)
        # A hint only. The live client still decides class, charge and reuse restrictions.
        clickable = bool(effect and (click_type != 4 or kind == 'equipped'))
        items[slot] = dict(slot=slot, index=index, slot_label=label, kind=kind, parent=parent,
                           id=item, name=_name(row['name'],f'Item {item}'), size=size,
                           icon=int(row['icon']) if row.get('icon') is not None else -1,
                           charges=charges, stackable=stackable, count=max(1, charges) if stackable else 1,
                           bag_slots=slots, bag_size=int(row.get('bag_size') or 0),
                           click_type=click_type, click_effect=effect, click_level=max(0,level),
                           clickable=clickable)
    return dict(inventory=list(items.values()), carried_capacity=layout.carried)


class Panels:
    """The companion owns one of these per world-entry event. No idle work."""
    def __init__(self):
        self.cache = {}

    def read(self, engine, panel, character_id, now):
        if panel not in ('inventory', 'spells'):
            return {}
        if (not engine.db or engine.db.poll() is not None or type(character_id) is not int
                or not 0 < character_id <= 0xffffffff):
            self.cache.clear()
            return dict(panel_detail='Waiting for a saved character in this world.')
        previous = self.cache.get(panel)
        if previous and previous[0] == character_id and now < previous[1]:
            return previous[2]
        layout = MAC if engine.profile == 'takp' else ROF2
        try:
            reader = _inventory if panel == 'inventory' else _spells
            data = reader(engine, layout, character_id)
            encoded = json.dumps([engine.profile, character_id, data], separators=(',', ':')).encode()
            data[panel+'_key'] = hashlib.sha256(encoded).hexdigest()[:24]
        except (OSError, ValueError, TypeError, OverflowError, KeyError, subprocess.TimeoutExpired):
            # Never keep showing item locations after a failed refresh.
            data = dict(panel_detail='Saved '+panel+' unavailable. Check the game window or try again.')
        self.cache[panel] = (character_id, now + REFRESH, data)
        return data
