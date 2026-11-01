"""One saved Codex thread for Aura, shared by screenshot and text turns."""

import asyncio
import json
import os
from pathlib import Path
import re
import tempfile


def aura_state_directory():
    override = os.environ.get('AURA_STATE_DIR')
    return Path(override) if override else Path.home() / 'Library' / 'Application Support' / 'Aura'


class CodexConversation:
    def __init__(self, state_path=None, name='Aura · screen assistant'):
        self.state_path = Path(state_path) if state_path else None
        self.name = name
        self.thread_id = None
        self.loaded = False
        self._lock = None

    @property
    def lock(self):
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def load(self):
        if self.loaded:
            return
        if self.state_path and self.state_path.exists():
            data = json.loads(self.state_path.read_text())
            thread = data.get('threadId')
            if thread is not None and (not isinstance(thread, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', thread)):
                raise ValueError('Invalid Aura chat state. Use Option+N to start a new chat.')
            self.thread_id = thread
        self.loaded = True

    def working_directory(self, fallback):
        if self.state_path:
            workspace = self.state_path.parent / 'codex-workspace'
            workspace.mkdir(parents=True, exist_ok=True)
            return str(workspace)
        return fallback

    def save(self, thread_id):
        if self.state_path:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            handle = tempfile.NamedTemporaryFile(mode='w', dir=self.state_path.parent, delete=False)
            try:
                with handle:
                    json.dump({'threadId': thread_id}, handle)
                os.replace(handle.name, self.state_path)
            finally:
                if os.path.exists(handle.name):
                    os.unlink(handle.name)
        self.thread_id = thread_id
        self.loaded = True

    async def reset(self):
        async with self.lock:
            # The previous Codex chat remains saved; only Aura's pointer changes.
            self.save(None)
