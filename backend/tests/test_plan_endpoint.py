import os
import time
import unittest
from unittest.mock import MagicMock, patch

# Set mock secret key before any open_webui imports
os.environ['WEBUI_SECRET_KEY'] = 'mock_secret_key_for_unit_tests_only_12345'
os.environ['GCAT_PANEL_INTERNAL_URL'] = 'https://ai.gcat.ir'
os.environ['GCAT_INTERNAL_API_SECRET'] = 'mock_secret'
os.environ['GCAT_PLAN_ENABLED'] = 'true'

from open_webui.routers import plan


def _user(user_id: str = 'user_123'):
    user = MagicMock()
    user.id = user_id
    user.email = 'test@example.com'
    return user


class TestPlanEndpoint(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        plan._PLAN_CACHE.clear()

    async def test_get_user_plan_upstream_down(self):
        with patch('open_webui.routers.plan.requests.get', side_effect=Exception('refused')):
            res = await plan.get_user_plan(user=_user())
        self.assertEqual(res, {'available': False, 'reason': 'upstream'})

    async def test_get_user_plan_success(self):
        mock_payload = {
            'mode': 'subscription',
            'plan': {'name': 'Pro'},
            'limits': {'daily_tokens': 10000},
            'usage': {'daily': {'used_usd': 1.25, 'limit_usd': 6.0}},
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_payload

        with patch('open_webui.routers.plan.requests.get', return_value=mock_resp):
            res = await plan.get_user_plan(user=_user('user_456'))
        self.assertEqual(res, mock_payload)

    async def test_missing_secret_is_reported_as_config(self):
        with patch.object(plan, 'GCAT_INTERNAL_API_SECRET', ''):
            res = await plan.get_user_plan(user=_user())
        self.assertEqual(res, {'available': False, 'reason': 'config'})

    async def test_unauthorized_upstream_is_distinct(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 401

        with patch('open_webui.routers.plan.requests.get', return_value=mock_resp):
            res = await plan.get_user_plan(user=_user('user_789'))
        self.assertEqual(res, {'available': False, 'reason': 'unauthorized'})

    async def test_stale_cache_is_returned_when_upstream_fails(self):
        cached = {'available': True, 'plan': {'name': 'Pro'}}
        plan._PLAN_CACHE['user_stale'] = (cached, time.time() - 60)

        with patch('open_webui.routers.plan.requests.get', side_effect=Exception('refused')):
            res = await plan.get_user_plan(user=_user('user_stale'))

        self.assertTrue(res['available'])
        self.assertTrue(res['stale'])
        self.assertEqual(res['plan'], {'name': 'Pro'})

    async def test_history_failure_does_not_leak_exception_text(self):
        with patch('open_webui.routers.plan.requests.get', side_effect=Exception('secret detail')):
            res = await plan.get_user_payment_history(user=_user())
        self.assertEqual(res, {'items': [], 'total': 0, 'reason': 'upstream'})
        self.assertNotIn('secret detail', str(res))


if __name__ == '__main__':
    unittest.main()
