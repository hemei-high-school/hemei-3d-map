# 和美立體痛點地圖（原型）

115-1 502 社會探究用：讓各組把痛點標在和美高中周邊的立體地圖上，自選視角與風格，匯出 PNG 放進刊物或展板。

## 使用

```sh
cd web && python3 -m http.server 8765   # 開 http://127.0.0.1:8765/
```

單一 HTML（`web/index.html`），MapLibre GL JS 由 CDN 載入；無伺服器端，痛點存在瀏覽器 localStorage，可下載／讀入小組檔（JSON）。

四種風格：白模、立體街道、手繪、空拍寫實。可調方位角、傾斜、建物高度倍率；匯出 2 倍／3 倍 PNG，可附標題與下方痛點說明。

- 痛點可以在地圖上點選，或貼 Google 地圖座標／網址（支援 `24.1, 120.4`、度分秒、含 `!3d!4d` 的地點網址、`@lat,lng` 網址；分享短網址不支援），也可以一次貼多筆（`座標 | 標題 | 說明`）。
- 路名可逐條勾選，預設道周路、鹿和路、彰美路。
- 自製 3D 地標（`web/models.js`，three.js 程式產生）：道東書院（閩式曲線屋面、燕尾脊、泮池、照牆）、街長宿舍（日式四坡屋頂）、和美圓環（地面色環）、樹木（依空拍綠度產生）。

## 重新產生圖資

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install rasterio pyproj numpy pillow shapely
python tools/process.py            # 加 --no-aerial 可跳過空拍圖降採樣
python tools/crop.py 名稱 lon lat 邊長m [m/px]       # 從原始空拍裁高解析度畫面（量測地標用）
python tools/qa_overlay.py 名稱 lon lat 邊長m        # 在原始空拍上疊模型輪廓、建物、樹木檢查對位
```

需要的原始資料（不進 git）：

| 檔案 | 來源 |
|---|---|
| `data/aerial/*.tif`（+ .tfw/.prj） | 自有空拍正射拼接 2026-02-05，EPSG:32651，4.24 cm/px；原檔在 Mac mini `~/Downloads/和美空拍/` |
| `data/osm_raw.osm` | `https://api.openstreetmap.org/api/0.6/map?bbox=120.4900,24.1070,120.4995,24.1175` |
| `data/overture_buildings.geojson` | Overture 2026-11-18.0 buildings，DuckDB 以 bbox 篩選（見開發紀錄） |

## 已知限制

- 建物高度全為估計值（OSM 幾乎沒有樓層資料），一般民宅 2–5 層依 id 固定隨機。
- 建物輪廓覆蓋率約六成；缺口以「街廓底座」（2.5 m 低矮量體）填補。
- 範圍限空拍覆蓋區（約 860 m × 1000 m）。
- 空拍圖是 UTM 51N 方格，與經緯度方格夾約 1 度；像素↔經緯度一定要經過 pyproj，不能用四角線性內插（會偏 8 m）。
- 地標名單與道東書院尺寸寫死在 `tools/landmarks.py`。
