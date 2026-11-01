"""Direct startup and local configuration, without a native window or AI call."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from html.parser import HTMLParser

from core.overlay_config import load_overlay_config
from core.macos_runtime import install_overlay_startup
from core.prompts import get_interview_answer_prompt
from services.context_manager import PersistentContextManager
from services.vision_service import VisionService
from unittest.mock import AsyncMock


class OverlayConfigurationTests(unittest.TestCase):
    def test_default_configuration_selects_codex_for_text_and_images_with_voice_off(self):
        config = load_overlay_config()
        self.assertEqual(config['provider']['name'], 'Codex (Local)')
        self.assertEqual(config['visionProvider']['name'], 'Codex (Local)')
        self.assertFalse(config['voiceEnabled'])
        self.assertEqual(config['context']['mode'], 'screen_assistant')

    def test_local_model_and_instructions_are_loaded_without_an_api_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'overlay_config.json'
            path.write_text(json.dumps({'codexModel': 'my-local-default', 'instructions': 'Summarize meeting slides.'}))
            config = load_overlay_config(path)
        self.assertEqual(config['provider']['model'], 'my-local-default')
        self.assertEqual(config['context']['assistantInstructions'], 'Summarize meeting slides.')
        self.assertNotIn('apiKey', config)

    def test_invalid_configuration_fails_instead_of_opening_a_form(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'overlay_config.json'
            path.write_text('{"languages": "Python"}')
            with self.assertRaisesRegex(ValueError, 'languages'):
                load_overlay_config(path)

    def test_index_contains_only_overlay_with_no_setup_or_clickable_controls(self):
        class Tags(HTMLParser):
            names = []
            ids = []
            def handle_starttag(self, tag, attrs):
                self.names.append(tag)
                self.ids.extend(value for key, value in attrs if key == 'id')
        parser = Tags()
        parser.feed((Path(__file__).resolve().parents[1] / 'web/index.html').read_text())
        self.assertIn('live-view', parser.ids)
        self.assertNotIn('onboarding-view', parser.ids)
        self.assertNotIn('preflight-view', parser.ids)
        for tag in ['button', 'form', 'input', 'select', 'textarea']:
            self.assertNotIn(tag, parser.names)

    def test_screen_context_uses_office_instructions_instead_of_candidate_persona(self):
        context = PersistentContextManager()
        context.initialize_persistent_context({'mode': 'screen_assistant', 'assistantInstructions': 'Explain these meeting slides.'})
        prompt = get_interview_answer_prompt('Summarize', context)
        self.assertIn('office work and meetings', prompt)
        self.assertIn('Explain these meeting slides.', prompt)
        self.assertNotIn('expert interview coach', prompt)


class FirstShowTests(unittest.TestCase):
    def test_initial_window_is_ordered_without_activation_or_key_focus(self):
        class Original:
            app = Mock()
        backend = SimpleNamespace(BrowserView=Original,
                                  AppKit=SimpleNamespace(NSApplicationActivationPolicyAccessory=1))
        install_overlay_startup(backend)
        Original.app.setActivationPolicy_.assert_called_once_with(1)
        view = backend.BrowserView()
        view.hidden = False
        view.window, view.shown, view.app = Mock(), Mock(), Mock()
        view.app.isRunning.return_value = False
        view.menu = None
        view._recreate_menus = Mock(return_value='menu')
        view.first_show()
        view.window.orderFrontRegardless.assert_called_once()
        view.window.makeKeyAndOrderFront_.assert_not_called()
        view.app.activateIgnoringOtherApps_.assert_not_called()
        view.app.run.assert_called_once()
        view.shown.set.assert_called_once()
        installed = backend.BrowserView
        install_overlay_startup(backend)
        self.assertIs(backend.BrowserView, installed)

    def test_refused_accessory_policy_does_not_launch_a_dock_app(self):
        original = SimpleNamespace(app=Mock())
        original.app.setActivationPolicy_.return_value = False
        backend = SimpleNamespace(BrowserView=original,
                                  AppKit=SimpleNamespace(NSApplicationActivationPolicyAccessory=1))
        with self.assertRaisesRegex(RuntimeError, 'accessory app'):
            install_overlay_startup(backend)
        self.assertIs(backend.BrowserView, original)


class OfficeVisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_office_screenshots_use_the_local_assistant_instructions(self):
        context = PersistentContextManager()
        context.initialize_persistent_context({'mode': 'screen_assistant', 'assistantInstructions': 'Summarize the diagram.'})
        service = VisionService()
        service.set_context_manager(context)
        manager = Mock()
        manager.analyze_screenshots = AsyncMock(return_value=('Summary', {'success': True}))
        service.get_vision_manager = Mock(return_value=manager)
        await service.analyze_coding_problem('Codex (Local)', 'codex-default', ['data:image/jpeg;base64,AAAA'])
        prompt = manager.analyze_screenshots.call_args.args[0]
        self.assertIn('Summarize the diagram.', prompt)
        self.assertNotIn('MCQs', prompt)
