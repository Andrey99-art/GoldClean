# ПУТЬ: core/ratelimit_keys.py
# КОНТЕКСТ: gunicorn стоит за nginx, поэтому REMOTE_ADDR — это адрес прокси,
# а X-Forwarded-For клиент может подделать. Доверяем XFF только от доверенных
# прокси и берём ПРАВЫЙ (последний) адрес — его дописал наш прокси.
import ipaddress
from functools import lru_cache
from typing import Union

from django.conf import settings
from django.http import HttpRequest

IPAddress = Union[ipaddress.IPv4Address, ipaddress.IPv6Address]
IPNetwork = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]

DEFAULT_TRUSTED_PROXY_NETWORKS = (
    '127.0.0.1/32', '::1/128', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
)


@lru_cache(maxsize=8)
def _networks(cidrs: tuple[str, ...]) -> tuple[IPNetwork, ...]:
    nets: list[IPNetwork] = []
    for cidr in cidrs:
        try:
            nets.append(ipaddress.ip_network(cidr, strict=False))
        except ValueError:
            continue
    return tuple(nets)


def _parse_ip(value: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_trusted_proxy(address: str) -> bool:
    ip = _parse_ip(address)
    if ip is None:
        return False
    cidrs = tuple(getattr(settings, 'TRUSTED_PROXY_NETWORKS', DEFAULT_TRUSTED_PROXY_NETWORKS))
    return any(ip in net for net in _networks(cidrs))


def client_ip(group: object, request: HttpRequest) -> str:
    """Реальный IP клиента: последний адрес X-Forwarded-For от доверенного прокси."""
    remote = request.META.get('REMOTE_ADDR', '')
    if _is_trusted_proxy(remote):
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if forwarded:
            candidate = forwarded.split(',')[-1].strip()
            if _parse_ip(candidate) is not None:
                return candidate
    return remote if _parse_ip(remote) is not None else ''
