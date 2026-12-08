"""Every translation has the keys and the placeholders of the English one."""

import json
from pathlib import Path
import re

import pytest

TRANSLATIONS = Path(__file__).parents[1] / "custom_components" / "elausys_ajax" / "translations"


def _flatten(node: dict, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in node.items():
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{prefix}{key}."))
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def _load(lang: str) -> dict[str, str]:
    return _flatten(json.loads((TRANSLATIONS / f"{lang}.json").read_text(encoding="utf-8")))


@pytest.mark.parametrize("lang", ["de", "nl", "fr"])
def test_translation_matches_english(lang: str) -> None:
    english, translated = _load("en"), _load(lang)
    assert translated.keys() == english.keys()
    for key, text in english.items():
        assert set(re.findall(r"{\w+}", translated[key])) == set(re.findall(r"{\w+}", text)), key
