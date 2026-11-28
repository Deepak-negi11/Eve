"""Non-secret, codebase-owned configuration for direct-to-overlay startup."""

import json
from pathlib import Path

from core.app_paths import overlay_config_path

CONFIG_PATH = Path(__file__).resolve().parents[1] / 'overlay_config.json'
DEFAULT_INSTRUCTIONS = 'Help with the screen content I capture. Be concise and suggest practical next steps.'
DEFAULT_OVERLAY_OPACITY = 0.1


def load_overlay_config(path=None):
    path = Path(path) if path is not None else overlay_config_path()
    data = json.loads(path.read_text(encoding='utf-8'))
    model = data.get('codexModel', 'codex-default')
    languages = data.get('languages', [])
    instructions = data.get('instructions', DEFAULT_INSTRUCTIONS)
    if not isinstance(model, str) or not model.strip():
        raise ValueError('codexModel must be a non-empty string')
    if not isinstance(languages, list) or any(not isinstance(item, str) for item in languages):
        raise ValueError('languages must be an array of strings')
    if not isinstance(instructions, str):
        raise ValueError('instructions must be a string')
    return {
        'provider': {'name': 'Codex (Local)', 'model': model.strip()},
        'visionProvider': {'name': 'Codex (Local)', 'model': model.strip()},
        'languages': languages,
        'voiceEnabled': False,
        'context': {'mode': 'screen_assistant', 'assistantInstructions': instructions.strip() or DEFAULT_INSTRUCTIONS},
    }
