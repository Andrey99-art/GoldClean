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


def localbusiness_jsonld(services: Iterable[Any]) -> str:
    """JSON-LD с ценами; json.dumps печатает точку в десятичных (шаблон локализовал бы в запятую)."""
    data = dict(BUSINESS)
    data['makesOffer'] = [
        {
            '@type': 'Offer',
            'itemOffered': {'@type': 'Service', 'name': str(service.name)},
            # float здесь только для JSON-сериализации, деньги считаются в Decimal
            'price': float(service.base_price),
            'priceCurrency': 'PLN',
        }
        for service in services
    ]
    # '</script>' в названии услуги разорвал бы script-блок
    return json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
