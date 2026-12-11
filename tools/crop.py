"""從空拍原始檔裁出指定經緯度周邊的高解析度畫面：python tools/crop.py 名稱 lon lat 邊長m [m/px]"""
import sys, rasterio
from rasterio.windows import Window
from rasterio.enums import Resampling
from pyproj import Transformer
from PIL import Image, ImageDraw
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
name, lon, lat, size = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
mpp = float(sys.argv[5]) if len(sys.argv) > 5 else 0.1
x, y = Transformer.from_crs(4326, 32651, always_xy=True).transform(lon, lat)
with rasterio.open(next((ROOT / "data/aerial").glob("*.tif"))) as src:
    col, row = ~src.transform * (x, y)
    half = size / 2 / abs(src.transform.a)
    win = Window(col - half, row - half, half * 2, half * 2)
    n = int(size / mpp)
    a = src.read([1, 2, 3], window=win, out_shape=(3, n, n), boundless=True, fill_value=0, resampling=Resampling.average)
img = Image.fromarray(np.moveaxis(a, 0, -1))
d = ImageDraw.Draw(img)
step = int(10 / mpp)  # 每 10 公尺一條格線，方便量尺寸
for i in range(0, n, step):
    d.line([(i, 0), (i, n)], fill=(255, 255, 0), width=1); d.line([(0, i), (n, i)], fill=(255, 255, 0), width=1)
d.line([(n/2-8, n/2), (n/2+8, n/2)], fill=(255, 0, 0), width=2); d.line([(n/2, n/2-8), (n/2, n/2+8)], fill=(255, 0, 0), width=2)
img.save(ROOT / f"data/crops/{name}.jpg", quality=85)
print(name, n, "px; grid = 10 m; up = north")
