"""在空拍原始檔上疊模型輪廓、OSM 建物、樹木（正確的 UTM 換算）：python tools/qa_overlay.py 名稱 lon lat 邊長m"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, rasterio
from rasterio.windows import Window
from rasterio.enums import Resampling
from pyproj import Transformer
from PIL import Image, ImageDraw
from shapely.geometry import shape
import landmarks as LMK
ROOT = Path(__file__).resolve().parent.parent
name, lon, lat, size = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
mpp = size / 900
T = Transformer.from_crs(4326, 32651, always_xy=True)
with rasterio.open(next((ROOT / "data/aerial").glob("*.tif"))) as src:
    x, y = T.transform(lon, lat); col, row = ~src.transform * (x, y)
    half = size / 2 / abs(src.transform.a)
    a = src.read([1, 2, 3], window=Window(col - half, row - half, 2 * half, 2 * half), out_shape=(3, 900, 900), boundless=True, resampling=Resampling.average)
img = Image.fromarray(np.moveaxis(a, 0, -1)); d = ImageDraw.Draw(img)
def px(lo, la):
    X, Y = T.transform(lo, la); return ((X - x) / mpp + 450, (y - Y) / mpp + 450)
L = LMK.Local(lon, lat)
for f in json.loads((ROOT / "web/data/buildings.geojson").read_text())["features"]:
    pts = [px(*p) for p in f["geometry"]["coordinates"][0]]
    if all(-100 < q[0] < 1000 and -100 < q[1] < 1000 for q in pts):
        d.line(pts, fill=(255, 0, 255) if f["properties"]["custom"] else (255, 255, 0), width=1)
M = json.loads((ROOT / "web/data/models.json").read_text())
for m in M["models"]:
    for poly in LMK.footprint_polys(m, L): d.line([px(*p) for p in poly.exterior.coords], fill=(0, 255, 255), width=3)
for t in M["trees"]:
    q = px(t[0], t[1]); d.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], outline=(0, 255, 0), width=2)
img.save(f"/private/tmp/claude-501/s/416415910127/scratchpad/qa_{name}.jpg", quality=85)
