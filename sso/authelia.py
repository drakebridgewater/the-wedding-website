"""Ask Authelia who the visitor is, instead of trusting Remote-* headers.

Same approach as family-hub: the site is public at Traefik, so any Remote-User
header a browser sends is untrusted. We forward the visitor's cookies to
Authelia's forward-auth endpoint as if they were opening /sso/login/ on this
site. Authelia answers 200 plus Remote-User / Remote-Groups / Remote-Name /
Remote-Email only for a valid session that its access_control rule allows.
"""
import logging
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urlsplit

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


@dataclass
class AutheliaUser:
    username: str
    name: str = ''
    email: str = ''
    groups: List[str] = field(default_factory=list)


def _client_ip(request):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR', '127.0.0.1')


def check_session(request, uri: str = '/sso/login/') -> Optional[AutheliaUser]:
    cookie = request.META.get('HTTP_COOKIE', '')
    if f'{settings.AUTHELIA_SESSION_COOKIE}=' not in cookie:
        return None
    site = urlsplit(settings.SSO_SITE_URL)
    try:
        res = requests.get(
            settings.AUTHELIA_INTERNAL_URL.rstrip('/') + settings.AUTHELIA_AUTHZ_PATH,
            headers={
                'Cookie': cookie,
                'Accept': 'application/json',
                'X-Forwarded-Method': 'GET',
                'X-Forwarded-Proto': site.scheme or 'https',
                'X-Forwarded-Host': site.netloc,
                'X-Forwarded-Uri': uri,
                'X-Forwarded-For': _client_ip(request),
            },
            allow_redirects=False,
            timeout=3,
        )
    except requests.RequestException as exc:
        logger.warning('Authelia check failed: %s', exc)
        return None
    if res.status_code != 200:
        return None
    username = (res.headers.get('Remote-User') or '').strip()
    if not username:
        logger.warning('Authelia returned 200 without Remote-User; check the forward-auth headers config')
        return None
    return AutheliaUser(
        username=username,
        name=res.headers.get('Remote-Name') or '',
        email=res.headers.get('Remote-Email') or '',
        groups=[g.strip() for g in (res.headers.get('Remote-Groups') or '').split(',') if g.strip()],
    )


def logout_url() -> str:
    from urllib.parse import quote
    return f'{settings.AUTHELIA_PUBLIC_URL.rstrip("/")}/logout?rd={quote(settings.SSO_SITE_URL.rstrip("/") + "/", safe="")}'
