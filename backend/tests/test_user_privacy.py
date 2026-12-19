import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

os.environ.setdefault('WEBUI_SECRET_KEY', 'mock_secret_key_for_unit_tests_only_12345')

from open_webui.models.users import UserInfoResponse, UserPublicProfileResponse
from open_webui.routers import users as users_router
from open_webui.utils import access_control


def _user(user_id: str = 'user_1', role: str = 'user'):
    return SimpleNamespace(
        id=user_id,
        role=role,
        name='Test User',
        email='test@example.com',
        profile_image_url='/static/user.png',
        model_dump=lambda: {
            'id': user_id,
            'name': 'Test User',
            'email': 'test@example.com',
            'role': role,
            'profile_image_url': '/static/user.png',
        },
    )


class TestUserPrivacy(unittest.TestCase):
    def test_user_search_is_admin_only(self):
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(users_router.search_users(user=_user(role='user'), db=MagicMock()))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_admin_can_search_users(self):
        with patch.object(
            users_router.Users,
            'get_users',
            new=AsyncMock(return_value={'users': [], 'total': 0}),
        ) as get_users:
            result = asyncio.run(users_router.search_users(user=_user(role='admin'), db=MagicMock()))

        self.assertEqual(result, {'users': [], 'total': 0})
        get_users.assert_awaited_once()

    def test_non_admin_user_info_returns_public_profile(self):
        target = _user('other_user')
        with (
            patch.object(users_router.Users, 'get_user_by_id', new=AsyncMock(return_value=target)),
            patch.object(users_router.Groups, 'get_groups_by_member_id', new=AsyncMock(return_value=[])),
            patch.object(users_router.Users, 'is_user_active', new=AsyncMock(return_value=True)),
        ):
            result = asyncio.run(users_router.get_user_info_by_id('other_user', user=_user('viewer'), db=MagicMock()))

        self.assertIsInstance(result, UserPublicProfileResponse)
        self.assertEqual(result.id, 'other_user')
        self.assertEqual(result.name, 'Test User')
        self.assertFalse(hasattr(result, 'email'))

    def test_self_and_admin_receive_full_user_info(self):
        target = _user('user_1')
        with (
            patch.object(users_router.Users, 'get_user_by_id', new=AsyncMock(return_value=target)),
            patch.object(users_router.Groups, 'get_groups_by_member_id', new=AsyncMock(return_value=[])),
            patch.object(users_router.Users, 'is_user_active', new=AsyncMock(return_value=True)),
        ):
            self_info = asyncio.run(users_router.get_user_info_by_id('user_1', user=_user('user_1'), db=MagicMock()))
            admin_info = asyncio.run(
                users_router.get_user_info_by_id('user_1', user=_user('admin', role='admin'), db=MagicMock())
            )

        self.assertIsInstance(self_info, UserInfoResponse)
        self.assertEqual(self_info.email, 'test@example.com')
        self.assertIsInstance(admin_info, UserInfoResponse)
        self.assertEqual(admin_info.email, 'test@example.com')

    def test_shared_chat_grants_are_link_only_for_non_admin(self):
        grants = [
            {'principal_type': 'anyone', 'principal_id': '*', 'permission': 'read'},
            {'principal_type': 'user', 'principal_id': 'other_user', 'permission': 'read'},
            {'principal_type': 'group', 'principal_id': 'group_1', 'permission': 'read'},
        ]
        allowed = asyncio.run(access_control.filter_allowed_access_grants({}, 'user_1', 'user', grants, 'shared_chat'))

        self.assertEqual(len(allowed), 1)
        self.assertEqual(
            (allowed[0]['principal_type'], allowed[0]['principal_id'], allowed[0]['permission']),
            ('anyone', '*', 'read'),
        )
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(access_control.validate_access_grants({}, 'user_1', 'user', grants, 'shared_chat'))
        self.assertEqual(ctx.exception.status_code, 403)

        valid_link = [{'principal_type': 'anyone', 'principal_id': '*', 'permission': 'read'}]
        validated = asyncio.run(access_control.validate_access_grants({}, 'user_1', 'user', valid_link, 'shared_chat'))
        self.assertEqual(len(validated), 1)
        self.assertEqual(
            (validated[0]['principal_type'], validated[0]['principal_id'], validated[0]['permission']),
            ('anyone', '*', 'read'),
        )

    def test_shared_chat_link_respects_open_chats_permission(self):
        valid_link = [{'principal_type': 'anyone', 'principal_id': '*', 'permission': 'read'}]
        closed = {
            'sharing': {'public_chats': False, 'open_chats': False},
            'access_grants': {'allow_users': True, 'allow_groups': True},
        }
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(access_control.validate_access_grants(closed, 'user_1', 'user', valid_link, 'shared_chat'))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_shared_chat_admin_keeps_full_audience(self):
        grants = [
            {'principal_type': 'anyone', 'principal_id': '*', 'permission': 'read'},
            {'principal_type': 'user', 'principal_id': 'other_user', 'permission': 'read'},
            {'principal_type': 'group', 'principal_id': 'group_1', 'permission': 'read'},
        ]
        allowed = asyncio.run(access_control.filter_allowed_access_grants({}, 'admin', 'admin', grants, 'shared_chat'))
        self.assertEqual(len(allowed), 3)


if __name__ == '__main__':
    unittest.main()
