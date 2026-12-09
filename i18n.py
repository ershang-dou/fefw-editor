"""i18n.py - the editor's interface language.

English is the editor's own language.  The Chinese interface (zh) shows

* the game's official Simplified Chinese names for characters, classes, items,
  skills, mounts, places and so on (zh_names.json, made by build_zh_names.py
  from the game's own message files), and
* translated editor text (i18n_zh.json), worded after the game's official
  Chinese terms.

Translation happens where text reaches the screen: widget text, tab and column
titles, table rows, menus, window titles and message boxes are passed through
tr().  Values the editor reads back (combobox choices, typed numbers) and
everything written to a save stay in English, so a language never changes what
is saved.  Japanese identifiers (the Flags page's Reads As column) are shown as
they are.

Text with numbers or names in it is matched against templates: an English
template "{} slot(s)" with the translation "{} 个存档" turns "3 slot(s)" into
"3 个存档".  Each filled-in part is translated too, so a unit or item name in a
message also shows its official name.  Text that matches nothing is shown in
English, so a missing translation never hides information.
"""
from __future__ import annotations

import json
import locale
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = getattr(sys, "_MEIPASS", HERE)

LANGUAGES = {"en": "English", "zh": "简体中文"}
DEFAULT = "en"

_lang = DEFAULT
_exact: dict[str, str] = {}
_names: dict[str, str] = {}
_templates: list = []           # (regex, translation, literal parts), most specific first
_by_start: dict[str, list] = {}  # first character of the template -> templates
_floating: list = []            # templates that start with a placeholder
_cache: dict[str, str] = {}
_installed = False

_HAS_LETTER = re.compile(r"[A-Za-z]")
_NUMBERISH = re.compile(r"^[\s\d.,:%+\-–—×x#/()·]*$")
_PLACEHOLDER = re.compile(r"\{(\d*)\}")


def system_language() -> str:
    """zh when the operating system's language is Chinese, else English."""
    names = []
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        if os.environ.get(var):
            names.append(os.environ[var])
    try:
        names.append(locale.getlocale()[0] or "")
    except (ValueError, TypeError):
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            names.append("zh" if (lcid & 0x3FF) == 0x04 else "")
        except Exception:                     # noqa: BLE001 - not fatal
            pass
    elif sys.platform == "darwin":
        try:
            import subprocess
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                                 capture_output=True, text=True, timeout=2).stdout
            first = re.search(r'"?([A-Za-z\-_]+)"?', out.split("(", 1)[-1])
            names.insert(0, first.group(1) if first else "")
        except Exception:                     # noqa: BLE001 - not fatal
            pass
    for name in names:
        if name:
            return "zh" if name.lower().startswith("zh") else "en"
    return DEFAULT


def _read(name: str) -> dict:
    path = os.path.join(DATA_DIR, name)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _compile(key: str, value: str):
    parts = key.split("{}")
    if len(parts) < 2 or not any(_HAS_LETTER.search(p) for p in parts):
        return None
    pattern = "^"
    for i, part in enumerate(parts):
        pattern += re.escape(part)
        if i < len(parts) - 1:
            # the last placeholder of a template that ends in one takes the rest
            pattern += "(.*)" if (i == len(parts) - 2 and parts[-1] == "") else "(.*?)"
    pattern += "$"
    # a value spans lines only where the template itself does ("Nothing
    # saved:\n\n{}"); otherwise each line of a message is matched on its own
    flags = re.S if "\n" in key else 0
    generic = len(re.sub(r"[^A-Za-z]", "", "".join(parts))) <= 6
    return (re.compile(pattern, flags), value, [p for p in parts if p], parts[0][:1],
            generic)


def load(lang: str) -> None:
    """Choose the interface language and read its tables."""
    global _lang
    _lang = lang if lang in LANGUAGES else DEFAULT
    _exact.clear()
    _names.clear()
    _templates.clear()
    _by_start.clear()
    _floating.clear()
    _cache.clear()
    if _lang == "en":
        return
    _names.update((_read("zh_names.json").get("names") or {}))
    table = _read("i18n_zh.json")
    for section in ("strings", "names"):
        _exact.update(table.get(section) or {})
    templates = dict(table.get("templates") or {})
    # pieces written to follow other text (" · first {}") are also matched on
    # their own, as the " · " list splitting below hands them over
    for table_part in (_exact, templates):
        for key, value in list(table_part.items()):
            if key.startswith(" · ") and value.startswith(" · "):
                table_part.setdefault(key[3:], value[3:])
    for key, value in templates.items():
        compiled = _compile(key, value)
        if compiled:
            _templates.append(compiled)
    # more literal text first: "Set {} to {}" before "{} to {}"
    _templates.sort(key=lambda t: -sum(len(p) for p in t[2]))
    for t in _templates:
        if t[3]:
            _by_start.setdefault(t[3], []).append(t)
        else:
            _floating.append(t)


def language() -> str:
    return _lang


def active() -> bool:
    return _lang != "en"


_SMALL_WORDS = {"of", "the", "and", "de", "von", "van", "a", "to", "in"}


def _value_like(original: str, translated: str) -> bool:
    """Whether a filled-in part reads as one value: translated, a number or
    symbol, or a name ("Yu Phas Temple", "Chapter_Kai_1_3").  A run of words
    that isn't any of these means the template matched the wrong sentence
    ("{} Part {}" against "Leda Part 1 Chapter 3")."""
    if translated != original or not _HAS_LETTER.search(original):
        return True
    words = original.strip().split()
    if len(words) <= 1:
        return True
    if any(w.isdigit() for w in words):
        return False
    return all(w[:1].isupper() or not w[:1].isalpha() or w in _SMALL_WORDS for w in words)


def _fill(value: str, groups, depth: int, generic: bool):
    args = [_translate(g, depth + 1) for g in groups]
    if not all(_value_like(g, a) for g, a in zip(groups, args)):
        return None
    # a template with hardly any words of its own ("{} of {}") only takes
    # values that are numbers or have a translation themselves
    if generic and any(a == g and _HAS_LETTER.search(g) and len(g) > 2
                       for g, a in zip(groups, args)):
        return None
    auto = iter(range(len(args)))

    def put(m):
        idx = int(m.group(1)) if m.group(1) else next(auto)
        return args[idx] if idx < len(args) else ""

    return _PLACEHOLDER.sub(put, value)


def _match(text: str, depth: int) -> str | None:
    candidates = _by_start.get(text[:1], [])
    for rx, value, parts, _first, generic in candidates:
        if not text.startswith(parts[0]):
            continue
        m = rx.match(text)
        if m:
            hit = _fill(value, m.groups(), depth, generic)
            if hit is not None:
                return hit
    for rx, value, parts, _first, generic in _floating:
        if not all(p in text for p in parts):
            continue
        m = rx.match(text)
        if m:
            hit = _fill(value, m.groups(), depth, generic)
            if hit is not None:
                return hit
    return None


def _translate(text: str, depth: int = 0) -> str:
    if not text or _NUMBERISH.match(text) or not _HAS_LETTER.search(text):
        return text
    hit = _exact.get(text) or _names.get(text)
    if hit is not None:
        return hit
    stripped = text.strip()
    if stripped != text:
        inner = _translate(stripped, depth)
        if inner != stripped:
            return text.replace(stripped, inner, 1)
        return text
    if depth < 4:
        hit = _match(text, depth)
        if hit is not None:
            return hit
    if "\n" in text:
        return "\n".join(_translate(line, depth) for line in text.split("\n"))
    # a summary built piece by piece ("{} of {} tiers · {} Boons" + " · Karma
    # Shards: {}"): the longest translatable head, then the rest
    if " · " in text and depth < 4:
        pieces = text.split(" · ")
        for k in range(len(pieces) - 1, 0, -1):
            head = " · ".join(pieces[:k])
            done = _translate(head, depth + 1) if k > 1 else None
            if done is not None and done != head:
                tail = _translate(" · ".join(pieces[k:]), depth + 1)
                if tail != " · ".join(pieces[k:]) or not _HAS_LETTER.search(tail):
                    return done + " · " + tail
    # a list of names ("Cai, Leda and Dietrich") or a choice ("A / B")
    for sep in (" · ", "  ", ", ", " / ", " — ", "; "):
        if sep in text:
            pieces = text.split(sep)
            done = [_translate(p, depth + 1) for p in pieces]
            # only when every worded piece has a translation: half-translated
            # sentences read worse than English
            if done != pieces and all(d != p or not _HAS_LETTER.search(p)
                                      for d, p in zip(done, pieces)):
                return ("、" if sep == ", " else sep).join(done)
    return text


def tr(text):
    """The interface text for an English string (unchanged in English)."""
    if _lang == "en" or not isinstance(text, str):
        return text
    hit = _cache.get(text)
    if hit is None:
        hit = _translate(text)
        if len(_cache) > 200_000:
            _cache.clear()
        _cache[text] = hit
    return hit


def name(english: str) -> str:
    """An official game name, or the English name when the game has none."""
    if _lang == "en" or not english:
        return english
    return _names.get(english) or _exact.get(english) or english


def matches(query: str, *texts) -> bool:
    """Search filter: the query in any text or in its translation."""
    if not query:
        return True
    q = query.lower()
    for t in texts:
        if t is None:
            continue
        t = str(t)
        if q in t.lower() or (_lang != "en" and q in tr(t).lower()):
            return True
    return False


class Choices:
    """Combobox choices shown translated but read back in English."""

    def __init__(self, values):
        self.values = list(values)
        self.shown = [tr(v) for v in self.values]
        self._back = dict(zip(self.shown, self.values))

    def show(self, value) -> str:
        return tr(value)

    def value(self, shown):
        return self._back.get(shown, shown)


# --------------------------------------------------------------------------
# Tk hooks
# --------------------------------------------------------------------------
_TEXT_KEYS = ("text", "label")


def _translate_cnf(cnf):
    if not isinstance(cnf, dict):
        return cnf
    if not any(k in cnf for k in _TEXT_KEYS):
        return cnf
    out = dict(cnf)
    for k in _TEXT_KEYS:
        if isinstance(out.get(k), str):
            out[k] = tr(out[k])
    return out


def install() -> None:
    """Translate text on its way to Tk.  Call once, before building windows."""
    global _installed
    if _installed or _lang == "en":
        return
    _installed = True
    import tkinter as tk
    from tkinter import commondialog, messagebox, simpledialog, ttk

    options = tk.Misc._options

    def _options(self, cnf, kw=None):
        if isinstance(cnf, (list, tuple)):
            cnf = [_translate_cnf(c) for c in cnf]
        else:
            cnf = _translate_cnf(cnf)
        return options(self, cnf, _translate_cnf(kw) if kw else kw)

    tk.Misc._options = _options

    format_optdict = ttk._format_optdict

    def _format_optdict(optdict, script=False, ignore=None):
        if isinstance(optdict, dict):
            optdict = _translate_cnf(optdict)
            vals = optdict.get("values")
            if isinstance(vals, (list, tuple)):
                optdict = dict(optdict, values=[tr(v) if isinstance(v, str) else v
                                                for v in vals])
        return format_optdict(optdict, script, ignore)

    ttk._format_optdict = _format_optdict

    wm_title = tk.Wm.wm_title

    def _title(self, string=None):
        return wm_title(self, tr(string) if string is not None else None)

    tk.Wm.wm_title = tk.Wm.title = _title

    show = messagebox._show

    def _show(title=None, message=None, _icon=None, _type=None, **kw):
        if "detail" in kw:
            kw["detail"] = tr(kw["detail"])
        return show(tr(title), tr(message), _icon, _type, **kw)

    messagebox._show = _show

    dialog_init = commondialog.Dialog.__init__

    def _dialog_init(self, master=None, **kw):
        if isinstance(kw.get("title"), str):
            kw["title"] = tr(kw["title"])
        dialog_init(self, master, **kw)

    commondialog.Dialog.__init__ = _dialog_init

    # Combobox choices: shown translated, read back in English, so code that
    # compares or indexes the chosen value works the same in every language.
    combo = ttk.Combobox
    combo_init, combo_configure = combo.__init__, combo.configure
    combo_get, combo_set = combo.get, combo.set

    def _choices(self, kw):
        vals = kw.get("values") if isinstance(kw, dict) else None
        if vals is None or isinstance(vals, str):
            return kw
        vals = list(vals)
        shown = [tr(v) if isinstance(v, str) else v for v in vals]
        self._i18n_back = {s: v for s, v in zip(shown, vals) if isinstance(s, str)}
        return dict(kw, values=shown)

    def _combo_init(self, master=None, **kw):
        combo_init(self, master, **_choices(self, kw))

    def _combo_configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            cnf = _choices(self, cnf)
        return combo_configure(self, cnf, **_choices(self, kw))

    def _combo_get(self):
        value = combo_get(self)
        return getattr(self, "_i18n_back", {}).get(value, value)

    def _combo_set(self, value):
        return combo_set(self, tr(value))

    combo.__init__ = _combo_init
    combo.configure = combo.config = _combo_configure
    combo.get, combo.set = _combo_get, _combo_set

    for fn_name in ("askinteger", "askfloat", "askstring"):
        fn = getattr(simpledialog, fn_name)

        def ask(title, prompt, __fn=fn, **kw):
            return __fn(tr(title), tr(prompt), **kw)

        setattr(simpledialog, fn_name, ask)
