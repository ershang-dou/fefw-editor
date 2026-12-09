"""build_zh_names.py - official Simplified Chinese names for the Chinese UI.

The game ships the same message labels in every language (Msg/JPja, Msg/EUen,
Msg/CNzh ...), so a label's Chinese text is the official translation of its
Japanese and English text.  This collects those names and keys them by the
English the editor already shows, so the Chinese interface uses the game's own
wording for characters, classes, items, skills, places, mounts and so on.

Catalogue entries are matched through their Japanese name first (the editor's
English is sometimes a hand translation, the Japanese is the game's), then
through the official English text.  Names the game's text does not contain are
left out: the interface keeps showing them in English.

    python build_zh_names.py <path to your dumped romfs folder>

(or set FEFW_ROM).  Writes zh_names.json.
"""
import glob
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import msbt                                   # noqa: E402

ROM = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("FEFW_ROM", "")
OUT = os.path.join(HERE, "zh_names.json")

# Dialogue, cutscenes and support conversations hold no names worth matching
# and would only add clashes.
STORY = re.compile(r"^(\d_|LG_|MV\d|SE_|SUP_|SideStory_|Stage_|InterruptTalk|"
                   r"GiftReaction|Die|Levelup|Ending|Theater|Watching|Serve|Bird|"
                   r"Divination|Advice|Guide|Tips|Library|Roster|Title|LikesDislikes|"
                   r"Article|Meal|Scout|whole)")
# Name files win when one Japanese or English text has two Chinese readings.
FIRST = ("Person", "Job", "Item", "Skill", "Ride", "Legion", "Spot", "Achievement",
         "Tutorial", "Chapter", "Clan", "Quest", "SubQuest", "Obelisk", "Rule")
MAX_LEN = 40


def _order(path: str) -> tuple:
    base = os.path.basename(path).split(".")[0]
    return (FIRST.index(base) if base in FIRST else len(FIRST), base)


def _clean(s: str) -> str:
    return unicodedata.normalize("NFKC", s).replace("\n", " ").strip()


def tables(rom: str):
    """(jp -> zh, en -> zh, label -> zh) from the non-story message files."""
    msg = os.path.join(rom, "Msg")
    jp_dir, zh_dir = os.path.join(msg, "JPja"), os.path.join(msg, "CNzh")
    en_dir = msbt.english_dir(msg)
    jp_zh: dict[str, str] = {}
    en_zh: dict[str, str] = {}
    by_label: dict[str, str] = {}
    for zh_path in sorted(glob.glob(os.path.join(zh_dir, "*.msbt*")), key=_order):
        base = os.path.basename(zh_path)
        if STORY.match(base) or not os.path.getsize(zh_path):
            continue
        try:
            zh = msbt.read(zh_path)
            jp = msbt.read(os.path.join(jp_dir, base))
            en = msbt.read(os.path.join(en_dir, base))
        except Exception as exc:              # noqa: BLE001 - skip a file we can't read
            print("  skipped %s: %s" % (base, exc))
            continue
        for label, ztext in zh.items():
            ztext = ztext.replace("\n", "").strip()
            if not ztext or "_H_" in label or len(ztext) > MAX_LEN:
                continue
            by_label.setdefault(label, ztext)
            jtext = _clean(jp.get(label, ""))
            etext = en.get(label, "").replace("\n", " ").strip()
            if jtext:
                jp_zh.setdefault(jtext, ztext)
            # names and short interface phrases, not sentences
            if (etext and len(etext.split()) <= 6 and not etext.endswith((".", "!", "?"))
                    and not etext.startswith(("(", "["))):
                en_zh.setdefault(etext, ztext)
    return jp_zh, en_zh, by_label


def _jp_forms(jp: str, loose: bool = False):
    """The Japanese name, then the same name without editor/game suffixes.

    loose also tries the part before an id suffix (木製の剣_チュートリアル is
    the tutorial copy of 木製の剣); only items use it, since unit template ids
    put the category first (PID_動物_馬 is not called 動物).
    """
    jp = _clean(jp)
    yield jp
    for prefix in ("PID_", "JID_", "SID_", "IID_", "RID_"):
        if jp.startswith(prefix):
            jp = jp[len(prefix):]
            yield jp
    base = re.sub(r"[+＋]\d+$", "", jp)
    if base != jp:
        yield base
    if loose and "_" in jp:
        yield jp.split("_")[0]


def _load(name: str):
    path = os.path.join(HERE, name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def catalogue_pairs():
    """(english, japanese, loose) names the editor shows, from its catalogues.

    Story characters, classes, items and mounts come first; generic unit
    templates (unit_ids.json) last, after the official English text.
    """
    for meta in (_load("item_ids.json") or {}).values():
        yield meta.get("en", ""), meta.get("jp", ""), True
    for name in ("job_ids.json", "skill_ids.json"):
        for meta in (_load(name) or {}).values():
            yield meta.get("en", ""), meta.get("jp", ""), False
    for meta in ((_load("unit_catalog.json") or {}).get("entries") or {}).values():
        yield meta.get("name", ""), meta.get("pid", ""), False
    for meta in ((_load("ride_names.json") or {}).get("mounts") or {}).values():
        yield meta.get("en", ""), meta.get("jp", ""), False
    for pair in (_load("supports.json") or {}).get("pairs") or []:
        yield pair.get("a_en", ""), pair.get("a", ""), False
        yield pair.get("b_en", ""), pair.get("b", ""), False
    points = _load("support_points.json") or {}
    for en, jp in zip(points.get("chars") or [], points.get("chars_jp") or []):
        yield en, jp, False
    for spot in (_load("map_spots.json") or {}).get("spots") or []:
        if len(spot) >= 3:
            yield spot[2], spot[1], False


def template_pairs():
    """Generic unit templates, matched only after the official English."""
    for meta in (_load("unit_ids.json") or {}).values():
        yield meta.get("name", ""), meta.get("pid", ""), False


def by_title_id():
    """(english, message label) pairs for catalogues that name their label."""
    for meta in ((_load("tutorial_names.json") or {}).get("entries") or {}).values():
        if meta.get("title_id"):
            yield meta.get("label", ""), meta["title_id"]


def main() -> int:
    if not ROM or not os.path.isdir(os.path.join(ROM, "Msg", "CNzh")):
        print(__doc__)
        return 1
    jp_zh, en_zh, label_zh = tables(ROM)
    names: dict[str, str] = {}
    source: dict[str, int] = {"japanese": 0, "label": 0, "english": 0}

    def by_japanese(pairs):
        for en, jp, loose in pairs:
            en = (en or "").strip()
            if not en or en in names or not jp:
                continue
            forged = re.search(r"[+＋](\d+)$", _clean(jp))
            for form in _jp_forms(jp, loose):
                if form in jp_zh:
                    names[en] = jp_zh[form]
                    # a forged copy (＋1 … ＋5) keeps its level after the name
                    if forged and not re.search(r"[+＋]\d+$", form):
                        names[en] += " +" + forged.group(1)
                    source["japanese"] += 1
                    break

    by_japanese(catalogue_pairs())
    for en, label in by_title_id():
        if en and en not in names and label in label_zh:
            names[en] = label_zh[label]
            source["label"] += 1
    for en, zh in en_zh.items():
        if en not in names and re.search(r"[A-Za-z]", en):
            names[en] = zh
            source["english"] += 1
    by_japanese(template_pairs())
    out = {
        "schema": 1,
        "source": "Msg/JPja, Msg/%s and Msg/CNzh of the game's romfs (official text)"
                  % os.path.basename(msbt.english_dir(os.path.join(ROM, "Msg"))),
        "names": dict(sorted(names.items())),
    }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=0, sort_keys=False)
        fh.write("\n")
    print("wrote %d names to %s (%s)" % (len(names), os.path.basename(OUT),
                                          ", ".join("%s %d" % kv for kv in source.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
