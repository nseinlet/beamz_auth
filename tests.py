from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from django.test import RequestFactory, SimpleTestCase, override_settings

from .views import otp, otp_totp_qr_code


@override_settings(ALLOWED_HOSTS=['testserver'], LOGIN_REDIRECT_URL='/app/')
class OtpRedirectTests(SimpleTestCase):
    def test_verified_user_redirects_only_to_allowed_destinations(self):
        for target, expected in (
            (None, '/app/'),
            ('/profile/?tab=security', '/profile/?tab=security'),
            ('https://testserver/profile/', 'https://testserver/profile/'),
            ('https://example.com/', '/app/'),
            ('//example.com/', '/app/'),
            ('https://testserver@example.com/', '/app/'),
            ('http://testserver/profile/', '/app/'),
            ('javascript:alert(1)', '/app/'),
        ):
            with self.subTest(target=target):
                request = RequestFactory().get(
                    '/otp/', {'next': target} if target is not None else {}, secure=True
                )
                request.user = SimpleNamespace(is_verified=Mock(return_value=True))

                response = otp.__wrapped__(request)

                self.assertEqual(response.status_code, 302)
                self.assertEqual(response['Location'], expected)

    @patch('beamz_auth.views.transaction.atomic', return_value=nullcontext())
    @patch('beamz_auth.views.OTPTokenForm')
    def test_successful_token_verification_uses_same_redirect_check(self, form_class, atomic):
        device = SimpleNamespace(persistent_id='device/1')
        form_class.return_value._verify_token.return_value = device
        form_class.return_value.user = SimpleNamespace()
        request = RequestFactory().post(
            '/otp/?next=https://example.com/', {'otp_token': '123456'}, secure=True
        )
        request.user = SimpleNamespace(
            is_verified=Mock(return_value=False),
            get_otp_device=Mock(return_value={'instance': device}),
        )
        request.session = {}

        response = otp.__wrapped__(request)

        self.assertEqual(response['Location'], '/app/')
        self.assertIn('otp_device_id', request.session)


class TotpQrCodeTests(SimpleTestCase):
    def request_for_device(self, device):
        request = RequestFactory().get('/otp/totp_qr/')
        request.user = SimpleNamespace(ensure_totp_device=Mock(return_value=device))
        return request

    @patch('beamz_auth.views.write_qrcode_image')
    def test_confirmed_device_returns_white_pixel(self, write_qrcode):
        request = self.request_for_device(SimpleNamespace(confirmed=True))
        response = otp_totp_qr_code.__wrapped__(request)

        self.assertEqual(response['Content-Type'], 'image/svg+xml')
        image = ElementTree.fromstring(response.content)
        self.assertEqual((image.get('width'), image.get('height')), ('1', '1'))
        rectangle = image.find('{http://www.w3.org/2000/svg}rect')
        self.assertIsNotNone(rectangle)
        self.assertEqual((rectangle.get('width'), rectangle.get('height'), rectangle.get('fill')), ('1', '1', 'white'))
        write_qrcode.assert_not_called()

    @patch('beamz_auth.views.write_qrcode_image')
    def test_unconfirmed_device_returns_qr_code(self, write_qrcode):
        device = SimpleNamespace(confirmed=False, config_url='otpauth://totp/example')
        request = self.request_for_device(device)
        response = otp_totp_qr_code.__wrapped__(request)

        self.assertEqual(response['Content-Type'], 'image/svg+xml')
        write_qrcode.assert_called_once_with(device.config_url, response)
