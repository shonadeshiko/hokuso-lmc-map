"""
土地被覆の変化（草地・森林の維持と増減）を2020年と2024年から作る。

草地・森林の「継続年数」は2時点では出せないため、2時点の比較（維持・減少・増加）を出す。
使い方(先に ingest_inzai_data.py で JAXA 土地被覆2020/2024を取り込んでおく):
    python pipeline/process/derive_landcover_change.py
出力: data/processed/rasters/inzai_landcover_change_2020_2024.tif
値: 1=それ以外 2=草地・森林のまま 3=草地・森林が減った 4=草地・森林が増えた (0=値なし)
"""

import json
from pathlib import Path

import numpy as np
import rasterio
from rio_cogeo.cogeo import cog_translate
from rio_cogeo.profiles import cog_profiles

PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"
SRC_A = PROCESSED_DIR / "rasters" / "inzai_jaxa_landcover_2020.tif"
SRC_B = PROCESSED_DIR / "rasters" / "inzai_jaxa_landcover_2024.tif"
DST = PROCESSED_DIR / "rasters" / "inzai_landcover_change_2020_2024.tif"
CATALOG = PROCESSED_DIR / "catalog.json"

GREEN_CODES = [5, 6, 7, 8, 9, 11]  # 草地・森林(4種)・竹林


def main() -> None:
    if not (SRC_A.exists() and SRC_B.exists()):
        print("スキップ（先に JAXA 土地被覆2020/2024 を取り込んでください）")
        return
    with rasterio.open(SRC_A) as a, rasterio.open(SRC_B) as b:
        if (a.width, a.height) != (b.width, b.height) or a.transform != b.transform:
            raise SystemExit("2020年と2024年の格子が一致しません。同じ範囲・解像度のデータが必要です。")
        ca, cb = a.read(1), b.read(1)
        profile = a.profile.copy()
    ga, gb = np.isin(ca, GREEN_CODES), np.isin(cb, GREEN_CODES)
    out = np.ones(ca.shape, dtype="uint8")
    out[ga & gb] = 2
    out[ga & ~gb] = 3
    out[~ga & gb] = 4
    out[(ca == 0) | (cb == 0)] = 0
    profile.update({"dtype": "uint8", "nodata": 0, "count": 1})
    tmp = DST.with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(out, 1)
    cog_translate(str(tmp), str(DST), cog_profiles.get("deflate"), overview_level=0, in_memory=False, quiet=True)
    tmp.unlink()

    entry = {
        "id": "inzai_landcover_change_2020_2024",
        "name": "草地・森林の維持と変化 2020→2024（白井・印西）",
        "unit": "区分(1-4)",
        "description": "JAXA土地被覆2020と2024の比較。2=草地・森林のまま 3=減った 4=増えた 1=それ以外。",
        "path": "rasters/inzai_landcover_change_2020_2024.tif",
    }
    data = json.loads(CATALOG.read_text(encoding="utf-8")) if CATALOG.exists() else {"rasters": []}
    data["rasters"] = [r for r in data.get("rasters", []) if r["id"] != entry["id"]] + [entry]
    CATALOG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {k: int((out == k).sum()) for k in (2, 3, 4)}
    print(f"完了: {DST}  維持={counts[2]} 減少={counts[3]} 増加={counts[4]}（セル数）")


if __name__ == "__main__":
    main()
