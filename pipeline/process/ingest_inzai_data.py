"""
印旛沼流域(高解像度版)の実データを取り込むパイプライン。

- ラスタ: EPSG:4326に再投影し、COG(Cloud Optimized GeoTIFF)に変換
  (定義の"src"にリストを渡すと、複数ファイルをモザイク結合してから処理する)
- ベクタ: EPSG:4326に変換し、GeoJSONとして書き出し（フロントで直接fetchできる）
- 生成物は data/processed/catalog.json (ラスタ) と
  data/processed/vectors_catalog.json (ベクタ) に登録される

RASTER_DEFS / VECTOR_DEFS にファイルを追加するだけで、
新しいデータを取り込めるようにしてある。
元データは data/raw/inzai/{raster,vector}/ に配置する（Git管理外）。

このファイルは gisdata(千葉県版)の ingest_chiba_data.py をベースにした構成。
gisdataと同じ印旛沼流域を対象に、より高解像度なデータへの置き換えを想定している。
実データが揃い次第、RASTER_DEFS / VECTOR_DEFS に定義を追加していく。
"""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.merge import merge as rasterio_merge
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rio_cogeo.cogeo import cog_translate
from rio_cogeo.profiles import cog_profiles

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "inzai"
PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"
RASTERS_DIR = PROCESSED_DIR / "rasters"
VECTORS_DIR = PROCESSED_DIR / "vectors"

DST_CRS = "EPSG:4326"

# id, 元ファイル名(または複数ファイルのリスト=モザイク結合), 表示名, 単位, 説明, リサンプリング方法
RASTER_DEFS: list[dict] = [
    {
        "id": "inzai_paddy_ratio",
        "src": "05_水田の占有率_12_千葉県.tif",
        "name": "水田の占有率（千葉県）",
        "unit": "比率(0-1)",
        "description": "グリッド内における水田の占有割合。値が高いほど水田が多い。",
        "resampling": Resampling.bilinear,
    },
    {
        "id": "inzai_landscape_diversity",
        "src": "04_自然的景観の多様度_12_千葉県.tif",
        "name": "自然的景観の多様度（千葉県）",
        "unit": "指数(0-1)",
        "description": "自然的景観の多様度を示す指数。値が高いほど景観の多様性が高い。",
        "resampling": Resampling.bilinear,
    },
    {
        "id": "inzai_hand_rank",
        "src": "HANDランク_白井印西.tif",
        "name": "HANDランク（白井・印西）",
        "unit": "ランク(1-5)",
        "description": "最近接水路との比高(HAND)による区分。値が大きいほど水路との比高が小さい(水路に近い)。",
        "resampling": Resampling.nearest,
    },
    {
        "id": "inzai_dev_pressure_2020_2024",
        "src": "開発圧v2_2020-2024_白井印西.tif",
        "name": "開発圧 2020-2024 v2（白井・印西）",
        "unit": "区分(-1,0,+1)",
        "description": "2020年から2024年にかけての開発圧の変化区分(v2データ)。+1:都市化(開発圧増加) 0:変化なし -1:開発後退(緑地化等)。",
        "resampling": Resampling.nearest,
    },
    {
        "id": "inzai_dev_pressure_2011_2022",
        "src": "開発圧v2_2011-2022_白井印西.tif",
        "name": "開発圧 2011-2022 v2（白井・印西）",
        "unit": "区分(-1,0,+1)",
        "description": "2011年から2022年にかけての開発圧の変化区分(v2データ)。+1:都市化(開発圧増加) 0:変化なし -1:開発後退(緑地化等)。",
        "resampling": Resampling.nearest,
    },
    {
        "id": "inzai_twi_rank",
        "src": "TWIランク_白井印西.tif",
        "name": "TWIランク（白井・印西）",
        "unit": "ランク(1-5)",
        "description": "地形的湿潤度指数(TWI)に基づく浸水・湛水しやすさの目安ランク。値が大きいほど水が集まりやすい地形。",
        "resampling": Resampling.nearest,
    },
    {
        "id": "inzai_jaxa_landcover_2020",
        "src": "JAXA_HRLC土地被覆_2020_白井印西.tif",
        "name": "JAXA 土地被覆 2020（白井・印西）",
        "unit": "分類コード(1-15)",
        "description": "JAXA高解像度土地利用土地被覆図の分類コード。1水域 2市街地 3水田 4畑 5草地 6-9森林 10裸地等 11竹林 他。",
        "resampling": Resampling.nearest,
        "uint8_scale": 1,
    },
    {
        "id": "inzai_jaxa_landcover_2024",
        "src": "JAXA_HRLC土地被覆_2024_白井印西.tif",
        "name": "JAXA 土地被覆 2024（白井・印西）",
        "unit": "分類コード(1-15)",
        "description": "JAXA高解像度土地利用土地被覆図の分類コード。洪水の流出抑制量(近似)の計算にも使う。",
        "resampling": Resampling.nearest,
        "uint8_scale": 1,
    },
    {
        "id": "inzai_dev_pressure_v1_2020_2024",
        "src": "開発圧v1_2020-2024_白井印西.tif",
        "name": "開発圧 2020-2024 v1（白井・印西）",
        "unit": "区分(-1,0,+1)",
        "description": "開発圧の変化区分(v1データ)。v2との比較用。+1:都市化 0:変化なし -1:緑地化等。",
        "resampling": Resampling.nearest,
    },
    {
        "id": "inzai_gi_terrain_score",
        "src": "GI地形スコア_白井印西.tif",
        "name": "GI地形スコア（白井・印西）",
        "unit": "スコア(1.0-5.0)",
        "description": "地形条件から見たグリーンインフラ(GI)適性の統合スコア(連続値)。",
        "resampling": Resampling.bilinear,
        "uint8_scale": 10,  # 10倍してuint8化(小数点以下1桁の精度を保持)。frontendで10で割り戻す
    },
]

# id, 元ファイル名, 表示名, 説明, publish(公開する列)
# data/processed/ はそのまま公開され、誰でも取得できる。"publish" には画面(web/index.html)で
# 使う列だけを書く。書いていない列は出力しない。"publish" 自体が無い定義は出力せずに飛ばす。
VECTOR_DEFS: list[dict] = [
    {
        "id": "inzai_boundary",
        "src": "白井印西域_行政界+1kmバッファ.gpkg",
        "name": "白井・印西域（行政界+1kmバッファ）",
        "description": "白井市・印西市の行政界に1kmのバッファを加えた範囲のポリゴン。",
        "publish": ["name"],
    },
    {
        "id": "inzai_mesh100m_gi",
        "src": "メッシュ100m_GI統合_白井印西.gpkg",
        "name": "100mメッシュ GI統合スコア（白井・印西）",
        "description": "100mメッシュ単位のグリーンインフラ(GI)統合データのうち、森林・市街地の割合。",
        "publish": ["forest_frac", "urban_frac"],
    },
    {
        "id": "inzai_mesh100m_gi_infil",
        "src": "メッシュ100m_GI統合浸透込み_白井印西.gpkg",
        "name": "100mメッシュ GI統合（雨水浸透込み・白井印西）",
        "description": "100mメッシュGI統合データに雨水浸透機能の指標を加えた版。",
    },
    {
        "id": "inzai_mesh100m_gi_infil_priority",
        "src": "メッシュ100m_GI統合浸透込み優先度_白井印西.gpkg",
        "name": "100mメッシュ GI統合（雨水浸透込み・優先度・白井印西）",
        "description": "雨水浸透機能を加味して優先度を再計算した100mメッシュGI統合データ。",
    },
    {
        "id": "inzai_esv250",
        "src": "esv_mesh250_白井印西.gpkg",
        "name": "生態系サービス 250mメッシュ（白井・印西）",
        "description": "標準地域メッシュ250m。炭素蓄積・窒素流出・雨水保持・洪水被害額・農地割合。"
        "技術検証版(第三者レビュー未実施)。",
        "post": "esv250",
        "publish": [
            "carbon_density_tC_ha", "carbon_density_tC_ha_p", "n_export_kg_yr", "n_export_kg_yr_p",
            "swy_infil_ratio", "flood_damage_mid_yen", "flood_damage_mid_yen_p", "farmland_frac",
        ],
    },
    {
        "id": "inzai_infiltration_potential",
        "src": "03_地形・地質等から期待される雨水浸透機能_12_千葉県.shp",
        "name": "雨水浸透機能（千葉県）",
        "description": "地形・地質等から期待される雨水浸透機能の適地区分('result'列: "
        "01最適地/02適地/03不適地/05判定不能/06判定対象外/07除外区域)。",
        # 元のshpの属性(dbf)がlatin1として読めるUTF-8のバイト列になっている
        # (実際はUTF-8encodeなのにfiona/pyogrioがlatin1として復号している)ため、
        # 文字列列をlatin1で再エンコードしutf-8で読み直して文字化けを直す。
        "fix_mojibake": True,
        "publish": ["result"],
        # 地形分類由来のポリゴンで頂点数が非常に多く(2,031件で約50万頂点)、
        # 無圧縮だと34MB近くになる。0.0003度(約30m)まで単純化して約8MBに
        # 軽量化する(このレイヤは参考情報の県全域オーバーレイのため、
        # 多少の輪郭の粗さは許容する)。
        "simplify_tolerance": 0.0003,
    },
]


def merge_rasters(src_paths: list[Path], tmp_dir: Path) -> Path:
    """複数のラスタ(例: 分割されたファイル)をモザイク結合する。"""
    srcs = [rasterio.open(p) for p in src_paths]
    try:
        mosaic, transform = rasterio_merge(srcs)
        profile = srcs[0].profile.copy()
        profile.update(
            {
                "height": mosaic.shape[1],
                "width": mosaic.shape[2],
                "transform": transform,
            }
        )
        merged_path = tmp_dir / "merged.tif"
        with rasterio.open(merged_path, "w", **profile) as dst:
            dst.write(mosaic)
        return merged_path
    finally:
        for s in srcs:
            s.close()


def reproject_to_cog(
    src_path: Path,
    dst_cog_path: Path,
    resampling: Resampling,
    uint8_scale: float | None = None,
) -> None:
    """
    uint8_scale を指定すると、値をscale倍してuint8(0-255)に丸めて保存する
    (例: 1.0-5.0の連続値をscale=10で保存すると10-50のuint8になり、
    frontend側でscaleで割り戻すことで小数点以下1桁の精度を保ったまま軽量化できる)。
    整数ランクなど元々小さい整数値のデータは uint8_scale=1 を指定する。
    """
    with rasterio.open(src_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, DST_CRS, src.width, src.height, *src.bounds
        )
        kwargs = src.meta.copy()
        kwargs.update(
            {
                "crs": DST_CRS,
                "transform": transform,
                "width": width,
                "height": height,
            }
        )
        if uint8_scale is not None:
            kwargs["dtype"] = "float32"

        tmp_path = dst_cog_path.with_suffix(".reproj.tif")
        dst_cog_path.parent.mkdir(parents=True, exist_ok=True)

        with rasterio.open(tmp_path, "w", **kwargs) as dst:
            for band in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, band),
                    destination=rasterio.band(dst, band),
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=DST_CRS,
                    resampling=resampling,
                )

    if uint8_scale is not None:
        with rasterio.open(tmp_path) as src:
            data = src.read(1)
            nodata_mask = np.isnan(data) if src.nodata is None else (data == src.nodata)
            scaled = np.clip(np.round(data * uint8_scale), 0, 255).astype("uint8")
            scaled[nodata_mask] = 0

            uint8_profile = src.profile.copy()
            uint8_profile.update({"dtype": "uint8", "nodata": 0})
            uint8_path = dst_cog_path.with_suffix(".uint8.tif")
            with rasterio.open(uint8_path, "w", **uint8_profile) as dst:
                dst.write(scaled, 1)
        tmp_path.unlink()
        tmp_path = uint8_path

    # ブラウザ側はCOGを全体取得してから自前でウィンドウ読み込みする方式のため、
    # ズームレベル別のオーバービュー(ピラミッド)は使わない。生成すると
    # ファイルサイズが3割前後増えるだけなので、overview_level=0で無効化する。
    cog_translate(
        str(tmp_path),
        str(dst_cog_path),
        cog_profiles.get("deflate"),
        overview_level=0,
        in_memory=False,
        quiet=True,
    )
    tmp_path.unlink()


def process_rasters() -> list[dict]:
    catalog = []
    for definition in RASTER_DEFS:
        src_names = definition["src"]
        if isinstance(src_names, str):
            src_names = [src_names]
        src_paths = [RAW_DIR / "raster" / name for name in src_names]

        missing = [p for p in src_paths if not p.exists()]
        if missing:
            print(f"スキップ（未取得）: {missing[0]}")
            continue

        dst_path = RASTERS_DIR / f"{definition['id']}.tif"
        print(f"処理中: {', '.join(src_names)} -> {dst_path.name}")
        uint8_scale = definition.get("uint8_scale")

        if len(src_paths) > 1:
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            merged_path = merge_rasters(src_paths, dst_path.parent)
            reproject_to_cog(merged_path, dst_path, definition["resampling"], uint8_scale)
            merged_path.unlink()
        else:
            reproject_to_cog(src_paths[0], dst_path, definition["resampling"], uint8_scale)

        entry = {
            "id": definition["id"],
            "name": definition["name"],
            "unit": definition["unit"],
            "description": definition["description"],
            "path": f"rasters/{definition['id']}.tif",
        }
        if uint8_scale is not None:
            entry["scale"] = uint8_scale
        catalog.append(entry)
        print(f"完了: {dst_path}")
    return catalog


# ---- 250mメッシュ(生態系サービス)の整形 ----
# 計算に使う列だけ残す。存在しない列は警告して飛ばす。公開する列は VECTOR_DEFS の "publish" で絞る。
ESV250_KEEP = [
    "lc_paddy", "lc_crop",
    "carbon_density_tC_ha", "n_export_kg_yr", "swy_infil_ratio", "flood_damage_mid_yen",
]
# 色分け用に、値を地域内の百分位(0-1)にした列 "<列>_p" を作る列
ESV250_PERCENTILE = ["carbon_density_tC_ha", "n_export_kg_yr", "flood_damage_mid_yen"]


def postprocess_esv250(gdf):
    missing = [c for c in ESV250_KEEP if c not in gdf.columns]
    if missing:
        print("  警告: 次の列が元データにありません（飛ばします）:", ", ".join(missing))
    keep = [c for c in ESV250_KEEP if c in gdf.columns]
    gdf = gdf[keep + [gdf.geometry.name]].copy()
    if "lc_crop" in gdf.columns and "lc_paddy" in gdf.columns:
        gdf["farmland_frac"] = (gdf["lc_crop"].fillna(0) + gdf["lc_paddy"].fillna(0)).clip(0, 1)
    for col in ESV250_PERCENTILE:
        if col in gdf.columns:
            # 0のセルは0、正の値は「正の値どうしの中での百分位」にする
            # （洪水被害額のように0が多い列でも、0のセルが中間色にならないように）
            pos = gdf[col] > 0
            pct = gdf[col].where(pos).rank(pct=True, method="average")
            gdf[f"{col}_p"] = pct.where(pos, 0.0).round(3)
    num = gdf.select_dtypes(include=["float64", "float32"]).columns
    gdf[num] = gdf[num].round(4)
    return gdf


POSTPROCESSORS = {"esv250": postprocess_esv250}


def select_public_columns(gdf, publish: list[str]):
    """公開する列だけを残す。元データに無い列は警告して飛ばす。"""
    missing = [c for c in publish if c not in gdf.columns]
    if missing:
        print("  警告: publish の次の列がありません（飛ばします）:", ", ".join(missing))
    return gdf[[c for c in publish if c in gdf.columns] + [gdf.geometry.name]].copy()


def process_vectors() -> list[dict]:
    catalog = []
    for definition in VECTOR_DEFS:
        src_path = RAW_DIR / "vector" / definition["src"]
        if not src_path.exists():
            print(f"スキップ（未取得）: {src_path}")
            continue
        if "publish" not in definition:
            print(f"スキップ（公開する列 publish が未指定）: {definition['id']}")
            continue

        dst_path = VECTORS_DIR / f"{definition['id']}.geojson"
        print(f"処理中: {definition['src']} -> {dst_path.name}")

        gdf = gpd.read_file(src_path)
        print("  列:", ", ".join(c for c in gdf.columns if c != gdf.geometry.name))
        if definition.get("fix_mojibake"):
            for col in gdf.select_dtypes(include=["object", "str"]).columns:
                if col == gdf.geometry.name:
                    continue
                gdf[col] = gdf[col].apply(
                    lambda v: v.encode("latin1").decode("utf-8") if isinstance(v, str) else v
                )
        if gdf.crs is not None and gdf.crs.to_string() != DST_CRS:
            gdf = gdf.to_crs(DST_CRS)
        if definition.get("post"):
            gdf = POSTPROCESSORS[definition["post"]](gdf)
        gdf = select_public_columns(gdf, definition["publish"])

        simplify_tolerance = definition.get("simplify_tolerance")
        if simplify_tolerance is not None:
            gdf["geometry"] = gdf.geometry.simplify(simplify_tolerance, preserve_topology=True)

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        gdf.to_file(dst_path, driver="GeoJSON")

        catalog.append(
            {
                "id": definition["id"],
                "name": definition["name"],
                "description": definition["description"],
                "path": f"vectors/{definition['id']}.geojson",
                "feature_count": int(len(gdf)),
            }
        )
        print(f"完了: {dst_path} ({len(gdf)}件)")
    return catalog


def merge_catalog(existing_path: Path, new_entries: list[dict], key: str) -> None:
    if existing_path.exists():
        existing = json.loads(existing_path.read_text(encoding="utf-8"))
    else:
        existing = {key: []}

    existing_ids = {item["id"] for item in existing.get(key, [])}
    for entry in new_entries:
        if entry["id"] not in existing_ids:
            existing.setdefault(key, []).append(entry)
        else:
            existing[key] = [entry if item["id"] == entry["id"] else item for item in existing[key]]

    existing_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    raster_entries = process_rasters()
    vector_entries = process_vectors()

    merge_catalog(PROCESSED_DIR / "catalog.json", raster_entries, "rasters")
    merge_catalog(PROCESSED_DIR / "vectors_catalog.json", vector_entries, "vectors")

    print("\nカタログ更新完了")


if __name__ == "__main__":
    main()
