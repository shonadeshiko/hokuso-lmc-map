# 北総の水と緑｜印西・白井のグリーンインフラマップ（試作）

自宅や事業所の周辺の自然の特性を地図で調べ、雨水浸透・水害軽減などの対策を探すための
静的サイトの試作です。[inzaidata](https://github.com/shonadeshiko/inzaidata) の処理済みデータを流用しています。

## 画面構成（`web/index.html`）

- **地図で調べる**: 地図クリック／座標入力で場所を選ぶと、右パネルに自然の特性と対策のヒントを表示。
  「目的から地図を重ねる」で主題図を1つ重ねられる（凡例・透過度・注意書き付き）。
- **対策図鑑**: 取り組みの例と、地図での見方・現地で確かめること。
- **プロジェクトマップ**: 画面確認用の**架空の**活動例（実在しない）。`PROJECTS` 配列で編集。
- **使い方**: 調べ方とデータの注意。

静的配信（MapLibre GL + turf.js + geotiff.js）。ラスタはブラウザでCOGを全体取得して読み込む。

## データ

`data/processed/` に処理済みデータをコミット済み（inzaidata からコピー）。CIが `web/data/` へコピーして配信する。

| 地図の項目 | データ |
|---|---|
| 雨庭の向き・不向き | `inzai_infiltration_potential`（雨水浸透機能の適地区分を3区分に整理） |
| 水の集まりやすさ / 水路との高低差 | TWIランク / HANDランク |
| 自然的景観の多様度 / 水田の割合 | 各ラスタ |
| 森林の割合 / 市街地の割合 | 100mメッシュ（`forest_frac` / `urban_frac`） |
| GI地形スコア / 土地利用の変化 | GI地形スコア / 開発圧（2011–22・2020–24） |

### 未取り込み（画面には「掲載準備」「整備中」と表示）

地下水面までの深さ、雨水浸透機能（推定）、湧水魚の生息適地、地下水流線図、洪水調整量、
草原・樹林の継続年数、集水域の農地率、窒素流出抑制量、炭素蓄積量、支流ごとの流域、標高。
取り込み方は `pipeline/process/ingest_inzai_data.py`（`RASTER_DEFS` / `VECTOR_DEFS` に追記して実行）。
出典・利用条件の表記は元データの確認後に「使い方」ページへ追記する。

## 注意

- ランク系ラスタ（TWI・HAND）は最高区分「5」に約6割が集中する。ヒントの判定は両方が5の場所に絞っている。
- プロジェクトマップの内容はすべて架空。実在の団体・募集として扱わないこと。
- `<meta name="robots" content="noindex,nofollow">` を付けている（試作のため）。

## 事例・活動の追加方法（運営側）

事例は `data/processed/projects.json` に1件ずつ書く。画面では、地図上のオレンジの点、
場所を選んだときの右パネル「近くの活動（5km以内）」、「プロジェクトマップ」ページに反映される。

```json
{
  "id": "p5",                      // 他と重複しない半角英数字
  "title": "活動の名前",
  "area": "白井市",                 // 表示用の地区名
  "lng": 140.062, "lat": 35.793,   // 経度, 緯度（代表点。正確な位置を出したくない場合はずらす）
  "measure": "yatsu",              // rain-garden / storage / paddy / yatsu / forest / permeable
  "status": "募集中",              // 募集中 / 準備中 / 実施済み
  "date": "月1回・半年間",          // 任意
  "summary": "1〜2文の説明",
  "dummy": true                    // 架空の例のときだけ true（「架空の例」と表示される）。実在の事例では削除
}
```

1. `projects.json` の `projects` 配列に追記する（GitHubの画面から直接編集してもよい）。
2. `python pipeline/validate_projects.py` で入力ミスを確認する（任意だが推奨）。
3. `main` にコミット/pushすると、自動でサイトに反映される。

実在の団体・場所を載せる場合は、掲載の同意を得て、位置は代表点にとどめること。
`dummy` の例（現在の4件）は画面確認用の架空データなので、実データを入れる際に削除する。

## ローカル確認

```bash
mkdir -p web/data && cp -r data/processed/* web/data/
cd web && python -m http.server 8000   # http://localhost:8000
```

## 公開（GitHub Pages）

`main` へのpushで `.github/workflows/pages.yml` が動く。初回のみ、リポジトリの
Settings → Pages → Source を **GitHub Actions** にする。
