from types import SimpleNamespace
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from django.test import RequestFactory, SimpleTestCase

from .views import otp_totp_qr_code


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
