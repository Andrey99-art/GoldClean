// Full-page hero: the Blender-authored Gold Clean 3D logo with the broom/spray
// cleaning loop (act 1) and a gold-edged map of Warsaw and its powiats,
// district sparkles and every served town from the DB
// (act 2), driven by scroll. Progressive enhancement: only runs with WebGL +
// motion allowed; else the static logo shows. City outline is stylized.
import * as THREE from 'three';
import { RoomEnvironment } from './vendor/three/environments/RoomEnvironment.js';
import { GLTFLoader } from './vendor/three/loaders/GLTFLoader.js';
import { MeshoptDecoder } from './vendor/three/libs/meshopt_decoder.module.js';
import { METRO_OUTLINE } from './metro-outline.js';

function makeGltfLoader() {
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    return loader;
}

// Единый формат цены во всём сайте: целые злотые без копеек («220 zł»),
// дробные — с запятой («204,80 zł»), никогда с точкой. toFixed(2) даёт
// точку и хвост «.00», из-за чего одна и та же услуга показывалась как
// 219 / 220 / 219,99 в разных местах.
function fmtPLN(value) {
    const n = Math.round(Number(value) * 100) / 100;
    return Number.isInteger(n) ? `${n} zł` : `${n.toFixed(2).replace('.', ',')} zł`;
}

// Touch devices get a lighter scene: lower DPR cap, no MSAA, fewer particles.
const IS_COARSE = window.matchMedia('(pointer: coarse)').matches;
const MAX_DPR = IS_COARSE ? 1 : 2;
const MIN_DPR = IS_COARSE ? 0.7 : 1;
const DPR_STEP = IS_COARSE ? 0.15 : 0.25;
const SLOW_FRAME = IS_COARSE ? 0.022 : 0.028;
const FAST_FRAME = IS_COARSE ? 0.0155 : 0.0175;
const GOLD = 0xD4BC5E;
const PARTICLES = IS_COARSE ? 72 : 220;
const SWAY = 0.4;
const BOB = 0.1;
// Телефонная вёрстка — тот же брейкпоинт, что @media (max-width:768px) в
// emblem.css; один MediaQueryList на fitLogo() и сдвиги логотипа в animate().
const PHONE_LAYOUT = window.matchMedia('(max-width: 768px)');
// Доля видимой высоты сцены под логотип: на телефоне нижняя часть первого
// экрана — фото-лента с H1 и CTA, и логотип обязан закончиться выше неё.
const LOGO_FIT_H_DESKTOP = 0.6;
const LOGO_FIT_H_PHONE = 0.4;
// Подъём логотипа на телефонах, в мировых единицах (видимая высота при z=6
// ≈ 4.97, т.е. 0.7 ≈ 14% vh). Камера стоит на y=0.2, поэтому без подъёма
// центр логотипа попадает на ~54% vh и даже при доле 0.4 низ слова CLEAN
// (с амплитудой BOB ±2% vh) опускается до ~76% vh — прямо на H1 (~72% vh).
// С подъёмом центр на ~40% vh, низ ~62% vh, а верх фото-ленты даже при самом
// длинном абзаце остаётся ниже ~64% vh.
const PHONE_LOGO_LIFT = 0.7;
const SPRAY_MAX = IS_COARSE ? 220 : 750;
const SPRAY_RATE = IS_COARSE ? 240 : 700;
// Bottle tilt window inside the 18 s Blender loop — mist only in this window.
const SPRAY_START = 13.1;
const SPRAY_END = 15.2;
// Окно растворения 3D-сцены на выходе из акта, в долях wipe (0..1): сцена
// полностью исчезает при wipe = DISSOLVE_START + DISSOLVE_SPAN. Прежнее окно
// (0.1…0.8) затягивало выход: полупрозрачный canvas слишком долго висел над
// тёмным фоном stage, и на телефоне путь от CTA до калькулятора читался как
// «большая пустая тёмная зона» (жалоба клиента). Фейд укорочен: к wipe=0.5.
const DISSOLVE_START = 0.05;
const DISSOLVE_SPAN = 0.45;

// Real Warsaw city boundary (geoBoundaries POL ADM2, simplified + decimated).
const WARSAW_CITY = [[20.915,52.354],[20.912,52.353],[20.925,52.340],[20.925,52.329],[20.922,52.324],[20.913,52.322],[20.911,52.324],[20.908,52.322],[20.907,52.323],[20.895,52.321],[20.888,52.313],[20.876,52.315],[20.881,52.309],[20.876,52.299],[20.876,52.280],[20.881,52.280],[20.879,52.265],[20.864,52.250],[20.891,52.247],[20.894,52.242],[20.890,52.232],[20.880,52.232],[20.873,52.229],[20.873,52.226],[20.875,52.225],[20.875,52.217],[20.872,52.215],[20.871,52.209],[20.855,52.206],[20.852,52.201],[20.853,52.197],[20.857,52.191],[20.856,52.188],[20.867,52.191],[20.867,52.182],[20.898,52.183],[20.899,52.184],[20.915,52.186],[20.911,52.180],[20.919,52.177],[20.919,52.171],[20.925,52.168],[20.924,52.166],[20.938,52.160],[20.954,52.156],[20.954,52.153],[20.958,52.150],[20.978,52.143],[20.985,52.139],[20.980,52.133],[20.980,52.128],[20.983,52.124],[20.989,52.124],[20.985,52.120],[20.986,52.118],[20.987,52.116],[20.984,52.112],[20.987,52.111],[20.984,52.106],[20.987,52.105],[20.987,52.104],[21.018,52.104],[21.019,52.106],[21.036,52.106],[21.044,52.113],[21.080,52.098],[21.089,52.104],[21.104,52.106],[21.100,52.108],[21.110,52.113],[21.109,52.114],[21.116,52.119],[21.123,52.120],[21.127,52.126],[21.130,52.127],[21.132,52.123],[21.135,52.123],[21.140,52.133],[21.150,52.140],[21.154,52.140],[21.153,52.143],[21.165,52.145],[21.176,52.147],[21.176,52.148],[21.188,52.151],[21.189,52.149],[21.215,52.152],[21.235,52.159],[21.249,52.153],[21.247,52.152],[21.256,52.147],[21.262,52.152],[21.254,52.157],[21.260,52.162],[21.263,52.167],[21.271,52.169],[21.268,52.170],[21.267,52.173],[21.271,52.172],[21.270,52.174],[21.260,52.183],[21.265,52.186],[21.240,52.196],[21.243,52.199],[21.251,52.202],[21.249,52.204],[21.249,52.207],[21.254,52.209],[21.262,52.210],[21.250,52.223],[21.250,52.232],[21.254,52.235],[21.255,52.239],[21.249,52.237],[21.239,52.236],[21.238,52.245],[21.254,52.246],[21.255,52.253],[21.252,52.253],[21.250,52.263],[21.190,52.256],[21.179,52.257],[21.184,52.260],[21.185,52.266],[21.171,52.277],[21.172,52.289],[21.169,52.291],[21.164,52.290],[21.161,52.286],[21.149,52.279],[21.105,52.274],[21.100,52.285],[21.099,52.286],[21.096,52.286],[21.084,52.303],[21.086,52.303],[21.078,52.322],[21.090,52.324],[21.085,52.337],[21.082,52.337],[21.081,52.343],[21.086,52.344],[21.082,52.354],[21.079,52.354],[21.074,52.367],[21.061,52.366],[21.061,52.363],[21.054,52.363],[21.049,52.362],[21.049,52.364],[21.045,52.364],[21.031,52.362],[21.028,52.365],[21.023,52.357],[21.014,52.356],[21.009,52.357],[21.006,52.364],[20.995,52.362],[20.992,52.363],[20.978,52.359],[20.971,52.359],[20.966,52.368],[20.954,52.368],[20.952,52.366],[20.944,52.366],[20.939,52.362],[20.935,52.363],[20.939,52.358],[20.934,52.360],[20.931,52.358],[20.924,52.360],[20.923,52.357],[20.915,52.354]];
// Decorative district sparkles (not clickable — the DB has one Warszawa row).
const DISTRICTS = [
    ['Śródmieście', 21.01, 52.229], ['Mokotów', 21.02, 52.19], ['Wola', 20.97, 52.23],
    ['Praga-Północ', 21.04, 52.255], ['Ursynów', 21.04, 52.14], ['Żoliborz', 20.99, 52.27],
    ['Bemowo', 20.91, 52.25], ['Białołęka', 21.20, 52.32], ['Wilanów', 21.09, 52.13],
    ['Bielany', 21.05, 52.31], ['Targówek', 21.09, 52.29], ['Ochota', 20.98, 52.19],
];
const stage = document.getElementById('emblem-stage');
const canvas = document.getElementById('emblem-canvas');
const copy1 = document.getElementById('emblem-copy-1');
const copy2 = document.getElementById('emblem-copy-2');
const hint = document.querySelector('.emblem-hint');
const footerEl = document.querySelector('.emblem-footer');
const townCard = document.getElementById('emblem-town-card');
const townName = document.getElementById('emblem-town-name');
const townCharge = document.getElementById('emblem-town-charge');
const townClose = document.getElementById('emblem-town-close');
const townCalc = document.getElementById('emblem-town-calc');
const townQuoteBtn = document.getElementById('emblem-town-quote');
const quoteForm = document.getElementById('emblem-quote');
const quoteClose = document.getElementById('emblem-quote-close');
const quoteTown = document.getElementById('emblem-quote-town');
const quoteMsg = document.getElementById('emblem-quote-msg');
const calcDrawer = document.getElementById('emblem-calc');
const calcClose = document.getElementById('emblem-calc-close');
const calcRooms = document.getElementById('emblem-calc-rooms');
const calcBath = document.getElementById('emblem-calc-bath');
const calcSqm = document.getElementById('emblem-calc-sqm');
const calcWindows = document.getElementById('emblem-calc-windows');
const calcRoomsWrap = document.getElementById('emblem-calc-rooms-wrap');
const calcBathWrap = document.getElementById('emblem-calc-bath-wrap');
const calcSqmWrap = document.getElementById('emblem-calc-sqm-wrap');
const calcSum = document.getElementById('emblem-calc-sum');
const calcBreakdown = document.getElementById('emblem-calc-breakdown');
const calcMsg = document.getElementById('emblem-calc-msg');
const calcBook = document.getElementById('emblem-calc-book');
const calcTownSelect = document.getElementById('emblem-calc-town');
const calcTownMsg = document.getElementById('emblem-calc-town-msg');
const heroCta = document.getElementById('emblem-hero-cta');
const heroOrder = document.getElementById('emblem-hero-order');
const leadPopupEl = document.getElementById('leadPopup');
let footerVisible = false;
let pickedCity = null;
let selectedCity = null, selRing = null, warsawCityRef = null;
let wipeNow = 0;
let calcTimer = null;
let calcPrice = null;
let calcAutoClosed = false;
let calcClosedStep = 1;
let calcFromHero = false;
const tip = document.getElementById('emblem-city-tip');
const mapLabel = document.getElementById('emblem-map-label');
const pickerEl = document.getElementById('emblem-picker');
const pickerInput = document.getElementById('emblem-picker-input');
const pickerList = document.getElementById('emblem-picker-list');
const pickerMsg = document.getElementById('emblem-picker-msg');
const geoBtn = document.getElementById('emblem-geo');
const zoomEl = document.getElementById('emblem-zoom');
const townLabelsEl = document.getElementById('emblem-town-labels');
const cabinetBtn = document.getElementById('emblem-cabinet-btn');
const cabinetPanel = document.getElementById('emblem-cabinet');
const menuBtn = document.getElementById('emblem-menu-btn');
const menuPanel = document.getElementById('emblem-menu');
const wipeEl = document.getElementById('emblem-wipe');
const heroEl = document.querySelector('.hero-section');
// Embedded in the homepage the site chrome stays; standalone /emblem/ hides it.
const embedded = stage.dataset.embedded === '1';
const coarsePointer = window.matchMedia('(pointer: coarse)').matches;

// The DB city list comes from the server (data-cities: name, surcharge and
// coordinates when known). Towns without coordinates stay in the picker/card
// but are not drawn on the map instead of silently disappearing.
const CITIES = (JSON.parse(stage.dataset.cities || '[]'))
    .map((c) => ({
        name: c.name,
        charge: Number(c.charge) || 0,
        lon: typeof c.lon === 'number' ? c.lon : null,
        lat: typeof c.lat === 'number' ? c.lat : null,
        isWarsaw: c.name === 'Warszawa',
    }))
    .filter((c) => c.name);
const MAP_CITIES = CITIES.filter((c) => c.lon !== null && c.lat !== null);

// GTM dataLayer events (no-ops until consent lets GTM load).
function track(event, params) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push(Object.assign({ event }, params));
}

function webglAvailable() {
    const probe = document.createElement('canvas');
    // capability probe: null context = no WebGL, not an error to surface
    return !!(probe.getContext('webgl2') || probe.getContext('webgl'));
}
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

let renderer, scene, camera, clock, coin, map, glow, motes, mixer, spray;
let running = true;
let animTime = 0;
let scrollT = 0;
let spinVel = 0, dragYaw = 0, dragging = false, dragMoved = false, lastX = 0, lastY = 0;
let dragAxis = null, dragPointerType = 'mouse', dragStartX = 0, dragStartY = 0;
let mapYaw = 0, mapYawVel = 0, userZoom = 1.0, zoomTarget = 1.0;
let placedCities = [];
let markersRequested = false;
// Slow/save-data connections get landmarks only as the map actually appears.
const slowConnection = (() => {
    const c = navigator.connection || {};
    return !!(c.saveData || /(^|-)2g$/.test(c.effectiveType || ''));
})();
const markerScrollTrigger = slowConnection ? 0.3 : 0.05;
let baseDpr = 1, renderDpr = 1, frameTime = 1 / 60, qualityClock = 0;
const activePointers = new Map();
let pinchDist = 0;
const mouse = { x: 0, y: 0 };
const tilt = { x: 0, y: 0 };
const rings = [];
const hitDots = [];
let raycaster, pointer;
let coinMats = [], mapMats = [], beacon = null, markerTemplate = null;

// City-scale projection fitted to the whole metro: centre (20.97, 52.215),
// ~5.6 world units per degree so every served town stays in frame.
function m2(lon, lat) { return new THREE.Vector2((lon - 20.97) * 5.6, (lat - 52.215) * 5.6); }

// Warsaw-city polygon in map units, for grounding markers on the raised city slab
// vs the surrounding powiat base.
const WARSAW_CITY_XY = WARSAW_CITY.map(([lon, lat]) => { const p = m2(lon, lat); return [p.x, p.y]; });
function pointInPoly(px, py, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
        const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
        if ((yi > py) !== (yj > py) && (px < (xj - xi) * (py - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
}

function glowTexture() {
    const c = document.createElement('canvas');
    c.width = c.height = 256;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
    g.addColorStop(0, 'rgba(212,188,94,0.5)');
    g.addColorStop(0.4, 'rgba(212,188,94,0.16)');
    g.addColorStop(1, 'rgba(212,188,94,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 256, 256);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
}

// Round soap-bubble sprite — bubbles read as "cleaning", square points do not.
function bubbleTexture() {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 30);
    g.addColorStop(0, 'rgba(255,250,235,0.95)');
    g.addColorStop(0.55, 'rgba(212,188,94,0.30)');
    g.addColorStop(0.86, 'rgba(212,188,94,0.45)');
    g.addColorStop(1, 'rgba(212,188,94,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(32, 32, 30, 0, Math.PI * 2);
    ctx.fill();
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
}

// Brushed-metal detail texture: fine anisotropic streaks + grain, used as a roughness
// variation map and a faint bump so gold reads as real metal, not flat colour.
function goldDetailMaps() {
    const c = document.createElement('canvas');
    c.width = c.height = 256;
    const ctx = c.getContext('2d');
    const img = ctx.createImageData(256, 256);
    for (let y = 0; y < 256; y++) {
        for (let x = 0; x < 256; x++) {
            const i = (y * 256 + x) * 4;
            const streak = Math.sin((y + Math.sin(x * 0.05) * 6) * 0.9) * 18;
            const grain = (Math.random() - 0.5) * 26;
            const v = Math.max(0, Math.min(255, 128 + streak + grain));
            img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
            img.data[i + 3] = 255;
        }
    }
    ctx.putImageData(img, 0, 0);
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(3, 3);
    tex.anisotropy = 8;
    return tex;
}

function buildMotes() {
    const pos = new Float32Array(PARTICLES * 3);
    for (let i = 0; i < PARTICLES; i++) {
        const r = 2.4 + Math.random() * 3.5;
        const th = Math.random() * Math.PI * 2;
        const ph = Math.acos(2 * Math.random() - 1);
        pos[i * 3] = r * Math.sin(ph) * Math.cos(th);
        pos[i * 3 + 1] = r * Math.cos(ph) * 0.6;
        pos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    return new THREE.Points(geo, new THREE.PointsMaterial({
        map: bubbleTexture(), color: 0xffffff, size: 0.08,
        transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending,
        depthWrite: false, sizeAttenuation: true,
    }));
}

function collectMats(root, list) {
    root.traverse((o) => {
        if (o.material) { o.material.transparent = true; list.push(o.material); }
    });
}

function buildLogo(gltf) {
    const group = new THREE.Group();
    const model = gltf.scene;
    group.add(model);
    // The GLB carries one 8 s clip per animated node; one mixer plays them
    // together, so the broom sweep, the spray and the sparkles stay in sync.
    mixer = new THREE.AnimationMixer(model);
    gltf.animations.forEach((clip) => mixer.clipAction(clip).play());
    const box = new THREE.Box3().setFromObject(model);
    group.userData.model = model;
    group.userData.size = box.getSize(new THREE.Vector3());
    group.userData.center = box.getCenter(new THREE.Vector3());
    group.userData.loopDur = Math.max(...gltf.animations.map((c) => c.duration));
    return group;
}

// Fit the logo into the camera frustum: phones are narrow, so scale to the
// smaller of the visible width/height and centre the composition at z=0.
function fitLogo() {
    if (!coin) return;
    const { model, size, center } = coin.userData;
    const visH = 2 * camera.position.z * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const visW = visH * camera.aspect;
    // Телефон: меньшая доля высоты, чтобы логотип не наезжал на фото-ленту
    // с H1 (парный ему подъём — PHONE_LOGO_LIFT в animate()).
    const fitH = PHONE_LAYOUT.matches ? LOGO_FIT_H_PHONE : LOGO_FIT_H_DESKTOP;
    const s = Math.min(visH * fitH / size.y, visW * 0.85 / size.x);
    model.scale.setScalar(s);
    model.position.set(-center.x * s, -center.y * s, -center.z * s);
}

// Real spray is an aerosol, not drops: one Points cloud (single draw call),
// additive colour fading to black = invisible dead particles.
function buildSpray(parent) {
    const geo = new THREE.BufferGeometry();
    const pos = new Float32Array(SPRAY_MAX * 3);
    const col = new Float32Array(SPRAY_MAX * 3);
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3).setUsage(THREE.DynamicDrawUsage));
    const points = new THREE.Points(geo, new THREE.PointsMaterial({
        map: bubbleTexture(), size: 0.045, transparent: true, opacity: 0.55,
        vertexColors: true, blending: THREE.AdditiveBlending,
        depthWrite: false, sizeAttenuation: true,
    }));
    points.frustumCulled = false;
    parent.add(points);
    return {
        points, pos, col,
        vel: new Float32Array(SPRAY_MAX * 3),
        life: new Float32Array(SPRAY_MAX),
        maxLife: new Float32Array(SPRAY_MAX),
        cursor: 0, debt: 0,
        nozzle: parent.userData.model.getObjectByName('Bottle_nozzle'),
        loopDur: parent.userData.loopDur,
    };
}

function updateSpray(dt) {
    const s = spray;
    const t = mixer.time % s.loopDur;
    if (t > SPRAY_START && t < SPRAY_END && s.nozzle) {
        s.debt += dt * SPRAY_RATE;
        const origin = coin.worldToLocal(s.nozzle.getWorldPosition(new THREE.Vector3()));
        while (s.debt >= 1) {
            s.debt -= 1;
            const i = s.cursor;
            s.cursor = (s.cursor + 1) % SPRAY_MAX;
            s.pos.set([origin.x, origin.y, origin.z], i * 3);
            const spread = 0.45;
            s.vel[i * 3] = -4.5 - Math.random() * 1.5 + (Math.random() - 0.5) * spread;
            s.vel[i * 3 + 1] = -0.5 + (Math.random() - 0.5) * spread;
            s.vel[i * 3 + 2] = (Math.random() - 0.5) * spread * 0.6;
            s.life[i] = s.maxLife[i] = 0.6 + Math.random() * 0.4;
        }
    } else {
        s.debt = 0;
    }
    for (let i = 0; i < SPRAY_MAX; i++) {
        if (s.life[i] <= 0) continue;
        s.life[i] -= dt;
        const drag = Math.max(0, 1 - dt * 2.0);
        s.vel[i * 3] *= drag;
        s.vel[i * 3 + 1] = s.vel[i * 3 + 1] * drag - dt * 0.25;
        s.vel[i * 3 + 2] *= drag;
        s.pos[i * 3] += s.vel[i * 3] * dt;
        s.pos[i * 3 + 1] += s.vel[i * 3 + 1] * dt;
        s.pos[i * 3 + 2] += s.vel[i * 3 + 2] * dt;
        const a = Math.max(0, s.life[i] / s.maxLife[i]) * 0.55;
        s.col[i * 3] = a;
        s.col[i * 3 + 1] = a * 0.98;
        s.col[i * 3 + 2] = a * 0.9;
    }
    s.points.geometry.attributes.position.needsUpdate = true;
    s.points.geometry.attributes.color.needsUpdate = true;
}

function buildWarsawMap() {
    const group = new THREE.Group();
    // outer powiats first: every served town sits inside a real boundary
    METRO_OUTLINE.forEach(({ rings }) => {
        rings.forEach((ring) => {
            const slab = new THREE.Mesh(
                new THREE.ExtrudeGeometry(new THREE.Shape(ring.map(([lon, lat]) => m2(lon, lat))), { depth: 0.18, bevelEnabled: false }),
                new THREE.MeshStandardMaterial({ color: 0x100e0b, metalness: 0.2, roughness: 0.6 }),
            );
            slab.position.z = -0.06;
            group.add(slab);
            const edges = new THREE.LineSegments(
                new THREE.EdgesGeometry(slab.geometry, 25),
                new THREE.LineBasicMaterial({ color: GOLD, transparent: true, opacity: 0.45 }),
            );
            edges.position.z = -0.06;
            group.add(edges);
        });
    });
    const shape = new THREE.Shape(WARSAW_CITY.map(([lon, lat]) => m2(lon, lat)));
    const slab = new THREE.Mesh(
        new THREE.ExtrudeGeometry(shape, { depth: 0.3, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 2 }),
        new THREE.MeshStandardMaterial({ color: 0x15120e, metalness: 0.25, roughness: 0.55 }),
    );
    group.add(slab);
    group.add(new THREE.LineSegments(
        new THREE.EdgesGeometry(slab.geometry, 25),
        new THREE.LineBasicMaterial({ color: GOLD, transparent: true, opacity: 0.85 }),
    ));
    const warsawCity = MAP_CITIES.find((c) => c.isWarsaw) || MAP_CITIES[0];
    const warsaw = warsawCity ? m2(warsawCity.lon, warsawCity.lat) : new THREE.Vector2(0.3, 0.15);
    for (let i = 0; i < 3; i++) {
        const ring = new THREE.Mesh(
            new THREE.RingGeometry(0.1, 0.12, 48),
            new THREE.MeshBasicMaterial({ color: GOLD, transparent: true, opacity: 0.7, side: THREE.DoubleSide, depthWrite: false }),
        );
        ring.position.set(warsaw.x, warsaw.y, 0.31);
        ring.userData.phase = i / 3;
        rings.push(ring);
        group.add(ring);
    }
    // decorative district sparkles (not clickable — no DB rows behind them)
    const dGeo = new THREE.SphereGeometry(0.02, 8, 6);
    const dMat = new THREE.MeshBasicMaterial({ color: GOLD, transparent: true, opacity: 0.55 });
    DISTRICTS.forEach(([, lon, lat]) => {
        const p = m2(lon, lat);
        const d = new THREE.Mesh(dGeo, dMat);
        d.position.set(p.x, p.y, 0.30);
        group.add(d);
    });
    const dotGeo = new THREE.SphereGeometry(0.045, 12, 8);
    const hitGeo = new THREE.SphereGeometry(0.16, 8, 6);
    const hitMat = new THREE.MeshBasicMaterial({ visible: false });
    MAP_CITIES.forEach((city) => {
        const { lon, lat, isWarsaw } = city;
        const p = m2(lon, lat);
        const dot = new THREE.Mesh(dotGeo, new THREE.MeshStandardMaterial({ color: GOLD, metalness: 1, roughness: 0.3, transparent: true }));
        dot.position.set(p.x, p.y, 0.36);
        city.node = dot;   // for the selection ring + the dot-following label
        city.dot = dot;    // fallback sphere, hidden once the grounded marker loads
        if (isWarsaw) dot.scale.setScalar(2.1);
        group.add(dot);
        if (isWarsaw) beacon = dot;
        // invisible, larger hit target so a town is easy to tap on phones
        const hit = new THREE.Mesh(hitGeo, hitMat);
        hit.position.set(p.x, p.y, 0.36);
        hit.userData.city = city;
        city.hit = hit;    // moved/shrunk with the landmark once the GLB layout runs
        group.add(hit);
        hitDots.push(hit);
    });
    // pulses around the town picked from the picker, GPS or a tap
    selRing = new THREE.Mesh(
        new THREE.RingGeometry(0.12, 0.15, 48),
        new THREE.MeshBasicMaterial({ color: GOLD, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthWrite: false }),
    );
    selRing.visible = false;
    group.add(selRing);
    // Plaques exist immediately (and survive a failed marker GLB download),
    // anchored to the dots until the grounded landmarks replace them.
    placedCities = MAP_CITIES.map((city) => ({ city }));
    if (townLabelsEl) {
        MAP_CITIES.forEach((city) => {
            const el = document.createElement('div');
            el.className = 'emblem-town-label';
            el.textContent = city.name;
            el.addEventListener('click', () => selectCity(city));
            townLabelsEl.appendChild(el);
            city.labelEl = el;
        });
    }
    warsawCityRef = warsawCity || null;
    group.position.y = -0.25;
    return group;
}

// Per-town plaque: dark rounded card, gold border and serif town name,
// rendered to a canvas texture on a camera-facing sprite that stands on the map.
const LABEL_FONT = '600 72px Georgia, "Times New Roman", serif';
const LABEL_H = 0.045;
const _measureCtx = document.createElement('canvas').getContext('2d');
_measureCtx.font = LABEL_FONT;
function labelAspect(name) {
    return (_measureCtx.measureText(name).width + 96) / 160;
}
// Replace the floating sphere dots with grounded house markers once the GLB loads.
function groundCityMarkers() {
    const url = stage.dataset.markerModel;
    if (!url || !map) return;
    // Hide the fallback dots while the kit streams so they never flash first.
    MAP_CITIES.forEach((c) => { if (c.dot) c.dot.visible = false; });
    makeGltfLoader().load(url, (gltf) => {
        markerTemplate = gltf.scene;
        // Multi-tone premium palette: gold walls, darker roof, dark glazing, light trim.
        const palette = {
            marker_wall: { color: 0xdcc06a, metalness: 0.85, roughness: 0.35 },
            marker_roof: { color: 0x6b4d1f, metalness: 0.9, roughness: 0.42 },
            marker_glass: { color: 0x0a0908, metalness: 0.2, roughness: 0.5 },
            marker_trim: { color: 0xf2dc99, metalness: 0.9, roughness: 0.3 },
        };
        const detailMap = goldDetailMaps();
        markerTemplate.traverse((o) => {
            // Rebuilt landmarks carry their own textured PBR materials; only the
            // legacy flat variants (marker_*) get the gold palette treatment.
            if (!o.isMesh || !o.material || !o.material.name.startsWith('marker_')) return;
            const name = o.material.name;
            const spec = palette[name] || palette.marker_wall;
            if (name === 'marker_glass' || name === 'marker_roof') {
                o.material = new THREE.MeshStandardMaterial({
                    color: spec.color, metalness: spec.metalness, roughness: spec.roughness,
                    envMapIntensity: 1.0, roughnessMap: detailMap,
                });
            } else {
                // gold walls + light trim: lacquered clearcoat, brushed detail, strong reflections
                o.material = new THREE.MeshPhysicalMaterial({
                    color: spec.color, metalness: spec.metalness, roughness: spec.roughness,
                    clearcoat: 0.5, clearcoatRoughness: 0.15, envMapIntensity: 1.25,
                    roughnessMap: detailMap, bumpMap: detailMap, bumpScale: 0.004,
                });
            }
        });
        const variants = markerTemplate.children;
        if (!variants.length) return;
        const byName = {};
        variants.forEach((v) => { byName[v.name] = v; });
        // Each town gets its own culturally accurate landmark (from the deepsearch report).
        const TOWN_MARKER = {
            'Warszawa': 'castle', 'Piastów': 'bialy_palac', 'Pruszków': 'palace_portico',
            'Piaseczno': 'ratusz', 'Sulejówek': 'manor_portico', 'Kobyłka': 'basilica',
            'Ożarów Mazowiecki': 'manor_simple', 'Zielonka': 'dps_spire', 'Legionowo': 'manor_portico',
            'Józefosław': 'church', 'Ząbki': 'church_spire', 'Stare Babice': 'church',
            'Brwinów': 'palace_portico', 'Grodzisk Mazowiecki': 'generic', 'Marki': 'church',
            'Raszyn': 'church', 'Łomianki': 'manor_simple', 'Łazy': 'monastery',
            'Nowa Iwiczna': 'church_neogothic', 'Wołomin': 'church', 'Konstancin-Jeziorna': 'watertower',
            'Jabłonna': 'palace_pavilions', 'Młochów': 'palace_mansard', 'Milanówek': 'church',
            'Mysiadło': 'generic', 'Nowa Wola': 'church_neogothic', 'Janki': 'generic', 'Góraszka': 'generic',
        };
        const MARKER_SCALE = 0.65;
        // Collision-aware layout: slightly smaller landmarks, then nudge only
        // overlapping towns apart — never more than 0.05 units from the real spot.
        const placed = MAP_CITIES.map((city) => {
            const p = m2(city.lon, city.lat);
            const scale = (city.isWarsaw ? 1.35 : 1.0) * MARKER_SCALE;
            const r = Math.max(0.11 * scale, LABEL_H * labelAspect(city.name) / 2);
            return { city, scale, r, x: p.x, y: p.y, ox: p.x, oy: p.y };
        });
        for (let it = 0; it < 40; it++) {
            let moved = false;
            for (let i = 0; i < placed.length; i++) {
                for (let j = i + 1; j < placed.length; j++) {
                    const a = placed[i], b = placed[j];
                    let dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy);
                    const need = a.r + b.r + 0.012;
                    if (d >= need) continue;
                    if (d < 1e-6) { dx = 0.01; dy = 0.005; d = Math.hypot(dx, dy); }
                    const push = (need - d) / 2, ux = dx / d, uy = dy / d;
                    [[a, -1], [b, 1]].forEach(([t, s]) => {
                        const nx = t.x + ux * push * s, ny = t.y + uy * push * s;
                        if (Math.hypot(nx - t.ox, ny - t.oy) <= 0.05) { t.x = nx; t.y = ny; moved = true; }
                    });
                }
            }
            if (!moved) break;
        }
        placedCities = placed;
        placed.forEach(({ city, scale, x, y }) => {
            const baseZ = pointInPoly(x, y, WARSAW_CITY_XY) ? 0.30 : 0.12;
            const key = TOWN_MARKER[city.name] || 'generic';
            const src = byName[key] || byName.generic || variants[0];
            // Keep the cloned node's own transform intact (meshopt/quantized
            // GLBs carry their dequantization scale/translation there) and
            // apply the map placement/scale on a wrapper group instead.
            const holder = new THREE.Group();
            holder.add(src.clone());
            holder.rotation.x = Math.PI / 2;   // glTF is Y-up; stand the marker on the map's +Z
            holder.position.set(x, y, baseZ);
            holder.scale.setScalar(scale);
            map.add(holder);
            city.node = holder;           // label + selection ring now anchor to the marker
            if (city.dot) city.dot.visible = false;
            if (city.hit) city.hit.position.set(x, y, baseZ + 0.05);
        });
        // Tap targets follow the markers and never overlap: radius is capped by
        // the nearest neighbour, so a phone tap picks the intended town.
        placed.forEach(({ city, x, y }) => {
            if (!city.hit) return;
            let nn = Infinity;
            placed.forEach((o) => { if (o.city !== city) nn = Math.min(nn, Math.hypot(o.x - x, o.y - y)); });
            const r = Math.max(0.06, Math.min(0.16, nn * 0.45));
            city.hit.scale.setScalar(r / 0.16);
        });
        beacon = (MAP_CITIES.find((c) => c.isWarsaw) || {}).node || beacon;
    }, undefined, (err) => {
        console.warn('place marker failed to load', err);
        MAP_CITIES.forEach((c) => { if (c.dot) c.dot.visible = true; });  // dots as fallback
    });
}

// Load the multi-megabyte landmark kit only when the visitor approaches the
// map; dots, labels and taps already work while it streams in.
function requestGroundMarkers() {
    if (markersRequested || !map) return;
    markersRequested = true;
    groundCityMarkers();
}

function cityAt(e) {
    const rect = canvas.getBoundingClientRect();
    pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(hitDots)[0];
    return hit ? hit.object.userData.city : null;
}

function csrfToken() {
    const el = quoteForm && quoteForm.querySelector('input[name="csrfmiddlewaretoken"]');
    return el ? el.value : '';
}

// Picker + GPS select the same town as a dot tap: pulse its dot and open the card.
function selectCity(city) {
    selectedCity = city;
    if (pickerInput) pickerInput.value = city.name;
    if (pickerList) pickerList.hidden = true;
    if (pickerMsg) pickerMsg.textContent = '';
    openTownCard(city);
}

// Diacritic-insensitive match: "ozarow" finds "Ożarów Mazowiecki".
function normTxt(s) { return s.toLowerCase().normalize('NFD').replace(/\p{M}/gu, ''); }
function onPickerInput() {
    const q = normTxt(pickerInput.value.trim());
    pickerMsg.textContent = '';
    pickerList.replaceChildren();
    if (!q) { pickerList.hidden = true; return; }
    const matches = CITIES.filter((c) => normTxt(c.name).includes(q))
        .sort((a, b) => {
            const ap = normTxt(a.name).startsWith(q), bp = normTxt(b.name).startsWith(q);
            return ap === bp ? a.name.localeCompare(b.name) : (ap ? -1 : 1);
        })
        .slice(0, 6);
    if (!matches.length) { pickerList.hidden = true; return; }
    matches.forEach((c) => {
        const li = document.createElement('li');
        const btn = document.createElement('button');
        btn.type = 'button';
        const name = document.createElement('span');
        name.textContent = c.name;
        const charge = document.createElement('span');
        charge.textContent = c.charge > 0 ? `+${fmtPLN(c.charge)}` : '0 zł';
        btn.append(name, charge);
        btn.addEventListener('click', () => selectCity(c));
        li.appendChild(btn);
        pickerList.appendChild(li);
    });
    pickerList.hidden = false;
}

function nearestCity(latitude, longitude) {
    let best = null, bestD = Infinity;
    MAP_CITIES.forEach((c) => {
        const dx = (c.lon - longitude) * Math.cos(latitude * Math.PI / 180) * 111;
        const dy = (c.lat - latitude) * 111;
        const d = dx * dx + dy * dy;
        if (d < bestD) { bestD = d; best = c; }
    });
    return best ? { city: best, distance: Math.sqrt(bestD) } : null;
}

// Shared town state: map card, calc select and saved town all stay in sync.
function rememberTown(city) {
    pickedCity = city;
    if (calcTownSelect) calcTownSelect.value = city.name;
    if (pickerInput) pickerInput.value = city.name;
    if (calcTownMsg) calcTownMsg.textContent = '';
    try { localStorage.setItem('gc_town', city.name); } catch (err) { /* storage may be blocked */ }
}

// Hero CTA: straight into the price drawer, with geolocation requested in the
// same user gesture (contextual prompt). Denial / outside-area falls back to
// the town select inside the drawer instead of a dead-end message.
function onHeroCtaClick(e) {
    e.preventDefault();
    track('hero_cta_click', {});
    openCalc(true);
    if (!navigator.geolocation) {
        if (calcTownMsg) calcTownMsg.textContent = pickerEl.dataset.msgUnsupported;
        return;
    }
    navigator.geolocation.getCurrentPosition((pos) => {
        const hit = nearestCity(pos.coords.latitude, pos.coords.longitude);
        if (hit && hit.distance <= 60) {
            rememberTown(hit.city);
            selectedCity = hit.city;
            updateCalcSummary();
            requestPrice();
        } else if (calcTownMsg) {
            calcTownMsg.textContent = pickerEl.dataset.msgFar;
        }
    }, () => {
        if (calcTownMsg) calcTownMsg.textContent = pickerEl.dataset.msgDenied;
    }, { timeout: 9000, maximumAge: 300000 });
}

// Hero secondary CTA: opens the callback/lead popup (same as the classic hero
// "Place your order" button). Fallback without 3D stays a #calculator-section link.
function onHeroOrderClick(e) {
    const leadPopup = document.getElementById('leadPopup');
    if (!leadPopup) return;
    e.preventDefault();
    track('hero_order_click', {});
    leadPopup.classList.add('active');
    document.body.style.overflow = 'hidden';
}

function useMyLocation() {
    if (!navigator.geolocation) {
        pickerMsg.textContent = pickerEl.dataset.msgUnsupported;
        return;
    }
    geoBtn.disabled = true;
    navigator.geolocation.getCurrentPosition((pos) => {
        geoBtn.disabled = false;
        const hit = nearestCity(pos.coords.latitude, pos.coords.longitude);
        // >60 km away is outside the metro: a wrong auto-pick would mislead.
        if (hit && hit.distance <= 60) selectCity(hit.city);
        else pickerMsg.textContent = pickerEl.dataset.msgFar;
    }, () => {
        geoBtn.disabled = false;
        pickerMsg.textContent = pickerEl.dataset.msgDenied;
    }, { timeout: 9000, maximumAge: 300000 });
}

const _labelV = new THREE.Vector3();
function updateMapLabel(k, hideOverlay) {
    if (!mapLabel) return;
    // default label on the capital teaches "dots = towns" before any tap
    const city = selectedCity || warsawCityRef;
    if (!city || !city.node || k < 0.45 || hideOverlay || wipeNow > 0) { mapLabel.style.display = 'none'; return; }
    city.node.getWorldPosition(_labelV);
    _labelV.project(camera);
    if (_labelV.z > 1) { mapLabel.style.display = 'none'; return; }
    mapLabel.style.display = 'block';
    mapLabel.textContent = city.charge > 0 ? `${city.name} · +${fmtPLN(city.charge)}` : city.name;
    const lx = (_labelV.x * 0.5 + 0.5) * window.innerWidth;
    mapLabel.style.left = `${Math.max(96, Math.min(window.innerWidth - 96, lx))}px`;
    mapLabel.style.top = `${(-_labelV.y * 0.5 + 0.5) * window.innerHeight}px`;
}

function checkedService() {
    return document.querySelector('input[name="calc_service"]:checked');
}

function checkedFreq() {
    const el = document.querySelector('input[name="calc_freq"]:checked');
    return el ? el.value : 'one_time';
}

// Extras for /calculate/: quantity steppers count when >0, checkboxes when ticked.
// Варианты услуги (химчистка) живут в своих блоках: скрытый блок другой
// услуги не должен попадать в payload, а ковёр отдаёт дробную площадь.
function collectExtras() {
    const extras = [];
    if (!calcDrawer) return extras;
    calcDrawer.querySelectorAll('.emblem-extra').forEach((row) => {
        // Модификаторы (дом/пылесос/животные) — не доп. услуги: у них нет id
        // в каталоге, в payload они идут отдельными булевыми полями.
        if (row.classList.contains('emblem-modifier')) return;
        const block = row.closest('.emblem-calc-variants');
        if (block && block.hidden) return;
        const id = Number(row.dataset.id);
        const sqmInput = row.querySelector('.emblem-variant-sqm');
        const out = row.querySelector('output');
        const check = row.querySelector('.emblem-extra-check');
        if (sqmInput) {
            const area = parseFloat(String(sqmInput.value).replace(',', '.')) || 0;
            if (area > 0) extras.push({ id, quantity: 1, sqm: area });
        } else if (out) {
            const qty = parseInt(out.textContent, 10) || 0;
            if (qty > 0) extras.push({ id, quantity: qty });
        } else if (check && check.checked) {
            extras.push({ id, quantity: 1 });
        }
    });
    return extras;
}

function syncCalcFields() {
    const svc = checkedService();
    const isSqm = !!(svc && svc.dataset.sqm === '1');
    const isVariants = !!(svc && svc.dataset.variants === '1');
    const isWindow = !!(svc && svc.dataset.window === '1');
    if (calcRoomsWrap) calcRoomsWrap.hidden = isSqm || isVariants || isWindow;
    if (calcBathWrap) calcBathWrap.hidden = isSqm || isVariants || isWindow;
    if (calcSqmWrap) calcSqmWrap.hidden = !isSqm || isVariants || isWindow;
    const windowsWrap = document.getElementById('emblem-calc-windows-wrap');
    if (windowsWrap) windowsWrap.hidden = !isWindow;
    if (calcDrawer) {
        calcDrawer.querySelectorAll('.emblem-calc-variants').forEach((block) => {
            block.hidden = !isVariants || block.dataset.service !== svc.value;
        });
    }
}

function openCalc(fromHero = false) {
    if (!calcDrawer) return;
    calcFromHero = fromHero;
    // Если калькулятор свернули прокруткой — возвращаем клиента на тот же
    // шаг с теми же цифрами, а не заставляем проходить визард заново.
    let restore = calcAutoClosed ? calcClosedStep : 1;
    const svcNow = checkedService();
    if (svcNow && svcNow.dataset.window === '1' && restore === 2) restore = 1;
    calcAutoClosed = false;
    calcDrawer.classList.add('is-open');
    closeTownCard();
    if (quoteForm) quoteForm.classList.remove('is-open');
    if (calcTownSelect && pickedCity) calcTownSelect.value = pickedCity.name;
    setCalcStep(restore);
    syncCalcFields();
    requestPrice();
    track('gc_calc_open', { town: pickedCity ? pickedCity.name : '' });
}

function closeCalc() {
    if (calcDrawer) calcDrawer.classList.remove('is-open');
    calcAutoClosed = false;
    calcFromHero = false;
}

// Уход из акта карты сворачивает калькулятор, но НЕ стирает ввод: когда
// посетитель возвращается в акт, ящик открывается сам — тот же шаг и цифры.
function closeCalcTransient() {
    if (!calcDrawer || !calcDrawer.classList.contains('is-open')) return;
    calcClosedStep = currentCalcStep();
    calcAutoClosed = true;
    calcDrawer.classList.remove('is-open');
}

function reopenCalc() {
    if (!calcDrawer) return;
    calcDrawer.classList.add('is-open');
    setCalcStep(calcClosedStep);
    syncCalcFields();
    requestPrice();
    calcAutoClosed = false;
}

function currentCalcStep() {
    if (!calcDrawer) return 1;
    const s = calcDrawer.querySelector('.emblem-calc-step:not([hidden])');
    return s ? Number(s.dataset.step) : 1;
}

function setCalcStep(n) {
    if (!calcDrawer) return;
    const steps = calcDrawer.querySelectorAll('.emblem-calc-step');
    const total = steps.length || 3;
    n = Math.max(1, Math.min(total, n));
    steps.forEach((s) => { s.hidden = String(s.dataset.step) !== String(n); });
    const num = calcDrawer.querySelector('#emblem-calc-step-n');
    if (num) num.textContent = String(n);
    const fill = calcDrawer.querySelector('#emblem-calc-progress-fill');
    if (fill) fill.style.width = `${(n / total) * 100}%`;
    const back = calcDrawer.querySelector('#emblem-calc-back');
    const next = calcDrawer.querySelector('#emblem-calc-next');
    if (back) back.hidden = n === 1;
    if (next) next.hidden = n === total;
    updateCalcSummary();
}

// Step 3 = a real order review: what the client picked, in their own words.
function updateCalcSummary() {
    const box = document.getElementById('emblem-calc-summary');
    if (!box || !calcDrawer) return;
    const L = box.dataset;
    const svc = checkedService();
    const isSqm = svc && svc.dataset.sqm === '1';
    const rows = [];
    const row = (label, value) => {
        const el = document.createElement('div');
        el.className = 'emblem-calc-summary-row';
        const span = document.createElement('span');
        span.textContent = label ?? '';
        const b = document.createElement('b');
        b.textContent = value ?? '';
        el.append(span, b);
        return el;
    };
    const svcName = calcDrawer.querySelector('.emblem-calc-service:has(input:checked) .emblem-calc-service-name');
    if (svcName) rows.push(row(L.lService, svcName.textContent));
    const isVariants = svc && svc.dataset.variants === '1';
    const isWindow = svc && svc.dataset.window === '1';
    if (isWindow) {
        rows.push(row(L.lWindows, String(parseInt(calcWindows.value, 10) || 5)));
    } else if (isVariants) {
        const picked = [];
        calcDrawer.querySelectorAll('.emblem-calc-variants:not([hidden]) .emblem-variant').forEach((r) => {
            const name = r.querySelector('.emblem-extra-name').textContent;
            const sqmInput = r.querySelector('.emblem-variant-sqm');
            if (sqmInput) {
                const area = parseFloat(String(sqmInput.value).replace(',', '.')) || 0;
                if (area > 0) picked.push(`${name} — ${Number(area.toFixed(2))} m²`);
            } else {
                const qty = parseInt(r.querySelector('output').textContent, 10) || 0;
                if (qty > 0) picked.push(`${name} ×${qty}`);
            }
        });
        rows.push(row(L.lVariants, picked.length ? picked.join(', ') : L.lNone));
    } else if (isSqm) {
        const areaVal = parseFloat(String(calcSqm.value).replace(',', '.'));
        rows.push(row(L.lArea, Number.isFinite(areaVal) ? `${Number(areaVal.toFixed(2))} m²` : calcSqm.value));
    } else {
        rows.push(row(L.lRooms, calcRooms.textContent));
        rows.push(row(L.lBathrooms, calcBath.textContent));
    }
    // В оконном заказе доп. услуг нет — эндпоинт их не принимает.
    const extras = isWindow ? [] : collectExtras();
    const globalExtras = extras.filter((x) => {
        const r = calcDrawer.querySelector(`.emblem-extra[data-id="${x.id}"]`);
        return r && !r.closest('.emblem-calc-variants');
    });
    if (globalExtras.length) {
        const names = [];
        calcDrawer.querySelectorAll('.emblem-extra').forEach((r) => {
            if (r.closest('.emblem-calc-variants')) return;
            const hit = globalExtras.find((x) => x.id === Number(r.dataset.id));
            if (hit) names.push(`${r.querySelector('.emblem-extra-name').textContent} ×${hit.quantity}`);
        });
        rows.push(row(L.lExtras, names.join(', ')));
    } else {
        rows.push(row(L.lExtras, L.lNone));
    }
    // Отмеченные модификаторы — отдельными строками с их бейджами.
    const modLabels = { 'emblem-mod-house': L.lHouse, 'emblem-mod-vacuum': L.lVacuum, 'emblem-mod-animals': L.lAnimals };
    Object.keys(modLabels).forEach((id) => {
        const el = document.getElementById(id);
        if (el && el.checked) {
            const badge = el.closest('.emblem-modifier').querySelector('.emblem-extra-price');
            rows.push(row(modLabels[id], badge ? badge.textContent : ''));
        }
    });
    const freqEl = calcDrawer.querySelector('input[name="calc_freq"]:checked');
    if (freqEl) rows.push(row(L.lFreq, freqEl.parentElement.querySelector('span').textContent));
    if (pickedCity) rows.push(row(L.lTown, pickedCity.name));
    box.replaceChildren(...rows);
}

function requestPrice() {
    updateCalcSummary();
    if (calcTimer) clearTimeout(calcTimer);
    calcPrice = null;
    if (calcBook) calcBook.disabled = true;
    calcTimer = setTimeout(() => { calcTimer = null; fetchPrice(); }, 250);
}

async function fetchPrice() {
    const svc = checkedService();
    if (!svc || !svc.value) return;
    const isSqm = svc.dataset.sqm === '1';
    const isVariants = svc.dataset.variants === '1';
    const isWindow = svc.dataset.window === '1';
    // Окна считает свой эндпоинт: створки, без комнат/доп. услуг/частоты.
    const modChecked = (id) => {
        const el = document.getElementById(id);
        return !!(el && el.checked);
    };
    const payload = isWindow
        ? { service_id: Number(svc.value), window_count: parseInt(calcWindows.value, 10) || 5 }
        : {
            service_id: Number(svc.value), frequency: checkedFreq(), additional_services: collectExtras(),
            is_private_house: modChecked('emblem-mod-house'),
            bring_vacuum: modChecked('emblem-mod-vacuum'),
            has_animals: modChecked('emblem-mod-animals'),
        };
    if (!isWindow) {
        if (isSqm) {
            payload.sqm = parseFloat(String(calcSqm.value).replace(',', '.')) || 40;
        } else if (!isVariants) {
            payload.rooms = parseInt(calcRooms.textContent, 10) || 1;
            payload.bathrooms = parseInt(calcBath.textContent, 10) || 1;
        }
    }
    if (calcMsg) calcMsg.textContent = '…';
    try {
        const resp = await fetch(isWindow ? stage.dataset.windowUrl : stage.dataset.calcUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
            body: JSON.stringify(payload),
        });
        const json = await resp.json();
        if (json.error) {
            calcMsg.textContent = json.error;
            calcPrice = null;
            if (calcBook) calcBook.disabled = true;
            // Не показываем цену прошлой услуги: расчёт не прошёл — итога нет.
            if (calcSum) calcSum.textContent = fmtPLN(0);
            if (calcBreakdown) calcBreakdown.textContent = '';
        } else {
            calcMsg.textContent = '';
            renderPrice(json.total_price);
        }
    } catch (err) {
        calcMsg.textContent = '⚠️';
        calcPrice = null;
        if (calcBook) calcBook.disabled = true;
        if (calcSum) calcSum.textContent = fmtPLN(0);
        if (calcBreakdown) calcBreakdown.textContent = '';
    }
}

function renderPrice(price) {
    calcPrice = price;
    const charge = pickedCity ? pickedCity.charge : 0;
    const total = price + charge;
    if (calcSum) {
        calcSum.textContent = fmtPLN(total);
        calcSum.classList.remove('is-bump');
        void calcSum.offsetWidth;   // restart the pulse animation
        calcSum.classList.add('is-bump');
    }
    if (calcBreakdown) {
        calcBreakdown.textContent = charge > 0
            ? `${fmtPLN(price)} + ${fmtPLN(charge)}`
            : '';
    }
    if (calcBook) {
        calcBook.disabled = false;
        calcBook.dataset.total = total.toFixed(2);
    }
    track('gc_calc_price', { town: pickedCity ? pickedCity.name : '', price });
}

async function bookFromCalc() {
    if (calcTimer) { clearTimeout(calcTimer); calcTimer = null; await fetchPrice(); }
    if (calcPrice == null) return;
    const town = pickedCity ? pickedCity.name : (quoteTown ? quoteTown.value : '');
    const total = Number(calcBook ? calcBook.dataset.total : 0) || 0;
    track('gc_calc_book', { town, total: calcBook ? calcBook.dataset.total : '' });
    track('begin_checkout', { event_category: 'conversion', event_label: '3D Calculator', value: total, currency: 'PLN' });
    window.location.href = stage.dataset.orderUrl + (town ? '?city=' + encodeURIComponent(town) : '');
}

function closeTownCard() {
    if (townCard) townCard.classList.remove('is-open');
}

function openTownCard(city) {
    rememberTown(city);
    if (townCard && townName && townCharge) {
        townName.textContent = city.name;
        townCharge.textContent = city.charge > 0 ? `+${fmtPLN(city.charge)}` : '0 zł';
        townCard.classList.add('is-open');
    }
    track('gc_town_click', { town: city.name, charge: city.charge });
}

function openQuote(prefill) {
    if (!quoteForm) return;
    closeCalc();
    quoteTown.value = prefill || quoteTown.value || '';
    quoteMsg.textContent = '';
    quoteForm.classList.add('is-open');
    closeTownCard();
    track('gc_quickquote_open', { town: quoteTown.value });
}

function closeQuote() {
    if (quoteForm) quoteForm.classList.remove('is-open');
}

async function submitQuote(e) {
    e.preventDefault();
    if (!quoteForm) return;
    const data = new FormData(quoteForm);
    const csrfInput = quoteForm.querySelector('input[name="csrfmiddlewaretoken"]');
    const payload = {
        name: (data.get('name') || '').toString().trim(),
        phone: (data.get('phone') || '').toString().trim(),
        email: (data.get('email') || '').toString().trim(),
        message: '3D map quick quote. Town: ' + ((data.get('town') || '').toString().trim() || '—'),
    };
    if (!payload.name || !payload.phone || !payload.email) {
        quoteMsg.textContent = quoteForm.dataset.msgRequired || 'Please fill in all required fields.';
        return;
    }
    quoteMsg.textContent = '…';
    try {
        const resp = await fetch(stage.dataset.submitUrl, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfInput ? csrfInput.value : '',
            },
            body: JSON.stringify(payload),
        });
        const json = await resp.json();
        if (json.success) {
            quoteMsg.textContent = quoteForm.dataset.msgOk || 'OK';
            if (json.telegram_url) {
                const a = document.createElement('a');
                a.href = json.telegram_url;
                a.target = '_blank';
                a.rel = 'noopener';
                a.textContent = ' Telegram';
                quoteMsg.appendChild(a);
            }
            quoteForm.reset();
            track('gc_quickquote_submit', { town: payload.message });
            track('generate_lead', { event_category: 'conversion', event_label: '3D Quick Quote' });
        } else {
            quoteMsg.textContent = json.error || quoteForm.dataset.msgErr || 'Error';
        }
    } catch (err) {
        quoteMsg.textContent = quoteForm.dataset.msgErr || 'Error';
    }
}

function onPointerDown(e) {
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (activePointers.size === 2) {           // second finger: switch to pinch-zoom
        const [a, b] = [...activePointers.values()];
        pinchDist = Math.hypot(a.x - b.x, a.y - b.y);
        dragging = false;
        dragMoved = true;                       // a pinch is not a town tap
        spinVel = 0;
        mapYawVel = 0;
        return;
    }
    dragging = true;
    dragMoved = false;
    dragAxis = null;
    dragPointerType = e.pointerType || 'mouse';
    dragStartX = lastX = e.clientX;
    dragStartY = lastY = e.clientY;
    // Mouse capture only: on touch the browser must stay free to scroll (pan-y).
    if (dragPointerType === 'mouse' && canvas.setPointerCapture) {
        try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    }
}
function onPointerMove(e) {
    mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
    mouse.y = (e.clientY / window.innerHeight) * 2 - 1;
    if (activePointers.has(e.pointerId)) activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (activePointers.size === 2) {           // pinch zoom only on the map act
        if (scrollT < 0.5) return;
        const [a, b] = [...activePointers.values()];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        if (pinchDist > 0 && d > 0) zoomTarget = Math.max(0.6, Math.min(2.5, zoomTarget * d / pinchDist));
        pinchDist = d;
        return;
    }
    if (dragging) {
        const dx = e.clientX - lastX, dy = e.clientY - lastY;
        if (!dragAxis) {
            // Decide gesture intent once: on touch a horizontal drag rotates,
            // a vertical drag belongs to page scrolling and never nudges the
            // scene. Mouse/pen keep full 2-axis drag (yaw + tilt).
            const tx = e.clientX - dragStartX, ty = e.clientY - dragStartY;
            if (Math.hypot(tx, ty) < 8) {
                lastX = e.clientX; lastY = e.clientY;
                return;
            }
            dragMoved = true;
            dragAxis = Math.abs(tx) > Math.abs(ty) * 1.15 ? 'x' : 'y';
        }
        if (dragAxis === 'y') {
            lastX = e.clientX; lastY = e.clientY;
            return;
        }
        if (scrollT < 0.5) {
            dragYaw = Math.max(-1.2, Math.min(1.2, dragYaw + dx * 0.004));
            spinVel = dx * 0.25;
        } else {
            // Horizontal yaw only: the map never tilts under its empty underside.
            mapYaw += dx * 0.004;
            mapYawVel = dx * 0.004;
        }
        lastX = e.clientX; lastY = e.clientY;
    } else if (scrollT >= 0.5 && tip && (e.pointerType === 'mouse' || e.pointerType === 'pen')) {
        const city = cityAt(e);
        canvas.style.cursor = city ? 'pointer' : 'grab';
        if (city) {
            tip.textContent = city.charge > 0
                ? `${city.name} · +${fmtPLN(city.charge)}`
                : city.name;
            tip.style.display = 'block';
            tip.style.left = String(Math.max(96, Math.min(window.innerWidth - 96, e.clientX))) + 'px';
            tip.style.top = String(e.clientY - 34) + 'px';
        } else {
            tip.style.display = 'none';
        }
    }
}
function onPointerUp(e) {
    if (!activePointers.has(e.pointerId)) return;
    activePointers.delete(e.pointerId);
    if (activePointers.size < 2) pinchDist = 0;
    dragging = false;
    dragAxis = null;
    if (!dragMoved && scrollT >= 0.5) {
        const city = cityAt(e);
        if (city) {
            selectedCity = city;
            openTownCard(city);
        } else {
            closeTownCard();
        }
    }
}

function onPointerCancel(e) {
    activePointers.delete(e.pointerId);
    pinchDist = 0;
    dragging = false;
    dragAxis = null;
    dragMoved = true;          // cancelled scroll gesture must not count as a tap
    spinVel = 0;               // ...and must not leave inertial spin/rotation behind
    mapYawVel = 0;
}

// Сворачивание панелей акта (карточка города, калькулятор, быстрая заявка)
// при уходе из акта и возврат калькулятора при скролле назад. На
// тач-устройствах rAF-цикл приостановлен, пока открыт оверлей
// (overlaysBlockScene), поэтому это же условие дублирует IntersectionObserver
// на классическом hero — он работает без участия rAF. Функция идемпотентна:
// повторный вызов с тем же состоянием ничего не меняет, двойного
// закрытия/открытия на десктопе не будет.
function syncMapActOverlays() {
    if (!embedded || !heroEl) return;
    const vh = window.innerHeight;
    const dist = stage.clientHeight - vh;
    const raw = dist > 0 ? (window.scrollY - stage.offsetTop) / dist : 0;
    const heroTop = heroEl.getBoundingClientRect().top;
    if (heroTop < vh || (raw < 0.35 && !calcFromHero)) {
        closeTownCard(); closeCalcTransient(); closeQuote();
    } else if (calcAutoClosed) {
        // вернулись в акт карты — калькулятор возвращается сам
        reopenCalc();
    }
}

function onScroll() {
    const dist = stage.clientHeight - window.innerHeight;
    const raw = dist > 0 ? (window.scrollY - stage.offsetTop) / dist : 0;
    scrollT = Math.min(1, Math.max(0, raw));
    if (scrollT >= markerScrollTrigger) requestGroundMarkers();
    // The canvas is FIXED (not sticky), so it never slides over the next
    // section. On the homepage the cleaning wipe is SLAVED TO THE HERO'S REAL
    // TOP EDGE: the foam band rides exactly where the classic site enters the
    // viewport, so below the band there is always real content — the stage's
    // dark background can never show through. Driven HERE (scroll handler).
    if (embedded) {
        const vh = window.innerHeight;
        const heroTop = heroEl ? heroEl.getBoundingClientRect().top : vh;
        const wipe = Math.min(1, Math.max(0, 1 - heroTop / vh));
        wipeNow = wipe;
        canvas.style.clipPath = wipe > 0 ? `inset(0 0 ${wipe * 100}% 0)` : '';
        // Dissolve the scene as the page rises so the exit is a gentle fade, not
        // a hard bright cut across the map; the clip still guarantees real
        // content below the band (no dark stage background shows through).
        const dissolve = Math.min(1, Math.max(0, (wipe - DISSOLVE_START) / DISSOLVE_SPAN));
        canvas.style.opacity = String(1 - dissolve * dissolve * (3 - 2 * dissolve));
        canvas.style.pointerEvents = wipe >= 1 ? 'none' : 'auto';
        if (wipeEl) {
            wipeEl.style.top = `${heroTop}px`;
            wipeEl.style.opacity = heroTop > vh ? '0' : String(Math.min(0.65, Math.max(0, heroTop / 220)));
        }
        if (heroEl) heroEl.classList.toggle('is-entered', heroTop < vh * 0.95);
        // no town UI may follow the visitor out of the map act
        if (tip) tip.style.display = 'none';
        syncMapActOverlays();
        // chrome returns only when the classic site nearly fills the viewport
        if (raw < 0.9) document.body.classList.add('home-3d');
        else if (wipe > 0.9) document.body.classList.remove('home-3d');
    } else {
        const canvasFade = 1 - Math.min(1, Math.max(0, (raw - 0.98) / 0.07));
        canvas.style.opacity = String(canvasFade);
        canvas.style.pointerEvents = canvasFade > 0.01 ? 'auto' : 'none';
        if (heroEl) heroEl.classList.toggle('is-entered', raw > 1.02);
        if (raw > 0.98) { closeTownCard(); closeCalcTransient(); closeQuote(); }
        else if (calcAutoClosed && !footerVisible) reopenCalc();
    }
    // the self-revealing intro is for the opening moment only
    if (raw > 0.4) document.body.classList.add('intro-done');
}
function onResize() {
    const w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    fitLogo();
    onScroll();
}
function setRunning(v) { running = v; }
function fade(list, o) { list.forEach((m) => { m.opacity = o * (m.userData.base ?? 1); }); }

function overlaysBlockScene() {
    if (document.hidden) return true;
    if (leadPopupEl && leadPopupEl.classList.contains('active')) return true;
    if (!IS_COARSE) return false;
    return !!(
        (calcDrawer && calcDrawer.classList.contains('is-open')) ||
        (quoteForm && quoteForm.classList.contains('is-open')) ||
        (townCard && townCard.classList.contains('is-open'))
    );
}

function animate() {
    requestAnimationFrame(animate);
    // While a form covers the act (or the tab is hidden) the 3D loop is paused:
    // the last frame stays on screen and the phone spends its frames on the UI.
    if (!running || overlaysBlockScene()) return;
    const dt = Math.min(clock.getDelta(), 0.05);
    animTime += dt;
    const t = animTime;
    const k = scrollT * scrollT * (3 - 2 * scrollT);

    // Adaptive resolution: keep full DPR at 60 fps, step down only on devices
    // that cannot hold it (and step back up when there is headroom).
    frameTime += (dt - frameTime) * 0.08;
    qualityClock += dt;
    if (qualityClock > 2) {
        qualityClock = 0;
        if (frameTime > SLOW_FRAME && renderDpr > MIN_DPR) {
            renderDpr = Math.max(MIN_DPR, renderDpr - DPR_STEP);
            renderer.setPixelRatio(renderDpr);
            renderer.setSize(window.innerWidth, window.innerHeight, false);
        } else if (frameTime < FAST_FRAME && renderDpr < baseDpr) {
            renderDpr = Math.min(baseDpr, renderDpr + DPR_STEP);
            renderer.setPixelRatio(renderDpr);
            renderer.setSize(window.innerWidth, window.innerHeight, false);
        }
    }

    spinVel *= 0.98;
    dragYaw = Math.max(-1.2, Math.min(1.2, dragYaw + spinVel * dt));
    // Sway instead of a full spin: the letters must stay readable.
    coin.rotation.y = Math.sin(t * 0.45) * SWAY + dragYaw;
    if (mixer) mixer.update(dt);
    if (spray) updateSpray(dt);
    // на телефоне логотип ещё и поднят (PHONE_LOGO_LIFT): низ первого экрана
    // занимает фото-лента с H1, и слово CLEAN должно кончаться выше её верха
    coin.position.y = Math.sin(t * 0.8) * BOB + k * 3.6
        + (PHONE_LAYOUT.matches ? PHONE_LOGO_LIFT : 0);
    // тот же брейкпоинт, что в emblem.css (@media max-width:768px), — на
    // ширине ровно 768px телефонная вёрстка не должна получать десктопный сдвиг
    coin.position.x = PHONE_LAYOUT.matches ? 0 : 1.4;
    // Logo exits early and fast so it clears the frame before the map dominates.
    const coinFade = Math.max(0, 1 - k * 1.5);
    coin.scale.setScalar(Math.max(0.001, 1 - k * 1.35));
    coin.visible = k < 0.72;
    fade(coinMats, coinFade);
    glow.position.copy(coin.position);
    glow.material.opacity = coinFade * 0.9;

    // Map enters later, eased, so it rises after the logo has cleared — a clean
    // handoff instead of both sitting in the frame at once.
    const mk = Math.min(1, Math.max(0, (k - 0.22) / 0.6));
    const mke = mk * mk * (3 - 2 * mk);
    map.visible = k > 0.2;
    // dolly into the city as the act ends — the wipe then cleans the lens
    camera.position.z = 6 - k * 1.2;
    // smooth, eased zoom toward the button/pinch target
    userZoom += (zoomTarget - userZoom) * Math.min(1, dt * 8);
    if (Math.abs(camera.zoom - userZoom) > 0.0005) { camera.zoom = userZoom; camera.updateProjectionMatrix(); }
    // user drag adds a persistent yaw/pitch on top of the idle sway
    mapYaw += mapYawVel * dt * 60;
    mapYawVel *= Math.pow(0.06, dt);
    const swayScale = coarsePointer ? 0.3 : 1;
    map.rotation.x = Math.max(-1.5, Math.min(-0.4, -1.15 + Math.sin(t * 0.25) * 0.03 * swayScale + (1 - mke) * -0.4));
    map.rotation.y = Math.sin(t * 0.15) * 0.1 * swayScale + mapYaw;
    // slight push-in at the end so the wipe reads as moving INTO the scene
    map.scale.setScalar(0.6 + 0.5 * mke + 0.18 * mke * mke);
    map.position.y = -0.25 + (1 - mke) * -0.7;
    fade(mapMats, mke);
    rings.forEach((r) => {
        const p = (t * 0.4 + r.userData.phase) % 1;
        r.scale.setScalar(1 + p * 3.2);
        r.material.opacity = (1 - p) * 0.55 * mke;
    });

    tilt.x += (mouse.y * 0.1 - tilt.x) * 0.05;
    tilt.y += (mouse.x * 0.14 - tilt.y) * 0.05;
    motes.rotation.y += dt * 0.03;

    // the copy blocks are position:fixed, so they would float over whatever
    // follows the hero — watch the footer (standalone) or the hero's own end
    // (embedded on the homepage, where normal content follows the stage)
    const hideOverlay = embedded
        ? window.scrollY + window.innerHeight > stage.offsetTop + stage.clientHeight - 40
        : footerVisible;
    if (hideOverlay) { closeTownCard(); closeCalcTransient(); closeQuote(); closeMenu(); }
    if (menuBtn) menuBtn.classList.toggle('is-on', !hideOverlay);
    if (copy1) {
        const copy1Gone = hideOverlay || k >= 0.5;
        copy1.style.opacity = copy1Gone ? '0' : String(Math.max(0, 1 - k * 2));
        copy1.style.visibility = copy1Gone ? 'hidden' : '';
    }
    if (copy2) { copy2.style.opacity = hideOverlay ? '0' : String(Math.max(0, k * 2 - 0.9)); copy2.style.visibility = hideOverlay ? 'hidden' : ''; }
    if (hint) hint.style.opacity = hideOverlay ? '0' : '1';
    if (pickerEl) pickerEl.classList.toggle('is-on', k > 0.45 && !hideOverlay);
    if (zoomEl) zoomEl.classList.toggle('is-on', k > 0.45 && !hideOverlay);
    // Cabinet lives in act 1 only — on the map it would cover the town picker.
    if (cabinetBtn) {
        const cabOn = k <= 0.45 && !hideOverlay;
        cabinetBtn.classList.toggle('is-on', cabOn);
        if (!cabOn) closeCabinet();
    }
    // per-town plaques: projected each frame. Desktop keeps every town label
    // (nudged apart in pixels); phones show a prioritized, non-overlapping set
    // that grows as you zoom in, so the overview stays readable instead of
    // turning into a pile of 28 scattered pills.
    if (townLabelsEl) {
        const showPlaques = k > 0.45 && !hideOverlay && wipeNow === 0;
        if (!showPlaques) {
            placedCities.forEach(({ city }) => {
                if (city.labelEl) city.labelEl.style.display = 'none';
            });
        } else {
            const vw = window.innerWidth, vh = window.innerHeight;
            // синхронно с CSS-брейкпоинтом max-width:768px (emblem.css)
            const compact = vw <= 768;
            const items = [];
            placedCities.forEach(({ city }) => {
                const el = city.labelEl;
                if (!el || !city.node) return;
                city.node.getWorldPosition(_labelV);
                _labelV.project(camera);
                if (_labelV.z > 1) { el.style.display = 'none'; return; }
                el.style.display = 'block';
                if (!city.labelW) {
                    city.labelW = el.offsetWidth || Math.max(54, city.name.length * 7 + 20);
                    city.labelH = el.offsetHeight || 24;
                }
                const sx = (_labelV.x * 0.5 + 0.5) * vw;
                const sy = (-_labelV.y * 0.5 + 0.5) * vh;
                items.push({
                    city, el, w: city.labelW, h: city.labelH,
                    x: sx, y: sy + 16 + city.labelH / 2,
                    ox: sx, oy: sy + 16 + city.labelH / 2,
                });
            });
            if (compact) {
                // Phones: only labels that fit without overlapping. Priority:
                // selected town, Warszawa, then nearest to the map centre; the
                // rest appear automatically as zooming spreads towns apart.
                const cx = vw / 2, cy = vh * 0.5;
                const rank = (it) => (it.city === selectedCity ? -1 : it.city.isWarsaw ? 0 : 1);
                items.sort((a, b) => {
                    const ra = rank(a), rb = rank(b);
                    if (ra !== rb) return ra - rb;
                    return Math.hypot(a.ox - cx, a.oy - cy) - Math.hypot(b.ox - cx, b.oy - cy);
                });
                const placed = [];
                const maxLabels = userZoom > 1.5 ? 14 : 9;
                // Embedded homepage shifts the picker below the Menu button on
                // phones — keep projected town pills out from under it.
                const topSafe = embedded ? 176 : 56;
                items.forEach((it) => {
                    const half = it.w / 2;
                    const x = Math.max(half + 4, Math.min(vw - half - 4, it.x));
                    const y = Math.max(topSafe + 12 + it.h / 2, Math.min(vh - 64 - it.h / 2, it.y));
                    if (placed.length >= maxLabels || it.oy < topSafe - 20 || it.oy > vh - 56) {
                        it.el.style.display = 'none';
                        return;
                    }
                    const clash = placed.some((p) => (
                        Math.abs(p.x - x) < (p.w + it.w) / 2 + 5
                        && Math.abs(p.y - y) < (p.h + it.h) / 2 + 4
                    ));
                    if (clash) { it.el.style.display = 'none'; return; }
                    it.el.style.transform = `translate(${x}px, ${y}px) translateX(-50%) translateY(-50%)`;
                    placed.push({ x, y, w: it.w, h: it.h });
                });
            } else {
                const pad = 4, maxPush = 20;
                for (let iter = 0; iter < 8; iter++) {
                    let moved = false;
                    for (let i = 0; i < items.length; i++) {
                        for (let j = i + 1; j < items.length; j++) {
                            const a = items[i], b = items[j];
                            const overlapX = (a.w + b.w) / 2 + pad - Math.abs(a.x - b.x);
                            const overlapY = (a.h + b.h) / 2 + pad - Math.abs(a.y - b.y);
                            if (overlapX <= 0 || overlapY <= 0) continue;
                            const dir = b.y >= a.y ? 1 : -1;
                            const push = (overlapY / 2 + 1) * dir;
                            [[a, -1], [b, 1]].forEach(([t, s]) => {
                                const ny = t.y + push * s;
                                t.y = Math.max(t.oy - maxPush, Math.min(t.oy + maxPush, ny));
                                moved = true;
                            });
                        }
                    }
                    if (!moved) break;
                }
                items.forEach((it) => {
                    const half = it.w / 2;
                    const x = Math.max(half + 2, Math.min(vw - half - 2, it.x));
                    const y = Math.max(it.h / 2 + 2, Math.min(vh - it.h / 2 - 2, it.y));
                    it.el.style.transform = `translate(${x}px, ${y}px) translateX(-50%) translateY(-50%)`;
                });
            }
        }
    }
    if (selRing) {
        selRing.visible = !!(selectedCity && selectedCity.node) && k > 0.45;
        if (selectedCity && selectedCity.node) {
            selRing.position.set(selectedCity.node.position.x, selectedCity.node.position.y, 0.37);
            selRing.scale.setScalar(1 + 0.25 * Math.sin(t * 4));
        }
    }
    updateMapLabel(k, hideOverlay);

    renderer.render(scene, camera);
}

// Account cabinet: toggle the panel; language buttons POST to set_language
// with a language-prefix-stripped next so the redirect lands on the new locale.
function closeCabinet() {
    if (cabinetPanel) cabinetPanel.hidden = true;
    if (cabinetBtn) cabinetBtn.setAttribute('aria-expanded', 'false');
}
function toggleCabinet() {
    if (!cabinetPanel) return;
    const willOpen = cabinetPanel.hidden;
    cabinetPanel.hidden = !willOpen;
    if (cabinetBtn) cabinetBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    if (willOpen) closeMenu();
}

function closeMenu() {
    if (menuPanel) menuPanel.hidden = true;
    if (menuBtn) menuBtn.setAttribute('aria-expanded', 'false');
}
function toggleMenu() {
    if (!menuPanel) return;
    const willOpen = menuPanel.hidden;
    menuPanel.hidden = !willOpen;
    if (menuBtn) menuBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    if (willOpen) closeCabinet();
}

function init() {
    if (!embedded) document.body.classList.add('emblem-page');
    renderer = new THREE.WebGLRenderer({
        canvas, antialias: !IS_COARSE, alpha: true, powerPreference: 'high-performance',
        // Paused loop (form open / tab hidden) keeps the last rendered frame on
        // screen instead of letting the drawing buffer clear to black.
        preserveDrawingBuffer: true,
    });
    baseDpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
    // Touch starts just below CSS resolution so the first frames are smooth;
    // adaptive quality steps up to baseDpr when the device has headroom.
    renderDpr = IS_COARSE ? Math.min(baseDpr, 0.9) : baseDpr;
    renderer.setPixelRatio(renderDpr);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.3;
    scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
    camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.set(0, 0.2, 6);
    clock = new THREE.Clock();
    raycaster = new THREE.Raycaster();
    pointer = new THREE.Vector2();

    const start = (gltf) => {
        coin = buildLogo(gltf);
        spray = buildSpray(coin);
        collectMats(coin, coinMats);
        coinMats.forEach((m) => { m.userData.base = m.opacity ?? 1; });
        scene.add(coin);
        map = buildWarsawMap();
        collectMats(map, mapMats);
        mapMats.forEach((m) => { m.userData.base = m.opacity ?? 1; });
        map.visible = false;
        scene.add(map);
        // Stream the landmark kit during act 1 so the map never shows the
        // fallback dots first (no dot→landmark flash on scroll).
        requestGroundMarkers();
        glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
        glow.scale.setScalar(9);
        scene.add(glow);
        motes = buildMotes();
        scene.add(motes);
        const key = new THREE.DirectionalLight(0xfff2dd, 2.6);
        key.position.set(3, 4, 5);
        scene.add(key);
        const rim = new THREE.DirectionalLight(0xD4BC5E, 1.9);
        rim.position.set(-4, -2, -3);
        scene.add(rim);
        // warm frontal glow so golds read vivid instead of flat
        const warmth = new THREE.PointLight(0xffd27a, 9, 8, 2);
        warmth.position.set(0, 1.2, 2.6);
        scene.add(warmth);
        onResize();
        stage.classList.add('is-live');
        // 3D is live: fade the boot veil out (keep gc-boot so it stays displayed
        // during the fade), then remove the element and the class together.
        const bootVeil = document.getElementById('emblem-boot');
        if (bootVeil) {
            setTimeout(() => { bootVeil.remove(); document.documentElement.classList.remove('gc-boot'); }, 700);
        } else {
            document.documentElement.classList.remove('gc-boot');
        }
        canvas.addEventListener('pointerdown', onPointerDown);
        canvas.addEventListener('pointerleave', () => { if (tip) tip.style.display = 'none'; });
        window.addEventListener('pointermove', onPointerMove);
        window.addEventListener('pointerup', onPointerUp);
        window.addEventListener('pointercancel', onPointerCancel);
        window.addEventListener('scroll', onScroll, { passive: true });
        window.addEventListener('resize', onResize);
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') { closeTownCard(); closeCalc(); closeQuote(); }
        });
        // town card + quick-quote wiring
        if (townClose) townClose.addEventListener('click', closeTownCard);
        if (pickerInput) pickerInput.addEventListener('input', onPickerInput);
        if (geoBtn) geoBtn.addEventListener('click', useMyLocation);
        if (heroCta) heroCta.addEventListener('click', onHeroCtaClick);
        if (heroOrder) heroOrder.addEventListener('click', onHeroOrderClick);
        if (calcTownSelect) {
            [...CITIES].sort((a, b) => a.name.localeCompare(b.name, 'pl')).forEach((c) => {
                const opt = document.createElement('option');
                opt.value = c.name;
                opt.textContent = c.charge > 0 ? `${c.name} (+${fmtPLN(c.charge)})` : c.name;
                calcTownSelect.appendChild(opt);
            });
            calcTownSelect.addEventListener('change', () => {
                const city = CITIES.find((c) => c.name === calcTownSelect.value);
                if (!city) {
                    pickedCity = null;
                    if (calcTownMsg) calcTownMsg.textContent = '';
                    updateCalcSummary();
                    requestPrice();
                    return;
                }
                rememberTown(city);
                selectedCity = city;
                updateCalcSummary();
                requestPrice();
            });
        }
        const zoomInBtn = document.getElementById('emblem-zoom-in');
        const zoomOutBtn = document.getElementById('emblem-zoom-out');
        if (zoomInBtn) zoomInBtn.addEventListener('click', () => { zoomTarget = Math.min(2.5, zoomTarget * 1.25); });
        if (zoomOutBtn) zoomOutBtn.addEventListener('click', () => { zoomTarget = Math.max(0.6, zoomTarget / 1.25); });
        if (cabinetBtn) cabinetBtn.addEventListener('click', (e) => { e.stopPropagation(); toggleCabinet(); });
        const cabinetClose = document.getElementById('emblem-cabinet-close');
        if (cabinetClose) cabinetClose.addEventListener('click', closeCabinet);
        if (menuBtn) menuBtn.addEventListener('click', (e) => { e.stopPropagation(); toggleMenu(); });
        const menuCloseBtn = document.getElementById('emblem-menu-close');
        if (menuCloseBtn) menuCloseBtn.addEventListener('click', closeMenu);
        // Every language switcher inside the act shares the origin-locked handler.
        document.querySelectorAll('.emblem-stage [data-lang]').forEach((b) => {
            b.addEventListener('click', () => {
                // Origin-locked switch: swap the language prefix on the current
                // host. The URL prefix selects the locale, so no server redirect
                // is involved and the switch can never leap to another domain.
                const lang = b.dataset.lang;
                const path = location.pathname.replace(/^\/(pl|en|ru|uk)(?=\/|$)/, '');
                location.assign(location.origin + '/' + lang + (path || '/') + location.search);
            });
        });
        document.addEventListener('click', (e) => {
            if (cabinetPanel && !cabinetPanel.hidden && !cabinetPanel.contains(e.target)
                && cabinetBtn && !cabinetBtn.contains(e.target)) closeCabinet();
            if (menuPanel && !menuPanel.hidden && !menuPanel.contains(e.target)
                && menuBtn && !menuBtn.contains(e.target)) closeMenu();
        });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') { closeCabinet(); closeMenu(); }
        });
        if (quoteClose) quoteClose.addEventListener('click', closeQuote);
        if (townQuoteBtn) {
            townQuoteBtn.addEventListener('click', () => openQuote(pickedCity ? pickedCity.name : ''));
        }
        if (quoteForm) quoteForm.addEventListener('submit', submitQuote);
        if (townCalc) {
            townCalc.addEventListener('click', () => openCalc());
        }
        if (calcClose) calcClose.addEventListener('click', closeCalc);
        if (calcBook) calcBook.addEventListener('click', bookFromCalc);
        const calcBack = calcDrawer && calcDrawer.querySelector('#emblem-calc-back');
        const calcNext = calcDrawer && calcDrawer.querySelector('#emblem-calc-next');
        const calcStepJump = (dir) => {
            const svc = checkedService();
            let n = currentCalcStep() + dir;
            // У окон нет шага 2: доп. услуги и частота к ним не применяются.
            if (svc && svc.dataset.window === '1' && n === 2) n += dir;
            return n;
        };
        if (calcBack) calcBack.addEventListener('click', () => setCalcStep(calcStepJump(-1)));
        if (calcNext) calcNext.addEventListener('click', () => setCalcStep(calcStepJump(1)));
        if (calcDrawer) {
            calcDrawer.querySelectorAll('.emblem-extra').forEach((row) => {
                row.querySelectorAll('button[data-extra-step]').forEach((btn) => {
                    btn.addEventListener('click', () => {
                        const out = row.querySelector('output');
                        out.textContent = String(Math.min(20, Math.max(0, (parseInt(out.textContent, 10) || 0) + Number(btn.dataset.extraStep))));
                        requestPrice();
                    });
                });
                const check = row.querySelector('.emblem-extra-check');
                if (check) check.addEventListener('change', requestPrice);
            });
        }
        document.querySelectorAll('input[name="calc_service"]').forEach((el) => {
            el.addEventListener('change', () => { syncCalcFields(); requestPrice(); });
        });
        document.querySelectorAll('input[name="calc_freq"]').forEach((el) => {
            el.addEventListener('change', requestPrice);
        });
        if (calcWindows) {
            calcWindows.addEventListener('input', requestPrice);
            calcWindows.addEventListener('change', () => {
                const v = parseInt(calcWindows.value, 10);
                calcWindows.value = String(Math.min(500, Math.max(5, Number.isFinite(v) ? v : 5)));
                requestPrice();
            });
        }
        if (calcDrawer) {
            calcDrawer.querySelectorAll('.emblem-variant-sqm').forEach((input) => {
                input.addEventListener('input', requestPrice);
                input.addEventListener('change', () => {
                    const v = parseFloat(String(input.value).replace(',', '.'));
                    if (Number.isFinite(v)) {
                        const clamped = Math.min(500, Math.max(0, Number(v.toFixed(2))));
                        if (clamped !== v) input.value = String(clamped);
                    }
                    requestPrice();
                });
            });
        }
        if (calcSqm) {
            calcSqm.addEventListener('input', requestPrice);
            calcSqm.addEventListener('change', () => {
                const v = parseFloat(String(calcSqm.value).replace(',', '.'));
                if (Number.isFinite(v)) {
                    const clamped = Math.min(500, Math.max(10, Number(v.toFixed(2))));
                    if (clamped !== v) calcSqm.value = String(clamped);
                }
                requestPrice();
            });
        }
        if (calcDrawer) {
            calcDrawer.querySelectorAll('.emblem-stepper button[data-step]').forEach((btn) => {
                btn.addEventListener('click', () => {
                    const wrap = btn.closest('.emblem-counter');
                    const field = wrap && wrap.querySelector('output, input');
                    if (!field) return;
                    const min = Number(wrap.dataset.min || 1);
                    const max = Number(wrap.dataset.max || 10);
                    const isInput = field.tagName === 'INPUT';
                    const raw = isInput ? field.value : field.textContent;
                    const current = parseFloat(String(raw).replace(',', '.'));
                    const base = Number.isFinite(current) ? current : min;
                    const next = Math.min(max, Math.max(min, Number((base + Number(btn.dataset.step)).toFixed(2))));
                    if (isInput) field.value = String(next);
                    else field.textContent = String(next);
                    requestPrice();
                });
            });
        }
        try {
            const saved = localStorage.getItem('gc_town');
            if (saved && quoteTown) quoteTown.value = saved;
        } catch (err) { /* storage may be blocked */ }
        document.addEventListener('visibilitychange', () => setRunning(!document.hidden));
        new IntersectionObserver((es) => setRunning(es[0].isIntersecting && !document.hidden), { threshold: 0.05 }).observe(stage);
        if (footerEl) {
            new IntersectionObserver((es) => { footerVisible = es[0].isIntersecting; }, { threshold: 0.01 }).observe(footerEl);
        }
        if (embedded && heroEl) {
            // Планшеты: пока открыт оверлей, rAF-цикл приостановлен и его
            // страховка закрытия не работает, а события scroll при открытом
            // липком ящике доходят не всегда (прокрутка уходит в панель).
            // Observer на классическом hero сам отмечает пересечение границы
            // вьюпорта и повторяет то же идемпотентное условие.
            new IntersectionObserver(() => syncMapActOverlays(), { threshold: 0 }).observe(heroEl);
        }
        if (heroEl) document.body.classList.add('hero-anim');
        animate();
    };

    const modelUrl = stage.dataset.modelLogo;
    if (modelUrl) {
        makeGltfLoader().load(modelUrl, start, undefined, (err) => {
            // no is-live class on failure -> the static logo fallback stays
            console.warn('3D logo failed to load', err);
            document.documentElement.classList.remove('gc-boot');
        });
    }
}

// Boot after all module state has been initialized. Module scripts execute
// after HTML parse, so waiting for window.load only delays the first frame.
if (stage && canvas && !reducedMotion && webglAvailable()) {
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init, { once: true });
    } else {
        init();
    }
} else {
    // No WebGL / reduced motion: skip the veil so the static logo shows at once.
    document.documentElement.classList.remove('gc-boot');
}
