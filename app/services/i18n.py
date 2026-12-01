from __future__ import annotations

import json
from functools import lru_cache

from app.config import I18N_DIR


@lru_cache(maxsize=4)
def load_catalog(lang: str) -> dict[str, str]:
    code = "en" if lang == "en" else "hu"
    path = I18N_DIR / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def translate(key: str, lang: str = "hu") -> str:
    catalog = load_catalog(lang)
    if key in catalog:
        return catalog[key]
    return load_catalog("hu").get(key, key)


def localized(row: dict, base_field: str, lang: str = "hu") -> str:
    if lang == "en":
        val = (row.get(f"{base_field}_en") or "").strip()
        if val:
            return val
    return (row.get(f"{base_field}_hu") or "").strip()
