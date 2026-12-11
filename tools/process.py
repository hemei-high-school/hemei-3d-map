"""把原始圖資整理成網頁可用的檔案。

輸入：
  data/aerial/*.tif   空拍正射拼接（WGS84 / UTM 51N, EPSG:32651）
  data/osm_raw.osm    OSM 官方 API 下載的範圍資料
輸出（web/data/）：
  aerial.webp + aerial.json   降解析度空拍圖與四角經緯度
  buildings.geojson           建物（含估計高度、是否為地標）
  roads.geojson               道路中心線（含寬度）
  areas.geojson               校園、公園、水域等面
  sketch.geojson              手繪風格用：加了抖動的建物與道路
"""
import json, math, random, sys, hashlib
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from PIL import Image
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "data"
OUT.mkdir(parents=True, exist_ok=True)
TIF = next((ROOT / "data" / "aerial").glob("*.tif"))
to_ll = Transformer.from_crs(32651, 4326, always_xy=True)

# ---------- 1. 空拍圖 ----------
def aerial(target_m_per_px=0.32):
    with rasterio.open(TIF) as src:
        f = target_m_per_px / abs(src.transform.a)
        w, h = int(src.width / f), int(src.height / f)
        arr = src.read(out_shape=(src.count, h, w), resampling=Resampling.average)
        b = src.bounds
    rgba = np.moveaxis(arr[:4], 0, -1).astype(np.uint8)
    img = Image.fromarray(rgba, "RGBA")
    # 空拍圖不公開（2026-12-12 決定），只留在 data/ 給樹木、太陽能板偵測用
    img.save(ROOT / "data" / "aerial_small.webp", quality=82, method=6)
    corners = [to_ll.transform(x, y) for x, y in
               [(b.left, b.top), (b.right, b.top), (b.right, b.bottom), (b.left, b.bottom)]]
    (OUT / "extent.json").write_text(json.dumps({"coordinates": corners}))
    print("aerial", w, h, corners)
    return corners

# ---------- 2. OSM ----------
LANDMARKS = {  # OSM 名稱 -> 顯示名稱；高度另訂（公尺），None 表示用估計值
    "和美高中": None, "育群大樓": 16, "立德大樓": 16, "志學大樓": 16, "臻美大樓": 16,
    "道東書院": 7, "和美鎮公所": 14, "和美圖書館": 14, "天佑宮": 11, "聯興宮": 9,
    "道周醫院": 22, "和美聖體堂": 12, "和美國小": None, "活動中心": 13,
}
FLOORS = {"house": 3, "terrace": 3, "residential": 4, "yes": 3, "apartments": 7,
          "commercial": 3, "retail": 2, "industrial": 2, "school": 4, "temple": 2,
          "church": 3, "office": 4, "hospital": 6, "supermarket": 2, "roof": 1,
          "shed": 1, "garage": 1, "public": 3}
ROAD_W = {"primary": 14, "secondary": 12, "tertiary": 10, "unclassified": 7,
          "residential": 6, "living_street": 5, "service": 4, "pedestrian": 4,
          "footway": 2, "path": 2, "track": 3}

def load_osm():
    r = ET.parse(ROOT / "data" / "osm_raw.osm").getroot()
    nodes = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in r.findall("node")}
    tg = lambda e: {t.get("k"): t.get("v") for t in e.findall("tag")}
    ways = {}
    for w in r.findall("way"):
        coords = [nodes[nd.get("ref")] for nd in w.findall("nd") if nd.get("ref") in nodes]
        ways[w.get("id")] = (coords, tg(w))
    rels = [(rl, tg(rl)) for rl in r.findall("relation")]
    return ways, rels

def stable_rand(key):
    return int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF

def inside(coords, bbox):
    x0, y0, x1, y1 = bbox
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in coords)

def osm(bbox):
    ways, rels = load_osm()
    bld, roads, areas = [], [], []
    # 在學校、公園範圍內的建物算地標群
    for wid, (c, t) in ways.items():
        if len(c) < 2 or not inside(c, bbox):
            continue
        closed = len(c) >= 4 and c[0] == c[-1]
        name = t.get("name", "")
        if "building" in t and closed:
            btype = t["building"]
            if "building:levels" in t:
                try: fl = float(t["building:levels"])
                except ValueError: fl = FLOORS.get(btype, 3)
            else:
                base = FLOORS.get(btype, 3)
                # 一般民宅 2~5 層隨機（以 id 固定，每次產生結果相同）
                fl = base + (round(stable_rand(wid) * 2 - 0.6) if btype in ("house", "yes", "terrace", "residential") else 0)
                fl = max(1, fl)
            h = fl * 3.3
            lm = name in LANDMARKS or btype in ("school", "temple", "church", "hospital") \
                or t.get("amenity") in ("townhall", "library", "place_of_worship")
            if name in LANDMARKS and LANDMARKS[name]:
                h = LANDMARKS[name]
            bld.append({"type": "Feature", "id": int(wid),
                        "properties": {"h": round(h, 1), "lm": 1 if lm else 0, "name": name,
                                       "kind": btype},
                        "geometry": {"type": "Polygon", "coordinates": [c]}})
        elif "highway" in t and t["highway"] in ROAD_W:
            roads.append({"type": "Feature", "properties": {
                "w": ROAD_W[t["highway"]], "kind": t["highway"], "name": name},
                "geometry": {"type": "LineString", "coordinates": c}})
        elif closed and (t.get("amenity") in ("school", "parking", "marketplace") or
                         t.get("leisure") in ("park", "pitch", "track", "sports_centre", "playground") or
                         t.get("landuse") in ("grass", "meadow", "recreation_ground") or
                         t.get("natural") == "water" or "water" in t):
            kind = ("school" if t.get("amenity") == "school" else
                    "water" if t.get("natural") == "water" or "water" in t else
                    "parking" if t.get("amenity") == "parking" else
                    "market" if t.get("amenity") == "marketplace" else "green")
            if t.get("leisure") == "pitch":
                kind = "pitch"
            if t.get("leisure") == "track":
                kind = "track"
            areas.append({"type": "Feature", "properties": {"kind": kind, "name": name},
                          "geometry": {"type": "Polygon", "coordinates": [c]}})
        elif t.get("waterway") in ("canal", "river", "stream", "ditch", "drain"):
            roads.append({"type": "Feature", "properties": {"w": 3, "kind": "waterway", "name": name},
                          "geometry": {"type": "LineString", "coordinates": c}})
    # 有名字但沒有 building 標籤的地標（例如道東書院）→ 記錄位置
    labels = []
    for wid, (c, t) in ways.items():
        n = t.get("name")
        if n in LANDMARKS and c and inside(c, bbox):
            xs, ys = zip(*c)
            labels.append({"name": n, "lon": sum(xs) / len(xs), "lat": sum(ys) / len(ys)})
    return bld, roads, areas, labels

# ---------- 3. 手繪風格：抖動幾何 ----------
M_PER_DEG_LAT = 111320.0
def jitter_line(coords, amp_m, step_m, seed, closed=False):
    rnd = random.Random(seed)
    lat0 = coords[0][1]
    mx = M_PER_DEG_LAT * math.cos(math.radians(lat0))
    pts = []
    for (x1, y1), (x2, y2) in zip(coords[:-1], coords[1:]):
        dx, dy = (x2 - x1) * mx, (y2 - y1) * M_PER_DEG_LAT
        n = max(1, int(math.hypot(dx, dy) / step_m))
        for i in range(n):
            pts.append((x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n))
    pts.append(coords[-1])
    # 平滑雜訊：低頻正弦疊加，讓線條像手抖而不是鋸齒
    ph1, ph2 = rnd.random() * 6.28, rnd.random() * 6.28
    out = []
    for i, (x, y) in enumerate(pts):
        ox = amp_m * (0.7 * math.sin(i * 0.9 + ph1) + 0.3 * math.sin(i * 2.3 + ph2))
        oy = amp_m * (0.7 * math.cos(i * 0.8 + ph2) + 0.3 * math.sin(i * 1.7 + ph1))
        out.append((x + ox / mx, y + oy / M_PER_DEG_LAT))
    if closed:
        out[-1] = out[0]
    return out

def sketch(bld, roads):
    feats = []
    for f in bld:
        if f["properties"].get("custom"):
            continue
        ring = f["geometry"]["coordinates"][0]
        for k in range(2 if f["properties"]["lm"] else 1):
            feats.append({"type": "Feature", "properties": {"kind": "bld", "lm": f["properties"]["lm"], "pass": k},
                          "geometry": {"type": "LineString",
                                       "coordinates": jitter_line(ring, 0.5 + 0.4 * k, 3, f"{f['id']}-{k}", True)}})
    for i, f in enumerate(roads):
        if f["properties"]["kind"] in ("footway", "path", "service"):
            continue
        for k in range(2):
            feats.append({"type": "Feature", "properties": {"kind": "road", "w": f["properties"]["w"], "pass": k},
                          "geometry": {"type": "LineString",
                                       "coordinates": jitter_line(f["geometry"]["coordinates"], 0.8, 6, f"r{i}-{k}")}})
    return feats

# ---------- 4. 補 Overture 非 OSM 建物 ----------
from shapely.geometry import shape, mapping, box, Polygon, MultiPolygon, Point
from shapely.ops import unary_union, transform as shp_transform
from shapely.strtree import STRtree

def add_overture(bld, bbox):
    p = ROOT / "data" / "overture_buildings.geojson"
    if not p.exists():
        return bld
    osm_geoms = [shape(f["geometry"]) for f in bld]
    tree = STRtree(osm_geoms)
    added = 0
    for f in json.loads(p.read_text())["features"]:
        if f["properties"]["src"] == "OpenStreetMap":
            continue
        g = shape(f["geometry"])
        if g.geom_type == "MultiPolygon":
            g = max(g.geoms, key=lambda x: x.area)
        if any(g.intersection(osm_geoms[i]).area > 0.3 * g.area for i in tree.query(g)):
            continue
        key = f["properties"]["id"]
        fl = 3 + round(stable_rand(key) * 2 - 0.6)
        bld.append({"type": "Feature", "id": 9_000_000 + added,
                    "properties": {"h": round(fl * 3.3, 1), "lm": 0, "name": "", "kind": "ml"},
                    "geometry": {"type": "Polygon", "coordinates": [list(g.exterior.coords)]}})
        added += 1
    print("overture added", added)
    return bld

# ---------- 5. 街廓：道路以外的土地，當作低矮底座 ----------
def blocks(roads, areas, bbox, extra=()):
    lat0 = (bbox[1] + bbox[3]) / 2
    mx = M_PER_DEG_LAT * math.cos(math.radians(lat0))
    fwd = lambda x, y, z=None: ((x - bbox[0]) * mx, (y - bbox[1]) * M_PER_DEG_LAT)
    inv = lambda x, y, z=None: (x / mx + bbox[0], y / M_PER_DEG_LAT + bbox[1])
    from shapely.geometry import LineString
    road_polys = []
    for f in roads:
        k = f["properties"]["kind"]
        if k in ("footway", "path", "track"):
            continue
        ln = shp_transform(fwd, LineString(f["geometry"]["coordinates"]))
        road_polys.append(ln.buffer(f["properties"]["w"] / 2 + 1.0, cap_style=2))
    flat = [shp_transform(fwd, shape(f["geometry"])).buffer(0) for f in areas
            if f["properties"]["kind"] in ("school", "green", "pitch", "water", "parking", "market")]
    flat += [shp_transform(fwd, g).buffer(1.5) for g in extra]
    world = shp_transform(fwd, box(*bbox))
    land = world.difference(unary_union(road_polys)).difference(unary_union(flat))
    land = land.buffer(-1.5).buffer(1.0)  # 留人行道寬、修毛邊
    out = []
    for g in (land.geoms if hasattr(land, "geoms") else [land]):
        if g.area < 80:
            continue
        g = g.simplify(0.8)
        out.append({"type": "Feature", "properties": {"h": 2.5},
                    "geometry": mapping(shp_transform(inv, g))})
    print("blocks", len(out))
    return out

def fc(feats):
    return {"type": "FeatureCollection", "features": feats}

def rounded(obj, nd=7):
    if isinstance(obj, float): return round(obj, nd)
    if isinstance(obj, list): return [rounded(x, nd) for x in obj]
    if isinstance(obj, tuple): return [rounded(x, nd) for x in obj]
    if isinstance(obj, dict): return {k: rounded(v, nd) for k, v in obj.items()}
    return obj

if __name__ == "__main__":
    corners = aerial() if "--no-aerial" not in sys.argv else json.loads((OUT / "extent.json").read_text())["coordinates"]
    xs, ys = zip(*corners)
    bbox = (min(xs), min(ys), max(xs), max(ys))
    bld, roads, areas, labels = osm(bbox)
    bld = add_overture(bld, bbox)
    # 地標整理、自製模型、樹木、路名（見 tools/landmarks.py）
    import landmarks as LMK
    ways, _ = load_osm()
    r = ET.parse(ROOT / "data" / "osm_raw.osm").getroot()
    nodes_named = {}
    for n in r.findall("node"):
        t = {x.get("k"): x.get("v") for x in n.findall("tag")}
        if t.get("amenity") == "hospital" and "name" in t:
            nodes_named[t["name"]] = (float(n.get("lon")), float(n.get("lat")))
    sampler = LMK.AerialSampler(ROOT / "data" / "aerial_small.webp")
    models, labels, custom, byname = LMK.curate(bld, ways, nodes_named, bbox, sampler)
    tree_regions = [byname[k][0][1] for k in ("德美公園", "和中廣場", "和美高中", "和美國小")]
    tree_regions.append(byname["道東書院"][0][1].buffer(0.00025))
    excl = custom + [shape(f["geometry"]).buffer(0.00002) for f in bld if f["properties"]["lm"] or f["properties"]["kind"] != "ml"]
    excl += [shape(a["geometry"]).buffer(0.00001) for a in areas if a["properties"]["kind"] in ("pitch", "track", "green")]
    tr = LMK.trees(sampler, corners, tree_regions, excl)
    (OUT / "models.json").write_text(json.dumps({"models": models, "trees": tr}, ensure_ascii=False, separators=(",", ":")))
    (OUT / "roadlabels.json").write_text(json.dumps(LMK.road_labels(roads, bbox), ensure_ascii=False, separators=(",", ":")))
    print("models", [m["id"] for m in models], "trees", len(tr))
    (OUT / "blocks.geojson").write_text(json.dumps(rounded(fc(blocks(roads, areas, bbox, custom + [byname["道東書院"][0][1], Point(*LMK.ROUNDABOUT_LL).buffer(0.00018)]))), separators=(",", ":")))
    for name, data in [("buildings", bld), ("roads", roads), ("areas", areas), ("sketch", sketch(bld, roads))]:
        (OUT / f"{name}.geojson").write_text(json.dumps(rounded(fc(data)), ensure_ascii=False, separators=(",", ":")))
        print(name, len(data))
    (OUT / "landmarks.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1))
    print("landmarks", [l["name"] for l in labels])
