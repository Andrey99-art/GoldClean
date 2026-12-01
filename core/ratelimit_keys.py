# ПУТЬ: core/ratelimit_keys.py
# КОНТЕКСТ: gunicorn стоит за nginx, поэтому REMOTE_ADDR — это адрес прокси,
# и лимит по нему заблокировал бы всех посетителей сразу.


def client_ip(group, request):
    """Первый адрес X-Forwarded-For; fallback на REMOTE_ADDR без прокси."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')
