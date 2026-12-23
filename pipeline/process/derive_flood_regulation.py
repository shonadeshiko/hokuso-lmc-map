"""
洪水の流出抑制量（近似）を計算する。

土地被覆(JAXA)の分類ごとに、SCS流出曲線番号法(CN法)で想定降雨に対する流出量を求め、
「全面が舗装された場合」との差を、その場所が抑えている流出量(mm)として出す。

  抑制量(mm) = 流出量(基準:全面舗装 CN=98) - 流出量(その土地被覆のCN)

これは近似であり、実測や河川・下水道の流下計算ではない。次の仮定を含む。
  - 降雨量は下の RAINFALL_MM の1回の雨(総降雨)
  - 土壌は一律(水文学的土壌群B相当)。土壌・地下水位・先行降雨は反映しない
  - CN値は一般的な値を仮置きしたもの。CN_TABLE を実情に合わせて直す
画面には「推定値（仮定による）」と表示する。数値を引用するときは仮定を併記すること。

使い方(先に ingest_inzai_data.py で JAXA 土地被覆2024を取り込んでおく):
    python pipeline/process/derive_flood_regulation.py
出力: data/processed/rasters/inzai_flood_regulation.tif, catalog.json に追記
"""

import json
from pathlib import Path

import numpy as np
import rasterio
from rio_cogeo.cogeo import cog_translate
from rio_cogeo.profiles import cog_profiles

PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"
SRC = PROCESSED_DIR / "rasters" / "inzai_jaxa_landcover_2024.tif"
DST = PROCESSED_DIR / "rasters" / "inzai_flood_regulation.tif"
CATALOG = PROCESSED_DIR / "catalog.json"

# ---- 仮定(ここを直して再実行する) ----
RAINFALL_MM = 100.0   # 想定する1回の雨の総降雨量(mm)
BASELINE_CN = 98      # 基準(全面舗装)
SCALE = 2             # uint8に 0.5mm 刻みで保存する(値 = mm * SCALE)

# JAXA分類コード -> CN(土壌群B相当の仮置き)。
# 凡例: 1水域 2市街地 3水田 4畑 5草地 6-9森林 10裸地 11竹林 12ソーラーパネル 13湿地 14農業用温室 15岩礁・干潟
CN_TABLE = {
    1: 100,   # 水域
    2: 92,    # 市街地(緑地を含むため完全な不浸透ではない)
    3: 80,    # 水田(湛水による貯留を見込んで低め)
    4: 78,    # 畑
    5: 69,    # 草地
    6: 60, 7: 60, 8: 60, 9: 60,   # 森林(落葉広葉・落葉針・常緑広葉・常緑針)
    10: 86,   # 裸地
    11: 62,   # 竹林
    12: 88,   # ソーラーパネル(パネル面は不浸透だが、下の地面に落ちるため市街地よりやや低め)
    13: 75,   # 湿地(貯留はあるが水位が高く浸透しにくい)
    14: 95,   # 農業用温室(屋根面はほぼ不浸透)
    15: 90,   # 岩礁・干潟
}


def runoff_mm(cn: float, p: float) -> float:
    """SCS-CN法の直接流出深(mm)。"""
    s = 25400.0 / cn - 254.0
    ia = 0.2 * s
    return 0.0 if p <= ia else (p - ia) ** 2 / (p - ia + s)


def build_lookup() -> np.ndarray:
    q_base = runoff_mm(BASELINE_CN, RAINFALL_MM)
    lut = np.zeros(256, dtype="uint8")
    for code, cn in CN_TABLE.items():
        reduction = max(0.0, q_base - runoff_mm(cn, RAINFALL_MM))
        lut[code] = int(min(255, round(reduction * SCALE)))
    return lut


def main() -> None:
    if not SRC.exists():
        print(f"スキップ（先に JAXA 土地被覆2024 を取り込んでください）: {SRC}")
        return
    lut = build_lookup()
    with rasterio.open(SRC) as src:
        codes = src.read(1)
        profile = src.profile.copy()
        out = lut[codes]
        out[codes == 0] = 0  # 元のnodata(0)は値なし
    profile.update({"dtype": "uint8", "nodata": 0, "count": 1})
    tmp = DST.with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(out, 1)
    cog_translate(str(tmp), str(DST), cog_profiles.get("deflate"), overview_level=0, in_memory=False, quiet=True)
    tmp.unlink()

    entry = {
        "id": "inzai_flood_regulation",
        "name": "洪水の流出抑制量（近似・白井印西）",
        "unit": "mm(想定降雨に対する、全面舗装との流出量の差)",
        "description": f"JAXA土地被覆2024とCN法による近似。降雨{RAINFALL_MM:g}mm・土壌一律・CN仮置き。推定値。",
        "path": "rasters/inzai_flood_regulation.tif",
        "scale": SCALE,
        "assumptions": {"rainfall_mm": RAINFALL_MM, "baseline_cn": BASELINE_CN, "cn_table": CN_TABLE},
    }
    data = json.loads(CATALOG.read_text(encoding="utf-8")) if CATALOG.exists() else {"rasters": []}
    data["rasters"] = [r for r in data.get("rasters", []) if r["id"] != entry["id"]] + [entry]
    CATALOG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完了: {DST}（降雨 {RAINFALL_MM:g}mm、最大抑制 {out.max() / SCALE:.1f}mm）")


if __name__ == "__main__":
    main()
