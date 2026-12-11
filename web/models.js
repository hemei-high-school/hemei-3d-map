// 自製 3D 地標：道東書院（閩式，曲線屋面＋燕尾脊）、街長宿舍（日式四坡屋頂）、
// 和美圓環（地面色環）、樹木。全部用程式產生幾何，不需要外部 3D 模型檔。
//
// 座標：場景以 origin 經緯度為原點，x＝東、y＝北、z＝上，單位公尺。
// 每個模型有自己的 u（正面寬度）/ v（縱深往後）座標，rot＝v 軸方位角（順時針度數）。
import * as THREE from 'https://unpkg.com/three@0.170.0/build/three.module.js';

const M_LAT = 111320;

export const PALETTES = {
  clay:   { schoolWall:'#e9a886', schoolTrim:'#d98f6c', schoolRoof:'#ece3d6', panel:'#6d7c93', tower:'#e4c3ae', wall:'#f4f0e8', roof:'#d98f6c', ridge:'#b9714f', base:'#e2dbcf', court:'#e9e0d2', plaza:'#e4d8c6', pond:'#bcd0d4', column:'#ece5da', jpWall:'#f4f0e8', jpRoof:'#9ea4a7', jpRidge:'#7f8588', leaf:'#c6d1b6', trunk:'#cfc3b0', ring:'#da9068', edges:false },
  street: { schoolWall:'#efe2cd', schoolTrim:'#c8553d', schoolRoof:'#dcd6cc', panel:'#3f5878', tower:'#e2d5c1', wall:'#b55a42', roof:'#cf6b4c', ridge:'#86392a', base:'#cfc4b3', court:'#c98e74', plaza:'#d29a7e', pond:'#6f9c8f', column:'#8e3b2c', jpWall:'#ddd3c1', jpRoof:'#5d6368', jpRidge:'#3f4448', leaf:'#7aa865', trunk:'#7b5f45', ring:'#c8553d', edges:false },
  sketch: { schoolWall:'#efc7aa', schoolTrim:'#d98a6a', schoolRoof:'#f1e6d0', panel:'#7d8ea6', tower:'#ecd5bd', wall:'#e2a487', roof:'#d98a6a', ridge:'#a45a43', base:'#e9dcc1', court:'#e6c3a6', plaza:'#e9c9ac', pond:'#9fc3c9', column:'#b06a50', jpWall:'#efe2c8', jpRoof:'#8e949a', jpRidge:'#6d7277', leaf:'#a9c98f', trunk:'#9b7b5c', ring:'#d98a6a', edges:true, ink:'#4a3926' },
};

export function createModelLayer(map, data, origin) {
  const mats = {};
  const mat = role => mats[role] ||= new THREE.MeshLambertMaterial({ color:'#ffffff', side:THREE.DoubleSide,
    map: role === 'schoolWall' ? texFacadeRef.v : role === 'schoolWallGym' ? texGymRef.v : null });
  const texFacadeRef = {}, texGymRef = {};
  const edgeMat = new THREE.LineBasicMaterial({ color:'#4a3926', transparent:true, opacity:.85 });
  const edges = [];
  const root = new THREE.Group();
  const mx = M_LAT * Math.cos(origin[1] * Math.PI / 180);
  const toScene = (lon, lat) => [(lon - origin[0]) * mx, (lat - origin[1]) * M_LAT];

  function addMesh(parent, geom, role, withEdges = true) {
    const m = new THREE.Mesh(geom, mat(role)); parent.add(m);
    if (withEdges) { const e = new THREE.LineSegments(new THREE.EdgesGeometry(geom, 28), edgeMat); e.visible = false; m.add(e); edges.push(e); }
    return m;
  }

  // ---------- 學校大樓立面紋理：一格＝一個柱距（4 m）× 一層樓 ----------
  // 灰階貼圖，實際顏色由材質顏色染上，所以換風格時只要改材質顏色
  function facadeTexture(gym) {
    const c = document.createElement('canvas'); c.width = 128; c.height = 128;
    const g = c.getContext('2d');
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, 128, 128);
    if (gym) {
      // 體育館：細長直條窗＋上方通風帶
      g.fillStyle = '#9a9a9a'; for (let x = 10; x < 128; x += 32) g.fillRect(x, 30, 12, 80);
      g.fillStyle = '#bdbdbd'; g.fillRect(0, 8, 128, 10);
    } else {
      g.fillStyle = '#efefef'; g.fillRect(0, 0, 128, 20);            // 樑
      g.fillStyle = '#a9b1b8'; g.fillRect(12, 26, 104, 58);          // 窗帶（玻璃）
      g.fillStyle = '#ffffff'; for (const x of [45, 81]) g.fillRect(x, 26, 3, 58);  // 窗框
      g.fillStyle = '#dcdcdc'; g.fillRect(0, 92, 128, 5);            // 走廊欄杆頂
      g.fillStyle = '#e4e4e4'; g.fillRect(0, 123, 128, 5);           // 樓板
    }
    const t = new THREE.CanvasTexture(c);
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    return t;
  }
  texFacadeRef.v = facadeTexture(false); texGymRef.v = facadeTexture(true);

  function school(p) {
    const g = new THREE.Group();
    const pts = p.poly.slice(0, -1), H = p.floors * p.floorH, par = 1.1, bay = 4;
    // 外牆（貼立面紋理）與女兒牆
    const wp = [], wu = [], pp = [];
    let s0 = 0;
    for (let i = 0; i < pts.length; i++) {
      const [ax, ay] = pts[i], [bx, by] = pts[(i + 1) % pts.length];
      const len = Math.hypot(bx - ax, by - ay), s1 = s0 + len;
      const u0 = s0 / bay, u1 = s1 / bay, v1 = p.floors;
      wp.push(ax, ay, 0, bx, by, 0, bx, by, H, ax, ay, 0, bx, by, H, ax, ay, H);
      wu.push(u0, 0, u1, 0, u1, v1, u0, 0, u1, v1, u0, v1);
      pp.push(ax, ay, H, bx, by, H, bx, by, H + par, ax, ay, H, bx, by, H + par, ax, ay, H + par);
      s0 = s1;
    }
    const wg = new THREE.BufferGeometry();
    wg.setAttribute('position', new THREE.Float32BufferAttribute(wp, 3));
    wg.setAttribute('uv', new THREE.Float32BufferAttribute(wu, 2)); wg.computeVertexNormals();
    const wm = addMesh(g, wg, p.gym ? 'schoolWallGym' : 'schoolWall');
    const pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.Float32BufferAttribute(pp, 3)); pg.computeVertexNormals();
    addMesh(g, pg, 'schoolTrim', false);
    // 屋頂面
    const shape = new THREE.Shape(pts.map(([x, y]) => new THREE.Vector2(x, y)));
    const rg = new THREE.ShapeGeometry(shape); rg.translate(0, 0, H + .05); addMesh(g, rg, 'schoolRoof', false);
    // 樓梯間（屋突）
    if (!p.gym) { const tb = new THREE.BoxGeometry(5, 4.5, 3.2); tb.translate(p.tower[0], p.tower[1], H + 1.6); addMesh(g, tb, 'tower'); }
    // 太陽能板（依空拍位置），略朝南傾斜
    if (p.panels.length) {
      const pgeo = new THREE.BoxGeometry(1.6, 1.0, .06); pgeo.rotateX(-.2);
      const im = new THREE.InstancedMesh(pgeo, mat('panel'), p.panels.length), o = new THREE.Object3D();
      p.panels.forEach(([x, y], i) => { o.position.set(x, y, H + .55); o.updateMatrix(); im.setMatrixAt(i, o.matrix); });
      g.add(im);
    }
    return g;
  }

  // ---------- 閩式殿宇：ridge 沿 x 的標準形，再依 axis 旋轉 ----------
  function hall(p) {
    const g = new THREE.Group();
    const alongU = p.axis === 'u';
    const len = alongU ? p.u1 - p.u0 : p.v1 - p.v0, dep = alongU ? p.v1 - p.v0 : p.u1 - p.u0;
    const a = len / 2, b = dep / 2, base = 0.45, z0 = base + p.wallH, rh = p.roofH;
    g.position.set((p.u0 + p.u1) / 2, (p.v0 + p.v1) / 2, 0);
    if (!alongU) g.rotation.z = Math.PI / 2;
    // 台基
    const bg = new THREE.BoxGeometry(len + .8, dep + .8, base); bg.translate(0, 0, base / 2); addMesh(g, bg, 'base', false);
    // 牆身或柱子
    if (p.open) {
      for (const sx of [-1, -1/3, 1/3, 1]) for (const sy of [-1, 1]) {
        const c = new THREE.CylinderGeometry(.18, .2, p.wallH, 8); c.rotateX(Math.PI / 2); c.translate(sx * (a - .3), sy * (b - .3), base + p.wallH / 2);
        addMesh(g, c, 'column', false);
      }
    } else {
      const w = new THREE.BoxGeometry(len, dep, p.wallH); w.translate(0, 0, base + p.wallH / 2); addMesh(g, w, 'wall');
    }
    // 曲面屋頂：兩坡、內凹，兩端起翹（燕尾脊的殿起翹更大）
    const oh = .7, ex = .25, NX = 18, NT = 5, curve = p.swallow ? 1.1 : .45;
    const zAt = (x, t) => z0 + rh * Math.pow(t, 1.5) + curve * Math.pow(Math.min(1, Math.abs(x) / a), 4) * (.35 + .65 * t * t);
    const pos = [], idx = [];
    for (const side of [-1, 1]) {
      const start = pos.length / 3;
      for (let j = 0; j <= NT; j++) for (let i = 0; i <= NX; i++) {
        const x = -a - ex + (2 * (a + ex)) * i / NX, t = j / NT, y = side * (b + oh) * (1 - t);
        pos.push(x, y, zAt(x, t));
      }
      for (let j = 0; j < NT; j++) for (let i = 0; i < NX; i++) {
        const k = start + j * (NX + 1) + i;
        idx.push(k, k + 1, k + NX + 1, k + 1, k + NX + 2, k + NX + 1);
      }
    }
    const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); rg.setIndex(idx); rg.computeVertexNormals();
    addMesh(g, rg, 'roof');
    // 山牆（硬山）三角形
    if (!p.open) for (const sx of [-1, 1]) {
      const tg = new THREE.BufferGeometry();
      tg.setAttribute('position', new THREE.Float32BufferAttribute([sx * a, -b, z0, sx * a, b, z0, sx * a, 0, zAt(a, 1) - .05], 3));
      tg.computeVertexNormals(); addMesh(g, tg, 'wall', false);
    }
    // 屋脊
    const segs = 14;
    for (let i = 0; i < segs; i++) {
      const xa = -a - ex + 2 * (a + ex) * i / segs, xb = -a - ex + 2 * (a + ex) * (i + 1) / segs;
      const za = zAt(xa, 1), zb = zAt(xb, 1), l = Math.hypot(xb - xa, zb - za);
      const r = new THREE.BoxGeometry(l + .02, .45, .5);
      r.rotateY(-Math.atan2(zb - za, xb - xa)); r.translate((xa + xb) / 2, 0, (za + zb) / 2 + .2);
      addMesh(g, r, 'ridge', false);
    }
    // 燕尾：脊的兩端各分叉成兩支往上翹
    if (p.swallow) for (const sx of [-1, 1]) {
      const xe = sx * (a + ex), ze = zAt(xe, 1) + .2;
      for (const fy of [-1, 1]) {
        const f = new THREE.BoxGeometry(1.9, .22, .3);
        f.translate(.95, 0, 0);
        f.rotateY(-0.62);                    // 往上翹
        f.rotateZ(fy * 0.38);                // 左右分叉
        if (sx < 0) f.rotateZ(Math.PI);
        f.translate(xe, 0, ze);
        addMesh(g, f, 'ridge', false);
      }
    }
    return g;
  }

  // ---------- 日式四坡屋（寄棟） ----------
  function hip(p) {
    const g = new THREE.Group();
    const len = p.u1 - p.u0, dep = p.v1 - p.v0, a = len / 2, b = dep / 2, base = .5, z0 = base + p.wallH, z1 = z0 + p.roofH, oh = .9;
    g.position.set((p.u0 + p.u1) / 2, (p.v0 + p.v1) / 2, 0);
    const bg = new THREE.BoxGeometry(len + .4, dep + .4, base); bg.translate(0, 0, base / 2); addMesh(g, bg, 'base', false);
    const w = new THREE.BoxGeometry(len, dep, p.wallH); w.translate(0, 0, base + p.wallH / 2); addMesh(g, w, 'jpWall');
    const A = a + oh, B = b + oh, r = Math.max(0, a - b);
    const P = [[-A, -B, z0], [A, -B, z0], [A, B, z0], [-A, B, z0], [-r, 0, z1], [r, 0, z1]];
    const F = [[0, 1, 5], [0, 5, 4], [2, 3, 4], [2, 4, 5], [1, 2, 5], [3, 0, 4]];
    const pos = []; for (const f of F) for (const k of f) pos.push(...P[k]);
    const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); rg.computeVertexNormals();
    addMesh(g, rg, 'jpRoof');
    const ridge = new THREE.BoxGeometry(2 * r + .4, .35, .35); ridge.translate(0, 0, z1 + .1); addMesh(g, ridge, 'jpRidge', false);
    return g;
  }

  function flat(p, role) {
    const s = new THREE.Shape(p.poly.map(([u, v]) => new THREE.Vector2(u, v)));
    const geo = new THREE.ShapeGeometry(s); geo.translate(0, 0, .1); return addMesh(new THREE.Group(), geo, role, false).parent;
  }
  function pond(p) {
    const g = new THREE.Group(); g.position.set(p.cu, p.cv, 0);
    const half = (r, z) => { const s = new THREE.Shape(); s.moveTo(-r, 0); s.lineTo(r, 0); s.absarc(0, 0, r, 0, -Math.PI, true); const geo = new THREE.ShapeGeometry(s, 24); geo.translate(0, 0, z); return geo; };
    addMesh(g, half(p.r + .6, .14), 'base', false); addMesh(g, half(p.r, .2), 'pond', false);
    return g;
  }
  function wall(p) {
    const g = new THREE.Group(), len = p.u1 - p.u0, dep = p.v1 - p.v0;
    const w = new THREE.BoxGeometry(len, dep, p.h); w.translate((p.u0 + p.u1) / 2, (p.v0 + p.v1) / 2, p.h / 2); addMesh(g, w, 'wall');
    const c = new THREE.BoxGeometry(len + .5, dep + .7, .35); c.translate((p.u0 + p.u1) / 2, (p.v0 + p.v1) / 2, p.h + .15); addMesh(g, c, 'roof', false);
    return g;
  }
  function ring(p) {
    const geo = new THREE.RingGeometry(p.r0, p.r1, 72); geo.translate(0, 0, .25);
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color:'#c8553d', transparent:true, opacity:.6, side:THREE.DoubleSide, depthWrite:false }));
    m.userData.ring = true; return m;
  }

  for (const model of data.models) {
    const grp = new THREE.Group();
    const [x, y] = toScene(model.lon, model.lat);
    grp.position.set(x, y, 0); grp.rotation.z = -model.rot * Math.PI / 180;
    for (const p of model.parts) {
      if (p.type === 'hall') grp.add(hall(p));
      else if (p.type === 'hip') grp.add(hip(p));
      else if (p.type === 'flat') grp.add(flat(p, p.role));
      else if (p.type === 'pond') grp.add(pond(p));
      else if (p.type === 'wall') grp.add(wall(p));
      else if (p.type === 'ring') grp.add(ring(p));
      else if (p.type === 'school') grp.add(school(p));
    }
    root.add(grp);
  }

  // ---------- 樹 ----------
  const n = data.trees.length;
  const canopyG = new THREE.IcosahedronGeometry(1, 1), trunkG = new THREE.CylinderGeometry(.14, .2, 1, 6); trunkG.rotateX(Math.PI / 2);
  const canopy = new THREE.InstancedMesh(canopyG, mat('leaf'), n), trunk = new THREE.InstancedMesh(trunkG, mat('trunk'), n);
  const o = new THREE.Object3D();
  data.trees.forEach(([lon, lat, h], i) => {
    const [x, y] = toScene(lon, lat), r = .32 * h;
    o.position.set(x, y, h - r * .9); o.scale.set(r, r, r * .85); o.rotation.set(0, 0, i); o.updateMatrix(); canopy.setMatrixAt(i, o.matrix);
    const th = Math.max(1, h - r * 1.5);
    o.position.set(x, y, th / 2); o.scale.set(1, 1, th); o.rotation.set(0, 0, 0); o.updateMatrix(); trunk.setMatrixAt(i, o.matrix);
  });
  root.add(canopy, trunk);

  // ---------- 接上 MapLibre ----------
  const scene = new THREE.Scene(); scene.add(root);
  scene.add(new THREE.AmbientLight(0xffffff, 1.55));
  const sun = new THREE.DirectionalLight(0xffffff, 1.9); sun.position.set(-60, -90, 140); scene.add(sun);
  const mc = maplibregl.MercatorCoordinate.fromLngLat(origin, 0), s = mc.meterInMercatorCoordinateUnits();
  const localToMerc = new THREE.Matrix4().makeTranslation(mc.x, mc.y, mc.z).scale(new THREE.Vector3(s, -s, s));
  let renderer, camera = new THREE.Camera();

  const layer = {
    id:'models3d', type:'custom', renderingMode:'3d',
    onAdd(m, gl) { renderer = new THREE.WebGLRenderer({ canvas:m.getCanvas(), context:gl, antialias:true }); renderer.autoClear = false; },
    render(gl, args) {
      if (!root.visible) return;
      const arr = args?.defaultProjectionData?.mainMatrix || args?.modelViewProjectionMatrix || args;
      camera.projectionMatrix = new THREE.Matrix4().fromArray(arr).multiply(localToMerc);
      renderer.resetState();
      renderer.setViewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
      renderer.render(scene, camera);
    },
  };

  return {
    layer,
    setStyle(key, heightK) {
      const pal = PALETTES[key];
      root.visible = !!pal;
      if (pal) {
        for (const [role, m] of Object.entries(mats)) if (pal[role]) m.color.set(pal[role]);
        if (mats.schoolWallGym) mats.schoolWallGym.color.set(pal.schoolWall);
        edges.forEach(e => e.visible = pal.edges); edgeMat.color.set(pal.ink || '#4a3926');
      }
      root.scale.z = Math.max(.02, heightK);
      map.triggerRepaint();
    },
  };
}
