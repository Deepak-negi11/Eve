import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, mock_open, patch

from core.provider_catalog import CODEX_BASE_URL, CODEX_PROVIDER, with_builtin_providers
from services.codex_conversation import CodexConversation
from services.codex_client import CodexClient, CodexRPC, codex_input, create_ai_client, find_codex


class CodexInputTests(unittest.TestCase):
    def test_text_and_screenshots_are_forwarded_as_native_inputs(self):
        image = 'data:image/png;base64,aGVsbG8='
        messages = [{'role': 'user', 'content': [{'type': 'text', 'text': 'Explain'}, {'type': 'image_url', 'image_url': {'url': image}}]}]
        self.assertEqual(codex_input(messages), [{'type': 'text', 'text': 'Explain'}, {'type': 'image', 'url': image}])

    def test_remote_image_and_empty_input_are_rejected(self):
        with self.assertRaises(ValueError):
            codex_input([])
        with self.assertRaises(ValueError):
            codex_input([{'content': [{'type': 'image_url', 'image_url': {'url': 'https://example.invalid/image.png'}}]}])

    def test_builtin_provider_preserves_saved_catalog_and_works_without_key(self):
        existing = [{'name': 'Saved', 'apiKey': 'test-key'}]
        catalog = with_builtin_providers(existing)
        self.assertEqual(existing, [{'name': 'Saved', 'apiKey': 'test-key'}])
        self.assertEqual(len(with_builtin_providers(catalog)), 3)
        self.assertEqual(catalog[-2]['name'], CODEX_PROVIDER['name'])
        self.assertIsInstance(create_ai_client(CODEX_BASE_URL, ''), CodexClient)

    def test_missing_binary_explains_installation_and_login(self):
        with patch('services.codex_client.os.path.isfile', return_value=False):
            with self.assertRaisesRegex(RuntimeError, 'codex login'):
                find_codex()


class CodexProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        original_spawn = asyncio.create_subprocess_exec
        fixture = Path(__file__).parent / 'fixtures/fake_codex_server.py'
        self.processes = []

        async def spawn(*args, **kwargs):
            process = await original_spawn(sys.executable, '-u', str(fixture), **kwargs)
            self.processes.append(process)
            return process

        self.binary_patch = patch('services.codex_client.find_codex', return_value='/test/codex')
        self.spawn_patch = patch('services.codex_client.asyncio.create_subprocess_exec', side_effect=spawn)
        self.binary_patch.start()
        self.spawn_patch.start()

    async def asyncTearDown(self):
        self.binary_patch.stop()
        self.spawn_patch.stop()
        for process in self.processes:
            self.assertIsNotNone(process.returncode, 'Codex child process leaked')

    async def test_login_and_catalog_check_do_not_expose_account_identity(self):
        status = await CodexClient().status()
        self.assertTrue(status['connected'])
        self.assertEqual(status['auth_mode'], 'chatgpt')
        self.assertNotIn('private@example.invalid', str(status))

    async def test_answer_filters_commentary_and_does_not_duplicate_completed_item(self):
        response = await CodexClient().create(messages=[{'content': 'Question'}])
        self.assertEqual(response.choices[0].message.content, 'Hello from Codex')

    async def test_full_item_fallback_when_no_delta_is_available(self):
        response = await CodexClient().create(messages=[{'content': 'no-deltas'}])
        self.assertEqual(response.choices[0].message.content, 'Hello from Codex')

    async def test_large_stdio_event_does_not_break_the_screenshot_answer(self):
        response = await CodexClient().create(messages=[{'content': 'large-event'}])
        self.assertEqual(response.choices[0].message.content, 'Hello from Codex')

    async def test_stream_closes_child_when_caller_stops_early(self):
        stream = await CodexClient().create(messages=[{'content': 'Question'}], stream=True)
        chunk = await stream.__anext__()
        self.assertEqual(chunk.choices[0].delta.content, 'Hello from Codex')
        await stream.aclose()

    async def test_failed_turn_does_not_return_partial_success(self):
        with self.assertRaisesRegex(RuntimeError, 'Usage limit reached'):
            await CodexClient().create(messages=[{'content': 'fail'}])

    async def test_disconnect_is_reported_and_child_is_reaped(self):
        with self.assertRaisesRegex(RuntimeError, 'disconnected'):
            await CodexClient().create(messages=[{'content': 'disconnect'}])

    async def test_timeout_closes_child(self):
        client = CodexClient()
        client.request_timeout = 0.2
        with self.assertRaises(asyncio.TimeoutError):
            await client.create(messages=[{'content': 'timeout'}])

    async def test_cancellation_closes_child(self):
        task = asyncio.create_task(CodexClient().create(messages=[{'content': 'timeout'}]))
        # A protocol handshake establishes that the subprocess exists before cancel.
        while not self.processes:
            await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_four_images_and_later_turn_resume_the_same_saved_thread(self):
        calls = []
        original = CodexRPC.request

        async def record(rpc, method, params):
            calls.append((method, json.loads(json.dumps(params))))
            return await original(rpc, method, params)

        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'chat.json'
            content = [{'type': 'text', 'text': 'Analyze all four together'}]
            content += [{'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,aGVsbG8='}} for _ in range(4)]
            with patch.object(CodexRPC, 'request', new=record):
                await CodexClient(CodexConversation(state)).create(messages=[{'content': content}])
                await CodexClient(CodexConversation(state)).create(messages=[{'content': 'Continue the same conversation'}])
            self.assertEqual(json.loads(state.read_text())['threadId'], 'thread-1')
        starts = [params for method, params in calls if method == 'thread/start']
        resumes = [params for method, params in calls if method == 'thread/resume']
        turns = [params for method, params in calls if method == 'turn/start']
        self.assertEqual(len(starts), 1)
        self.assertFalse(starts[0]['ephemeral'])
        self.assertEqual(resumes[0]['threadId'], 'thread-1')
        self.assertTrue(resumes[0]['excludeTurns'])
        self.assertEqual([turn['threadId'] for turn in turns], ['thread-1', 'thread-1'])
        self.assertEqual(sum(item['type'] == 'image' for item in turns[0]['input']), 4)

    async def test_new_chat_resets_only_the_saved_pointer(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'chat.json'
            conversation = CodexConversation(state)
            conversation.save('old-thread')
            await conversation.reset()
            self.assertIsNone(json.loads(state.read_text())['threadId'])
            self.assertIsNone(conversation.thread_id)

    async def test_aura_text_and_vision_managers_load_codex_from_an_old_catalog(self):
        # Only config and third-party imports are stubbed. Exercise Aura's real
        # manager selection, request construction, adapter, and subprocess path.
        config = ModuleType('core.config')
        config.settings = SimpleNamespace(GENERATE_FULL_ANSWERS=True)
        prompts = ModuleType('core.prompts')
        prompts.get_interview_answer_prompt = lambda question, _: question
        prompts.get_quick_response_prompt = prompts.get_interview_answer_prompt
        context = ModuleType('services.context_manager')
        context.PersistentContextManager = Mock
        openai = ModuleType('openai')
        openai.APIStatusError = type('APIStatusError', (Exception,), {})

        def load(name, filename):
            spec = importlib.util.spec_from_file_location(name, Path(__file__).parents[1] / 'services' / filename)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

        with patch.dict(sys.modules, {'core.config': config, 'core.prompts': prompts,
                                     'services.context_manager': context, 'orjson': json, 'openai': openai}):
            llm = load('aura_llm_integration', 'llm_service.py')
            vision = load('aura_vision_integration', 'vision_service.py')
        selection = {'provider': CODEX_PROVIDER['name'], 'model': 'codex-default'}
        with patch('builtins.open', mock_open(read_data='[]')):
            manager = llm.MultiLLMManager()
            self.assertTrue(manager.load_configuration(selection))
            vision_manager = vision.VisionService()
            self.assertTrue(vision_manager.load_vision_providers(selection))
        answer, metadata = await manager.providers['primary'].get_ai_answer('Question')
        self.assertTrue(metadata['success'])
        self.assertEqual(answer, 'Hello from Codex')
        answer, metadata = await vision_manager.active_vision_providers['primary'].analyze_screenshots(
            'Describe', ['data:image/png;base64,aGVsbG8='])
        self.assertTrue(metadata['success'])
        self.assertEqual(answer, 'Hello from Codex')
