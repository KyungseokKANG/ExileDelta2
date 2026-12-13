"""(앱 내장 — tools/build_names.py 와 앱의 번역 데이터 자동 갱신이 함께 씀)
PoE2 영문 ↔ 한글 번역 사전을 만든다.

출처
- Exiled Exchange 2 (MIT, github.com/Kvan7/Exiled-Exchange-2) `renderer/public/data/{en,ko}`:
  stats.ndjson(옵션 문장, ref 로 영·한 짝) · items.ndjson(베이스·고유·젬 이름) · client_strings.js(머리글)
- RePoE fork PoE2 (repoe-fork.github.io/poe2): 옵션(mods) · 베이스 아이템 (영문만 — PoE2 는 한글 RePoE 가 없음)

출력
- names_ko.json  {"names": {"Lightning Arrow": "번개 화살", ...}}   (젬 이름 등 영→한, 계산 설정 소제목 번역)
- ko_en.json     한글 아이템 텍스트 → 영문 변환 사전 (ko2en.py)
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "tools" / ".cache"
OUT_DIR = ROOT / "data"  # 앱에서 자동 갱신할 때는 바꿔서 씀
REPOE = "https://repoe-fork.github.io/poe2/"
EE = "https://raw.githubusercontent.com/Kvan7/Exiled-Exchange-2/master/renderer/public/data/"

CHANGED: list[str] = []  # 이번 실행에서 실제로 새로 받은 파일

# PoE2 한글 클라이언트의 아이템 종류(첫 줄 '아이템 종류: …') → 영문. 공개 데이터에 한글 종류 이름이 없어 직접 적음.
# PoB 는 베이스 이름으로 종류를 판단하므로, 여기에 없는 종류여도 계산에는 지장 없음.
CLASSES_KO = {
    "활": "Bows", "쇠뇌": "Crossbows", "육척봉": "Quarterstaves", "창": "Spears", "도리깨": "Flails",
    "한손 철퇴": "One Hand Maces", "양손 철퇴": "Two Hand Maces", "셉터": "Sceptres", "마법봉": "Wands",
    "지팡이": "Staves", "집중구": "Foci", "방패": "Shields", "버클러": "Bucklers", "화살통": "Quivers",
    "한손 검": "One Hand Swords", "양손 검": "Two Hand Swords", "한손 도끼": "One Hand Axes",
    "양손 도끼": "Two Hand Axes", "단검": "Daggers", "클로": "Claws", "부적": "Talismans",
    "투구": "Helmets", "갑옷": "Body Armours", "장갑": "Gloves", "장화": "Boots",
    "목걸이": "Amulets", "반지": "Rings", "허리띠": "Belts",
    "생명력 플라스크": "Life Flasks", "마나 플라스크": "Mana Flasks", "호부": "Charms",
    "주얼": "Jewels", "경로석": "Waystones", "서판": "Tablet", "보조 젬": "Support Gems",
    "스킬 젬": "Skill Gems", "미가공 젬": "Uncut Gems",
}
# client_strings.js 키 → PoB 가 읽는 영문 속성 이름 (EE2 영문 값과 같지 않은 것만)
CLIENT_KEYS = {
    "ITEM_LEVEL": "Item Level", "QUALITY": "Quality", "SOCKETS": "Sockets", "ARMOUR": "Armour",
    "EVASION": "Evasion Rating", "ENERGY_SHIELD": "Energy Shield", "BLOCK_CHANCE": "Block chance",
    "PHYSICAL_DAMAGE": "Physical Damage", "ELEMENTAL_DAMAGE": "Elemental Damage",
    "LIGHTNING_DAMAGE": "Lightning Damage", "COLD_DAMAGE": "Cold Damage", "FIRE_DAMAGE": "Fire Damage",
    "CHAOS_DAMAGE": "Chaos Damage", "CRIT_CHANCE": "Critical Hit Chance", "ATTACK_SPEED": "Attacks per Second",
    "RUNIC_WARD": "Runic Ward", "SPIRIT": "Spirit", "GEM_LEVEL": "Level", "RELOAD_SPEED": "Reload Time",
}


def download(url: str, path: Path, refresh: bool) -> None:
    """refresh 면 ETag 로 바뀐 경우만 다시 받는다 (304 면 캐시 유지)."""
    import urllib.error

    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not refresh:
        return
    tag_file = path.with_name(path.name + ".etag")
    headers = {"User-Agent": "ExileDelta2-data/1.0"}
    if path.exists() and tag_file.exists():
        headers["If-None-Match"] = tag_file.read_text(encoding="utf-8").strip()
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = r.read()
            etag = r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return
        raise
    print("download", url)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    if etag:
        tag_file.write_text(etag, encoding="utf-8")
    CHANGED.append(path.name)


_MARKUP_RE = re.compile(r"\[([^\[\]|]+)\|([^\[\]]+)\]|\[([^\[\]|]+)\]")


def clean_markup(s: str) -> str:
    """RePoE poe2 문장의 키워드 표시 '[Armour|Armour]' · '[Spirit]' → 보이는 글자만."""
    return _MARKUP_RE.sub(lambda m: m.group(2) or m.group(3), s)


def fetch(name: str, refresh: bool):
    """RePoE poe2 JSON (옵션 문장의 키워드 표시는 지움)."""
    path = CACHE / ("poe2_" + name.replace("/", "_"))
    download(REPOE + name, path, refresh)
    d = json.loads(path.read_text(encoding="utf-8"))
    if name.startswith("mods") and isinstance(d, dict):
        for m in d.values():
            if isinstance(m, dict) and m.get("text"):
                m["text"] = clean_markup(m["text"])
    return d


def ee_ndjson(path: str, refresh: bool) -> list[dict]:
    """Exiled Exchange 2 (MIT) 데이터. 묶음 줄({"stats": [...]}) 은 펼친다."""
    cp = CACHE / ("ee2_" + path.replace("/", "_"))
    download(EE + path, cp, refresh)
    out = []
    for line in cp.read_text(encoding="utf-8").splitlines():
        if line.strip():
            x = json.loads(line)
            out.extend(x["stats"] if "stats" in x else [x])
    return out


_CS_RE = re.compile(r"^\s*([A-Z0-9_]+):\s*(['\"])(.*)\2,?\s*$")


def ee_client_strings(lang: str, refresh: bool) -> dict[str, str]:
    cp = CACHE / f"ee2_{lang}_client_strings.js"
    download(EE + f"{lang}/client_strings.js", cp, refresh)
    out = {}
    for ln in cp.read_text(encoding="utf-8").splitlines():
        m = _CS_RE.match(ln)
        if m:
            out[m.group(1)] = m.group(3).replace("\\'", "'")
    return out


# PobTools-zh: PoE2 게임 데이터에서 추출한 ko-KR 사전 (영문 → 한글). 번역 권리는 GGG. (MIT 엔진, 게임 자료 GGG)
# stats.json(옵션·패시브 효과 전부) · passives.json(노드 이름) · items/uniques(이름). THIRD_PARTY_NOTICES 참고.
POBTOOLS = "https://raw.githubusercontent.com/Hsiung-Shao/PobTools-zh/main/pob-zh-engine/dist/Data/poe2/ko-KR/"


_PT_PH = re.compile(r"\{(\d+):[^}]*\}")  # 게임 형식 지정자 '{0:+d}' '{0:.1f}' → '{0}' (수치는 아이템 줄의 부호 그대로)


def _norm_ph(s: str) -> str:
    return _PT_PH.sub(r"{\1}", s)


def pobtools(name: str, refresh: bool) -> dict:
    cp = CACHE / ("pt_" + name)
    download(POBTOOLS + name, cp, refresh)
    try:
        d = json.loads(cp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d.get("entries", d) if isinstance(d, dict) else {}


def main(refresh: bool | None = None) -> None:
    if refresh is None:
        refresh = "--refresh" in sys.argv
    names: dict[str, str] = {}
    for x in ee_ndjson("ko/items.ndjson", refresh):
        if x.get("namespace") == "GEM" and x.get("name") and x.get("refName") and x["name"] != x["refName"]:
            names.setdefault(x["refName"], x["name"])
    # EE2 에 아직 없는 젬 이름(1.0 신규 스킬 · 아이템 부여 스킬 등)은 PobTools 젬 자료로 보충 — 짧은 제목만
    for en, ko in pobtools("gems.json", refresh).items():
        en, ko = clean_markup(str(en)).strip(), clean_markup(str(ko)).strip()
        if (en and ko and en != ko and len(en) <= 40 and "{" not in en and "\n" not in en
                and not en.endswith(".") and en[:1].isupper()):
            names.setdefault(en, ko)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "names_ko.json").write_text(json.dumps({"names": names}, ensure_ascii=False, separators=(",", ":")),
                                           encoding="utf-8")
    print(f"names_ko.json: {len(names)} names")
    build_ko_en(refresh)
    build_rare_names(refresh)


# 게임에서 뽑은 한↔영 이름 사전 (레어·마법·주얼의 생성 이름까지). 공식 API 는 영문만 주므로 이걸로 한글화.
RARE_NAMES_URL = ("https://raw.githubusercontent.com/chomg88/colding-poe-ko2en/main/"
                  "web/public/data/dict-names-3ce7c78318.json.gz")


def build_rare_names(refresh: bool) -> None:
    """chomg88/colding-poe-ko2en 의 이름 사전(한→영 13만여개)을 영→한 으로 뒤집어 data/rare_names.json 생성."""
    import gzip

    cp = CACHE / "chomg88_names.json.gz"
    try:
        download(RARE_NAMES_URL, cp, refresh)
        d = json.loads(gzip.decompress(cp.read_bytes()).decode("utf-8"))
    except Exception as e:  # noqa: BLE001 - 네트워크 실패 시 기존 파일 유지
        print(f"rare_names.json: skip ({e})")
        return
    rev: dict[str, str] = {}
    for ko, en in d.items():
        if isinstance(en, str) and en.strip():
            rev.setdefault(en.strip().lower(), ko.strip())
    (OUT_DIR / "rare_names.json").write_text(
        json.dumps(rev, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"rare_names.json: {len(rev)} names")


PH_RE = re.compile(r"\{(\d+)\}")


def build_ko_en(refresh: bool) -> None:
    """한글 클라이언트 아이템 텍스트 → 영문 변환용 사전 (PoB 는 영문만 해석).

    stats: [한글 템플릿, 영문 템플릿]  ('{i}' 가 수치 자리)
    bases / uniques: 한글 이름 → 영문,  classes: 한글 아이템 종류 → 영문,  client: 한글 머리글 → 영문
    """
    cands: dict[str, list[str]] = {}
    n_ee = ee_stat_pairs(refresh, cands)
    mods_all = fetch("mods.min.json", refresh)
    # 같은 한글 문장이 여러 영문 stat 에 대응하면, 실제 아이템 옵션 문장에 나오는 영문을 우선
    mod_skel = set()
    for m in mods_all.values():
        if m.get("domain") in ("item", "desecrated", "misc", "flask") and m.get("text"):
            for ln in m["text"].split("\n"):
                mod_skel.add(_skel(ln))
    pairs: dict[str, str] = {}
    for k, lst in cands.items():
        pairs[k] = next((e for e in lst if _skel(e) in mod_skel), lst[0])
    b_en = fetch("base_items.min.json", refresh)
    bases: dict[str, str] = {}
    uniques: dict[str, str] = {}
    # PobTools-zh (게임 추출, 권위) 이름을 먼저 → 표시 번역에서 우선, EE2 가 빈 곳 보충
    for en, ko in pobtools("items.json", refresh).items():
        en, ko = clean_markup(str(en)), clean_markup(str(ko))
        if en and ko and en != ko:
            bases.setdefault(ko, en)
    for en, ko in pobtools("uniques.json", refresh).items():
        en, ko = clean_markup(str(en)), clean_markup(str(ko))
        if en and ko and en != ko:
            uniques.setdefault(ko, en)
    for x in ee_ndjson("ko/items.ndjson", refresh):
        if x.get("name") and x.get("refName") and x["name"] != x["refName"]:
            if x.get("namespace") == "ITEM":
                bases.setdefault(x["name"], x["refName"])
            elif x.get("namespace") == "UNIQUE":
                uniques.setdefault(x["name"], x["refName"])
    # 머리글 (아이템 레벨, 퀄리티, 방어도 …): 한글 값 → 영문 속성 이름
    cs_ko, cs_en = ee_client_strings("ko", refresh), ee_client_strings("en", refresh)
    client: dict[str, str] = {}
    for key, ko in cs_ko.items():
        en = CLIENT_KEYS.get(key) or cs_en.get(key)
        ko_s, en_s = ko.strip().rstrip(":").strip(), (en or "").strip().rstrip(":").strip()
        if ko_s and en_s and ko_s != en_s:
            client.setdefault(ko_s, en_s)
    stats = sorted(pairs.items(), key=lambda kv: _skel(kv[1]) not in mod_skel)
    # implicit 종류: PoE2 는 바알 타락 implicit 만 (총주교/포식자 없음)
    implicit_kinds: dict[str, list[str]] = {}
    for m in mods_all.values():
        if m.get("generation_type") == "corrupted" and m.get("domain") == "item" and m.get("text"):
            for ln in m["text"].split("\n"):
                lst = implicit_kinds.setdefault(_skel(ln), [])
                if "corrupted" not in lst:
                    lst.append("corrupted")
    base_implicits: dict[str, list[str]] = {}
    for b in b_en.values():
        if b.get("name") and b.get("implicits") and b.get("domain") == "item":
            sk = []
            for mid in b["implicits"]:
                for ln in (mods_all.get(mid, {}).get("text") or "").split("\n"):
                    if ln.strip():
                        sk.append(_skel(ln))
            if sk:
                base_implicits.setdefault(b["name"], sk)
    mod_tags: dict[str, list[str]] = {}
    for m in mods_all.values():
        if m.get("domain") in ("item", "desecrated", "misc") and m.get("text") and m.get("implicit_tags"):
            t = m["text"]
            for sk in {_skel(t)} | {_skel(ln) for ln in t.split("\n") if ln.strip()}:
                lst = mod_tags.setdefault(sk, [])
                for tg in m["implicit_tags"]:
                    if tg not in lst:
                        lst.append(tg)
    class_tags: dict[str, list[str]] = {}
    for b in b_en.values():
        if b.get("domain") == "item" and b.get("release_state") == "released" and b.get("item_class"):
            s = set(class_tags.get(b["item_class"], []))
            s.update(b.get("tags") or [])
            class_tags[b["item_class"]] = sorted(s)
    # 영문 옵션·패시브 효과 → 한글 표시: PobTools-zh(게임 추출, 권위) 먼저 + EE2 짝 보충.
    #   passive 는 [영문 템플릿, 한글 템플릿] 목록 ('{0}' 수치 자리). passive_ko 가 골격으로 찾아 수치를 채움.
    passive: list[list[str]] = []
    seen_sk: set[str] = set()
    n_pt = 0
    for src in ("stats.json", "gems.json"):
        for en, ko in pobtools(src, refresh).items():
            en, ko = _norm_ph(clean_markup(str(en))), _norm_ph(clean_markup(str(ko)))
            if not en or not ko or en == ko:
                continue
            sk = _skel(en)
            if sk in seen_sk:
                continue
            seen_sk.add(sk)
            passive.append([en, ko])
            n_pt += 1
    for ko, en in stats:  # EE2 보충 (PobTools 에 없는 골격만)
        if _skel(en) not in seen_sk:
            seen_sk.add(_skel(en))
            passive.append([en, ko])
    # 패시브 노드 이름 (영문 → 한글): tree_view 노드 제목 표시용
    node_names: dict[str, str] = {}
    for en, ko in pobtools("passives.json", refresh).items():
        en, ko = clean_markup(str(en)), clean_markup(str(ko))
        if en and ko and en != ko:
            node_names.setdefault(en, ko)
    out = OUT_DIR / "ko_en.json"
    out.write_text(json.dumps({"game": "poe2", "stats": stats, "bases": bases, "uniques": uniques,
                               "classes": CLASSES_KO, "client": client,
                               "implicit_kinds": implicit_kinds, "base_implicits": base_implicits,
                               "class_tags": class_tags, "mod_tags": mod_tags,
                               "node_names": node_names, "passive": passive},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"ko_en.json: {len(pairs)} EE2 stat lines, passive {len(passive)} (PobTools {n_pt}), "
          f"{len(bases)} bases, {len(uniques)} uniques, {len(node_names)} node names ({out.stat().st_size / 1024:.0f} KB)")


def _hash_tpl(s: str) -> str:
    """매처의 '#' 를 순서대로 {0},{1}.. 로."""
    n = iter(range(100))
    return re.sub("#", lambda _: "{%d}" % next(n), s)


_RANGE = re.compile(r"\(\s*-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?\s*\)")
_NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")


def _skel(s: str) -> str:
    """비교용 골격: 범위·숫자·자리표시를 모두 '#' 로, 부호 제거."""
    s = PH_RE.sub("#", s)
    s = _RANGE.sub("#", s)
    s = _NUM.sub("#", s)
    return re.sub(r"[+-]#", "#", s).strip().lower()


def ee_stat_pairs(refresh: bool, pairs: dict[str, list[str]]) -> int:
    ko = ee_ndjson("ko/stats.ndjson", refresh)
    en_by_ref: dict[str, dict] = {}
    for x in ee_ndjson("en/stats.ndjson", refresh):
        en_by_ref.setdefault(x["ref"], x)
    n = 0
    for x in ko:
        e = en_by_ref.get(x["ref"])
        if not e:
            continue
        em = e["matchers"]
        for i, m in enumerate(x["matchers"]):
            # 같은 위치·같은 성격(negate/value/advanced)의 영문 매처와 짝
            cand = [y for y in em if bool(y.get("negate")) == bool(m.get("negate"))
                    and y.get("value") == m.get("value") and bool(y.get("advanced")) == bool(m.get("advanced"))]
            target = em[i] if i < len(em) and em[i] in cand else (cand[0] if cand else None)
            if not target:
                continue
            kl, el = m["string"].split("\n"), target["string"].split("\n")
            if len(kl) > 1 and m["string"].count("#") == target["string"].count("#"):
                kj = _hash_tpl("\n".join(x.strip() for x in kl))
                ej = _hash_tpl("\n".join(x.strip() for x in el))
                lst = pairs.setdefault(kj, [])
                if ej not in lst:
                    lst.append(ej)
                    n += 1
            if len(kl) != len(el) or kl[0].count("#") != el[0].count("#"):
                continue
            for k1, e1 in zip(kl, el):
                k1, e1 = k1.strip(), e1.strip()
                if k1 and e1 and k1 != e1 and k1.count("#") == e1.count("#"):
                    lst = pairs.setdefault(_hash_tpl(k1), [])
                    if _hash_tpl(e1) not in lst:
                        lst.append(_hash_tpl(e1))
                        n += 1
    return n


if __name__ == "__main__":
    main()
