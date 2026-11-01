import asyncio
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from services import vision_service
from services.vision_service import VisionManager
from core.provider_catalog import CODEX_BASE_URL


class FakeClient:
    """Answers per key: 'hang' never returns, 'fail' errors at once, else answers."""

    def __init__(self, key, calls):
        self.key = key
        self.calls = calls
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **_):
        self.calls.append(self.key)
        if self.key.startswith('hang'):
            await asyncio.sleep(60)
        if self.key.startswith('fail'):
            raise RuntimeError('429 rate limited')
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='answer'))])


def fake_clients(calls):
    return patch.object(vision_service, 'create_ai_client', lambda _url, key: FakeClient(key, calls))


class VisionBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_keys_share_one_budget_instead_of_one_each(self):
        calls = []
        started = time.monotonic()
        with fake_clients(calls), patch.object(vision_service, 'VISION_TIMEOUT_S', 0.3):
            vision = VisionManager('Groq', 'https://example.invalid/v1', '', 'model', api_keys=['hang-1', 'hang-2', 'hang-3'])
            answer, info = await vision.analyze_screenshots('prompt', ['data:image/png;base64,aGk='])
        self.assertLess(time.monotonic() - started, 0.6)
        self.assertEqual(calls, ['hang-1'])
        self.assertEqual(info['attempts'], 1)
        self.assertIn('ran out of time after 1 of 3 keys', answer)
        self.assertFalse(info['success'])

    async def test_fast_failure_still_rotates_to_the_next_key(self):
        calls = []
        with fake_clients(calls):
            vision = VisionManager('Groq', 'https://example.invalid/v1', '', 'model', api_keys=['fail-1', 'good-2'])
            answer, info = await vision.analyze_screenshots('prompt', ['data:image/png;base64,aGk='])
        self.assertEqual(answer, 'answer')
        self.assertEqual(calls, ['fail-1', 'good-2'])
        self.assertTrue(info['key_rotated'])

    async def test_local_transport_error_is_not_reported_as_exhausted_api_keys(self):
        calls = []
        with fake_clients(calls):
            vision = VisionManager('Codex (Local)', CODEX_BASE_URL, '', 'codex-default', api_keys=['fail-local'])
            answer, info = await vision.analyze_screenshots('prompt', ['image'])
        self.assertFalse(info['success'])
        self.assertEqual(info['error_code'], 'local_provider_failed')
        self.assertIn('analysis failed', answer)
        self.assertNotIn('keys', answer)
