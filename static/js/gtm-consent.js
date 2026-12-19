// GTM грузится только после согласия (RODO): баннер вызывает window.acceptCookieConsent.
// Consent Mode v2: до согласия все рекламные/аналитические сигналы — denied.
window.dataLayer = window.dataLayer || [];
window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
// Все события сайта уходят обычными объектами {event: ...} в dataLayer —
// их гарантированно видят Custom Event триггеры GTM и Previews.
window.gcTrackEvent = window.gcTrackEvent || function (name, params) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push(Object.assign({ event: name }, params || {}));
};

window.gtag('consent', 'default', {
    ad_storage: 'denied',
    ad_user_data: 'denied',
    ad_personalization: 'denied',
    analytics_storage: 'denied',
    functionality_storage: 'granted',
    security_storage: 'granted'
});

function grantConsentSignals() {
    window.gtag('consent', 'update', {
        ad_storage: 'granted',
        ad_user_data: 'granted',
        ad_personalization: 'granted',
        analytics_storage: 'granted'
    });
}

window.loadGTM = function () {
    if (window.__gtmLoaded) return;
    window.__gtmLoaded = true;
    (function (w, d, s, l, i) {
        w[l] = w[l] || [];
        w[l].push({'gtm.start': new Date().getTime(), event: 'gtm.js'});
        var f = d.getElementsByTagName(s)[0],
            j = d.createElement(s),
            dl = l != 'dataLayer' ? '&l=' + l : '';
        j.async = true;
        j.src = 'https://www.googletagmanager.com/gtm.js?id=' + i + dl;
        f.parentNode.insertBefore(j, f);
    })(window, document, 'script', 'dataLayer', 'GTM-K7BKQ53X');
};

window.acceptCookieConsent = function () {
    if (window.__gcConsentGranted) return;
    window.__gcConsentGranted = true;
    grantConsentSignals();
    window.loadGTM();
};

if (localStorage.getItem('cookieConsent') === 'accepted') {
    window.acceptCookieConsent();
}
