/*
==========================================================================
   NEW YEAR GLOBE — УПРАВЛЕНИЕ КАРТОЧКОЙ: ГИРОСКОП + ПЕРЕТАСКИВАНИЕ
   Пользователь двигает и наклоняет карточку в разумных пределах:
   сдвиг ±48/±32px, наклон от перетаскивания ±8°, гироскоп ±6°,
   суммарный наклон ±10°. Двойной клик/тап — сброс в исходное положение.
   Guards: гироскоп только на (hover: none) и не при prefers-reduced-motion;
   на touch вертикальный скролл страницы сохранён (touch-action: pan-y),
   поэтому палец управляет горизонталью, мышь — обеими осями.
   Только transform: layout не трогаем, CLS остаётся 0.
==========================================================================
*/
(function () {
    'use strict';

    var card = document.querySelector('.ny-globe-card');
    if (!card) return;

    var MOVE_X = 48;          // предел сдвига по горизонтали, px
    var MOVE_Y = 32;          // предел сдвига по вертикали, px
    var DRAG_DEG = 8;         // предел наклона от перетаскивания
    var GYRO_DEG = 6;         // предел наклона от гироскопа
    var TOTAL_DEG = 10;       // суммарный предел наклона
    var DRAG_ROTATE_FACTOR = 0.15; // градусов на px перетаскивания

    var reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var isTouch = window.matchMedia('(hover: none)').matches;

    // Пользовательское положение (переживает уход карточки из viewport)
    var userTx = 0, userTy = 0, userRx = 0, userRy = 0;
    // Вклад гироскопа (обнуляется вне viewport и во время перетаскивания)
    var gyroRx = 0, gyroRy = 0;
    var baseBeta = null, baseGamma = null;
    var dragging = false;
    var dragStartX = 0, dragStartY = 0, dragBaseTx = 0, dragBaseTy = 0;
    var rafId = 0;
    var listening = false;
    var inView = false;

    var needsPermission = typeof window.DeviceOrientationEvent !== 'undefined' &&
        typeof window.DeviceOrientationEvent.requestPermission === 'function';
    var permitted = !needsPermission && typeof window.DeviceOrientationEvent !== 'undefined';

    function clamp(value, limit) {
        return Math.max(-limit, Math.min(limit, value));
    }

    function apply() {
        var rx = clamp(userRx + gyroRx, TOTAL_DEG);
        var ry = clamp(userRy + gyroRy, TOTAL_DEG);
        card.style.transform = 'translate(' + userTx.toFixed(1) + 'px, ' + userTy.toFixed(1) + 'px) ' +
            'rotateX(' + rx.toFixed(2) + 'deg) rotateY(' + ry.toFixed(2) + 'deg)';
    }

    function scheduleApply() {
        if (!rafId) {
            rafId = window.requestAnimationFrame(function () {
                rafId = 0;
                apply();
            });
        }
    }

    /* ---------- Гироскоп (ambient-наклон на touch) ---------- */
    function onOrientation(event) {
        if (dragging || event.beta === null || event.gamma === null) return;
        if (baseBeta === null) {
            baseBeta = event.beta;
            baseGamma = event.gamma;
        }
        gyroRy = clamp(event.gamma - baseGamma, GYRO_DEG);
        gyroRx = clamp(-(event.beta - baseBeta), GYRO_DEG);
        scheduleApply();
    }

    function attachGyro() {
        if (listening || !permitted || reducedMotion || !isTouch) return;
        listening = true;
        baseBeta = null;
        baseGamma = null;
        card.style.transition = 'transform 0.1s linear';
        window.addEventListener('deviceorientation', onOrientation);
    }

    function detachGyro() {
        if (!listening) return;
        listening = false;
        window.removeEventListener('deviceorientation', onOrientation);
        gyroRx = 0;
        gyroRy = 0;
        scheduleApply(); // пользовательское положение сохраняем
    }

    /* ---------- Перетаскивание (мышь: 2 оси, палец: горизонталь) ---------- */
    card.addEventListener('pointerdown', function (event) {
        if (event.button !== 0 && event.pointerType === 'mouse') return;
        dragging = true;
        dragStartX = event.clientX;
        dragStartY = event.clientY;
        dragBaseTx = userTx;
        dragBaseTy = userTy;
        gyroRx = 0;
        gyroRy = 0;
        card.style.transition = 'transform 0s';
        card.setPointerCapture(event.pointerId);
        // iOS: первый тап по карточке = жест для запроса доступа к датчику
        if (needsPermission && !permitted) {
            window.DeviceOrientationEvent.requestPermission().then(function (state) {
                permitted = state === 'granted';
                if (permitted && inView && !dragging) attachGyro();
            }).catch(function () {
                permitted = false;
            });
        }
    });

    card.addEventListener('pointermove', function (event) {
        if (!dragging) return;
        var dx = event.clientX - dragStartX;
        // На touch вертикаль отдаём скроллу страницы (touch-action: pan-y)
        var dy = event.pointerType === 'mouse' ? event.clientY - dragStartY : 0;
        userTx = clamp(dragBaseTx + dx, MOVE_X);
        userTy = clamp(dragBaseTy + dy, MOVE_Y);
        userRy = clamp(dx * DRAG_ROTATE_FACTOR, DRAG_DEG);
        userRx = clamp(-dy * DRAG_ROTATE_FACTOR, DRAG_DEG);
        scheduleApply();
    });

    function endDrag(event) {
        if (!dragging) return;
        dragging = false;
        if (card.hasPointerCapture(event.pointerId)) {
            card.releasePointerCapture(event.pointerId);
        }
        card.style.transition = 'transform 0.3s ease-out';
        baseBeta = null; // гироскоп продолжает от нового нуля, без рывка
        baseGamma = null;
        if (inView) attachGyro();
    }
    card.addEventListener('pointerup', endDrag);
    card.addEventListener('pointercancel', endDrag);

    /* ---------- Двойной клик/тап: сброс ---------- */
    card.addEventListener('dblclick', function () {
        userTx = 0; userTy = 0; userRx = 0; userRy = 0;
        gyroRx = 0; gyroRy = 0;
        baseBeta = null;
        baseGamma = null;
        card.style.transition = 'transform 0.5s cubic-bezier(0.2, 0.6, 0.2, 1)';
        scheduleApply();
    });

    /* ---------- Слушаем датчик только пока карточка видна ---------- */
    var observer = new IntersectionObserver(function (entries) {
        inView = entries[0].isIntersecting;
        if (inView) {
            attachGyro();
        } else {
            detachGyro();
        }
    }, { threshold: 0.1 });
    observer.observe(card);

    window.addEventListener('pagehide', function () {
        detachGyro();
        observer.disconnect();
    });
})();