// Full-page POV walk-through of the clean-home diorama. Progressive enhancement:
// runs only with WebGL + motion allowed; otherwise the stacked HTML fallback stays.
// Authoring coords are Blender Z-up; b2t() maps to the Y-up glTF/Three.js frame.
import * as THREE from 'three';
import { GLTFLoader } from './vendor/three/loaders/GLTFLoader.js';
import { RoomEnvironment } from './vendor/three/environments/RoomEnvironment.js';

const MAX_DPR = 2;
const EYE = 1.5;
const WALK_SPEED = 2.2;
const PLAYER_RADIUS = 0.25;
const LOOK_SPEED = 0.0032;
const PITCH_MIN = -1.2, PITCH_MAX = 1.2;
const VACUUM_SPEED = 0.5;
const COLLECT_RADIUS = 0.35;
const TOUR_INTERVAL = 6000;
const BOUNDS = { x: [-3.1, 3.1], y: [-2.1, 2.1] };

// Wall colliders as Blender-plan AABBs [x0,x1,y0,y1]; door gaps left passable.
const COLLIDERS = [
    [-3.3, 3.3, 2.14, 2.3],
    [-3.3, -3.14, -2.3, 2.3],
    [-3.3, 3.3, -2.3, -2.14],
    [3.14, 3.3, -2.3, 2.3],
    [0.14, 0.26, -2.3, -0.6],
    [0.14, 0.26, 0.6, 2.3],
    [1.14, 1.26, -2.3, -1.2],
    [1.14, 1.26, -0.3, 0.6],
    [1.2, 3.3, 0.54, 0.66],
    [1.2, 2.06, -1.23, -1.17],   // ajar bathroom door leaf inside the bath
];
const ROOMS = {
    entry: { stand: [0.7, -1.6], look: [-0.5, 0.2] },
    living: { stand: [-1.4, -0.6], look: [-3.0, 0.6] },
    kitchen: { stand: [1.5, 1.5], look: [2.5, 1.7] },
    bath: { stand: [1.8, -0.9], look: [2.6, -1.7] },
};
const ROOM_ORDER = ['entry', 'living', 'kitchen', 'bath'];
const HOTSPOTS = { living: [-1.6, 0.5], kitchen: [2.2, 1.4], bath: [2.2, -1.2] };
// Point lights sit at the actual lamp fixtures, not generic room centres.
const ROOM_LIGHTS = { living: [-1.5, 0.5], kitchen: [2.3, 1.2], bath: [2.2, -1.2], entry: [0.7, 0.0] };
// Vacuum patrol loop, Blender plan coords — every waypoint and every segment
// was checked against the wall AABBs, so the vacuum never clips furniture or walls.
const VAC_PATH = [
    [-1.6, -0.6], [-2.3, 0.3], [-0.9, 1.0], [-0.2, 0.3],
    [0.7, 0.3], [0.7, -0.4], [1.7, -0.9], [2.4, -0.9], [1.7, -0.5],
    [0.7, -0.3], [0.7, 1.1], [1.45, 1.25], [1.45, 0.8], [0.7, 0.8], [-0.2, 0.3],
];

const stage = document.getElementById('immersive-stage');
const canvas = document.getElementById('immersive-canvas');
const poster = document.getElementById('immersive-poster');

function b2t(v) { return new THREE.Vector3(v[0], v[2], -v[1]); }
function webglAvailable() {
    const probe = document.createElement('canvas');
    // capability probe: null context = no WebGL, not an error to surface
    return !!(probe.getContext('webgl2') || probe.getContext('webgl'));
}

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
if (stage && canvas && !reducedMotion && webglAvailable()) {
    window.addEventListener('load', init, { once: true });
}

let renderer, scene, camera, raycaster, pointer, clock;
let running = true;
let vacBody = null, vacTurret = null, vacSeg = 0, vacT = 0;
let tourTimer = null, tourIdx = 0, tvVideo = null;
const markers = [];
const debris = [];
const keys = { f: false, b: false, l: false, r: false };
const player = { x: 0.7, y: -1.6, yaw: 0, pitch: -0.05 };

function teleport(name) {
    const r = ROOMS[name] || ROOMS.entry;
    player.x = r.stand[0];
    player.y = r.stand[1];
    const dx = r.look[0] - r.stand[0], dy = r.look[1] - r.stand[1];
    player.yaw = Math.atan2(-dx, dy);
    player.pitch = -0.05;
    stage.querySelectorAll('.immersive-nav button').forEach((b) => {
        b.classList.toggle('is-active', b.dataset.room === name);
    });
    stage.querySelectorAll('.immersive-panel').forEach((p) => {
        p.classList.toggle('is-active', p.dataset.room === name);
    });
}

function collide() {
    for (const [x0, x1, y0, y1] of COLLIDERS) {
        const cx = Math.min(x1, Math.max(x0, player.x));
        const cy = Math.min(y1, Math.max(y0, player.y));
        const dx = player.x - cx, dy = player.y - cy;
        const d = Math.hypot(dx, dy);
        if (d < PLAYER_RADIUS && d > 1e-6) {
            player.x = cx + (dx / d) * PLAYER_RADIUS;
            player.y = cy + (dy / d) * PLAYER_RADIUS;
        } else if (d <= 1e-6) {
            player.y = y0 - PLAYER_RADIUS;
        }
    }
    player.x = Math.min(BOUNDS.x[1], Math.max(BOUNDS.x[0], player.x));
    player.y = Math.min(BOUNDS.y[1], Math.max(BOUNDS.y[0], player.y));
}

function stepPlayer(dt) {
    const fx = -Math.sin(player.yaw), fy = Math.cos(player.yaw);
    const rx = Math.cos(player.yaw), ry = Math.sin(player.yaw);
    let mx = 0, my = 0;
    if (keys.f) { mx += fx; my += fy; }
    if (keys.b) { mx -= fx; my -= fy; }
    if (keys.r) { mx += rx; my += ry; }
    if (keys.l) { mx -= rx; my -= ry; }
    const len = Math.hypot(mx, my);
    if (len > 0) {
        player.x += (mx / len) * WALK_SPEED * dt;
        player.y += (my / len) * WALK_SPEED * dt;
        collide();
    }
}

function stepVacuum(dt) {
    if (!vacBody) return;
    const a = VAC_PATH[vacSeg], b = VAC_PATH[(vacSeg + 1) % VAC_PATH.length];
    const segLen = Math.hypot(b[0] - a[0], b[1] - a[1]);
    vacT += (VACUUM_SPEED * dt) / segLen;
    if (vacT >= 1) { vacT = 0; vacSeg = (vacSeg + 1) % VAC_PATH.length; }
    const px = a[0] + (b[0] - a[0]) * vacT;
    const py = a[1] + (b[1] - a[1]) * vacT;
    vacBody.position.set(px, 0.05, -py);
    vacBody.rotation.y = Math.atan2(b[0] - a[0], -(b[1] - a[1]));
    if (vacTurret) vacTurret.position.set(px, 0.11, -py);
    for (const g of debris) {
        if (g.visible && Math.hypot(g.position.x - px, g.position.z + py) < COLLECT_RADIUS) {
            g.visible = false;
        }
    }
}

function spawnDebris() {
    const geo = new THREE.BoxGeometry(0.04, 0.01, 0.04);
    const mat = new THREE.MeshStandardMaterial({ color: 0x4a4a42 });
    for (let i = 0; i < 40; i++) {
        const m = new THREE.Mesh(geo, mat);
        const x = -3.0 + Math.random() * 6.0;
        const y = -2.0 + Math.random() * 4.0;
        m.position.set(x, 0.012, -y);
        m.rotation.y = Math.random() * Math.PI;
        scene.add(m);
        debris.push(m);
    }
}

// Distant photo sky behind the real 3D exterior, so the horizon still reads photographic.
function addBackdrops() {
    const url = stage.dataset.texWarsaw;
    if (!url) return;
    new THREE.TextureLoader().load(url, (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        const mat = new THREE.MeshBasicMaterial({ map: tex, fog: false });
        const geo = new THREE.PlaneGeometry(240, 120);
        const spots = [
            { pos: [0, 30, -120], rotY: 0 },
            { pos: [-120, 30, 0], rotY: Math.PI / 2 },
            { pos: [0, 30, 120], rotY: Math.PI },
            { pos: [120, 30, 0], rotY: -Math.PI / 2 },
        ];
        spots.forEach(({ pos, rotY }) => {
            const m = new THREE.Mesh(geo, mat);
            m.position.set(...pos);
            m.rotation.y = rotY;
            scene.add(m);
        });
    }, undefined, (err) => console.error('warsaw backdrop load failed', err));
}

// Muted looping clip on the TV screen; paused whenever the tour is not running.
function applyVideo(root) {
    const url = stage.dataset.texVideo;
    const mesh = root.getObjectByName('TV_Screen');
    if (!url || !mesh) return;
    const v = document.createElement('video');
    v.src = url;
    v.muted = true;
    v.loop = true;
    v.playsInline = true;
    v.autoplay = true;
    v.addEventListener('canplay', () => { v.play().catch(() => {}); });
    const tex = new THREE.VideoTexture(v);
    tex.colorSpace = THREE.SRGBColorSpace;
    // the TV_Screen plane's glTF UVs render the clip sideways — un-rotate it
    // (flip the sign here if it lands rotated the other way)
    tex.flipY = false;
    tex.center.set(0.5, 0.5);
    tex.rotation = -Math.PI / 2;
    mesh.material = new THREE.MeshBasicMaterial({ map: tex });
    tvVideo = v;
}

// Uploaded artwork on the painting + medallion planes (clone material so the
// shared gold material elsewhere is untouched). Medallion is un-mirrored.
function applyTextures(root) {
    const loader = new THREE.TextureLoader();
    const slots = [
        ['WallArt', stage.dataset.texPainting],
        ['Medallion', stage.dataset.texMedallion],
    ];
    slots.forEach(([name, url]) => {
        const mesh = root.getObjectByName(name);
        if (!mesh || !url) return;
        loader.load(url, (tex) => {
            tex.colorSpace = THREE.SRGBColorSpace;
            if (name === 'Medallion') {
                tex.wrapS = THREE.RepeatWrapping;
                tex.repeat.x = -1;
                tex.offset.x = 1;
            }
            mesh.material = mesh.material.clone();
            mesh.material.map = tex;
            mesh.material.color.set(0xffffff);
            mesh.material.needsUpdate = true;
        }, undefined, (err) => console.error('texture load failed', name, err));
    });
    const mirror = root.getObjectByName('Bath_Mirror');
    if (mirror) {
        mirror.material = new THREE.MeshStandardMaterial({ color: 0xdfe8ec, metalness: 0.9, roughness: 0.05 });
    }
    // laptop screen shows an image (dedicated upload when provided, else the
    // Warsaw view as an interim wallpaper); same UV un-rotate as the TV.
    const laptop = root.getObjectByName('Laptop_Screen');
    const laptopUrl = stage.dataset.texLaptop || stage.dataset.texWarsaw;
    if (laptop && laptopUrl) {
        loader.load(laptopUrl, (tex) => {
            tex.colorSpace = THREE.SRGBColorSpace;
            tex.flipY = false;
            tex.center.set(0.5, 0.5);
            tex.rotation = -Math.PI / 2;
            laptop.material = new THREE.MeshBasicMaterial({ map: tex });
        }, undefined, (err) => console.error('laptop texture failed', err));
    }
}

function onPointerDown(e) { stopTour(); canvas.setPointerCapture(e.pointerId); canvas._drag = { x: e.clientX, y: e.clientY, moved: false }; }
function onPointerMove(e) {
    const d = canvas._drag;
    if (!d) return;
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true;
    player.yaw -= dx * LOOK_SPEED;
    player.pitch = Math.min(PITCH_MAX, Math.max(PITCH_MIN, player.pitch - dy * LOOK_SPEED));
    d.x = e.clientX; d.y = e.clientY;
}
function onPointerUp(e) {
    const d = canvas._drag;
    canvas._drag = null;
    if (d && !d.moved) pickHotspot(e);
}
function pickHotspot(e) {
    const rect = canvas.getBoundingClientRect();
    pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(markers)[0];
    if (hit) teleport(hit.object.userData.room);
}
const KEYMAP = { KeyW: 'f', ArrowUp: 'f', KeyS: 'b', ArrowDown: 'b', KeyA: 'l', ArrowLeft: 'l', KeyD: 'r', ArrowRight: 'r' };
function onKeyDown(e) { const k = KEYMAP[e.code]; if (k) { keys[k] = true; stopTour(); e.preventDefault(); } }
function onKeyUp(e) { const k = KEYMAP[e.code]; if (k) keys[k] = false; }
function onResize() {
    const w = stage.clientWidth, h = stage.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
}
function setRunning(v) {
    running = v;
    if (tvVideo) {
        if (v) tvVideo.play().catch(() => {});
        else tvVideo.pause();
    }
}

function startTour() {
    stopTour();
    tourIdx = 0;
    teleport(ROOM_ORDER[0]);
    tourTimer = setInterval(() => {
        tourIdx = (tourIdx + 1) % ROOM_ORDER.length;
        teleport(ROOM_ORDER[tourIdx]);
    }, TOUR_INTERVAL);
}
function stopTour() { if (tourTimer) { clearInterval(tourTimer); tourTimer = null; } }

function animate() {
    requestAnimationFrame(animate);
    if (!running) return;
    const dt = Math.min(clock.getDelta(), 0.05);
    stepPlayer(dt);
    stepVacuum(dt);
    camera.position.set(player.x, EYE, -player.y);
    camera.rotation.order = 'YXZ';
    camera.rotation.y = player.yaw;
    camera.rotation.x = player.pitch;
    renderer.render(scene, camera);
}

function bindMoveButtons() {
    stage.querySelectorAll('[data-move]').forEach((btn) => {
        const k = btn.dataset.move;
        const on = (e) => { e.preventDefault(); keys[k] = true; stopTour(); };
        const off = () => { keys[k] = false; };
        btn.addEventListener('pointerdown', on);
        btn.addEventListener('pointerup', off);
        btn.addEventListener('pointerleave', off);
        btn.addEventListener('pointercancel', off);
    });
}

function init() {
    document.body.classList.add('immersive-page');
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, MAX_DPR));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.1;
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x9fc3dc);
    scene.fog = new THREE.Fog(0x9fc3dc, 40, 200);
    // environment map so chrome / mirror reflect instead of rendering black
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
    camera = new THREE.PerspectiveCamera(70, 1, 0.05, 300);
    raycaster = new THREE.Raycaster();
    pointer = new THREE.Vector2();
    clock = new THREE.Clock();
    scene.add(new THREE.HemisphereLight(0xffffff, 0x6a5a48, 0.25));
    // sunlight angled in through the back / left windows
    const sun = new THREE.DirectionalLight(0xfff2dd, 2.0);
    sun.position.set(-6, 8, -6);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.left = -9; sun.shadow.camera.right = 9;
    sun.shadow.camera.top = 9; sun.shadow.camera.bottom = -9;
    sun.shadow.camera.near = 0.5; sun.shadow.camera.far = 40;
    sun.shadow.bias = -0.0005;
    scene.add(sun);
    Object.values(ROOM_LIGHTS).forEach(([x, y]) => {
        const l = new THREE.PointLight(0xffe6c0, 10, 7, 2);
        l.position.copy(b2t([x, y, 2.3]));
        l.castShadow = true;
        l.shadow.mapSize.set(512, 512);
        l.shadow.bias = -0.002;
        scene.add(l);
    });
    const tvGlow = new THREE.PointLight(0x88bbff, 3, 3, 2);
    tvGlow.position.copy(b2t([-2.8, 0.5, 1.3]));
    scene.add(tvGlow);
    const ground = new THREE.Mesh(
        new THREE.PlaneGeometry(200, 200),
        new THREE.MeshStandardMaterial({ color: 0x9a9a92 }),
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.02;
    ground.receiveShadow = true;
    scene.add(ground);
    const geo = new THREE.SphereGeometry(0.1, 12, 8);
    const mat = new THREE.MeshBasicMaterial({ color: 0xD4BC5E });
    Object.entries(HOTSPOTS).forEach(([room, [x, y]]) => {
        const m = new THREE.Mesh(geo, mat);
        m.position.copy(b2t([x, y, 1.3]));
        m.userData.room = room;
        scene.add(m);
        markers.push(m);
    });
    spawnDebris();
    addBackdrops();
    onResize();
    stage.classList.add('is-immersive');
    teleport('entry');

    new GLTFLoader().load(
        stage.dataset.model,
        (gltf) => {
            gltf.scene.traverse((o) => {
                if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
            });
            scene.add(gltf.scene);
            vacBody = gltf.scene.getObjectByName('RoboVac_Body');
            vacTurret = gltf.scene.getObjectByName('RoboVac_Turret');
            applyTextures(gltf.scene);
            applyVideo(gltf.scene);
            poster.classList.add('is-hidden');
        },
        undefined,
        (err) => {
            console.error('diorama load failed', err);
            stage.classList.remove('is-immersive');
            document.body.classList.remove('immersive-page');
        },
    );

    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    window.addEventListener('resize', onResize);
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    stage.querySelectorAll('.immersive-nav button').forEach((b) => {
        b.addEventListener('click', () => { stopTour(); teleport(b.dataset.room); });
    });
    const tourBtn = stage.querySelector('[data-action="tour"]');
    if (tourBtn) tourBtn.addEventListener('click', startTour);
    bindMoveButtons();
    document.addEventListener('visibilitychange', () => setRunning(!document.hidden));
    new IntersectionObserver((es) => setRunning(es[0].isIntersecting && !document.hidden), { threshold: 0.05 }).observe(stage);
    animate();
}
