"""fefw_layer.py - the parts of fefw_save that guess, replaced by fefw_core.

`fefw_save` finds units, item slots, skills and the convoy by scanning the
payload for values that look right; that is why it reports "copies" of a unit,
loses a unit in some slots and refuses swaps it cannot place.  This module keeps
every public name of `fefw_save` (ids, labels, item catalogue, paths, file
defaults) but answers the structural questions from `fefw_core`, which reads the
save's own block table, unit pool and object tree.

`editor.py` imports from here instead of from `fefw_save`.
"""
from __future__ import annotations

import json
import os
import re
import struct

import fefw_core as core
from fefw_save import *                      # noqa: F401,F403  (ids, labels, catalogue…)
from fefw_save import DATA_DIR
from fefw_save import (                      # noqa: F401
    Convoy, ConvoyRow, SaveError, SaveFile as _SaveFile, UnitRecord as _UnitRecord,
    item_ids, item_label, is_enemy, unit_ids,
)

# --------------------------------------------------------------------------
# units
# --------------------------------------------------------------------------
def _meta(person: int) -> dict:
    meta = unit_ids().get(person & 0xFFFFFFFF)
    if meta:
        return meta
    return {"pid": "PID_%08X" % (person & 0xFFFFFFFF),
            "name": "unknown 0x%08X" % (person & 0xFFFFFFFF),
            "kind": "npc"}


_BASE_SLOTS = ("base", "uid", "pid", "name", "stats_off", "level_off", "exp_off",
               "hp_off", "class_off", "stats", "level", "exp", "max_hp", "klass",
               "rank_offs", "skill_off", "job_hash", "hp_width")


class UnitRecord(_UnitRecord):
    """One unit, straight out of the save's UnitPool.

    `fefw_save.UnitRecord.__init__` walks `self.__slots__`, which in a subclass
    is the subclass's tuple, so the fields are set here by name.
    """

    __slots__ = ("start", "classes", "masteries", "growth_seed", "withdrawn")

    def __init__(self, **kw):
        for k in _BASE_SLOTS:
            setattr(self, k, kw.get(k))
        self.start = kw.get("start", -1)
        self.classes = kw.get("classes") or []
        self.masteries = kw.get("masteries") or []
        self.growth_seed: int | None = kw.get("growth_seed")
        self.withdrawn: bool = bool(kw.get("withdrawn"))

    @property
    def copies(self) -> int:
        return 1

    def inventory(self, payload):
        """Carried items from the record's first section (no scanning)."""
        from fefw_save import Inventory
        f = core.SaveFile(bytes(payload))
        u = unit_in(f, self.uid)
        if u is None:
            return None
        secs = core.sections(f, u)
        items = [(i, it.id, 1 if it.magic else 0)
                 for i, it in enumerate(core.unit_items(f, u))]
        return Inventory(secs[0] if secs else -1, items, [])


def _record(f: core.SaveFile, u: core.SaveUnit) -> UnitRecord:
    meta = _meta(u.person)
    lvl = f.payload[u.level_off]
    raw = f.u16(u.exp_off)
    into = raw - (lvl - 1) * 100
    growth_seed = None
    if (0 <= u.start and u.start + 0x16 <= u.end <= len(f.payload)
            and f.payload[u.start + 4] == 36):
        # Format 36: random_seed_; the next word is the separate lottery_seed_.
        growth_seed = f.u32(u.start + 0x12)
    rec = UnitRecord(base=u.start + 10, uid=u.person & 0xFFFFFFFF,
                     pid=meta["pid"], name=meta.get("name") or meta["pid"],
                     stats_off=u.start + 37, level_off=u.start + 59,
                     exp_off=u.start + 60, class_off=u.start + 14,
                     hp_off=u.start + 64, stats=list(u.stats), level=lvl,
                     exp=into if 0 <= into <= 99 else raw % 100,
                     klass=u.klass, max_hp=f.u16(u.hp_off), hp_width=4,
                     rank_offs=[], skill_off=0, job_hash=u.klass,
                     start=u.start, classes=list(u.classes),
                     masteries=list(u.masteries), growth_seed=growth_seed)
    return rec


def find_units(payload: bytes) -> list:
    f = core.SaveFile(bytes(payload))
    out = [_record(f, u) for u in f.units()]
    try:
        import unit_entries
        seen = {r.start for r in out}
        for kind, _, _, rows in unit_entries.pool_groups(f):
            if kind != 5:
                continue
            for u, _ in rows:
                if u.start not in seen:
                    rec = _record(f, u)
                    rec.withdrawn = True
                    out.append(rec)
                    seen.add(u.start)
    except core.SaveError:
        pass
    return out


def pick_live(recs):
    """One record per unit now, but the callers still ask."""
    return max(recs, key=lambda r: (r.level, r.exp)) if recs else None


class SaveFile(_SaveFile):
    def scan(self) -> None:
        self.units = find_units(bytes(self.payload))


def core_of(payload) -> core.SaveFile:
    return core.SaveFile(bytes(payload))


def unit_in(f: core.SaveFile, uid: int):
    return next((u for u in f.units() if u.person == (uid & 0xFFFFFFFF)), None)


# --------------------------------------------------------------------------
# items
# --------------------------------------------------------------------------
def item_slots(payload, uid: int) -> list:
    """[(index, item id)] for the unit's carried items, in record order."""
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return []
    return [(i, it.id) for i, it in enumerate(core.unit_items(f, u))]


def set_item(payload: bytearray, uid: int, index: int, item_id: int) -> bool:
    """Swap one carried item; the record is rebuilt, so nothing shifts out of line."""
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return False
    items = core.unit_items(f, u)
    if not (0 <= index < len(items)):
        return False
    old = items[index]
    items[index] = core.Item(item_id & 0xFFFFFFFF, old.extra, old.magic)
    payload[:] = core.with_items(f, u, items)
    return True


def add_item(payload: bytearray, uid: int, item_id: int) -> bool:
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return False
    items = core.unit_items(f, u)
    if len(items) >= 255:
        return False
    payload[:] = core.with_items(f, u, items + [core.Item(item_id & 0xFFFFFFFF)])
    return True


def remove_item(payload: bytearray, uid: int, index: int) -> bool:
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return False
    items = core.unit_items(f, u)
    if not (0 <= index < len(items)):
        return False
    payload[:] = core.with_items(f, u, [x for i, x in enumerate(items) if i != index])
    return True


# --------------------------------------------------------------------------
# arts / skills  (the record's sections after the items)
# --------------------------------------------------------------------------
SKILL_LIST_NAMES = ("Equipped arts", "Equipped skills", "List 3", "Arts known",
                    "List 5", "Learned (all)")


def skill_lists(payload, uid: int) -> list:
    """[[id, …], …] for each skill list the unit has."""
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return []
    # section 0 is the item list; every section after it is a skill list
    return [core.skill_list(f, u, i) for i in range(1, len(core.sections(f, u)))]


def set_skill_list(payload: bytearray, uid: int, index: int, ids) -> bool:
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return False
    payload[:] = core.with_skill_list(f, u, index + 1, list(ids))
    return True


_SKILLS = None


def _skills() -> dict:
    global _SKILLS
    if _SKILLS is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "skill_ids.json"), encoding="utf8") as fh:
                _SKILLS = {int(k, 16): v for k, v in json.load(fh).items()}
        except Exception:                     # noqa: BLE001 — names are optional
            _SKILLS = {}
    return _SKILLS


def skill_label(sid: int) -> str:
    """English name, else the game's own Japanese name, else the id."""
    meta = item_ids().get(sid & 0xFFFFFFFF)
    if meta:
        return item_label(sid, meta)
    s = _skills().get(sid & 0xFFFFFFFF)
    if s:
        return s.get("en") or s.get("jp") or s.get("sid")
    return "0x%08X" % (sid & 0xFFFFFFFF)


# --------------------------------------------------------------------------
# convoy
# --------------------------------------------------------------------------
def live_convoy(payload) -> "Convoy | None":
    """Read fresh rows, reusing a caller's validated decoded save when available."""
    f = payload if isinstance(payload, core.SaveFile) else core.SaveFile(bytes(payload))
    at = core.convoy_at(f)
    if at < 0:
        return None
    p = f.payload
    slots = core.convoy_read(f, at)
    rows = []
    i = at + 7
    for k, s in enumerate(slots):
        qty_off = i
        i += 2
        if s.item is None:
            rows.append(ConvoyRow(k, qty_off, 0, 0, 0))
            continue
        rows.append(ConvoyRow(k, qty_off, p[qty_off + 2], s.item.id, s.qty))
        i += 5 + len(s.item.extra)
    c = Convoy.__new__(Convoy)
    c.header = at
    c.slots = len(slots)
    c.rows = rows
    c.end = f.ptr(at)
    c.problem = None
    c.broken_slot = -1
    return c


def damaged_convoy_at(payload) -> int:
    """Start of a convoy list that is there but can't be read, else -1.

    Older versions of this editor did "Add" by writing a 7-byte item over empty
    2-byte slots, which knocks every later slot out of line; the game then
    can't read those items.  Such a list keeps its header (01, slot count).
    """
    f = core.SaveFile(bytes(payload))
    if core.convoy_at(f) >= 0:
        return -1
    blk = f.block("Transporter")
    if not blk:
        return -1
    p = f.payload
    for n in f.tree().nodes:
        if blk.start <= n.start and n.end <= blk.end and n.end - n.start > 8 \
                and p[n.start + 4] == 1 and 1 <= struct.unpack_from("<H", p, n.start + 5)[0] <= 20000:
            return n.start
    return -1


def salvage_convoy(payload) -> "tuple[int, list] | None":
    """(slot count, slots) rebuilt from a damaged list, or None.

    Reads the list slot by slot; where a slot can't be read (the list fell out
    of line), it steps one byte and tries again, which picks the rest of the
    items back up.  Empty slots are kept where they were found; if that makes
    the list longer than its slot count, empty slots are dropped from the end
    so every item survives.
    """
    at = damaged_convoy_at(payload)
    if at < 0:
        return None
    f = core.SaveFile(bytes(payload))
    p = f.payload
    n = struct.unpack_from("<H", p, at + 5)[0]
    end = f.ptr(at)
    ids = item_ids()
    out, i = [], at + 7
    while i + 2 <= end:
        q = struct.unpack_from("<H", p, i)[0]
        if q == 0:
            out.append(core.Slot(0, None))
            i += 2
            continue
        tag = p[i + 2] if i + 2 < end else None
        iid = struct.unpack_from("<I", p, i + 3)[0] if i + 7 <= end else None
        if tag in (0x41, 0x61) and iid in ids and q <= 999:
            extra = bytes(p[i + 7:i + 15]) if tag == 0x61 else b""
            out.append(core.Slot(q, core.Item(iid, extra)))
            i += 7 + len(extra)
        else:
            i += 1                       # out of line: step one byte and resync
    items = sum(1 for sl in out if sl.item)
    if items > n:
        return None
    while len(out) > n:                  # drop empty slots from the end first
        k = max(k for k, sl in enumerate(out) if not sl.item)
        out.pop(k)
    out += [core.Slot(0, None)] * (n - len(out))
    return n, out


def repair_convoy(payload: bytearray) -> int:
    """Rewrite a damaged list as a clean one.  Returns the items kept, or -1."""
    got = salvage_convoy(payload)
    if got is None:
        return -1
    _n, slots = got
    at = damaged_convoy_at(payload)
    f = core.SaveFile(bytes(payload))
    payload[:] = core.convoy_write(f, at, slots)
    return sum(1 for sl in slots if sl.item)


def convoy_rows(payload) -> list:
    c = live_convoy(payload)
    return c.rows if c else []


# The convoy is a fixed row of slots (1329 in every save seen), one per item:
# slot k belongs to the item in row k - 24 of item_ids.json (Item.bin order;
# seen on a real Auto save: Smithing Stone in slot 1008, Wolf Meat in 1028,
# Bakul in 1071).  A stack in another item's slot is ignored by the game, which
# is why 1.3.1's "Add" and "All materials" (first empty slot) didn't show up.
# The layout is game data, the same in every save, so the offset is fixed.
# The offset is 23, not 24: in all 28 game-written convoys checked (issue #38) the
# stack of an item sits at slot = row + 23, counting slots from 0 ("slot 1008" on
# screen is index 1007).  1.3.2 used 24 and so wrote into the neighbour's slot.
CONVOY_SLOT_OFFSET = 23


def convoy_home(iid: int, n_slots: int) -> "int | None":
    """The slot that belongs to an item, or None if it has none."""
    pos = _item_rows().get(iid & 0xFFFFFFFF)
    if pos is None:
        return None
    k = pos + CONVOY_SLOT_OFFSET
    return k if 0 <= k < n_slots else None


_ROWS: dict | None = None


def _item_rows() -> dict:
    global _ROWS
    if _ROWS is None:
        _ROWS = {iid: i for i, iid in enumerate(item_ids())}
    return _ROWS


# Gear (weapons, tomes, staves, shields, anything with 2+ uses) never stacks: every
# copy takes a slot of its own with quantity 1, and the game puts it in the first
# empty slot of the low part of the list - the slots whose "own item" (row - 23) is
# itself gear, which no stack ever uses.  item_stack.json lists those items
# (build_item_stack.py); without the file everything is treated as stackable.
_SINGLE: "set | None" = None
_POOL: "set | None" = None


def single_ids() -> set:
    """Item ids that take one slot per copy."""
    global _SINGLE
    if _SINGLE is None:
        try:
            with open(os.path.join(DATA_DIR, "item_stack.json"), encoding="utf8") as fh:
                data = json.load(fh)
            # "reported_single": consumables players report as one per slot
            # (issue #46) that the game-data rule in build_item_stack.py misses.
            _SINGLE = {int(x, 16) for x in
                       data.get("single", []) + data.get("reported_single", [])}
        except (OSError, ValueError):
            _SINGLE = set()
    return _SINGLE


def stacks(item_id: int) -> bool:
    """True if copies of the item share one slot (with a quantity)."""
    return (item_id & 0xFFFFFFFF) not in single_ids()


def _pool_slots() -> set:
    """Slots the game fills with non-stacking items."""
    global _POOL
    if _POOL is None:
        ids = list(item_ids())
        single = single_ids()
        _POOL = {k for k in range(len(ids) + CONVOY_SLOT_OFFSET)
                 if k - CONVOY_SLOT_OFFSET < 1 or ids[k - CONVOY_SLOT_OFFSET] in single}
    return _POOL


def convoy_free_gear_slots(payload) -> int:
    """How many more non-stacking items the convoy has room for."""
    f = core.SaveFile(bytes(payload))
    at = core.convoy_at(f)
    if at < 0:
        return 0
    slots = core.convoy_read(f, at)
    pool = _pool_slots()
    return sum(1 for k, s in enumerate(slots) if k in pool and not (s.item and s.qty))


def _open_convoy(payload):
    """(save, convoy offset, slots) for a copy of the payload, or None."""
    f = core.SaveFile(bytes(payload))
    at = core.convoy_at(f)
    if at < 0:
        return None
    return f, at, core.convoy_read(f, at)


def _store_convoy(payload, f, at, slots) -> None:
    payload[:] = core.convoy_write(f, at, slots)


def _apply_copies(slots, item_id: int, qty: int) -> None:
    """Put ``qty`` plain copies into empty gear slots. Raises if they will not fit."""
    pool = _pool_slots()
    free = [k for k, s in enumerate(slots) if k in pool and not (s.item and s.qty)]
    qty = max(1, int(qty))
    if len(free) < qty:
        raise core.SaveError(f"the convoy has room for {len(free)} more non-stacking "
                             f"item(s), not {qty}")
    iid = item_id & 0xFFFFFFFF
    for k in free[:qty]:
        slots[k] = core.Slot(1, core.Item(iid))


def _apply_stack(slots, item_id: int, qty: int) -> bool:
    """Add ``qty`` to the item's own slot, bringing stray copies home. False when
    it has no slot or that slot holds something else."""
    iid = item_id & 0xFFFFFFFF
    home = convoy_home(iid, len(slots))
    if home is None:
        return False
    cur = slots[home]
    if cur.item and cur.qty and cur.item.id != iid:
        return False
    total = max(1, int(qty)) + (cur.qty if cur.item and cur.qty else 0)
    item = cur.item if cur.item and cur.qty else core.Item(iid)
    for k, sl in enumerate(slots):
        if k != home and sl.item and sl.qty and sl.item.id == iid:
            total += sl.qty
            slots[k] = core.Slot(0, None)
    slots[home] = core.Slot(min(999, total), item)
    return True


def _apply_add(slots, item_id: int, qty: int) -> bool:
    if not stacks(item_id):
        _apply_copies(slots, item_id, qty)
        return True
    return _apply_stack(slots, item_id, qty)


def _apply_set_copies(slots, item_id: int, qty: int) -> bool:
    """Make the list hold exactly ``qty`` plain copies. False when it already
    does. Raises when only forged copies exist or the copies will not fit."""
    iid = item_id & 0xFFFFFFFF
    have = [k for k, s in enumerate(slots)
            if s.item and s.qty and s.item.id == iid and not s.item.extra]
    if not have and any(s.item and s.qty and s.item.id == iid for s in slots):
        raise core.SaveError("those are forged copies, each one unique - use Add item "
                             "to add plain ones")
    qty = max(0, int(qty))
    total = sum(slots[k].qty for k in have)
    if qty == total and all(slots[k].qty == 1 for k in have):
        return False
    for k in have[qty:]:
        slots[k] = core.Slot(0, None)
    for k in have[:qty]:            # one copy per slot; splits a stack the game wouldn't make
        slots[k] = core.Slot(1, slots[k].item)
    need = qty - len(have[:qty])
    if need > 0:
        _apply_copies(slots, iid, need)
    return True


def add_convoy_copies(payload: bytearray, item_id: int, qty: int = 1) -> bool:
    """Add ``qty`` copies of a non-stacking item, each in its own empty slot
    (always new slots, even when one is already in the convoy).  Raises
    SaveError, changing nothing, if there is not room for all of them."""
    opened = _open_convoy(payload)
    if opened is None:
        return False
    f, at, slots = opened
    _apply_copies(slots, item_id, qty)
    _store_convoy(payload, f, at, slots)
    return True


def set_convoy_copies(payload: bytearray, item_id: int, qty: int) -> bool:
    """Make the convoy hold exactly ``qty`` plain copies of a non-stacking item
    (forged copies, which carry extra data, are left alone).  Extra copies are
    taken from the highest slots.  Raises SaveError if it doesn't fit."""
    opened = _open_convoy(payload)
    if opened is None:
        return False
    f, at, slots = opened
    if not _apply_set_copies(slots, item_id, qty):
        return False
    _store_convoy(payload, f, at, slots)
    return True


def set_convoy_counts(payload: bytearray, pairs) -> bool:
    """Set plain-copy counts for many items in one rewrite. ``pairs`` is
    (item id, quantity). Raises, changing nothing, if any of them will not fit."""
    opened = _open_convoy(payload)
    if opened is None:
        return False
    f, at, slots = opened
    changed = False
    for iid, qty in pairs:
        changed = _apply_set_copies(slots, iid, qty) or changed
    if not changed:
        return False
    _store_convoy(payload, f, at, slots)
    return True


def add_convoy_slot(payload: bytearray, item_id: int, qty: int = 1) -> bool:
    """Put a stack in the item's own slot (added to what is there, max 999).
    Copies of it sitting in other items' slots are moved home with it.  False
    if the item has no slot or its slot holds another item.  Items that don't
    stack get one slot per copy instead (add_convoy_copies)."""
    opened = _open_convoy(payload)
    if opened is None:
        return False
    f, at, slots = opened
    if not _apply_add(slots, item_id, qty):
        return False
    _store_convoy(payload, f, at, slots)
    return True


# Forging/cooking materials sit in one run of Item.bin (and so of
# item_ids.json): ores from 錬成石 (Smithing Stone), then meat, fish, plants
# and leaves, ending with バウのフン (Bau Manure).  The two tutorial freebies
# (試供餌, 試供種) inside that run are left out.
_MAT_FIRST, _MAT_LAST = "錬成石", "バウのフン"
_MATERIALS: list | None = None


def material_ids() -> list:
    """Item ids of every forging/cooking material, in the game's order."""
    global _MATERIALS
    if _MATERIALS is None:
        out, inside = [], False
        for iid, meta in item_ids().items():
            jp = meta.get("jp") or ""
            inside = inside or jp == _MAT_FIRST
            if inside and not jp.startswith("試供"):
                out.append(iid)
            if jp == _MAT_LAST:
                break
        _MATERIALS = out if inside else []
    return _MATERIALS


def strongest_of_kind(kind: str) -> list:
    """One id per item of a type (Sword, Lance, Accessory…), at its highest
    forge level.  Internal ids (chapter copies, cutscene props, enemy-only
    variants with "_" or brackets in the name) are left out."""
    best: dict = {}
    for iid, meta in item_ids().items():
        jp = meta.get("jp") or ""
        if is_shadow(meta) or item_kind(meta) != kind or re.search(r"[_|（(]", jp):
            continue
        m = re.search(r"＋([０-９0-9]+)$", jp)
        lvl = int(m.group(1)) if m else 0
        base = jp[:m.start()] if m else jp
        if base not in best or lvl > best[base][0]:
            best[base] = (lvl, iid)
    return [iid for _lvl, iid in best.values()]


def _apply_materials(slots, qty: int) -> "tuple[int, int, int, int]":
    """Set every material stack to ``qty`` in place. Returns (already there and
    set, added, moved home, blocked because their slot holds something else)."""
    qty = max(1, min(0xFFFF, int(qty)))
    mats = material_ids()
    home = {iid: convoy_home(iid, len(slots)) for iid in mats}
    stray = set()
    for k, sl in enumerate(slots):
        if sl.item and sl.qty and sl.item.id in home and home[sl.item.id] != k:
            stray.add(sl.item.id)
            slots[k] = core.Slot(0, None)
    kept = added = moved = blocked = 0
    for iid in mats:
        k = home[iid]
        if k is None:
            blocked += 1
            continue
        sl = slots[k]
        if sl.item and sl.qty and sl.item.id == iid:
            slots[k] = core.Slot(qty, sl.item)
            kept += 1
        elif sl.item and sl.qty:
            blocked += 1
        else:
            slots[k] = core.Slot(qty, core.Item(iid))
            if iid in stray:
                moved += 1
            else:
                added += 1
    return kept, added, moved, blocked


def fill_materials(payload: bytearray, qty: int) -> "tuple[int, int, int, int]":
    """Every material to `qty`, each in its own slot.  Stacks sitting in some
    other item's slot (1.3.1 put them in the first empty one) are moved home.
    The slot count stays the same.  Returns (already there and set, added,
    moved home, blocked because their slot holds something else)."""
    opened = _open_convoy(payload)
    if opened is None:
        return 0, 0, 0, 0
    f, at, slots = opened
    mats = _apply_materials(slots, qty)
    _store_convoy(payload, f, at, slots)
    return mats


def stock_convoy(payload: bytearray, ids, qty: int, materials: bool = False):
    """Add every id, then stock materials, in one rewrite.

    Returns (items added, material counts). The payload is left unchanged when
    nothing was added or restocked. Raises, also unchanged, when non-stacking
    copies will not fit.
    """
    opened = _open_convoy(payload)
    mats = (0, 0, 0, 0)
    if opened is None:
        return 0, mats
    f, at, slots = opened
    n = 0
    for iid in ids:
        if _apply_add(slots, iid, qty):
            n += 1
    if materials:
        mats = _apply_materials(slots, qty)
    if n or any(mats[:3]):
        _store_convoy(payload, f, at, slots)
    return n, mats


def remove_convoy_slot(payload: bytearray, slot: int) -> bool:
    """Empty one slot; the slots after it stay where they are."""
    return clear_convoy_slots(payload, (slot,)) > 0


def clear_convoy_slots(payload: bytearray, indexes) -> int:
    """Empty every listed slot in one rewrite. Slots after them stay put.
    Returns how many occupied slots were cleared."""
    opened = _open_convoy(payload)
    if opened is None:
        return 0
    f, at, slots = opened
    n = 0
    for slot in indexes:
        if 0 <= slot < len(slots) and slots[slot].item:
            slots[slot] = core.Slot(0, None)
            n += 1
    if n:
        _store_convoy(payload, f, at, slots)
    return n


# --------------------------------------------------------------------------
# gold (fixed address: GameUserData + 6, in every slot)
# --------------------------------------------------------------------------
# GameUserData starts with the route, part and chapter the slot was saved in
# (e.g. 03 01 0c = Theodora's route, part 1, chapter 12).
ROUTE_LORDS = {1: "Cai", 2: "Dietrich", 3: "Theodora", 4: "Leda", 9: "Eshmel"}


def route_info(payload) -> "tuple[str, int, int] | None":
    """(lord, part, chapter) the slot was saved in, or None."""
    try:
        f = core.SaveFile(bytes(payload))
        ud = core.user_data(f)
    except Exception:                         # noqa: BLE001 — a label is optional
        return None
    if ud < 0:
        return None
    p = f.payload
    code = p[ud + 3]
    return ROUTE_LORDS.get(code, core.ROUTE_CODES.get(code, f"route {code}")), p[ud + 4], p[ud + 5]


def route_label(payload) -> str:
    info = route_info(payload)
    if not info:
        return ""
    lord, part, chapter = info
    return f"{lord} P{part} Ch{chapter}"


def current_gold(payload) -> "tuple[int, int] | None":
    f = core.SaveFile(bytes(payload))
    ud = core.user_data(f)
    if ud < 0:
        return None
    return f.u32(ud + core.GOLD_AT), ud + core.GOLD_AT


def set_gold(payload: bytearray, value: int) -> bool:
    f = core.SaveFile(bytes(payload))
    ud = core.user_data(f)
    if ud < 0:
        return False
    core.set_u32(f, ud + core.GOLD_AT, int(value))
    payload[:] = f.payload
    return True


def gold_offset(payload) -> int:
    cur = current_gold(payload)
    return cur[1] if cur else -1


# the amount-matching locator is gone: keep the names so old imports work
def find_money_candidates(payload, value) -> list:      # noqa: ARG001
    return []


def money_signature(payload, off):                      # noqa: ARG001
    return {}


def locate_money(payload, sig):                         # noqa: ARG001
    return gold_offset(payload) if gold_offset(payload) >= 0 else None


def money_matches(payload, sig):                        # noqa: ARG001
    return []


def load_money_sig() -> None:
    return None


def save_money_sig(sig) -> None:                        # noqa: ARG001
    return None


# --------------------------------------------------------------------------
# units: copy in, remove, mount / battalion
# --------------------------------------------------------------------------
def copy_unit_in(payload: bytearray, origin, uid: int) -> bool:
    """Copy a unit from another save file into this one."""
    dst = core.SaveFile(bytes(payload))
    src = core.SaveFile(core.unpack(open(origin, "rb").read()))
    u = unit_in(src, uid)
    if u is None:
        return False
    # Keep the guarded importer: it already allocates a unique number and
    # rejects duplicate identities and unsupported equipment/context layouts.
    import unit_entries
    payload[:] = unit_entries.copy_in(src, u, dst)
    return True


def renumber_unit(payload: bytearray, index: int) -> int | None:
    """Give unit ``index`` of the pool a unit number no other unit uses.

    Every unit carries a number the game identifies it by (Cai 1, Peter 7, ...;
    battalions and mounts name their owner by it).  A unit copied in from another
    slot brings the number it had *there*, which another unit here may already
    own - the game then treats both as the same unit: selecting one activates the
    other (issue #33).  Returns the new number, or None if it was already unique.
    """
    f = core.SaveFile(bytes(payload))
    units = f.units()
    u = units[index]
    g = core.gear(f, u)
    if g is None:
        return None
    taken = set()
    for o in units:
        if o.start == u.start:
            continue
        og = core.gear(f, o)
        if og is not None:
            taken.add(og.unit_number)
    st = core.party_store(f)
    if st:
        taken.update(l.owner for l in core.legions(f, st[2]) if l.owner != g.unit_number)
    if g.unit_number not in taken:
        return None
    new = next(n for n in range(1, 256) if n not in taken)
    p = f.payload
    p[core.tail_at(p, u.start, u.end) - 9] = new
    if g.ride or g.legion:
        ride = g.ride and core.Ride(g.ride.id, new, g.ride.serial, g.ride.flag, g.ride.date,
                                    g.ride.name, g.ride.allies, g.ride.last)
        legion = g.legion and core.Legion(g.legion.row, new, g.legion.id)
        g2 = core.gear(f, u)
        p[:] = core.with_gear(f, u, g2, ride, legion)
    payload[:] = f.payload
    return new


def remove_unit(payload: bytearray, uid: int) -> bool:
    f = core.SaveFile(bytes(payload))
    units = f.units()
    idx = next((i for i, u in enumerate(units) if u.person == (uid & 0xFFFFFFFF)), None)
    if idx is None:
        return False
    payload[:] = core.remove_unit(f, idx)
    return True


def unit_gear(payload, uid: int):
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    return core.gear(f, u) if u else None


def set_unit_gear(payload: bytearray, uid: int, ride, legion) -> bool:
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    if u is None:
        return False
    g = core.gear(f, u)
    if g is None:
        return False
    payload[:] = core.with_gear(f, u, g, ride, legion)
    return True


def battalions(payload) -> list:
    f = core.SaveFile(bytes(payload))
    st = core.party_store(f)
    return core.legions(f, st[2]) if st else []


def mounts(payload) -> list:
    f = core.SaveFile(bytes(payload))
    st = core.party_store(f)
    return core.rides(f, st[1]) if st else []


def add_battalion(payload: bytearray, legion) -> bool:
    f = core.SaveFile(bytes(payload))
    st = core.party_store(f)
    if not st:
        return False
    pool = core.legions(f, st[2])
    payload[:] = core.with_legions(f, st[2], pool + [legion])
    return True


def battalion_holders(f: core.SaveFile, legion) -> list:
    """Names of units whose gear carries this battalion."""
    out = []
    for u in f.units():
        g = core.gear(f, u)
        if g is not None and g.legion is not None and g.legion.id == legion.id:
            out.append(_meta(u.person).get("name") or "unit 0x%08X" % u.person)
    return out


def remove_battalion(payload: bytearray, index: int) -> bool:
    """Take a battalion out of the pool, leaving the other slots where they are.

    A battalion a unit still carries is refused: clear it from the unit first,
    so no unit is left holding a battalion the pool no longer has.
    """
    f = core.SaveFile(bytes(payload))
    st = core.party_store(f)
    if not st:
        return False
    pool = core.legions(f, st[2])
    if not (0 <= index < len(pool)):
        return False
    holders = battalion_holders(f, pool[index])
    if holders:
        raise core.SaveError("%s still carries this battalion. Clear it on the Mounts "
                             "page first." % ", ".join(holders))
    payload[:] = core.with_legion_removed(f, st[2], index)
    return True


# --------------------------------------------------------------------------
# mounts: names from the game's ride table, bonds per rider
# --------------------------------------------------------------------------
_RIDES: dict | None = None


def ride_names() -> dict[int, dict]:
    """Mount id (64-bit hash of its RID_ key) -> {jp, en, type, growth, unique}."""
    global _RIDES
    if _RIDES is None:
        with open(os.path.join(DATA_DIR, "ride_names.json"), encoding="utf8") as fh:
            _RIDES = {int(k, 16): v for k, v in json.load(fh)["mounts"].items()}
    return _RIDES


def ride_label(r) -> str:
    meta = ride_names().get(r.id)
    name = meta["en"] if meta else "unknown mount %016x" % r.id
    return f"{r.name} ({name})" if r.name else name


BOND_PER_LEVEL = 20     # 10 points showed as level 1½ and 30 as 2½ in game


def bond_level(points: int) -> float:
    """Bond level as the game's gauge shows it (1 – 5), from bond points."""
    return min(5.0, 1 + points / BOND_PER_LEVEL)


def ride_bonds(r) -> list[tuple[int, int]]:
    """(person serial, bond points) for each rider the mount knows."""
    return [(r.allies[i], r.allies[i + 1]) for i in range(0, len(r.allies), 3)]


def _with_bond(r, serial: int, points: int):
    bonds = dict(ride_bonds(r))
    bonds[serial] = points
    allies = b"".join(bytes([s, p, 0]) for s, p in bonds.items())
    return core.Ride(r.id, r.owner, r.serial, r.flag, r.date, r.name, allies, r.last)


def _store_ride(payload: bytearray, index: int, new) -> None:
    """Replace pool mount `index` with `new`; a unit carrying it gets the same copy."""
    f = core.SaveFile(bytes(payload))
    st = core.party_store(f)
    pool = core.rides(f, st[1])
    old = pool[index]
    pool[index] = new
    payload[:] = core.with_rides(f, st[1], pool)
    f = core.SaveFile(bytes(payload))
    for u in f.units():
        g = core.gear(f, u)
        if g is not None and g.ride == old:
            payload[:] = core.with_gear(f, u, g, new, g.legion)
            f = core.SaveFile(bytes(payload))


def add_mount(payload: bytearray, rid: int) -> bool:
    """A new, unassigned mount of a type from the ride table, unnamed and with
    no bonds.  Field values follow the game's own records: flag high nibble =
    the type's unique number, low nibble = first riding ability."""
    meta = ride_names().get(rid)
    if meta is None:
        raise core.SaveError("Choose a mount type from the list.")
    f = core.SaveFile(bytes(payload))
    st = core.party_store(f)
    if not st:
        return False
    pool = core.rides(f, st[1])
    new = core.Ride(rid, 0, 0, (meta["unique"] << 4) | 1, 0, "", b"", 0)
    payload[:] = core.with_rides(f, st[1], pool + [new])
    return True


def set_mount_bond(payload: bytearray, index: int, serial: int, points: int) -> bool:
    if not (0 <= points <= 255 and 0 < serial <= 255):
        raise core.SaveError("Bond points are 0 – 255.")
    pool = mounts(payload)
    if not (0 <= index < len(pool)):
        return False
    new = _with_bond(pool[index], serial, points)
    if new == pool[index]:
        return False
    _store_ride(payload, index, new)
    return True


def assign_mount(payload: bytearray, uid: int, index: int | None) -> bool:
    """Give unit `uid` pool mount `index` (None clears the unit's mount)."""
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    g = core.gear(f, u) if u else None
    if g is None:
        raise core.SaveError("This unit's record has no mount slot yet.")
    pool = mounts(payload)
    if index is None:
        if g.ride is None:
            return False
        if g.ride in pool:
            i = pool.index(g.ride)
            r = pool[i]
            _store_ride(payload, i, core.Ride(r.id, 0, r.serial, r.flag, r.date, r.name,
                                              r.allies, r.last))
            f = core.SaveFile(bytes(payload))
            u = unit_in(f, uid)
            g = core.gear(f, u)
        payload[:] = core.with_gear(f, u, g, None, g.legion)
        return True
    r = pool[index]
    if r.owner and r.owner != g.unit_number:
        raise core.SaveError("Another unit rides this mount. Clear it there first.")
    if g.ride is not None and g.ride != r:
        assign_mount(payload, uid, None)
    _store_ride(payload, index, core.Ride(r.id, g.unit_number, r.serial, r.flag, r.date,
                                          r.name, r.allies, r.last))
    f = core.SaveFile(bytes(payload))
    u = unit_in(f, uid)
    g = core.gear(f, u)
    new = mounts(payload)[index]
    if g.ride != new:
        payload[:] = core.with_gear(f, u, g, new, g.legion)
    return True
