"""Har bir tr() matnining ruscha va inglizchasi bo'lsin, {qiymatlar} mos kelsin"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import i18n  # noqa: E402
from core.classes import NAMES  # noqa: E402
from core.objects_tr import EN, RU  # noqa: E402
from core.texts_tr import CORE, TEXTS  # noqa: E402

KEYS = {t[0] for t in TEXTS + CORE}


def test_all_strings_are_translated():
    missing = []
    for p in [ROOT / "main.py", *ROOT.glob("ui/*.py"), ROOT / "core/export.py"]:
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and isinstance(n.args[0], ast.Constant):
                if n.args[0].value not in KEYS:
                    missing.append(f"{p.name}:{n.lineno} {n.args[0].value}")
    assert not missing, missing


def test_placeholders_match():
    for t in TEXTS + CORE:
        a, b, c = (sorted(re.findall(r"\{\w+\}", x)) for x in t)
        assert a == b == c, t


def test_objects_and_core_messages():
    assert len(NAMES) == len(RU) == len(EN) == 366
    i18n.set_lang("en")
    assert i18n.say("Ali Valiyev 5 daqiqadan beri ishlamayapti") == "Ali Valiyev has not been working for 5 min"
    assert i18n.say("Ali keldi, 12 daqiqa kechikdi") == "Ali arrived, 12 min late"
    assert i18n.obj("Stul") == "Chair"
    i18n.set_lang("uz")
