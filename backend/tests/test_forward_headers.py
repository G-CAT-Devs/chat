import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt

os.environ.setdefault('WEBUI_SECRET_KEY', 'mock_secret_key_for_unit_tests_only_12345')

from open_webui.utils import headers as forward_headers


def _user():
    return SimpleNamespace(
        id='owui-user-1',
        email='person@example.test',
        name='Test Person',
        role='user',
    )


def _request():
    return SimpleNamespace(
        cookies={},
        headers={},
        state=SimpleNamespace(auth_type='jwt'),
        client=SimpleNamespace(host='127.0.0.1'),
    )


class TestForwardHeaders(unittest.IsolatedAsyncioTestCase):
    async def test_jwt_identity_is_signed_and_custom_headers_cannot_override_it(self):
        secret = 'forward-secret-at-least-32-bytes-long'
        with (
            patch.object(forward_headers, 'ENABLE_FORWARD_USER_INFO_HEADERS', True),
            patch.object(forward_headers, 'FORWARD_USER_INFO_HEADER_JWT_SECRET', secret),
            patch.object(forward_headers, 'FORWARD_USER_INFO_HEADER_JWT', 'X-OpenWebUI-User-Jwt'),
            patch.object(forward_headers, 'FORWARD_USER_INFO_HEADER_USER_ID', 'X-OpenWebUI-User-Id'),
        ):
            result, _cookies = await forward_headers.get_headers_and_cookies(
                _request(),
                'http://quota-translator:8090/v1/chat/completions',
                'service-token',
                {
                    'auth_type': 'bearer',
                    'headers': {
                        'X-OpenWebUI-User-Jwt': 'forged',
                        'X-OpenWebUI-User-Id': 'forged',
                        'X-Custom': 'kept',
                    },
                },
                user=_user(),
            )

        self.assertEqual(result['Authorization'], 'Bearer service-token')
        self.assertEqual(result['X-Custom'], 'kept')
        self.assertNotEqual(result.get('X-OpenWebUI-User-Jwt'), 'forged')
        self.assertNotIn('X-OpenWebUI-User-Id', result)

        claims = jwt.decode(result['X-OpenWebUI-User-Jwt'], secret, algorithms=['HS256'])
        self.assertEqual(claims['sub'], 'owui-user-1')
        self.assertEqual(claims['email'], 'person@example.test')
        self.assertEqual(claims['iss'], 'open-webui')
        self.assertGreater(claims['exp'], claims['iat'])

    async def test_plain_headers_are_used_only_without_a_jwt_secret(self):
        with (
            patch.object(forward_headers, 'ENABLE_FORWARD_USER_INFO_HEADERS', True),
            patch.object(forward_headers, 'FORWARD_USER_INFO_HEADER_JWT_SECRET', None),
            patch.object(forward_headers, 'FORWARD_USER_INFO_HEADER_USER_ID', 'X-OpenWebUI-User-Id'),
            patch.object(forward_headers, 'FORWARD_USER_INFO_HEADER_USER_EMAIL', 'X-OpenWebUI-User-Email'),
        ):
            result, _cookies = await forward_headers.get_headers_and_cookies(
                _request(),
                'http://quota-translator:8090/v1/chat/completions',
                'service-token',
                {
                    'auth_type': 'bearer',
                    'headers': {'X-OpenWebUI-User-Id': 'forged'},
                },
                user=_user(),
            )

        self.assertEqual(result['X-OpenWebUI-User-Id'], 'owui-user-1')
        self.assertEqual(result['X-OpenWebUI-User-Email'], 'person@example.test')
        self.assertNotIn('X-OpenWebUI-User-Jwt', result)


if __name__ == '__main__':
    unittest.main()
