"""data/processed/projects.json の入力チェック。pushの前に実行する。

    python pipeline/validate_projects.py
"""
import json
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "projects.json"
MEASURES = {"rain-garden", "storage", "paddy", "yatsu", "forest", "permeable"}  # web/index.html の MEASURES.id
STATUSES = {"募集中", "準備中", "実施済み"}
# 印西市・白井市周辺のおおよその範囲(経度, 緯度)
LNG = (139.95, 140.30)
LAT = (35.70, 35.92)
REQUIRED = ["id", "title", "area", "lng", "lat", "measure", "status", "summary"]


def main() -> int:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    errors, seen = [], set()
    for i, p in enumerate(data.get("projects", []), 1):
        tag = f"#{i} {p.get('id', '?')}"
        for k in REQUIRED:
            if p.get(k) in (None, ""):
                errors.append(f"{tag}: '{k}' がありません")
        if p.get("id") in seen:
            errors.append(f"{tag}: id が重複しています")
        seen.add(p.get("id"))
        if p.get("measure") not in MEASURES:
            errors.append(f"{tag}: measure は {sorted(MEASURES)} のいずれか")
        if p.get("status") not in STATUSES:
            errors.append(f"{tag}: status は {sorted(STATUSES)} のいずれか")
        try:
            if not (LNG[0] <= float(p["lng"]) <= LNG[1] and LAT[0] <= float(p["lat"]) <= LAT[1]):
                errors.append(f"{tag}: lng/lat が印西・白井周辺の範囲外です（緯度と経度の入れ違いに注意）")
        except (KeyError, TypeError, ValueError):
            errors.append(f"{tag}: lng/lat は数値で指定してください")
    for e in errors:
        print("NG", e)
    print(f"{len(seen)}件を確認、エラー {len(errors)}件")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
