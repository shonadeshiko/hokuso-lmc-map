"""表示を速くするため、画面で使わない属性を落とし、座標を小数5桁(約1m)に丸める。

ingest_inzai_data.py の実行後に実行する（何度実行しても同じ結果になる）。
  python pipeline/process/optimize_vectors.py
"""
import json
from pathlib import Path

VECTORS_DIR = Path(__file__).resolve().parents[2] / "data" / "processed" / "vectors"

# id -> 残す属性（Noneなら全部残す）。画面で使うものだけを残す。
KEEP = {
    "inzai_mesh100m_gi": ["mesh4_code", "urban_frac", "forest_frac"],
    "inzai_infiltration_potential": ["result"],
    "inzai_esv250": None,
}
COORD_DIGITS = 5
VALUE_DIGITS = 3


def round_coords(c):
    if isinstance(c[0], (int, float)):
        return [round(c[0], COORD_DIGITS), round(c[1], COORD_DIGITS)]
    return [round_coords(x) for x in c]


def main() -> None:
    for vid, keep in KEEP.items():
        path = VECTORS_DIR / f"{vid}.geojson"
        if not path.exists():
            continue
        before = path.stat().st_size
        fc = json.loads(path.read_text(encoding="utf-8"))
        fc.pop("crs", None)  # GeoJSONはWGS84が標準
        for f in fc["features"]:
            props = f["properties"]
            if keep is not None:
                props = {k: props[k] for k in keep if k in props}
            f["properties"] = {k: (round(v, VALUE_DIGITS) if isinstance(v, float) and keep is not None else v)
                               for k, v in props.items()}
            f["geometry"]["coordinates"] = round_coords(f["geometry"]["coordinates"])
        path.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{vid}: {before/1e6:.1f}MB -> {path.stat().st_size/1e6:.1f}MB")


if __name__ == "__main__":
    main()
