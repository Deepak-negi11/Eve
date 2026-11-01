"""Adapt Aura's text/image requests to the supported local Codex app-server.

Authentication stays with Codex. Aura can resume one saved, read-only chat;
each turn owns a child process that is closed on completion or cancellation.
"""

import asyncio
from collections import deque
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace

from core.provider_catalog import CODEX_BASE_URL, CODEX_DEFAULT_MODEL, CLAUDE_BASE_URL

# A single app-server event can contain several inline screenshot images.
CODEX_EVENT_LIMIT_BYTES = 32 * 1024 * 1024


def find_codex():
    configured = os.environ.get('CODEX_CLI_PATH')
    candidates = [configured] if configured else [
        shutil.which('codex'), str(Path.home() / '.local/bin/codex'),
        '/opt/homebrew/bin/codex', '/usr/local/bin/codex',
        '/Applications/Codex.app/Contents/Resources/codex',
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError('Codex CLI was not found. Install Codex, run codex login, and restart Aura.')


class CodexRPC:
    def __init__(self, timeout=120):
        self.timeout = timeout
        self.process = None
        self.directory = None
        self.events = deque()
        self.sequence = 0

    async def __aenter__(self):
        executable = find_codex()
        self.directory = tempfile.TemporaryDirectory(prefix='aura-codex-')
        self.deadline = time.monotonic() + self.timeout
        try:
            self.process = await asyncio.create_subprocess_exec(
                executable, 'app-server', '--listen', 'stdio://',
                '-c', 'features.shell_tool=false', '-c', 'features.apps=false',
                '-c', 'features.plugins=false', '-c', 'features.multi_agent=false',
                '-c', 'web_search="disabled"', '-c', 'project_doc_max_bytes=0',
                cwd=self.directory.name,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                limit=CODEX_EVENT_LIMIT_BYTES,
            )
            await self.request('initialize', {
                'clientInfo': {'name': 'aura_ai', 'title': 'Aura AI', 'version': '1.1.0'},
            })
            await self.send({'method': 'initialized', 'params': {}})
            return self
        except BaseException:
            await self.__aexit__(None, None, None)
            raise

    async def __aexit__(self, *_):
        if self.process:
            if self.process.returncode is None:
                try:
                    self.process.terminate()
                except ProcessLookupError:
                    pass
            try:
                await asyncio.wait_for(self.process.wait(), timeout=2)
            except asyncio.TimeoutError:
                self.process.kill()
                await self.process.wait()
        if self.directory:
            self.directory.cleanup()

    async def send(self, message):
        self.process.stdin.write((json.dumps(message) + '\n').encode())
        await self.process.stdin.drain()

    async def receive(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise asyncio.TimeoutError('Codex response timed out')
        try:
            line = await asyncio.wait_for(self.process.stdout.readline(), timeout=remaining)
        except ValueError as error:
            raise RuntimeError('Codex returned an oversized local message. This is an Aura connection error, not a Codex usage limit. Reconnect with Option+O and retry.') from error
        if not line:
            raise RuntimeError('Codex app-server disconnected. Check codex login status and update Codex.')
        message = json.loads(line)
        if 'method' in message and 'id' in message:
            # Aura has no interactive approval/tool UI. Refuse unsupported requests.
            await self.send({'id': message['id'], 'error': {'code': -32601, 'message': 'Aura does not support interactive tools or approvals'}})
        return message

    async def request(self, method, params):
        self.sequence += 1
        request_id = self.sequence
        await self.send({'id': request_id, 'method': method, 'params': params})
        while True:
            message = await self.receive()
            if message.get('id') == request_id and 'method' not in message:
                if 'error' in message:
                    raise RuntimeError(message['error'].get('message', 'Codex request failed'))
                return message.get('result', {})
            if 'method' in message and 'id' not in message:
                self.events.append(message)

    async def next_event(self):
        if self.events:
            return self.events.popleft()
        return await self.receive()


def codex_input(messages):
    """Translate the Chat Completions content Aura already builds."""
    items = []
    for message in messages:
        content = message.get('content', '')
        if isinstance(content, str):
            items.append({'type': 'text', 'text': content})
            continue
        for part in content:
            if part.get('type') == 'text':
                items.append({'type': 'text', 'text': part['text']})
            elif part.get('type') == 'image_url':
                url = part['image_url']['url']
                if not url.startswith('data:image/'):
                    raise ValueError('Codex screenshots must be inline image data')
                items.append({'type': 'image', 'url': url})
            else:
                raise ValueError('Unsupported Codex input type')
    if not items:
        raise ValueError('Codex needs a question or screenshot')
    return items


@asynccontextmanager
async def conversation_scope(conversation):
    if conversation is None:
        yield None
    else:
        async with conversation.lock:
            conversation.load()
            yield conversation


class CodexClient:
    request_timeout = 120

    def __init__(self, conversation=None):
        self.conversation = conversation
        self.models = SimpleNamespace(list=self.list_models)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def status(self):
        async with CodexRPC(timeout=15) as rpc:
            account = await rpc.request('account/read', {'refreshToken': False})
            if not account.get('account'):
                raise RuntimeError('Codex is not signed in. Run codex login, then test again.')
            models = await rpc.request('model/list', {})
            # Never expose account email, access tokens, or credential files.
            return {'connected': True, 'auth_mode': account['account'].get('type'),
                    'models': models.get('data', [])}

    async def list_models(self):
        status = await self.status()
        return SimpleNamespace(data=status['models'])

    async def answer(self, messages, model):
        inputs = codex_input(messages)
        async with conversation_scope(self.conversation) as conversation:
            async with CodexRPC(timeout=self.request_timeout) as rpc:
                params = {
                    'cwd': conversation.working_directory(rpc.directory.name) if conversation else rpc.directory.name,
                    'sandbox': 'read-only', 'approvalPolicy': 'never',
                    'baseInstructions': 'You are Aura, a question-answering assistant. Answer the supplied question using the context and images supplied in this conversation. Return the answer directly. Do not use tools, inspect local files, or modify anything.',
                }
                if model != CODEX_DEFAULT_MODEL:
                    params['model'] = model
                if conversation and conversation.thread_id:
                    params['threadId'] = conversation.thread_id
                    # Keep model context on the saved thread without returning
                    # every historical image in one stdio JSON response.
                    params['excludeTurns'] = True
                    thread = await rpc.request('thread/resume', params)
                else:
                    params['ephemeral'] = conversation is None
                    thread = await rpc.request('thread/start', params)
                thread_id = thread['thread']['id']
                if conversation:
                    if not conversation.thread_id:
                        await rpc.request('thread/name/set', {'threadId': thread_id, 'name': conversation.name})
                    conversation.save(thread_id)
                turn = await rpc.request('turn/start', {'threadId': thread_id, 'input': inputs})
                turn_id = turn['turn']['id']
                phases, emitted = {}, set()
                while True:
                    event = await rpc.next_event()
                    data = event.get('params', {})
                    if data.get('threadId') != thread_id:
                        continue
                    method = event.get('method')
                    if method == 'item/started':
                        item = data.get('item', {})
                        phases[item.get('id')] = item.get('phase')
                    elif method == 'item/agentMessage/delta':
                        item_id = data.get('itemId')
                        if phases.get(item_id) != 'commentary' and data.get('delta'):
                            emitted.add(item_id)
                            yield data['delta']
                    elif method == 'item/completed':
                        item = data.get('item', {})
                        if item.get('type') == 'agentMessage' and item.get('phase') != 'commentary' and item.get('id') not in emitted and item.get('text'):
                            emitted.add(item.get('id'))
                            yield item['text']
                    elif method == 'turn/completed' and data.get('turn', {}).get('id') == turn_id:
                        result = data['turn']
                        if result.get('status') != 'completed':
                            error = result.get('error') or {}
                            raise RuntimeError(error.get('message', 'Codex turn did not complete'))
                        return

    async def create(self, messages, model=CODEX_DEFAULT_MODEL, stream=False, **_):
        if stream:
            async def chunks():
                answers = self.answer(messages, model)
                try:
                    async for text in answers:
                        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text))])
                finally:
                    await answers.aclose()
            return chunks()
        answer = ''.join([text async for text in self.answer(messages, model)])
        if not answer.strip():
            raise RuntimeError('Codex returned an empty answer')
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=answer))],
                               conversation_id=self.conversation.thread_id if self.conversation else None)


def create_ai_client(base_url, api_key):
    if base_url == CODEX_BASE_URL:
        return CodexClient()
    if base_url == CLAUDE_BASE_URL:
        from services.claude_client import ClaudeClient
        return ClaudeClient()
    from openai import AsyncOpenAI
    return AsyncOpenAI(base_url=base_url, api_key=api_key)
