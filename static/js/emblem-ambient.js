// Ambient Gold Clean emblem for the My Orders page: the same Blender logo,
// gold motes and warm lighting as the homepage hero, with the cleaning loop
// playing — but no scroll narrative, map or calculator. Deliberately
// independent of emblem.js so the homepage act can never regress from this.
import * as THREE from 'three';
import { RoomEnvironment } from './vendor/three/environments/RoomEnvironment.js';
import { GLTFLoader } from './vendor/three/loaders/GLTFLoader.js';
import { MeshoptDecoder } from './vendor/three/libs/meshopt_decoder.module.js';

const PARTICLES = 160;
const MAX_DPR = 1.75;
const wrap = document.getElementById('orders-ambient');
const canvas = document.getElementById('orders-ambient-canvas');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const coarsePointer = window.matchMedia('(pointer: coarse)').matches;

function webglAvailable() {
    try {
        const c = document.createElement('canvas');
        return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
    } catch (e) {
        return false;
    }
}

function makeGltfLoader() {
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    return loader;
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

function init() {
    const renderer = new THREE.WebGLRenderer({
        canvas, antialias: true, alpha: true, powerPreference: 'high-performance',
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, MAX_DPR));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.3;
    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.set(0, 0.2, 6);
    const clock = new THREE.Clock();
    let logo = null, mixer = null;
    let px = 0, py = 0;

    const glow = new THREE.Sprite(new THREE.SpriteMaterial({
        map: glowTexture(), blending: THREE.AdditiveBlending,
        depthWrite: false, transparent: true,
    }));
    glow.scale.setScalar(7);
    scene.add(glow);
    const motes = buildMotes();
    scene.add(motes);
    const key = new THREE.DirectionalLight(0xfff2dd, 2.6);
    key.position.set(3, 4, 5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xD4BC5E, 1.9);
    rim.position.set(-4, -2, -3);
    scene.add(rim);
    const warmth = new THREE.PointLight(0xffd27a, 9, 8, 2);
    warmth.position.set(0, 1.2, 2.6);
    scene.add(warmth);

    // Логотип в правой трети на широких экранах, над карточкой на узких
    function fit() {
        if (!logo) return;
        const { model, size, center } = logo.userData;
        const visH = 2 * camera.position.z * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
        const visW = visH * camera.aspect;
        const wide = camera.aspect > 1.05;
        const s = Math.min(
            visH * (wide ? 0.52 : 0.34) / size.y,
            visW * (wide ? 0.42 : 0.8) / size.x,
        );
        model.scale.setScalar(s);
        model.position.set(-center.x * s, -center.y * s, -center.z * s);
        logo.position.set(wide ? visW * 0.22 : 0, wide ? 0 : visH * 0.14, 0);
        glow.position.copy(logo.position);
    }

    function onResize() {
        const w = wrap.clientWidth, h = wrap.clientHeight;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        fit();
    }

    function animate() {
        requestAnimationFrame(animate);
        const dt = Math.min(clock.getDelta(), 0.05);
        const t = clock.elapsedTime;
        if (mixer) mixer.update(dt);
        if (logo) {
            // Плавное покачивание; параллакс только для мыши/пера
            logo.rotation.y = Math.sin(t * 0.35) * 0.16 + (coarsePointer ? 0 : px * 0.08);
            logo.rotation.x = coarsePointer ? 0 : py * 0.04;
        }
        motes.rotation.y = t * 0.02;
        renderer.render(scene, camera);
    }

    if (!coarsePointer) {
        window.addEventListener('pointermove', (e) => {
            px = (e.clientX / window.innerWidth) * 2 - 1;
            py = (e.clientY / window.innerHeight) * 2 - 1;
        }, { passive: true });
    }
    window.addEventListener('resize', onResize);
    onResize();

    makeGltfLoader().load(canvas.dataset.modelLogo, (gltf) => {
        const group = new THREE.Group();
        const model = gltf.scene;
        group.add(model);
        mixer = new THREE.AnimationMixer(model);
        gltf.animations.forEach((clip) => mixer.clipAction(clip).play());
        const box = new THREE.Box3().setFromObject(model);
        group.userData = {
            model,
            size: box.getSize(new THREE.Vector3()),
            center: box.getCenter(new THREE.Vector3()),
        };
        logo = group;
        scene.add(group);
        fit();
        wrap.classList.add('is-live');
        animate();
    }, undefined, (err) => {
        // Без is-live остаётся статичный логотип-заглушка
        console.warn('Orders ambient logo failed to load', err);
    });
}

if (wrap && canvas && !reducedMotion && webglAvailable()) {
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init, { once: true });
    } else {
        init();
    }
}
