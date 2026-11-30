from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.views import LoginView
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache

from sso.authelia import check_session, logout_url


def _safe_next(request, default='/dashboard/'):
    nxt = request.GET.get('next') or request.POST.get('next') or ''
    if url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return nxt
    return default


def _sync_user(info):
    """Find or create the Django user for an Authelia identity and set flags."""
    User = get_user_model()
    user = User.objects.filter(username__iexact=info.username).first()
    if user is None and info.email:
        # Link to an existing password account (e.g. the original "admin")
        # by email so their notes and history stay theirs.
        user = User.objects.filter(email__iexact=info.email).first()
    if user is None:
        user = User(username=info.username)
        user.set_unusable_password()
    groups = {g.lower() for g in info.groups}
    superuser_groups = {g.lower() for g in settings.SSO_SUPERUSER_GROUPS}
    user.is_active = True
    user.is_staff = True
    user.is_superuser = bool(groups & superuser_groups) if superuser_groups else True
    if info.email:
        user.email = info.email
    if info.name and not (user.first_name or user.last_name):
        first, _, last = info.name.partition(' ')
        user.first_name, user.last_name = first[:150], last[:150]
    user.save()
    return user


@never_cache
def sso_login(request):
    """Reached through Traefik's Authelia router, so the visitor is signed in
    to Authelia by now. Confirm that with Authelia itself, then start a Django
    session."""
    if not settings.SSO_ENABLED:
        raise Http404
    info = check_session(request)
    if info is None:
        return render(request, 'sso/error.html', {
            'reason': 'not_signed_in',
            'retry_url': reverse('sso-login') + '?next=' + _safe_next(request),
        }, status=401)
    allowed = {g.lower() for g in settings.SSO_ALLOWED_GROUPS}
    if allowed and not ({g.lower() for g in info.groups} & allowed):
        return render(request, 'sso/error.html', {
            'reason': 'not_in_group', 'username': info.username,
            'groups': ', '.join(settings.SSO_ALLOWED_GROUPS),
            'logout_url': logout_url(),
        }, status=403)
    user = _sync_user(info)
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    request.session.set_expiry(settings.SSO_SESSION_AGE)
    request.session['sso'] = True
    return HttpResponseRedirect(_safe_next(request))


def login_entry(request, *args, **kwargs):
    """/accounts/login/ and /admin/login/: send people to Authelia when SSO is
    on, unless the break-glass password login is enabled."""
    if settings.SSO_ENABLED and not settings.PASSWORD_LOGIN_ENABLED:
        nxt = _safe_next(request)
        return HttpResponseRedirect(reverse('sso-login') + '?next=' + nxt)
    return LoginView.as_view()(request, *args, **kwargs)


@require_POST
def logout_view(request):
    was_sso = request.session.get('sso', False)
    logout(request)
    if settings.SSO_ENABLED and was_sso:
        return HttpResponseRedirect(logout_url())
    return HttpResponseRedirect(settings.LOGOUT_REDIRECT_URL or '/')
