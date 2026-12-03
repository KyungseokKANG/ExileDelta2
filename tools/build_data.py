"""RePoE(repoe-fork PoE2) 데이터를 받아 앱에서 쓰는 data/mods_ko.json 을 생성한다.

PoE2 RePoE 에는 한글 데이터가 없어서, 한글 문장은 data/ko_en.json(Exiled Exchange 2 짝)으로 영문을 옮겨 만든다.
→ 먼저 tools/build_names.py 로 ko_en.json 을 만든 뒤 실행할 것.

사용법:
    python tools/build_data.py            # 캐시 있으면 재사용
    python tools/build_data.py --refresh  # 새로 다운로드
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
CACHE = ROOT / "tools" / ".cache"
OUT = ROOT / "data" / "mods_ko.json"
BASE_URL = "https://repoe-fork.github.io/poe2"

FILES = {
    "mods_en": "mods.min.json",
    "bases_en": "base_items.min.json",
}

# 일반 접두/접미 말고 따로 붙는 옵션 (search 다이얼로그의 카테고리)
SPECIAL = {
    "essence": "에센스",
    "desecrated": "훼손(심연)",
}

# (item_class, 한글명, 분류)
SLOTS = [
    ("Helmet", "투구", "방어구"),
    ("Body Armour", "갑옷", "방어구"),
    ("Gloves", "장갑", "방어구"),
    ("Boots", "장화", "방어구"),
    ("Shield", "방패", "방어구"),
    ("Buckler", "버클러", "방어구"),
    ("Focus", "집중구", "방어구"),
    ("Amulet", "목걸이", "장신구"),
    ("Ring", "반지", "장신구"),
    ("Belt", "허리띠", "장신구"),
    ("Quiver", "화살통", "장신구"),
    ("One Hand Mace", "한손 철퇴", "한손 무기"),
    ("One Hand Sword", "한손 검", "한손 무기"),
    ("One Hand Axe", "한손 도끼", "한손 무기"),
    ("Sceptre", "셉터", "한손 무기"),
    ("Wand", "마법봉", "한손 무기"),
    ("Spear", "창", "한손 무기"),
    ("Flail", "도리깨", "한손 무기"),
    ("Dagger", "단검", "한손 무기"),
    ("Claw", "클로", "한손 무기"),
    ("Two Hand Mace", "양손 철퇴", "양손 무기"),
    ("Two Hand Sword", "양손 검", "양손 무기"),
    ("Two Hand Axe", "양손 도끼", "양손 무기"),
    ("Warstaff", "육척봉", "양손 무기"),
    ("Bow", "활", "양손 무기"),
    ("Crossbow", "쇠뇌", "양손 무기"),
    ("Staff", "지팡이", "양손 무기"),
    ("Talisman", "부적", "양손 무기"),
]

INFLUENCES: dict[str, str] = {}  # PoE2 에는 영향력 없음


def fetch(name: str, refresh: bool) -> object:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / ("poe2_" + FILES[name].replace("/", "_"))
    if refresh or not path.exists():
        url = f"{BASE_URL}/{FILES[name]}"
        print(f"download {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "exile-delta2-data-builder"})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    return json.loads(path.read_text(encoding="utf-8"))


TOKEN_RE = re.compile(r"\(\s*(-?\d+(?:\.\d+)?)\s*[-~]\s*(-?\d+(?:\.\d+)?)\s*\)|(?<![\w.])(-?\d+(?:\.\d+)?)")
PAIR_RE = re.compile(r"(?:\([^)]*\)|\d+(?:\.\d+)?) to (?:\([^)]*\)|\d+(?:\.\d+)?)")


def template(texts: list[str]) -> str:
    """여러 티어 문장에서 티어마다 달라지는 수치만 # 으로 바꾼다 (고정 숫자는 유지)."""
    base = texts[0]
    toks = [list(TOKEN_RE.finditer(t)) for t in texts]
    n = len(toks[0])
    parts, last = [], 0
    for i, mt in enumerate(toks[0]):
        fixed = mt.group(3) is not None and all(
            len(tk) == n and tk[i].group(3) == mt.group(3) for tk in toks
        )
        if len(texts) == 1:
            fixed = False
        parts.append(base[last:mt.start()])
        parts.append(mt.group(0) if fixed else "#")
        last = mt.end()
    parts.append(base[last:])
    t = "".join(parts)
    return " / ".join(s.strip() for s in t.splitlines() if s.strip())


def spawn_weight(mod: dict, tags: set[str]) -> int:
    for sw in mod["spawn_weights"]:
        if sw["tag"] in tags:
            return sw["weight"]
    return 0


def display_ranges(text: str) -> list[tuple[float, float]]:
    out = []
    for a, b, n in TOKEN_RE.findall(text):
        if n:
            out.append((float(n), float(n)))
        else:
            out.append((float(a), float(b)))
    return out


def metric_kind(en_text: str) -> str:
    return "avg2" if PAIR_RE.search(en_text.splitlines()[0]) else "first"


def metric(kind: str, values: list[float]) -> float:
    if not values:
        return 0.0
    if kind == "avg2" and len(values) >= 2:
        return (values[0] + values[1]) / 2
    return values[0]


def ko_text(en: str) -> str:
    """영문 옵션 문장(범위 포함, 여러 줄) → 한글. 못 옮기면 영문."""
    import ko2en

    return ko2en.mod_ko(en.replace("\n", " / "))


def ko_label(en_tpl: str) -> str:
    import ko2en

    return ko2en.label_ko(en_tpl)


def ladder(cls: str, src: str, mids: list[str], mods: dict, names: dict[str, str] | None = None) -> dict:
    mids.sort(key=lambda x: (mods[x]["required_level"], x), reverse=True)
    top = mods[mids[0]]
    kind = metric_kind(top["text"])
    tiers = []
    for i, mid in enumerate(mids, start=1):
        m = mods[mid]
        ranges = display_ranges(m["text"].splitlines()[0])
        lo = metric(kind, [r[0] for r in ranges])
        hi = metric(kind, [r[1] for r in ranges])
        tiers.append({
            "t": i,
            "lv": m["required_level"],
            "name": (names or {}).get(mid) or m.get("name") or SPECIAL.get(src, ""),
            "text": ko_text(m["text"]),
            "lo": min(lo, hi),
            "hi": max(lo, hi),
        })
    en_tpl = template([mods[x]["text"] for x in mids])
    return {
        "gen": top["generation_type"],
        "ko": ko_label(en_tpl),
        "en": en_tpl,
        "metric": kind,
        "decimals": 1 if any(t["lo"] != int(t["lo"]) or t["hi"] != int(t["hi"]) for t in tiers) else 0,
        "tiers": tiers,
    }


def main() -> None:
    refresh = "--refresh" in sys.argv
    from dict_builder import clean_markup

    mods_en = fetch("mods_en", refresh)
    for m in mods_en.values():
        if m.get("text"):
            m["text"] = clean_markup(m["text"])
    bases = fetch("bases_en", refresh)

    def usable(m: dict) -> bool:
        return m["generation_type"] in ("prefix", "suffix") and bool(m["stats"]) and bool(m.get("text"))

    normal = {mid: m for mid, m in mods_en.items()
              if m["domain"] == "item" and usable(m) and not m.get("is_essence_only")}
    essence = {mid: m for mid, m in mods_en.items() if m["domain"] == "item" and usable(m) and m.get("is_essence_only")}
    desecrated = {mid: m for mid, m in mods_en.items() if m["domain"] == "desecrated" and usable(m)}
    print(f"mods: normal {len(normal)}, essence {len(essence)}, desecrated {len(desecrated)}")

    out_slots, out_mods, out_special = [], {}, {}
    for cls, ko_name, category in SLOTS:
        base_tags = [set(b["tags"]) for b in bases.values()
                     if b["item_class"] == cls and b.get("release_state") == "released" and b.get("domain") == "item"]
        if not base_tags:
            print(f"skip {cls}: no bases")
            continue

        def group(pool: dict) -> dict[str, list[str]]:
            lad: dict[str, list[str]] = {}
            for mid, m in pool.items():
                if any(spawn_weight(m, t) > 0 for t in base_tags):
                    key = f"{m['type']}|{','.join(s['id'] for s in m['stats'])}|{m['generation_type']}"
                    lad.setdefault(key, []).append(mid)
            return lad

        entries = []
        for key, mids in group(normal).items():
            e = ladder(cls, "", mids, normal)
            e.update(key=f"{cls}||{key}", inf="")
            entries.append(e)
        entries.sort(key=lambda e: (e["gen"], e["ko"]))
        special = []
        for src, pool in (("essence", essence), ("desecrated", desecrated)):
            for key, mids in group(pool).items():
                e = ladder(cls, src, mids, pool)
                e.update(key=f"{cls}|{src}|{key}", inf="", src=src)
                special.append(e)
        special.sort(key=lambda e: (e["gen"], e["ko"]))
        out_mods[cls] = entries
        out_special[cls] = special
        out_slots.append({"id": cls, "ko": ko_name, "en": cls, "category": category})
        n = {s: sum(e["src"] == s for e in special) for s in SPECIAL}
        print(f"{cls:20s} {len(entries):4d} options  {n}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "built": date.today().isoformat(),
        "source": BASE_URL,
        "game": "poe2",
        "influences": INFLUENCES,
        "slots": out_slots,
        "mods": out_mods,
        "crafted": {c: [] for c in out_mods},
        "special_names": SPECIAL,
        "special": out_special,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB)")


if __name__ == "__main__":
    main()
