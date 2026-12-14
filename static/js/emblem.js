// Full-page hero: the Blender-authored Gold Clean 3D logo with the broom/spray
// cleaning loop (act 1) and a gold-edged map of Warsaw and its powiats,
// district sparkles and every served town from the DB
// (act 2), driven by scroll. Progressive enhancement: only runs with WebGL +
// motion allowed; else the static logo shows. City outline is stylized.
import * as THREE from 'three';
import { RoomEnvironment } from './vendor/three/environments/RoomEnvironment.js';
import { GLTFLoader } from './vendor/three/loaders/GLTFLoader.js';
import { METRO_OUTLINE } from './metro-outline.js';

const MAX_DPR = 2;
const GOLD = 0xD4BC5E;
const PARTICLES = 220;
const SWAY = 0.4;
const BOB = 0.1;
const SPRAY_MAX = 750;
const SPRAY_RATE = 700;
// Bottle tilt window inside the 18 s Blender loop — mist only in this window.
const SPRAY_START = 13.1;
const SPRAY_END = 15.2;

// Real Warsaw city boundary (geoBoundaries POL ADM2, simplified + decimated).
const WARSAW_CITY = [[20.915,52.354],[20.912,52.353],[20.925,52.340],[20.925,52.329],[20.922,52.324],[20.913,52.322],[20.911,52.324],[20.908,52.322],[20.907,52.323],[20.895,52.321],[20.888,52.313],[20.876,52.315],[20.881,52.309],[20.876,52.299],[20.876,52.280],[20.881,52.280],[20.879,52.265],[20.864,52.250],[20.891,52.247],[20.894,52.242],[20.890,52.232],[20.880,52.232],[20.873,52.229],[20.873,52.226],[20.875,52.225],[20.875,52.217],[20.872,52.215],[20.871,52.209],[20.855,52.206],[20.852,52.201],[20.853,52.197],[20.857,52.191],[20.856,52.188],[20.867,52.191],[20.867,52.182],[20.898,52.183],[20.899,52.184],[20.915,52.186],[20.911,52.180],[20.919,52.177],[20.919,52.171],[20.925,52.168],[20.924,52.166],[20.938,52.160],[20.954,52.156],[20.954,52.153],[20.958,52.150],[20.978,52.143],[20.985,52.139],[20.980,52.133],[20.980,52.128],[20.983,52.124],[20.989,52.124],[20.985,52.120],[20.986,52.118],[20.987,52.116],[20.984,52.112],[20.987,52.111],[20.984,52.106],[20.987,52.105],[20.987,52.104],[21.018,52.104],[21.019,52.106],[21.036,52.106],[21.044,52.113],[21.080,52.098],[21.089,52.104],[21.104,52.106],[21.100,52.108],[21.110,52.113],[21.109,52.114],[21.116,52.119],[21.123,52.120],[21.127,52.126],[21.130,52.127],[21.132,52.123],[21.135,52.123],[21.140,52.133],[21.150,52.140],[21.154,52.140],[21.153,52.143],[21.165,52.145],[21.176,52.147],[21.176,52.148],[21.188,52.151],[21.189,52.149],[21.215,52.152],[21.235,52.159],[21.249,52.153],[21.247,52.152],[21.256,52.147],[21.262,52.152],[21.254,52.157],[21.260,52.162],[21.263,52.167],[21.271,52.169],[21.268,52.170],[21.267,52.173],[21.271,52.172],[21.270,52.174],[21.260,52.183],[21.265,52.186],[21.240,52.196],[21.243,52.199],[21.251,52.202],[21.249,52.204],[21.249,52.207],[21.254,52.209],[21.262,52.210],[21.250,52.223],[21.250,52.232],[21.254,52.235],[21.255,52.239],[21.249,52.237],[21.239,52.236],[21.238,52.245],[21.254,52.246],[21.255,52.253],[21.252,52.253],[21.250,52.263],[21.190,52.256],[21.179,52.257],[21.184,52.260],[21.185,52.266],[21.171,52.277],[21.172,52.289],[21.169,52.291],[21.164,52.290],[21.161,52.286],[21.149,52.279],[21.105,52.274],[21.100,52.285],[21.099,52.286],[21.096,52.286],[21.084,52.303],[21.086,52.303],[21.078,52.322],[21.090,52.324],[21.085,52.337],[21.082,52.337],[21.081,52.343],[21.086,52.344],[21.082,52.354],[21.079,52.354],[21.074,52.367],[21.061,52.366],[21.061,52.363],[21.054,52.363],[21.049,52.362],[21.049,52.364],[21.045,52.364],[21.031,52.362],[21.028,52.365],[21.023,52.357],[21.014,52.356],[21.009,52.357],[21.006,52.364],[20.995,52.362],[20.992,52.363],[20.978,52.359],[20.971,52.359],[20.966,52.368],[20.954,52.368],[20.952,52.366],[20.944,52.366],[20.939,52.362],[20.935,52.363],[20.939,52.358],[20.934,52.360],[20.931,52.358],[20.924,52.360],[20.923,52.357],[20.915,52.354]];
// Decorative district sparkles (not clickable — the DB has one Warszawa row).
const DISTRICTS = [
    ['Śródmieście', 21.01, 52.229], ['Mokotów', 21.02, 52.19], ['Wola', 20.97, 52.23],
    ['Praga-Północ', 21.04, 52.255], ['Ursynów', 21.04, 52.14], ['Żoliborz', 20.99, 52.27],
    ['Bemowo', 20.91, 52.25], ['Białołęka', 21.20, 52.32], ['Wilanów', 21.09, 52.13],
    ['Bielany', 21.05, 52.31], ['Targówek', 21.09, 52.29], ['Ochota', 20.98, 52.19],
];
// Coordinates for every City row in the DB (the model stores no coords).
const CITY_COORDS = {
    'Warszawa': [21.01, 52.23], 'Piastów': [20.71, 52.19], 'Pruszków': [20.81, 52.17],
    'Piaseczno': [21.02, 52.08], 'Sulejówek': [21.27, 52.25], 'Kobyłka': [21.20, 52.34],
    'Ożarów Mazowiecki': [20.80, 52.21], 'Zielonka': [21.13, 52.30], 'Legionowo': [20.93, 52.40],
    'Józefosław': [21.04, 52.13], 'Ząbki': [21.11, 52.31], 'Stare Babice': [20.79, 52.26],
    'Brwinów': [20.72, 52.14], 'Grodzisk Mazowiecki': [20.63, 52.10], 'Marki': [21.11, 52.33],
    'Raszyn': [20.90, 52.13], 'Łomianki': [20.89, 52.33], 'Łazy': [21.00, 52.02],
    'Nowa Iwiczna': [21.03, 52.12], 'Wołomin': [21.24, 52.34], 'Konstancin-Jeziorna': [21.12, 52.08],
    'Jabłonna': [20.91, 52.41], 'Młochów': [20.85, 52.11], 'Milanówek': [20.70, 52.12],
    'Mysłiadło': [21.05, 52.03], 'Nowa Wola': [21.00, 52.09], 'Janki': [20.93, 52.10],
    'Góraszka': [21.31, 52.19],
};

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
const calcRoomsWrap = document.getElementById('emblem-calc-rooms-wrap');
const calcBathWrap = document.getElementById('emblem-calc-bath-wrap');
const calcSqmWrap = document.getElementById('emblem-calc-sqm-wrap');
const calcSum = document.getElementById('emblem-calc-sum');
const calcBreakdown = document.getElementById('emblem-calc-breakdown');
const calcMsg = document.getElementById('emblem-calc-msg');
const calcBook = document.getElementById('emblem-calc-book');
let footerVisible = false;
let pickedCity = null;
let selectedCity = null, selRing = null, warsawCityRef = null;
let wipeNow = 0;
let calcTimer = null;
let calcPrice = null;
const tip = document.getElementById('emblem-city-tip');
const mapLabel = document.getElementById('emblem-map-label');
const pickerEl = document.getElementById('emblem-picker');
const pickerInput = document.getElementById('emblem-picker-input');
const pickerList = document.getElementById('emblem-picker-list');
const pickerMsg = document.getElementById('emblem-picker-msg');
const geoBtn = document.getElementById('emblem-geo');
const wipeEl = document.getElementById('emblem-wipe');
const heroEl = document.querySelector('.hero-section');
// Embedded in the homepage the site chrome stays; standalone /emblem/ hides it.
const embedded = stage.dataset.embedded === '1';

// The DB city list comes from the server (data-cities: name + surcharge), so the
// map always shows every place we actually deliver to — with its real price.
const CITIES = (JSON.parse(stage.dataset.cities || '[]'))
    .map((c) => {
        const lonLat = CITY_COORDS[c.name];
        if (!lonLat) { console.warn('no map coords for city', c.name); return null; }
        return {
            name: c.name,
            charge: Number(c.charge) || 0,
            lon: lonLat[0],
            lat: lonLat[1],
            isWarsaw: c.name === 'Warszawa',
        };
    })
    .filter(Boolean);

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
if (stage && canvas && !reducedMotion && webglAvailable()) {
    window.addEventListener('load', init, { once: true });
}

let renderer, scene, camera, clock, coin, map, glow, motes, mixer, spray;
let running = true;
let scrollT = 0;
let spinVel = 0, dragYaw = 0, dragging = false, dragMoved = false, lastX = 0, lastY = 0;
const mouse = { x: 0, y: 0 };
const tilt = { x: 0, y: 0 };
const rings = [];
const hitDots = [];
let raycaster, pointer;
let coinMats = [], mapMats = [], beacon = null;

// City-scale projection fitted to the whole metro: centre (20.97, 52.215),
// ~5.6 world units per degree so every served town stays in frame.
function m2(lon, lat) { return new THREE.Vector2((lon - 20.97) * 5.6, (lat - 52.215) * 5.6); }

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
    const s = Math.min(visH * 0.6 / size.y, visW * 0.85 / size.x);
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
    const warsawCity = CITIES.find((c) => c.isWarsaw) || CITIES[0];
    const warsaw = warsawCity ? m2(warsawCity.lon, warsawCity.lat) : new THREE.Vector2(0.3, 0.15);
    for (let i = 0; i < 3; i++) {
        const ring = new THREE.Mesh(
            new THREE.RingGeometry(0.1, 0.12, 48),
            new THREE.MeshBasicMaterial({ color: GOLD, transparent: true, opacity: 0.7, side: THREE.DoubleSide, depthWrite: false }),
        );
        ring.position.set(warsaw.x, warsaw.y, 0.34);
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
        d.position.set(p.x, p.y, 0.34);
        group.add(d);
    });
    const dotGeo = new THREE.SphereGeometry(0.045, 12, 8);
    const hitGeo = new THREE.SphereGeometry(0.16, 8, 6);
    const hitMat = new THREE.MeshBasicMaterial({ visible: false });
    CITIES.forEach((city) => {
        const { lon, lat, isWarsaw } = city;
        const p = m2(lon, lat);
        const dot = new THREE.Mesh(dotGeo, new THREE.MeshStandardMaterial({ color: GOLD, metalness: 1, roughness: 0.3, transparent: true }));
        dot.position.set(p.x, p.y, 0.36);
        city.node = dot;   // for the selection ring + the dot-following label
        if (isWarsaw) dot.scale.setScalar(2.1);
        group.add(dot);
        if (isWarsaw) beacon = dot;
        // invisible, larger hit target so a town is easy to tap on phones
        const hit = new THREE.Mesh(hitGeo, hitMat);
        hit.position.set(p.x, p.y, 0.36);
        hit.userData.city = city;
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
    warsawCityRef = warsawCity || null;
    group.position.y = -0.25;
    return group;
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
        charge.textContent = c.charge > 0 ? `+${c.charge.toFixed(2)} zł` : '0 zł';
        btn.append(name, charge);
        btn.addEventListener('click', () => selectCity(c));
        li.appendChild(btn);
        pickerList.appendChild(li);
    });
    pickerList.hidden = false;
}

function useMyLocation() {
    if (!navigator.geolocation) {
        pickerMsg.textContent = pickerEl.dataset.msgUnsupported;
        return;
    }
    geoBtn.disabled = true;
    navigator.geolocation.getCurrentPosition((pos) => {
        geoBtn.disabled = false;
        const { latitude: la, longitude: lo } = pos.coords;
        let best = null, bestD = Infinity;
        CITIES.forEach((c) => {
            const dx = (c.lon - lo) * Math.cos(la * Math.PI / 180) * 111;
            const dy = (c.lat - la) * 111;
            const d = dx * dx + dy * dy;
            if (d < bestD) { bestD = d; best = c; }
        });
        // >60 km away is outside the metro: a wrong auto-pick would mislead.
        if (best && Math.sqrt(bestD) <= 60) selectCity(best);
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
    mapLabel.textContent = city.charge > 0 ? `${city.name} · +${city.charge.toFixed(2)} zł` : city.name;
    mapLabel.style.left = `${(_labelV.x * 0.5 + 0.5) * window.innerWidth}px`;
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
function collectExtras() {
    const extras = [];
    if (!calcDrawer) return extras;
    calcDrawer.querySelectorAll('.emblem-extra').forEach((row) => {
        const id = Number(row.dataset.id);
        const out = row.querySelector('output');
        const check = row.querySelector('.emblem-extra-check');
        if (out) {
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
    if (calcRoomsWrap) calcRoomsWrap.hidden = isSqm;
    if (calcBathWrap) calcBathWrap.hidden = isSqm;
    if (calcSqmWrap) calcSqmWrap.hidden = !isSqm;
}

function openCalc() {
    if (!calcDrawer) return;
    calcDrawer.classList.add('is-open');
    closeTownCard();
    if (quoteForm) quoteForm.classList.remove('is-open');
    syncCalcFields();
    requestPrice();
    track('gc_calc_open', { town: pickedCity ? pickedCity.name : '' });
}

function closeCalc() {
    if (calcDrawer) calcDrawer.classList.remove('is-open');
}

function requestPrice() {
    if (calcTimer) clearTimeout(calcTimer);
    calcTimer = setTimeout(fetchPrice, 250);
}

async function fetchPrice() {
    const svc = checkedService();
    if (!svc || !svc.value) return;
    const isSqm = svc.dataset.sqm === '1';
    const payload = { service_id: Number(svc.value), frequency: checkedFreq(), additional_services: collectExtras() };
    if (isSqm) {
        payload.sqm = parseInt(calcSqm.textContent, 10) || 40;
    } else {
        payload.rooms = parseInt(calcRooms.textContent, 10) || 1;
        payload.bathrooms = parseInt(calcBath.textContent, 10) || 1;
    }
    if (calcMsg) calcMsg.textContent = '…';
    try {
        const resp = await fetch(stage.dataset.calcUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
            body: JSON.stringify(payload),
        });
        const json = await resp.json();
        if (json.error) {
            calcMsg.textContent = json.error;
            calcPrice = null;
        } else {
            calcMsg.textContent = '';
            renderPrice(json.total_price);
        }
    } catch (err) {
        calcMsg.textContent = '⚠️';
        calcPrice = null;
    }
}

function renderPrice(price) {
    calcPrice = price;
    const charge = pickedCity ? pickedCity.charge : 0;
    const total = price + charge;
    if (calcSum) {
        calcSum.textContent = `${total.toFixed(2)} zł`;
        calcSum.classList.remove('is-bump');
        void calcSum.offsetWidth;   // restart the pulse animation
        calcSum.classList.add('is-bump');
    }
    if (calcBreakdown) {
        calcBreakdown.textContent = charge > 0
            ? `${price.toFixed(2)} zł + ${charge.toFixed(2)} zł`
            : '';
    }
    if (calcBook) {
        calcBook.disabled = false;
        calcBook.dataset.total = total.toFixed(2);
    }
    track('gc_calc_price', { town: pickedCity ? pickedCity.name : '', price });
}

function bookFromCalc() {
    if (calcPrice == null) return;
    const town = pickedCity ? pickedCity.name : (quoteTown ? quoteTown.value : '');
    track('gc_calc_book', { town, total: calcBook ? calcBook.dataset.total : '' });
    window.location.href = stage.dataset.orderUrl + (town ? '?city=' + encodeURIComponent(town) : '');
}

function closeTownCard() {
    if (townCard) townCard.classList.remove('is-open');
}

function openTownCard(city) {
    pickedCity = city;
    if (townCard && townName && townCharge) {
        townName.textContent = city.name;
        townCharge.textContent = city.charge > 0 ? `+${city.charge.toFixed(2)} zł` : '0 zł';
        townCard.classList.add('is-open');
    }
    try { localStorage.setItem('gc_town', city.name); } catch (err) { /* storage may be blocked */ }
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
        } else {
            quoteMsg.textContent = json.error || quoteForm.dataset.msgErr || 'Error';
        }
    } catch (err) {
        quoteMsg.textContent = quoteForm.dataset.msgErr || 'Error';
    }
}

function onPointerDown(e) { closeTownCard(); dragging = true; dragMoved = false; lastX = e.clientX; lastY = e.clientY; canvas.setPointerCapture(e.pointerId); }
function onPointerMove(e) {
    mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
    mouse.y = (e.clientY / window.innerHeight) * 2 - 1;
    if (dragging) {
        const dx = e.clientX - lastX, dy = e.clientY - lastY;
        if (Math.abs(dx) + Math.abs(dy) > 3) dragMoved = true;
        if (scrollT < 0.5) {
            spinVel += dx * 0.0004;
        } else {
            map.rotation.y += dx * 0.004;
            map.rotation.x = Math.min(-0.45, Math.max(-1.4, map.rotation.x + dy * 0.003));
        }
        lastX = e.clientX; lastY = e.clientY;
    } else if (scrollT >= 0.5 && tip) {
        const city = cityAt(e);
        canvas.style.cursor = city ? 'pointer' : 'grab';
        if (city) {
            tip.textContent = city.charge > 0
                ? `${city.name} · +${city.charge.toFixed(2)} zł`
                : city.name;
            tip.style.display = 'block';
            tip.style.left = String(e.clientX) + 'px';
            tip.style.top = String(e.clientY - 34) + 'px';
        } else {
            tip.style.display = 'none';
        }
    }
}
function onPointerUp(e) {
    dragging = false;
    if (!dragMoved && scrollT >= 0.5) {
        const city = cityAt(e);
        if (city) {
            selectedCity = city;
            openTownCard(city);
        }
    }
}

function onScroll() {
    const dist = stage.clientHeight - window.innerHeight;
    const raw = dist > 0 ? (window.scrollY - stage.offsetTop) / dist : 0;
    scrollT = Math.min(1, Math.max(0, raw));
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
        canvas.style.opacity = '1';
        canvas.style.pointerEvents = wipe >= 1 ? 'none' : 'auto';
        if (wipeEl) {
            wipeEl.style.top = `${heroTop}px`;
            wipeEl.style.opacity = heroTop > vh ? '0' : String(Math.min(1, Math.max(0, heroTop / 120)));
        }
        if (heroEl) heroEl.classList.toggle('is-entered', heroTop < vh * 0.95);
        // no town UI may follow the visitor out of the map act
        if (tip) tip.style.display = 'none';
        if (heroTop < vh || raw < 0.35) closeTownCard();
        // chrome returns only when the classic site nearly fills the viewport
        if (raw < 0.9) document.body.classList.add('home-3d');
        else if (wipe > 0.9) document.body.classList.remove('home-3d');
    } else {
        const canvasFade = 1 - Math.min(1, Math.max(0, (raw - 0.98) / 0.07));
        canvas.style.opacity = String(canvasFade);
        canvas.style.pointerEvents = canvasFade > 0.01 ? 'auto' : 'none';
        if (heroEl) heroEl.classList.toggle('is-entered', raw > 1.02);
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

function animate() {
    requestAnimationFrame(animate);
    if (!running) return;
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;
    const k = scrollT * scrollT * (3 - 2 * scrollT);

    spinVel *= 0.98;
    dragYaw = Math.max(-1.2, Math.min(1.2, dragYaw + spinVel * dt));
    // Sway instead of a full spin: the letters must stay readable.
    coin.rotation.y = Math.sin(t * 0.45) * SWAY + dragYaw;
    if (mixer) mixer.update(dt);
    if (spray) updateSpray(dt);
    coin.position.y = Math.sin(t * 0.8) * BOB + k * 3.6;
    coin.scale.setScalar(Math.max(0.001, 1 - k * 0.9));
    coin.visible = k < 0.97;
    fade(coinMats, 1 - k);
    glow.position.copy(coin.position);
    glow.material.opacity = (1 - k) * 0.9;

    map.visible = k > 0.03;
    // dolly into the city as the act ends — the wipe then cleans the lens
    camera.position.z = 6 - k * 1.2;
    map.rotation.x = -1.15 + Math.sin(t * 0.25) * 0.03 + (1 - k) * -0.4;
    map.rotation.y = Math.sin(t * 0.15) * 0.1;
    // slight push-in at the end so the wipe reads as moving INTO the scene
    map.scale.setScalar(0.6 + 0.5 * k + 0.18 * k * k);
    map.position.y = -0.25 + (1 - k) * -0.7;
    fade(mapMats, k);
    rings.forEach((r) => {
        const p = (t * 0.4 + r.userData.phase) % 1;
        r.scale.setScalar(1 + p * 3.2);
        r.material.opacity = (1 - p) * 0.55 * k;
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
    if (copy1) { copy1.style.opacity = hideOverlay ? '0' : String(Math.max(0, 1 - k * 2)); copy1.style.visibility = hideOverlay ? 'hidden' : ''; }
    if (copy2) { copy2.style.opacity = hideOverlay ? '0' : String(Math.max(0, k * 2 - 0.9)); copy2.style.visibility = hideOverlay ? 'hidden' : ''; }
    if (hint) hint.style.opacity = hideOverlay ? '0' : '1';
    if (pickerEl) pickerEl.classList.toggle('is-on', k > 0.45 && !hideOverlay);
    if (selRing) {
        selRing.visible = !!selectedCity && k > 0.45;
        if (selectedCity) {
            selRing.position.set(selectedCity.node.position.x, selectedCity.node.position.y, 0.37);
            selRing.scale.setScalar(1 + 0.25 * Math.sin(t * 4));
        }
    }
    updateMapLabel(k, hideOverlay);

    renderer.render(scene, camera);
}

function init() {
    if (!embedded) document.body.classList.add('emblem-page');
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, MAX_DPR));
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
        canvas.addEventListener('pointerdown', onPointerDown);
        canvas.addEventListener('pointerleave', () => { if (tip) tip.style.display = 'none'; });
        window.addEventListener('pointermove', onPointerMove);
        window.addEventListener('pointerup', onPointerUp);
        window.addEventListener('scroll', onScroll, { passive: true });
        window.addEventListener('resize', onResize);
        // town card + quick-quote wiring
        if (townClose) townClose.addEventListener('click', closeTownCard);
        if (pickerInput) pickerInput.addEventListener('input', onPickerInput);
        if (geoBtn) geoBtn.addEventListener('click', useMyLocation);
        if (quoteClose) quoteClose.addEventListener('click', closeQuote);
        if (townQuoteBtn) {
            townQuoteBtn.addEventListener('click', () => openQuote(pickedCity ? pickedCity.name : ''));
        }
        if (quoteForm) quoteForm.addEventListener('submit', submitQuote);
        if (townCalc) {
            townCalc.addEventListener('click', openCalc);
        }
        if (calcClose) calcClose.addEventListener('click', closeCalc);
        if (calcBook) calcBook.addEventListener('click', bookFromCalc);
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
        if (calcDrawer) {
            calcDrawer.querySelectorAll('.emblem-stepper button[data-step]').forEach((btn) => {
                btn.addEventListener('click', () => {
                    const wrap = btn.closest('.emblem-counter');
                    const out = wrap && wrap.querySelector('output');
                    if (!out) return;
                    const min = Number(wrap.dataset.min || 1);
                    const max = Number(wrap.dataset.max || 10);
                    const next = Math.min(max, Math.max(min, (parseInt(out.textContent, 10) || min) + Number(btn.dataset.step)));
                    out.textContent = String(next);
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
        if (heroEl) document.body.classList.add('hero-anim');
        animate();
    };

    const modelUrl = stage.dataset.modelLogo;
    if (modelUrl) {
        new GLTFLoader().load(modelUrl, start, undefined, (err) => {
            // no is-live class on failure -> the static logo fallback stays
            console.warn('3D logo failed to load', err);
        });
    }
}
