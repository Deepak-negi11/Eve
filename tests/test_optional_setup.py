import unittest
from unittest.mock import AsyncMock, Mock, patch

from api.session_manager import InterviewSession
from services.context_manager import PersistentContextManager


class OptionalSetupTests(unittest.IsolatedAsyncioTestCase):
    def test_empty_profile_is_initialized_without_fabricated_identity(self):
        context = PersistentContextManager()
        self.assertFalse(context.ensure_context_available())
        context.initialize_persistent_context({})
        self.assertTrue(context.ensure_context_available())
        self.assertEqual(context.persistent_context['candidate_name'], '')

    async def test_screenshot_session_does_not_create_deepgram_connection(self):
        manager = Mock()
        manager.providers = {}
        manager.load_configuration.return_value = True
        manager.perform_health_checks = AsyncMock(return_value={'primary': True})
        with patch('api.session_manager.MultiLLMManager', return_value=manager), \
             patch('api.session_manager.vision_service'), \
             patch('api.session_manager.DeepgramManager') as deepgram:
            from api import session_manager as session_module
            session_module.vision_service.active_vision_providers = {}
            session = InterviewSession('test-no-voice')
            await session.initialize_managers({}, None, None, None, {})
            deepgram.assert_not_called()
            self.assertIsNone(session.stt_manager)
            self.assertTrue(session.is_active)

    async def test_voice_with_missing_key_continues_without_deepgram(self):
        manager = Mock()
        manager.providers = {}
        manager.load_configuration.return_value = True
        manager.perform_health_checks = AsyncMock(return_value={'primary': True})
        with patch('api.session_manager.MultiLLMManager', return_value=manager), \
             patch('api.session_manager.vision_service'), \
             patch('core.config.settings.DEEPGRAM_API_KEY', ''), \
             patch('api.session_manager.DeepgramManager') as deepgram:
            from api import session_manager as session_module
            session_module.vision_service.active_vision_providers = {}
            session = InterviewSession('test-voice')
            await session.initialize_managers({}, None, None, None, {}, voice_enabled=True)
            deepgram.assert_not_called()
            self.assertIsNone(session.stt_manager)
            self.assertTrue(session.is_active)
