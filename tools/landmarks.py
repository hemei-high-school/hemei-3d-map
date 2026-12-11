"""地標整理、3D 模型規格、樹木、路名標籤。由 process.py 呼叫。

地標名單依使用者 2026-12-12 的判斷：學校、道東書院、鎮公所、和美圓環、德美公園、
和中廣場、順天醫院、彰美路郵局、街長宿舍。宮廟不算地標。
"""
import math, re, json
from pathlib import Path
import numpy as np
from PIL import Image
from shapely.geometry import shape, Polygon, Point, LineString, mapping
from shapely.ops import linemerge, unary_union, substring

M_LAT = 111320.0

class Local:
    """以某個經緯度為原點的公尺座標（東=x、北=y）。範圍 1 公里內誤差可忽略。"""
    def __init__(self, lon, lat):
        self.lon0, self.lat0 = lon, lat
        self.mx = M_LAT * math.cos(math.radians(lat))
    def fwd(self, lon, lat):
        return ((lon - self.lon0) * self.mx, (lat - self.lat0) * M_LAT)
    def inv(self, x, y):
        return (self.lon0 + x / self.mx, self.lat0 + y / M_LAT)

def uv_to_en(u, v, rot):
    """模型座標（u 沿正面寬度、v 沿縱深往後）轉成東、北；rot＝v 軸的方位角（順時針度數）。"""
    r = math.radians(rot)
    return (u * math.cos(r) + v * math.sin(r), -u * math.sin(r) + v * math.cos(r))

# ---------------------------------------------------------------
# 道東書院：依空拍原始檔（4.24 cm/px）量測，Wikipedia 確認為四合院
# （門廳、正殿前後兩進、兩廂；前有照牆、泮池）。屋頂燕尾脊為推測。
# 座標單位公尺，原點＝建築群中心，v 軸指向後方（北偏東 11 度）。
# ---------------------------------------------------------------
DAODONG = {
    "id": "daodong", "name": "道東書院", "lon": 120.493721, "lat": 24.111596, "rot": 11,
    "parts": [
        {"type": "hall", "role": "main", "u0": -6.8, "u1": 6.8, "v0": 7.5, "v1": 16.3, "wallH": 5.2, "roofH": 3.4, "axis": "u", "swallow": True},
        {"type": "hall", "role": "side", "u0": -15.3, "u1": -6.8, "v0": 8.2, "v1": 16.0, "wallH": 3.8, "roofH": 2.3, "axis": "u", "swallow": False},
        {"type": "hall", "role": "side", "u0": 6.8, "u1": 15.3, "v0": 8.2, "v1": 16.0, "wallH": 3.8, "roofH": 2.3, "axis": "u", "swallow": False},
        {"type": "hall", "role": "pavilion", "u0": -6.0, "u1": 6.0, "v0": 1.5, "v1": 7.5, "wallH": 4.2, "roofH": 2.2, "axis": "u", "swallow": False, "open": True},
        {"type": "hall", "role": "wing", "u0": -15.3, "u1": -8.6, "v0": -13.5, "v1": 8.2, "wallH": 3.6, "roofH": 2.2, "axis": "v", "swallow": False},
        {"type": "hall", "role": "wing", "u0": 8.6, "u1": 15.3, "v0": -13.5, "v1": 8.2, "wallH": 3.6, "roofH": 2.2, "axis": "v", "swallow": False},
        {"type": "hall", "role": "gate", "u0": -7.0, "u1": 7.0, "v0": -16.3, "v1": -8.5, "wallH": 4.6, "roofH": 3.0, "axis": "u", "swallow": True},
        {"type": "hall", "role": "side", "u0": -15.3, "u1": -7.0, "v0": -16.3, "v1": -13.5, "wallH": 3.4, "roofH": 1.8, "axis": "u", "swallow": False},
        {"type": "hall", "role": "side", "u0": 7.0, "u1": 15.3, "v0": -16.3, "v1": -13.5, "wallH": 3.4, "roofH": 1.8, "axis": "u", "swallow": False},
        # 西側獨立的一棟（空拍左上，紅瓦長條屋）
        {"type": "hall", "role": "side", "u0": -41.7, "u1": -32.5, "v0": -1.7, "v1": 14.7, "wallH": 3.5, "roofH": 2.3, "axis": "v", "swallow": False},
        {"type": "flat", "role": "court", "poly": [[-8.6, -8.5], [8.6, -8.5], [8.6, 1.5], [-8.6, 1.5]]},
        {"type": "flat", "role": "plaza", "poly": [[-13, -30], [13, -30], [13, -16.3], [-13, -16.3]]},
        {"type": "pond", "role": "pond", "cu": 0, "cv": -34.6, "r": 8.5},
        {"type": "wall", "role": "screen", "u0": -9, "u1": 9, "v0": -46.1, "v1": -45.3, "h": 2.6},
    ],
}

def footprint_polys(model, L):
    """模型中有屋頂的部分在地面上的輪廓（經緯度），用來把重複的 OSM 建物拿掉。"""
    o = L.fwd(model["lon"], model["lat"])
    out = []
    for p in model["parts"]:
        if p["type"] not in ("hall", "hip"):
            continue
        pts = []
        for u, v in [(p["u0"], p["v0"]), (p["u1"], p["v0"]), (p["u1"], p["v1"]), (p["u0"], p["v1"])]:
            e, n = uv_to_en(u, v, model["rot"])
            pts.append(L.inv(o[0] + e, o[1] + n))
        out.append(Polygon(pts))
    return out

def hip_model_from_polygon(mid, name, poly_ll, wallH, roofH):
    """日式屋（街長宿舍）：用 OSM 輪廓的最小外接矩形做寄棟（四坡）屋頂。"""
    c = poly_ll.centroid
    L = Local(c.x, c.y)
    poly = Polygon([L.fwd(x, y) for x, y in poly_ll.exterior.coords])
    rect = poly.minimum_rotated_rectangle
    xs = list(rect.exterior.coords)[:4]
    e1 = (xs[1][0] - xs[0][0], xs[1][1] - xs[0][1]); e2 = (xs[2][0] - xs[1][0], xs[2][1] - xs[1][1])
    l1, l2 = math.hypot(*e1), math.hypot(*e2)
    # v 軸取短邊方向（縱深），u 軸是長邊
    vx, vy = (e2 if l1 >= l2 else e1)
    rot = math.degrees(math.atan2(vx, vy)) % 180
    w, d = max(l1, l2), min(l1, l2)
    rc = rect.centroid
    lon, lat = L.inv(rc.x, rc.y)
    return {"id": mid, "name": name, "lon": lon, "lat": lat, "rot": rot,
            "parts": [{"type": "hip", "role": "jp", "u0": -w / 2, "u1": w / 2, "v0": -d / 2, "v1": d / 2,
                       "wallH": wallH, "roofH": roofH, "axis": "u"}]}

ROUNDABOUT_LL = (120.49837, 24.11238)
ROUNDABOUT = {"id": "roundabout", "name": "和美圓環", "lon": 120.49837, "lat": 24.11238, "rot": 0,
              "parts": [{"type": "ring", "role": "ring", "r0": 15.5, "r1": 18.0}]}

def base_road(name):
    return re.sub(r"[一二三四五六七八九十]+段$", "", name)

# 使用者 2026-12-12 指出不存在的建物（落在這些點上的輪廓整個拿掉）
REMOVE_POINTS = [
    (120.4927179, 24.1121405),  # OSM 1287658789，60 m²，空拍是鋪面空地
    (120.4928391, 24.1125436),  # Overture AI 輪廓，空拍是小庭園
]
# 和美高中各棟樓層（OSM id → 樓層）；未列者用預設 4 層，待使用者確認
SCHOOL_FLOORS = {}
SCHOOL_DEFAULT_FLOORS = 4
FLOOR_H = 3.6

class AerialSampler:
    """空拍降解析度圖（UTM 51N 方格）上取樣；經緯度一律經 pyproj 換算。"""
    def __init__(self, png):
        import rasterio
        from pyproj import Transformer
        self.img = np.asarray(Image.open(png).convert("RGBA")).astype(np.float32)
        self.H, self.W = self.img.shape[:2]
        tif = next((Path(__file__).resolve().parent.parent / "data" / "aerial").glob("*.tif"))
        with rasterio.open(tif) as src:
            self.bd = src.bounds
        self.T = Transformer.from_crs(4326, 32651, always_xy=True)
        r, g, b = self.img[..., 0], self.img[..., 1], self.img[..., 2]
        self.exg = (2 * g - r - b) / (r + g + b + 1)
    def px(self, lon, lat):
        x, y = self.T.transform(lon, lat); bd = self.bd
        return int((x - bd.left) / (bd.right - bd.left) * self.W), int((bd.top - y) / (bd.top - bd.bottom) * self.H)
    def rgba(self, lon, lat, r=2):
        px, py = self.px(lon, lat)
        if not (r <= px < self.W - r and r <= py < self.H - r):
            return None
        return self.img[py - r:py + r + 1, px - r:px + r + 1].reshape(-1, 4).mean(0)

def is_panel(c):
    """太陽能板：偏藍、偏暗。"""
    if c is None or c[3] < 200: return False
    r, g, b = c[:3]
    return b > r + 12 and b > g - 4 and (r + g + b) / 3 < 150

def school_model(f, g, sampler):
    c = g.representative_point()
    L = Local(c.x, c.y)
    ring = [L.fwd(x, y) for x, y in g.exterior.coords]
    poly = Polygon(ring)
    area = poly.area
    floors = SCHOOL_FLOORS.get(f["id"], SCHOOL_DEFAULT_FLOORS)
    gym = area > 2000
    # 屋頂太陽能板：在內縮 0.8 m 的屋頂上，每 1.7 × 1.15 m 取樣一次
    inner = poly.buffer(-0.8)
    panels = []
    if not inner.is_empty:
        minx, miny, maxx, maxy = inner.bounds
        for yy in np.arange(miny + .6, maxy, 1.15):
            for xx in np.arange(minx + .85, maxx, 1.7):
                if inner.contains(Point(xx, yy)) and is_panel(sampler.rgba(*L.inv(xx, yy))):
                    panels.append([round(float(xx), 2), round(float(yy), 2)])
    t = poly.buffer(-3).representative_point() if not poly.buffer(-3).is_empty else poly.representative_point()
    return {"id": f"school-{f['id']}", "name": "", "lon": c.x, "lat": c.y, "rot": 0,
            "parts": [{"type": "school", "poly": [[round(x, 2), round(y, 2)] for x, y in ring],
                       "floors": 3 if gym else floors, "floorH": 4.2 if gym else FLOOR_H, "gym": gym,
                       "tower": [round(t.x, 2), round(t.y, 2)], "panels": panels}]}

# ---------------------------------------------------------------
def curate(bld, ways, nodes_named, bbox, sampler):
    """重設地標旗標；回傳 (models, labels, custom_polys)。"""
    lon_c, lat_c = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    L = Local(lon_c, lat_c)
    byname = {}
    for wid, (c, t) in ways.items():
        if t.get("name") and len(c) >= 4 and c[0] == c[-1]:
            byname.setdefault(t["name"], []).append((wid, Polygon(c)))
    removed = [f for f in bld if any(shape(f["geometry"]).contains(Point(*p)) for p in REMOVE_POINTS)]
    bld[:] = [f for f in bld if f not in removed]
    print("removed buildings", [f["id"] for f in removed])
    geoms = [shape(f["geometry"]) for f in bld]
    for f in bld:
        f["properties"]["lm"] = 0
        f["properties"]["custom"] = 0

    labels = []
    def label(name, lon, lat, kind):
        labels.append({"name": name, "lon": round(lon, 7), "lat": round(lat, 7), "kind": kind})

    # 學校：校地範圍內的建物都算地標
    for school in ("和美高中", "和美國小"):
        _, poly = byname[school][0]
        for f, g in zip(bld, geoms):
            if poly.contains(g.representative_point()):
                f["properties"]["lm"] = 1
        c = poly.centroid; label(school, c.x, c.y, "school")
    school_models = []
    _, hs = byname["和美高中"][0]
    for f, g in zip(bld, geoms):
        if hs.contains(g.representative_point()) and f["properties"]["lm"]:
            school_models.append(school_model(f, g, sampler))
            f["properties"]["custom"] = 1

    # 現代建築地標：拉高、換地標色
    def mark_way(wid, name, h, display):
        for f, g in zip(bld, geoms):
            if str(f["id"]) == str(wid):
                f["properties"].update(lm=1, h=h, name=display)
                c = g.centroid; label(display, c.x, c.y, "building"); return True
        return False
    mark_way(406999295, "和美鎮公所", 20, "和美鎮公所")
    mark_way(877717985, "和美郵局", 11, "彰美路郵局")
    # 順天醫院：OSM 只有一個點，取 25 公尺內面積最大的建物（推測，未現場確認）
    sx, sy = nodes_named["順天醫院"]
    p = Point(sx, sy)
    near = [(g.area, f, g) for f, g in zip(bld, geoms) if g.distance(p) * L.mx < 25]
    if near:
        _, f, g = max(near, key=lambda x: x[0])
        f["properties"].update(lm=1, h=18, name="順天醫院")
        c = g.centroid; label("順天醫院", c.x, c.y, "building")

    # 公園、廣場：只標名稱，樹木另外產生
    for park in ("德美公園", "和中廣場"):
        _, poly = byname[park][0]; c = poly.representative_point(); label(park, c.x, c.y, "park")

    # 自製模型：道東書院、街長宿舍、圓環
    models = [DAODONG, ROUNDABOUT] + school_models
    print("school models", len(school_models), "panels", sum(len(m["parts"][0]["panels"]) for m in school_models))
    custom = footprint_polys(DAODONG, L)
    # 街長宿舍：OSM 的「和美街長宿舍」範圍標在庭院裡（2026-12-12 空拍比對），
    # 改用灰瓦主屋本身的建物輪廓（主屋屋頂上取一點去找）
    roof_pt = Point(120.498322, 24.112060)
    jz = next(g for g in geoms if g.contains(roof_pt))
    jmodel = hip_model_from_polygon("jiezhang", "街長宿舍", jz, 3.4, 3.0)
    models.append(jmodel)
    custom += [jz.buffer(0), byname["和美街長宿舍"][0][1]]
    # 道東書院的中庭、前埕也算進去：OSM 在前埕畫了一個不存在的建物
    o = L.fwd(DAODONG["lon"], DAODONG["lat"])
    for p in DAODONG["parts"]:
        if p["type"] == "flat":
            custom.append(Polygon([L.inv(o[0] + e, o[1] + n) for e, n in (uv_to_en(u, v, DAODONG["rot"]) for u, v in p["poly"])]))
    cu = unary_union(custom)
    for f, g in zip(bld, geoms):
        rp = g.representative_point()
        if cu.contains(rp) or cu.intersection(g).area > 0.3 * g.area:
            f["properties"]["custom"] = 1
            f["properties"]["lm"] = 0
    label("道東書院", DAODONG["lon"], DAODONG["lat"], "model")
    label("街長宿舍", jmodel["lon"], jmodel["lat"], "model")
    label("和美圓環", ROUNDABOUT["lon"], ROUNDABOUT["lat"], "place")
    return models, labels, custom, byname

# ---------------------------------------------------------------
def trees(sampler, aerial_corners, regions_ll, exclude_ll, seed=7):
    """在指定範圍內，依空拍判斷植被決定哪裡種樹。藍綠色的跑道、球場不算（2026-12-12 修正）。"""
    (x0, y0), (x1, _), (_, y2) = aerial_corners[0], aerial_corners[1], aerial_corners[2]
    exg, img, W, H, to_px = sampler.exg, sampler.img, sampler.W, sampler.H, sampler.px
    a = img[..., 3]
    region = unary_union(regions_ll); excl = unary_union(exclude_ll) if exclude_ll else None
    L = Local((x0 + x1) / 2, (y0 + y2) / 2)
    minx, miny, maxx, maxy = region.bounds
    step = 3.0
    rng = np.random.default_rng(seed)
    cands = []
    ex, ey = L.fwd(minx, miny); fx, fy = L.fwd(maxx, maxy)
    for yy in np.arange(ey, fy, step):
        for xx in np.arange(ex, fx, step):
            jx, jy = xx + rng.uniform(-1, 1), yy + rng.uniform(-1, 1)
            lon, lat = L.inv(jx, jy)
            pt = Point(lon, lat)
            if not region.contains(pt) or (excl is not None and excl.contains(pt)):
                continue
            px, py = to_px(lon, lat)
            if not (0 <= px < W and 0 <= py < H) or a[py, px] < 200:
                continue
            win = exg[max(0, py - 3):py + 4, max(0, px - 3):px + 4]
            rgb = img[max(0, py - 3):py + 4, max(0, px - 3):px + 4, :3].reshape(-1, 3).mean(0)
            veg = rgb[1] > rgb[2] * 1.08 and rgb[1] > rgb[0] * 1.03   # 綠要明顯大於藍（排除藍綠色球場）
            gstd = img[max(0, py - 3):py + 4, max(0, px - 3):px + 4, 1].std()
            veg = veg and gstd > 9   # 樹冠深淺不一；漆成綠色的地面很均勻
            if win.mean() > 0.07 and veg:
                cands.append((win.mean(), jx, jy, lon, lat))
    cands.sort(reverse=True)
    kept = []
    for score, jx, jy, lon, lat in cands:
        if all((jx - kx) ** 2 + (jy - ky) ** 2 > 4.8 ** 2 for _, kx, ky, _, _ in kept):
            kept.append((score, jx, jy, lon, lat))
    out = [[round(float(lon), 7), round(float(lat), 7), round(float(5 + min(score, 0.25) * 18 + rng.uniform(-0.8, 0.8)), 1)]
           for score, _, _, lon, lat in kept]
    return out

# ---------------------------------------------------------------
def road_labels(roads, bbox):
    """每條有名字的路，每 300 公尺放一個標籤錨點，附上前後各 45 公尺的路徑。"""
    L = Local((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
    groups = {}
    for f in roads:
        p = f["properties"]
        if not p["name"] or p["kind"] in ("footway", "path", "service", "waterway", "track"):
            continue
        groups.setdefault(p["name"], []).append(LineString([L.fwd(*c) for c in f["geometry"]["coordinates"]]))
    out, totals = [], {}
    for name, lines in groups.items():
        merged = linemerge(lines)
        parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        base = base_road(name)
        for ln in parts:
            totals[base] = totals.get(base, 0) + ln.length
            if ln.length < 70:
                continue
            anchors = [ln.length / 2] if ln.length < 380 else list(np.arange(150, ln.length - 60, 300))
            for s in anchors:
                seg = substring(ln, max(0, s - 45), min(ln.length, s + 45))
                n = max(2, int(seg.length / 6))
                pts = [seg.interpolate(i / (n - 1), normalized=True) for i in range(n)]
                out.append({"name": name, "base": base,
                            "path": [[round(v, 7) for v in L.inv(pt.x, pt.y)] for pt in pts]})
    order = sorted(totals, key=lambda k: -totals[k])
    return {"roads": [{"base": b, "length": round(totals[b])} for b in order], "labels": out}
