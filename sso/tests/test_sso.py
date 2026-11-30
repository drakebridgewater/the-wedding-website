from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings


def _authelia(status=200, user='drake', groups='wedding-admins,family', email='drake@example.com', name='Drake B'):
    res = mock.Mock(status_code=status)
    res.headers = {'Remote-User': user, 'Remote-Groups': groups, 'Remote-Email': email, 'Remote-Name': name} if status == 200 else {}
    return res


@override_settings(SSO_ENABLED=True, PASSWORD_LOGIN_ENABLED=False, SSO_ALLOWED_GROUPS=['wedding-admins'],
                   SSO_SUPERUSER_GROUPS=[], LOGIN_URL='/sso/login/')
class SsoLoginTest(TestCase):
    def login(self, cookie='authelia_session=abc', next_url='/budget/', **authelia):
        self.client.cookies.load(cookie)
        with mock.patch('sso.authelia.requests.get', return_value=_authelia(**authelia)) as get:
            resp = self.client.get('/sso/login/', {'next': next_url})
        return resp, get

    def test_valid_session_logs_in_and_redirects(self):
        resp, get = self.login()
        self.assertRedirects(resp, '/budget/', fetch_redirect_response=False)
        user = User.objects.get(username='drake')
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertFalse(user.has_usable_password())
        headers = get.call_args.kwargs['headers']
        self.assertEqual(headers['X-Forwarded-Uri'], '/sso/login/')
        self.assertIn('authelia_session=abc', headers['Cookie'])

    def test_forged_remote_user_header_is_ignored(self):
        # No Authelia cookie: we never even ask Authelia, header is irrelevant.
        resp = self.client.get('/sso/login/', HTTP_REMOTE_USER='drake', HTTP_REMOTE_GROUPS='wedding-admins')
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(User.objects.exists())

    def test_authelia_rejects(self):
        resp, _ = self.login(status=302)
        self.assertEqual(resp.status_code, 401)

    def test_wrong_group(self):
        resp, _ = self.login(groups='family')
        self.assertEqual(resp.status_code, 403)
        self.assertContains(resp, "isn't in wedding-admins", status_code=403)

    def test_links_existing_account_by_email(self):
        admin = User.objects.create_superuser('admin', 'drake@example.com', 'pw')
        self.login()
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(int(self.client.session['_auth_user_id']), admin.pk)

    def test_open_redirect_blocked(self):
        resp, _ = self.login(next_url='https://evil.example/')
        self.assertRedirects(resp, '/dashboard/', fetch_redirect_response=False)

    def test_password_login_redirects_to_sso(self):
        resp = self.client.get('/accounts/login/?next=/dashboard/')
        self.assertRedirects(resp, '/sso/login/?next=/dashboard/', fetch_redirect_response=False)
        resp = self.client.post('/accounts/login/', {'username': 'x', 'password': 'y'})
        self.assertEqual(resp.status_code, 302)

    def test_planning_pages_bounce_to_sso(self):
        resp = self.client.get('/dashboard/')
        self.assertTrue(resp['Location'].startswith('/sso/login/'))

    def test_guest_pages_stay_public(self):
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_logout_goes_to_authelia(self):
        self.login()
        resp = self.client.post('/accounts/logout/')
        self.assertTrue(resp['Location'].startswith('https://authelia.bridgewater.digital/logout?rd='))


class SsoDisabledTest(TestCase):
    def test_sso_route_404_and_password_login_works(self):
        self.assertEqual(self.client.get('/sso/login/').status_code, 404)
        self.assertEqual(self.client.get('/accounts/login/').status_code, 200)
        User.objects.create_user('shawna', password='pw-12345!')
        resp = self.client.post('/accounts/login/', {'username': 'shawna', 'password': 'pw-12345!'})
        self.assertEqual(resp.status_code, 302)
