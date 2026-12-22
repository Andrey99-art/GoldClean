"""JSON-LD для поисковиков: LocalBusiness + услуги с ценами (schema.org)."""

import json
from collections.abc import Iterable
from typing import Any

BUSINESS = {
    '@context': 'https://schema.org',
    '@type': 'LocalBusiness',
    'name': 'Gold Clean',
    'url': 'https://goldclean2026.pl/',
    'telephone': '+48781628269',
    'priceRange': '$$',
    'address': {
        '@type': 'PostalAddress',
        'addressLocality': 'Warszawa',
        'addressCountry': 'PL',
    },
    'geo': {'@type': 'GeoCoordinates', 'latitude': 52.2297, 'longitude': 21.0122},
    'areaServed': {'@type': 'City', 'name': 'Warszawa'},
    'openingHoursSpecification': [{
        '@type': 'OpeningHoursSpecification',
        'dayOfWeek': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
        'opens': '08:00',
        'closes': '20:00',
    }],
}


def _offer_for(service: Any) -> dict[str, Any]:
    offer: dict[str, Any] = {
        '@type': 'Offer',
        'itemOffered': {'@type': 'Service', 'name': str(service.name)},
        'priceCurrency': 'PLN',
    }
    # float здесь только для JSON-сериализации, деньги считаются в Decimal
    per_sqm = float(service.price_per_sqm or 0)
    if getattr(service, 'is_sqm_based', False) and per_sqm > 0:
        offer['price'] = per_sqm
        offer['priceSpecification'] = {
            '@type': 'UnitPriceSpecification',
            'price': per_sqm,
            'priceCurrency': 'PLN',
            'unitCode': 'MTK',
            'unitText': 'm²',
        }
    elif getattr(service, 'is_variant_based', False):
        # У вариант-услуги base_price нулевой: «от» — минимальный вариант.
        offer['price'] = float(service.from_price)
    else:
        offer['price'] = float(service.base_price)
    return offer


def localbusiness_jsonld(
    services: Iterable[Any],
    image_url: str | None = None,
    area_served: Iterable[str] | None = None,
) -> str:
    """JSON-LD с ценами; json.dumps печатает точку в десятичных (шаблон локализовал бы в запятую)."""
    data: dict[str, Any] = dict(BUSINESS)
    if image_url:
        data['image'] = image_url
        data['logo'] = image_url
    if area_served:
        areas = [str(name) for name in area_served if name]
        if areas:
            data['areaServed'] = [{'@type': 'City', 'name': name} for name in areas]
    data['makesOffer'] = [_offer_for(service) for service in services]
    # '</script>' в названии услуги разорвал бы script-блок
    return json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
