"""Interfeys tili. Dasturdagi matnlar o'zbekcha yoziladi, ruscha va inglizchasi core/texts_tr.py va core/objects_tr.py da."""
import re

from .classes import NAMES
from .objects_tr import EN, RU
from .texts_tr import CORE, TEXTS

LANGS = (("uz", "O'zbekcha"), ("ru", "Русский"), ("en", "English"))
_COL = {"ru": 1, "en": 2}
_DICT = {k: {t[0]: t[c] for t in TEXTS + CORE} for k, c in _COL.items()}
_OBJ = {"ru": dict(zip(NAMES, RU)), "en": dict(zip(NAMES, EN))}
# hisoblash qismi va bazadagi voqealar tayyor o'zbekcha matn beradi: ular shablon bo'yicha tanib olinadi
_PAT = [(re.compile(re.sub(r"\\\{(\w+)\\\}", lambda m: f"(?P<{m[1]}>{'.+?' if m[1] in ('name', 'm') else '[0-9]+'})",
                           re.escape(t[0])), re.S), t[0]) for t in CORE if "{" in t[0]]
_lang = "uz"


def set_lang(k):
    global _lang
    _lang = k if k in _COL else "uz"


def lang():
    return _lang


def tr(s, /, **kw):
    """O'zbekcha matn -> tanlangan tildagisi. {nom} o'rniga kw qiymatlari qo'yiladi"""
    if _lang != "uz":
        s = _DICT[_lang].get(s, s)
    return s.format(**kw) if kw else s


def say(s):
    """Tayyor (qiymatlari qo'yilgan) o'zbekcha matnni tarjima qiladi"""
    if _lang == "uz" or not s:
        return s
    if s in _DICT[_lang]:
        return _DICT[_lang][s]
    for p, t in _PAT:
        m = p.fullmatch(s)
        if m:
            return tr(t, **m.groupdict())
    return s


def obj(name):
    """Obyekt nomi"""
    return name if _lang == "uz" else _OBJ[_lang].get(name) or tr(name)
