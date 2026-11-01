import asyncio
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from core.provider_catalog import CLAUDE_BASE_URL, CLAUDE_PROVIDER, is_local_provider, with_builtin_providers
from services.claude_client import ClaudeClient, claude_input
from services.codex_client import create_ai_client


class ClaudeInputsTests(unittest.TestCase):
    def test_text_and_image_input_are_translated_without_files(self):
        message = claude_input([{'content': [{'type': 'text', 'text': 'Explain'},
            {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,aGVsbG8='}}]}])
        self.assertEqual(message['message']['content'], [
            {'type': 'text', 'text': 'Explain'},
            {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': 'aGVsbG8='}}
        ])

    def test_remote_images_are_rejected(self):
        with self.assertRaises(ValueError):
            claude_input([{'content': [{'type': 'image_url', 'image_url': {'url': 'https://example.invalid/image.png'}}]}])

    def test_claude_is_a_builtin_local_provider_with_no_key(self):
        providers = with_builtin_providers([])
        self.assertIn(CLAUDE_PROVIDER, providers)
        self.assertEqual(with_builtin_providers(providers), providers)
        self.assertTrue(is_local_provider(CLAUDE_BASE_URL))
        self.assertIsInstance(create_ai_client(CLAUDE_BASE_URL, ''), ClaudeClient)
        self.assertFalse(CLAUDE_PROVIDER['supportsVision'])


class ClaudeProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        original_spawn = asyncio.create_subprocess_exec
        fixture = Path(__file__).parent / 'fixtures/fake_claude.py'
        self.processes = []

        async def spawn(*args, **kwargs):
            process = await original_spawn(sys.executable, '-u', str(fixture), *args[1:], **kwargs)
            self.processes.append(process)
            return process

        self.binary = patch('services.claude_client.find_claude', return_value='/test/claude')
        self.spawn = patch('services.claude_client.asyncio.create_subprocess_exec', side_effect=spawn)
        self.binary.start()
        self.spawn.start()

    async def asyncTearDown(self):
        self.binary.stop()
        self.spawn.stop()
        for process in self.processes:
            self.assertIsNotNone(process.returncode, 'Claude process leaked')

    async def test_authentication_does_not_expose_identity(self):
        status = await ClaudeClient().status()
        self.assertTrue(status['connected'])
        self.assertNotIn('private@example.invalid', str(status))

    async def test_nonstreaming_answer_does_not_duplicate_tokens(self):
        response = await ClaudeClient().create(messages=[{'content': 'Question'}])
        self.assertEqual(response.choices[0].message.content, 'Hello from Claude')

    async def test_result_fallback_when_partial_events_are_absent(self):
        response = await ClaudeClient().create(messages=[{'content': 'no-deltas'}])
        self.assertEqual(response.choices[0].message.content, 'Hello from Claude')

    async def test_stream_closes_process_on_early_exit(self):
        stream = await ClaudeClient().create(messages=[{'content': 'Question'}], stream=True)
        chunk = await stream.__anext__()
        self.assertEqual(chunk.choices[0].delta.content, 'Hello ')
        await stream.aclose()

    async def test_failed_result_is_not_returned_as_success(self):
        with self.assertRaisesRegex(RuntimeError, 'Usage limit reached'):
            await ClaudeClient().create(messages=[{'content': 'fail'}])

    async def test_disconnect_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, 'before completing'):
            await ClaudeClient().create(messages=[{'content': 'disconnect'}])

    async def test_timeout_closes_process(self):
        client = ClaudeClient()
        client.request_timeout = 0.2
        with self.assertRaises(asyncio.TimeoutError):
            await client.create(messages=[{'content': 'timeout'}])

    async def test_cancellation_closes_process(self):
        task = asyncio.create_task(ClaudeClient().create(messages=[{'content': 'timeout'}]))
        while not self.processes:
            await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
