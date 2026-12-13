"""젬 이름 영→한 보충 사전 (data/gems_ko.json).

EE2 · PobTools 한글 자료에 아직 없는 젬(1.0 신규 스킬 · 보조 등)의 한글 이름을 poe2db 한국어 젬 목록에서 뽑는다.
poe2db 링크는 영문 이름으로 되어 있어서(/kr/Viper_Strike) PoB2 Gems.lua 의 영문 이름과 짝지음.
앱에서는 names_ko.json 에 없는 이름만 이걸로 채움 (pob/config_ko._load_names).
"""
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
from pob import installer  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def slug(n: str) -> str:
    return n.replace(" ", "_").replace("'", "").replace(",", "")


def main() -> None:
    url = f"https://raw.githubusercontent.com/{installer.REPO}/{installer.DEV_SHA}/src/Data/Gems.lua"
    gems = requests.get(url, headers=UA, timeout=60).text
    en = set(re.findall(r'\n\t\tname = "([^"]+)"', gems)) | set(re.findall(r'baseTypeName = "([^"]+)"', gems))
    by_slug: dict[str, str] = {}
    for n in sorted(en):
        by_slug.setdefault(slug(n), n)
    out: dict[str, str] = {}
    for page in ("Skill_Gems", "Support_Gems"):
        s = requests.get(f"https://poe2db.tw/kr/{page}", headers=UA, timeout=60).text
        for sl, ko in re.findall(r'class="(?:gemitem|gem_\w+)"[^>]*href="/kr/([^"]+)">([^<]+)</a>', s):
            sl = urllib.parse.unquote(html.unescape(sl))
            ko = html.unescape(ko).strip()
            n = by_slug.get(sl) or by_slug.get(sl.replace("_Support", ""))
            if n and ko and ko != n:
                out.setdefault(n, ko)
    if len(out) < 500:
        raise SystemExit(f"너무 적음 ({len(out)}) — poe2db 페이지 모양이 바뀐 듯")
    dest = ROOT / "data" / "gems_ko.json"
    dest.write_text(json.dumps(dict(sorted(out.items())), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"gems_ko.json: {len(out)} names")


if __name__ == "__main__":
    main()
