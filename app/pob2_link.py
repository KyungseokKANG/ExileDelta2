"""PoB2 연동: PoB2 가 캐릭터를 가져올 때 남기는 응답 파일(poe_api_response.json)에서 패시브 트리 · 스킬 · 주얼을 읽는다.

PoB2(PoEAPI.lua)는 공식 API(OAuth) 응답을 받을 때마다 작업 폴더(설치 폴더)의 poe_api_response.json 에 그대로 쓴다.
캐릭터를 가져오면 {"character": {passives, skills, jewels, equipment, …}} 전체가 남는다.
→ 사용자가 PoB2 에서 자기 캐릭터를 가져오면, 이 앱은 그 파일만 읽는다 (PoB2 의 로그인 정보 · 토큰은 건드리지 않음).
파일은 마지막 응답 하나만 남으므로 캐릭터별로 LOCAL/pob2_chars/<이름>.json 에 복사해 둔다.

장비 · 레벨은 공식 사이트 로그인(poe2_account)으로 1분마다 최신을 받아 이 데이터에 덮어 쓴다 (importers.fetch_character).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from paths import LOCAL

CACHE = LOCAL / "pob2_chars"
FILENAME = "poe_api_response.json"
_seen: dict[str, float] = {}


def candidates() -> list[Path]:
    """PoB2 응답 파일이 있을 만한 곳 (설치 폴더 = 작업 폴더). 설정 'pob2_dir' 이 있으면 그걸 먼저."""
    out = []
    try:
        from storage import load_settings

        d = load_settings().get("pob2_dir")
        if d:
            out.append(Path(d) / FILENAME)
    except Exception:  # noqa: BLE001
        pass
    for env in ("APPDATA", "LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env)
        if base:
            for name in ("Path of Building Community (PoE2)", "Path of Building (PoE2)", "PathOfBuilding-PoE2"):
                out.append(Path(base) / name / FILENAME)
    docs = Path.home() / "Documents" / "Path of Building (PoE2)" / FILENAME
    out.append(docs)
    seen, uniq = set(), []
    for p in out:
        if str(p).lower() not in seen:
            seen.add(str(p).lower())
            uniq.append(p)
    return uniq


def _safe(name: str) -> str:
    return re.sub(r"[^\w\-]", "_", name)[:80] or "char"


def poll() -> list[str]:
    """응답 파일이 바뀌었으면 캐릭터 데이터를 복사해 둠. 새로 저장한 캐릭터 이름 목록."""
    saved = []
    for p in candidates():
        try:
            st = p.stat()
        except OSError:
            continue
        if _seen.get(str(p)) == st.st_mtime:
            continue
        _seen[str(p)] = st.st_mtime
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        ch = d.get("character") if isinstance(d, dict) else None
        if not isinstance(ch, dict) or not ch.get("name") or not isinstance(ch.get("passives"), dict):
            continue  # 캐릭터 목록 응답 등은 건너뜀
        CACHE.mkdir(parents=True, exist_ok=True)
        out = CACHE / f"{_safe(ch['name'])}.json"
        try:
            old = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = None
        if old and old.get("_mtime", 0) >= st.st_mtime:
            continue
        ch = dict(ch)
        ch["_mtime"] = st.st_mtime
        ch["_source"] = str(p)
        out.write_text(json.dumps(ch, ensure_ascii=False), encoding="utf-8")
        saved.append(ch["name"])
    return saved


def get(name: str) -> dict | None:
    """이 캐릭터의 PoB2 데이터 (패시브 · 스킬 · 주얼 · 장비). 없으면 None."""
    poll()
    try:
        return json.loads((CACHE / f"{_safe(name)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def found_file() -> Path | None:
    for p in candidates():
        if p.exists():
            return p
    return None
