/*
==========================================================================
   NEW YEAR GLOBE — ГИРОСКОП-НАКЛОН ДЛЯ TOUCH-УСТРОЙСТВ
   Карточка «снежный шар» следует наклону телефона (deviceorientation).
   Guards: только (hover: none), не при prefers-reduced-motion,
   только пока карточка в viewport (IntersectionObserver),
   iOS 13+ требует жеста пользователя для доступа к датчику —
   первый тап по карточке запрашивает permission.
==========================================================================
*/
(function () {
    'use strict';

    var card = document.querySelector('.ny-globe-card');
    // На десктопе работает CSS-hover-наклон; гироскоп нужен только touch.
    if (!card || !window.matchMedia('(hover: none)').matches) return;
    // Уважаем системную настройку «уменьшить движение».
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (typeof window.DeviceOrientationEvent === 'undefined') return;

    var MAX_DEG = 6;            // предел наклона, чтобы не выворачивать карточку
    var baseBeta = null;        // ориентация телефона в момент старта = «ноль»
    var baseGamma = null;
    var rafId = 0;
    var listening = false;
    var inView = false;
    // iOS 13+ прячет датчик за permission; Android отдаёт сразу.
    var needsPermission = typeof window.DeviceOrientationEvent.requestPermission === 'function';
    var permitted = !needsPermission;

    function clamp(value, limit) {
        return Math.max(-limit, Math.min(limit, value));
    }

    function onOrientation(event) {
        if (event.beta === null || event.gamma === null) return;
        if (baseBeta === null) {
            baseBeta = event.beta;
            baseGamma = event.gamma;
        }
        // gamma = влево-вправо → rotateY; beta = вперёд-назад → rotateX (инверсия)
        var ry = clamp(event.gamma - baseGamma, MAX_DEG);
        var rx = clamp(-(event.beta - baseBeta), MAX_DEG);
        if (!rafId) {
            rafId = window.requestAnimationFrame(function () {
                rafId = 0;
                card.style.transform = 'rotateX(' + rx.toFixed(2) + 'deg) rotateY(' + ry.toFixed(2) + 'deg)';
            });
        }
    }

    function attach() {
        if (listening || !permitted) return;
        listening = true;
        baseBeta = null;
        baseGamma = null;
        // Гироскоп даёт частые события — CSS-переход .7s сделал бы их вязкими.
        card.style.transition = 'transform 0.1s linear';
        window.addEventListener('deviceorientation', onOrientation);
    }

    function detach() {
        if (!listening) return;
        listening = false;
        window.removeEventListener('deviceorientation', onOrientation);
        if (rafId) {
            window.cancelAnimationFrame(rafId);
            rafId = 0;
        }
        card.style.transform = '';
        card.style.transition = '';
    }

    // Первый тап по карточке = жест пользователя для запроса permission (iOS).
    if (needsPermission) {
        card.addEventListener('pointerdown', function () {
            window.DeviceOrientationEvent.requestPermission().then(function (state) {
                permitted = state === 'granted';
                if (permitted && inView) attach();
            }).catch(function () {
                permitted = false; // отказ = карточка остаётся плоской, без ошибок
            });
        }, { once: true });
    }

    // Слушаем датчик только пока карточка видна — экономим батарею.
    var observer = new IntersectionObserver(function (entries) {
        inView = entries[0].isIntersecting;
        if (inView) {
            attach();
        } else {
            detach();
        }
    }, { threshold: 0.1 });
    observer.observe(card);

    window.addEventListener('pagehide', function () {
        detach();
        observer.disconnect();
    });
})();