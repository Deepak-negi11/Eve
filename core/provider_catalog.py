"""Built-in providers that do not require storing an API key."""

from copy import deepcopy

CODEX_BASE_URL = 'codex://local'
CODEX_DEFAULT_MODEL = 'codex-default'
CLAUDE_BASE_URL = 'claude://local'
CLAUDE_DEFAULT_MODEL = 'claude-default'
CODEX_PROVIDER = {
    'name': 'Codex (Local)',
    'baseURL': CODEX_BASE_URL,
    'apiKey': '',
    'models': [{'modelName': CODEX_DEFAULT_MODEL, 'description': 'Your signed-in Codex default model'}],
    'visionModels': [{'modelName': CODEX_DEFAULT_MODEL, 'description': 'Codex screenshot analysis'}],
    'supportsVision': True,
    'maxImages': 4,
    'defaultModel': CODEX_DEFAULT_MODEL,
}

CLAUDE_PROVIDER = {
    'name': 'Claude (Local)',
    'baseURL': CLAUDE_BASE_URL,
    'apiKey': '',
    'models': [{'modelName': CLAUDE_DEFAULT_MODEL, 'description': 'Your signed-in Claude default model'}],
    'visionModels': [],
    'supportsVision': False,
    'defaultModel': CLAUDE_DEFAULT_MODEL,
}


def is_local_provider(base_url):
    return base_url in (CODEX_BASE_URL, CLAUDE_BASE_URL)


def with_builtin_providers(providers):
    """Keep saved choices intact and make local Codex available on old installs."""
    providers = list(providers)
    for builtin in (CODEX_PROVIDER, CLAUDE_PROVIDER):
        if not any(provider.get('name') == builtin['name'] for provider in providers):
            providers.append(deepcopy(builtin))
    return providers
