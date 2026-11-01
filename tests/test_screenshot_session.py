import unittest
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock, patch

from api.session_manager import InterviewSession
from services.codex_client import CodexClient
from services.codex_conversation import CodexConversation


class ScreenshotSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_text_and_image_clients_use_the_same_conversation(self):
        conversation = CodexConversation()
        text, image = CodexClient(), CodexClient()
        llm = Mock(providers={'primary': SimpleNamespace(client=text)})
        llm.load_configuration.return_value = True
        llm.perform_health_checks = AsyncMock(return_value={'primary': True})
        vision = Mock(active_vision_providers={'primary': SimpleNamespace(client=image)})
        with patch('api.session_manager.MultiLLMManager', return_value=llm), patch('api.session_manager.vision_service', vision):
            session = InterviewSession('test-shared-chat', conversation)
            await session.initialize_managers({}, None, {}, None, {'mode': 'screen_assistant'})
        self.assertIs(text.conversation, conversation)
        self.assertIs(image.conversation, conversation)

    async def test_four_screenshots_reach_vision_in_one_request_with_correlation(self):
        session = InterviewSession('test-four-images')
        session._send_json = AsyncMock()
        images = ['data:image/png;base64,AAAA'] * 4
        analyze = AsyncMock(return_value=('Combined answer', {'success': True}))
        with patch('api.session_manager.vision_service.analyze_coding_problem', analyze):
            await session.handle_vision_analysis({'request_id': 'batch-4', 'screenshots': images,
                'visionConfig': {'provider': 'Codex (Local)', 'model': 'codex-default'}})
        self.assertEqual(analyze.await_count, 1)
        self.assertEqual(analyze.call_args.kwargs['screenshots'], images)
        self.assertEqual(session._send_json.call_args.args[1]['request_id'], 'batch-4')

    async def test_a_fifth_image_is_rejected_before_any_model_request(self):
        session = InterviewSession('test-too-many')
        session._send_json = AsyncMock()
        analyze = AsyncMock()
        with patch('api.session_manager.vision_service.analyze_coding_problem', analyze):
            await session.handle_vision_analysis({'request_id': 'too-many', 'screenshots': ['image'] * 5})
        analyze.assert_not_awaited()
        self.assertFalse(session._send_json.call_args.args[1]['success'])

    async def test_failed_vision_response_is_not_mislabeled_as_success(self):
        session = InterviewSession('test-local-transport-error')
        session._send_json = AsyncMock()
        analyze = AsyncMock(return_value=('Connection failed', {'error': 'Oversized local message'}))
        with patch('api.session_manager.vision_service.analyze_coding_problem', analyze):
            await session.handle_vision_analysis({'request_id': 'retry-me', 'screenshots': ['image'],
                'visionConfig': {'provider': 'Codex (Local)', 'model': 'codex-default'}})
        payload = session._send_json.call_args.args[1]
        self.assertFalse(payload['success'])
        self.assertEqual(payload['error'], 'Oversized local message')
        self.assertEqual(payload['request_id'], 'retry-me')
