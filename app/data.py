"""모드 DB 로딩과 티어 계산."""
from __future__ import annotations

import json
import sys
from pathlib import Path


UPDATABLE = {"data/ko_en.json", "data/names_ko.json"}


def updated_data_dir() -> Path:
    """앱이 자동으로 새로 만든 번역 사전 위치 (%APPDATA%\\ExileDelta2\\data)."""
    from paths import ROAMING

    return ROAMING / "data"


DICT_VERSION = 2  # dict_builder 출력 형식이 바뀌면 올림 → 예전 형식의 자동 갱신본은 무시


def _bundled_dict_at() -> float:
    """앱에 들어 있는 번역 사전을 만든 시각 (pack_app 이 data/dict_stamp.json 에 적음, 개발 폴더면 파일 시각)."""
    base = Path(__file__).resolve().parent.parent
    try:
        return float(json.loads((base / "data" / "dict_stamp.json").read_text(encoding="utf-8"))["at"])
    except (OSError, ValueError, KeyError, TypeError):
        try:
            return (base / "data" / "ko_en.json").stat().st_mtime
        except OSError:
            return 0.0


def _updated_ok() -> bool:
    """자동 갱신본을 쓸지: 형식이 맞고, 앱에 들어 있는 사전보다 새로 만든 것일 때만
    (예전에 받아 둔 갱신본이 앱 업데이트로 들어온 새 사전을 가리지 않게)."""
    try:
        meta = json.loads((updated_data_dir() / "meta.json").read_text(encoding="utf-8"))
        return meta.get("version") == DICT_VERSION and float(meta.get("at") or 0) >= _bundled_dict_at()
    except (OSError, ValueError, TypeError):
        return False


def resource_path(rel: str) -> Path:
    if rel in UPDATABLE and _updated_ok():
        p = updated_data_dir() / Path(rel).name
        if p.exists():
            return p
    # 앱 코드 폴더(app/)의 한 단계 위 = data/ 가 있는 곳 (개발 폴더 · exe 안 기본 코드 · 받은 업데이트 모두 같은 모양)
    base = Path(__file__).resolve().parent.parent
    if not (base / rel).exists() and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)  # 예전 단일 exe 구조
    return base / rel


def fmt_num(v: float) -> str:
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def tier_range_text(t: dict, entry: dict | None = None) -> str:
    """티어 수치 범위. entry 가 평균 비교 옵션이면 '평균 ' 접두."""
    if abs(t["lo"] - t["hi"]) < 1e-9:
        s = fmt_num(t["lo"])
    else:
        s = f"{fmt_num(t['lo'])}~{fmt_num(t['hi'])}"
    return f"평균 {s}" if entry and entry.get("metric") == "avg2" else s


def tier_for_value(entry: dict, value: float) -> dict | None:
    """value 이상을 굴릴 수 있는 가장 낮은 티어(=최소 요구 티어). 없으면 None."""
    ok = [t for t in entry["tiers"] if t["hi"] >= value - 1e-9]
    if not ok:
        return None
    return max(ok, key=lambda t: t["t"])


_RUNE_GRADE = {"Lesser": 0, "Greater": 2, "Perfect": 3}


def _rune_sort_key(e: dict) -> tuple:
    """룬 목록 순서: 종류(룬 · 영혼 핵 · 우상 …) → 이름(등급 뺀 것) → 등급 → 효과."""
    name = e.get("rune_name", "")
    first, _, rest = name.partition(" ")
    grade = _RUNE_GRADE.get(first)
    family = rest if grade is not None else name
    return (e.get("rtype", ""), family, 1 if grade is None else grade, e.get("en", ""))


def rune_label(e: dict) -> str:
    """룬 표시 이름: '하위 폭풍 룬' (한글 이름이 없으면 영문)."""
    return e.get("rune_ko") or e.get("rune_name", "")


BONDED_TIP = ("'결속됨' 줄은 결속 효과를 켜주는 패시브가 있어야 적용돼요. "
              "없으면 PoB 계산에도 안 들어가요.")


class ModDB:
    def __init__(self, path: Path | None = None):
        path = path or resource_path("data/mods_ko.json")
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        self.built: str = d["built"]
        self.source: str = d["source"]
        self.influences: dict[str, str] = d["influences"]
        self.slots: list[dict] = d["slots"]
        self.mods: dict[str, list[dict]] = d["mods"]
        self.crafted: dict[str, list[dict]] = d.get("crafted", {})  # 제작 벤치 옵션
        # 에센스 · 베일 해제(준) · 화석 전용 옵션 (entry["src"] 로 구분)
        self.special: dict[str, list[dict]] = d.get("special", {})
        self.special_names: dict[str, str] = d.get("special_names", {})
        self.special_names.setdefault("rune", "룬")
        self.runes: dict[str, list[dict]] = self._load_runes()
        self._slot_by_id = {s["id"]: s for s in self.slots}
        self._by_key = {e["key"]: e for _slot, lst in self.all_lists() for e in lst}
        for _slot, lst in self.all_lists():
            for e in lst:
                inf = self.influences.get(e["inf"], "")
                src = self.special_names.get(e.get("src", ""), "")
                names = " ".join(t.get("name", "") for t in e["tiers"]) if src else ""  # 에센스 이름으로도 검색
                e["_hay"] = f"{e['ko']} {e['en']} {inf} {src} {names}".lower()

    def _load_runes(self) -> dict[str, list[dict]]:
        """data/runes_ko.json(PoB2 ModRunes 추출) → 슬롯별 룬 옵션 엔트리 (src='rune')."""
        try:
            rd = json.loads(resource_path("data/runes_ko.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        try:
            import ko2en

            name_ko = ko2en.name_ko
        except Exception:  # noqa: BLE001
            def name_ko(_n: str) -> str:
                return ""
        out: dict[str, list[dict]] = {}
        for slot, lst in (rd.get("runes") or {}).items():
            entries = []
            for i, r in enumerate(lst):
                ko_name = name_ko(r["rune"])
                entries.append({
                    "key": f"rune:{slot}:{i}", "gen": "", "en": r["en"].replace("\n", " / "),
                    "ko": r["ko"].replace("\n", " / "), "inf": "", "src": "rune", "crafted": False,
                    "metric": "first", "rune_name": r["rune"], "rune_ko": ko_name, "rtype": r.get("rtype", ""),
                    "tiers": [{"name": f"{ko_name} {r['rune']}".strip(), "text": r["en"], "lo": 0, "hi": 0,
                               "t": 1, "lv": 0}]})
            # 같은 룬끼리 등급 순(하위 → 일반 → 상위 → 완벽한)으로 모아서 보여줌 (key 는 파일 순서 그대로)
            entries.sort(key=_rune_sort_key)
            out[slot] = entries
        return out

    def rune_options(self, slot: str) -> list[dict]:
        return self.runes.get(slot, [])

    def all_lists(self):
        """(slot, 옵션 목록) 전부: 일반 · 제작 벤치 · 에센스 · 룬 등."""
        return (*self.mods.items(), *self.crafted.items(), *self.special.items(), *self.runes.items())

    @property
    def total(self) -> int:
        return len(self._by_key)

    def has_slot(self, slot: str) -> bool:
        return slot in self._slot_by_id

    def slot_name(self, slot: str) -> str:
        s = self._slot_by_id.get(slot)
        return s["ko"] if s else slot

    def influence_name(self, inf: str) -> str:
        return self.influences.get(inf, inf)

    def options(self, slot: str) -> list[dict]:
        return self.mods.get(slot, [])

    def craft_options(self, slot: str) -> list[dict]:
        return self.crafted.get(slot, [])

    def special_options(self, slot: str) -> list[dict]:
        return self.special.get(slot, [])

    def get(self, key: str) -> dict | None:
        return self._by_key.get(key)

    def remap(self, key: str, new_slot: str) -> str | None:
        """같은 옵션을 다른 장비 종류의 키로 변환. 없으면 None."""
        rest = key.split("|", 1)[1] if "|" in key else ""
        nk = f"{new_slot}|{rest}"
        return nk if nk in self._by_key else None
