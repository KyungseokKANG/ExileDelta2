"""PoB2 의 ModRunes(룬·영혼 핵·우상) 데이터를 추출해 data/runes_ko.json 생성.

PoB2 가 설치돼 있어야 한다 (%LOCALAPPDATA%\\ExileDelta2\\pob\\<ver>\\src). ko_en.json(한글 옵션 사전)
이 먼저 있어야 한글 번역이 된다. PoB2 버전이 바뀌면(룬 추가 등) 다시 실행.

    python tools/build_runes.py
"""
from __future__ import annotations

import collections
import datetime
import glob
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "app" / "pob"))
OUT = ROOT / "data" / "runes_ko.json"

WEAPON = ["One Hand Mace", "Two Hand Mace", "Sceptre", "Wand", "Staff", "Warstaff", "Spear", "Bow", "Crossbow"]
# PoB 룬 itemType → 앱 ModDB 슬롯 id
SLOT_MAP = {
    "helmet": ["Helmet"], "body armour": ["Body Armour"], "gloves": ["Gloves"], "boots": ["Boots"],
    "armour": ["Helmet", "Body Armour", "Gloves", "Boots"],
    "shield": ["Shield"], "buckler": ["Buckler"], "focus": ["Focus"],
    "amulet": ["Amulet"], "talisman": ["Amulet"], "ring": ["Ring"], "belt": ["Belt"], "quiver": ["Quiver"],
    "one hand mace": ["One Hand Mace"], "two hand mace": ["Two Hand Mace"], "sceptre": ["Sceptre"],
    "wand": ["Wand"], "staff": ["Staff"], "quarterstaff": ["Warstaff"], "spear": ["Spear"],
    "bow": ["Bow"], "crossbow": ["Crossbow"], "weapon": WEAPON,
    "martial weapon": ["One Hand Mace", "Two Hand Mace", "Spear", "Bow", "Crossbow", "Warstaff"],
    "caster": ["Sceptre", "Wand", "Staff"], "martial weapon wand or staff": WEAPON,
}

PROBE = r"""
function es_runefull()
  local out = {}
  local db = data.itemMods.Runes
  for runeName, byType in pairs(db) do
    if type(byType) == "table" then
      for itemType, m in pairs(byType) do
        if type(m) == "table" then
          local lines = {}
          for _, l in ipairs(m) do lines[#lines + 1] = l end
          out[#out + 1] = { rune = runeName, slot = itemType, rtype = m.type, text = table.concat(lines, "\n") }
        end
      end
    end
  end
  return out
end
"""


def _pob_src() -> Path:
    base = os.path.expandvars(r"%LOCALAPPDATA%\ExileDelta2\pob")
    dirs = [p for p in glob.glob(os.path.join(base, "*", "src")) if os.path.isdir(p)]
    if not dirs:
        raise SystemExit("PoB2 가 설치돼 있지 않습니다 (먼저 앱을 한 번 실행해 PoB2 를 받으세요).")
    return Path(sorted(dirs)[-1])


def main() -> None:
    import ko2en
    from pob.engine import PobEngine, _to_py

    eng = PobEngine(_pob_src(), Path(tempfile.mkdtemp()))
    eng.lua.execute(PROBE.encode("utf-8"))
    rows = _to_py(eng.g.es_runefull())

    def tr(line: str) -> str:
        line = line.strip()
        if not line:
            return ""
        pre = ""
        m = re.match(r"^(Bonded):\s*(.+)$", line)
        if m:
            pre, line = "결속됨: ", m.group(2)
        return pre + (ko2en.passive_ko(line) or line)

    by_slot: dict[str, list] = collections.defaultdict(list)
    seen: dict[str, set] = collections.defaultdict(set)
    for e in rows:
        for s in SLOT_MAP.get(e["slot"], []):
            key = (e["rune"], e["text"])
            if key in seen[s]:
                continue
            seen[s].add(key)
            ko = "\n".join(tr(x) for x in e["text"].split("\n") if x.strip())
            by_slot[s].append({"rune": e["rune"], "en": e["text"], "ko": ko, "rtype": e["rtype"]})

    out = {"built": datetime.date.today().isoformat(), "runes": by_slot}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"runes_ko.json: {sum(len(v) for v in by_slot.values())} entries, {len(by_slot)} slots")


if __name__ == "__main__":
    main()
