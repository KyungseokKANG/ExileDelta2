"""PoB2(Path of Building Community — PoE2) 소스 설치/업데이트.

PoB 자체 업데이터처럼 manifest.xml 을 읽어 필요한 파일만 받는다.
계산에 필요 없는 이미지(트리 스프라이트 등)는 받지 않는다.
설치 위치: %LOCALAPPDATA%\\ExileDelta2\\pob\\<tag>\\{src,runtime,manifest.xml}
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

REPO = "PathOfBuildingCommunity/PathOfBuilding-PoE2"
from paths import LOCAL

BASE = LOCAL / "pob"
USER_DIR = BASE / "user"
UA = {"User-Agent": "ExileDelta2 (PoB headless installer)"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".webp", ".dds", ".tga", ".gif", ".ico", ".zst"}  # PoB2 트리 그림은 .dds.zst


def _current_file() -> Path:
    return BASE / "current.txt"


def installed() -> tuple[str, Path] | None:
    """(tag, src 경로) 또는 None."""
    try:
        tag = _current_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    root = BASE / tag
    if tag and (root / ".complete").exists() and (root / "src" / "Launch.lua").exists():
        return tag, root / "src"
    return None


# PoE2 1.0 신규 스킬(바이퍼 스트라이크 등)은 PoB2 정식판(0.25)에 아직 없고 개발판(dev)에만 있음.
# 정식판이 DEV_UNTIL 이상으로 나오기 전까지는 이 커밋의 개발판 스냅샷을 대신 씀 (점검 · 되돌리기는 정식판과 같음)
DEV_SHA = "868135ae474ee4014a32e3bd6a4a1d7a6e1ad4e9"
DEV_TAG = "dev-" + DEV_SHA[:7]
DEV_UNTIL = (0, 26, 0)


def _ver(tag: str) -> tuple:
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", tag or "")
    return tuple(int(x) for x in m.groups()) if m else ()


def release_tag() -> str:
    r = requests.get(f"https://api.github.com/repos/{REPO}/releases/latest", headers=UA, timeout=20)
    r.raise_for_status()
    return r.json()["tag_name"]


def latest_tag() -> str:
    tag = release_tag()
    v = _ver(tag)
    if v and v < DEV_UNTIL:
        return DEV_TAG
    return tag


def _sha_ok(data: bytes, sha1: str) -> bool:
    if hashlib.sha1(data).hexdigest() == sha1:
        return True
    norm = re.sub(rb"\r\n?|\n", b"\r\n", data)
    return hashlib.sha1(norm).hexdigest() == sha1


def _bad_file() -> Path:
    return BASE / "bad.json"


def _app_version() -> str:
    try:
        from version import VERSION

        return VERSION
    except Exception:  # noqa: BLE001
        return ""


def _bad_all() -> dict:
    import json

    try:
        d = json.loads(_bad_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def bad_tags() -> dict:
    """자체 점검에 실패한 버전 {tag: 이유} — 자동 업데이트에서 건너뜀.
    이 프로그램 버전에서 실패한 것만: 프로그램이 업데이트되면(호환 패치 등) 다시 점검해 봄."""
    cur = _app_version()
    out = {}
    for tag, v in _bad_all().items():
        if isinstance(v, dict) and v.get("app") == cur:
            out[tag] = v.get("reason", "")
    return out


def mark_bad(tag: str, reason: str) -> None:
    import json

    d = _bad_all()
    d[tag] = {"reason": reason[:300], "app": _app_version()}
    BASE.mkdir(parents=True, exist_ok=True)
    _bad_file().write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def is_complete(tag: str) -> bool:
    root = BASE / tag
    return (root / ".complete").exists() and (root / "src" / "Launch.lua").exists()


def activate(tag: str) -> None:
    """점검을 통과한 버전으로 전환. 바로 전 버전 하나는 되돌리기용으로 남긴다."""
    cur = installed()
    prev = cur[0] if cur and cur[0] != tag else None
    _current_file().write_text(tag, encoding="utf-8")
    if prev:
        (BASE / "previous.txt").write_text(prev, encoding="utf-8")
    keep = {tag, "user", prev}
    for d in BASE.iterdir():
        if d.is_dir() and d.name not in keep and (d / ".complete").exists():
            shutil.rmtree(d, ignore_errors=True)


def rollback() -> str | None:
    """바로 전 버전으로 되돌림. 되돌린 tag 또는 None."""
    try:
        prev = (BASE / "previous.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if prev and is_complete(prev):
        cur = installed()
        if cur:
            mark_bad(cur[0], "사용자가 이전 버전으로 되돌림")
        _current_file().write_text(prev, encoding="utf-8")
        return prev
    return None


def install(tag: str, progress=None, cancelled=None, activate_now: bool = True) -> Path:
    """tag 버전을 설치하고 src 경로를 반환. progress(done, total, text).
    activate_now=False 면 받기만 하고 현재 버전은 그대로 (자동 업데이트: 점검 후 activate)."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    root = BASE / tag
    root.mkdir(parents=True, exist_ok=True)
    if tag == DEV_TAG:
        return _install_dev(tag, root, progress, cancelled, activate_now)

    progress(0, 1, "manifest 받는 중…")
    man_url = f"https://raw.githubusercontent.com/{REPO}/{tag}/manifest.xml"
    r = requests.get(man_url, headers=UA, timeout=30)
    r.raise_for_status()
    man_bytes = r.content
    tree = ET.fromstring(man_bytes)

    sources = {}
    for s in tree.iter("Source"):
        if s.get("platform") not in (None, "win32"):
            continue
        sources[s.get("part")] = s.get("url").replace("{branch}", tag)

    jobs = []
    for f in tree.iter("File"):
        part, name, sha1 = f.get("part"), f.get("name"), f.get("sha1")
        if Path(name).suffix.lower() in SKIP_EXT or part not in sources:
            continue
        if part in ("program", "tree"):
            dest = root / "src" / name
        elif part == "runtime":
            if not name.startswith("lua/"):
                continue  # dll 등 네이티브 런타임은 필요 없음
            dest = root / "runtime" / name
        else:
            continue
        jobs.append((sources[part] + name, dest, sha1))

    total = len(jobs)
    done = 0
    session = requests.Session()
    session.headers.update(UA)

    def fetch(url: str, dest: Path, sha1: str) -> None:
        if dest.exists() and _sha_ok(dest.read_bytes(), sha1):
            return
        for attempt in range(3):
            if cancelled():
                raise RuntimeError("취소됨")
            try:
                resp = session.get(url, timeout=60)
                resp.raise_for_status()
                data = resp.content
                if not _sha_ok(data, sha1):
                    raise RuntimeError(f"sha1 불일치: {dest.name}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, dest)
                return
            except Exception:
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(fetch, *j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()
            done += 1
            if done % 5 == 0 or done == total:
                progress(done, total, f"PoB {tag} 파일 받는 중… {done}/{total}")

    (root / "manifest.xml").write_bytes(man_bytes)
    (root / ".complete").write_text(tag, encoding="utf-8")
    if activate_now:
        activate(tag)
    progress(total, total, f"PoB {tag} 설치 완료")
    return root / "src"


def _git_blob_ok(data: bytes, sha: str) -> bool:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == sha


def _install_dev(tag: str, root: Path, progress, cancelled, activate_now: bool) -> Path:
    """개발판 스냅샷 설치 — 정식판 manifest 대신 git 트리 목록으로 받고 blob 해시로 확인."""
    progress(0, 1, "파일 목록 받는 중…")
    r = requests.get(f"https://api.github.com/repos/{REPO}/git/trees/{DEV_SHA}?recursive=1", headers=UA, timeout=30)
    r.raise_for_status()
    tree = r.json()
    if tree.get("truncated"):
        raise RuntimeError("파일 목록이 잘렸어요")
    raw = f"https://raw.githubusercontent.com/{REPO}/{DEV_SHA}/"
    jobs = []
    for f in tree.get("tree", []):
        path = f.get("path", "")
        if f.get("type") != "blob" or Path(path).suffix.lower() in SKIP_EXT:
            continue
        if path.startswith("src/") and not path.startswith("src/Export/"):
            pass
        elif path.startswith("runtime/lua/") or path == "manifest.xml":
            pass
        else:
            continue
        jobs.append((raw + path, root / path, f["sha"]))

    total = len(jobs)
    done = 0
    session = requests.Session()
    session.headers.update(UA)

    def fetch(url: str, dest: Path, sha: str) -> None:
        if dest.exists() and _git_blob_ok(dest.read_bytes(), sha):
            return
        for attempt in range(3):
            if cancelled():
                raise RuntimeError("취소됨")
            try:
                resp = session.get(url, timeout=60)
                resp.raise_for_status()
                data = resp.content
                if not _git_blob_ok(data, sha):
                    raise RuntimeError(f"해시 불일치: {dest.name}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, dest)
                return
            except Exception:
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(fetch, *j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()
            done += 1
            if done % 5 == 0 or done == total:
                progress(done, total, f"PoB 개발판 파일 받는 중… {done}/{total}")

    (root / ".complete").write_text(tag, encoding="utf-8")
    if activate_now:
        activate(tag)
    progress(total, total, "PoB 개발판 설치 완료")
    return root / "src"
