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


def _updated_ok() -> bool:
    try:
        meta = json.loads((updated_data_dir() / "meta.json").read_text(encoding="utf-8"))
        return meta.get("version") == DICT_VERSION
    except (OSError, ValueError):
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
        out: dict[str, list[dict]] = {}
        for slot, lst in (rd.get("runes") or {}).items():
            entries = []
            for i, r in enumerate(lst):
                entries.append({
                    "key": f"rune:{slot}:{i}", "gen": "", "en": r["en"].replace("\n", " / "),
                    "ko": r["ko"].replace("\n", " / "), "inf": "", "src": "rune", "crafted": False,
                    "metric": "first", "rune_name": r["rune"],
                    "tiers": [{"name": r["rune"], "text": r["en"], "lo": 0, "hi": 0, "t": 1, "lv": 0}]})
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
