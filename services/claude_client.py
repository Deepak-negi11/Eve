"""Use the supported Claude Code print interface for Aura text and images."""

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace

from core.provider_catalog import CLAUDE_DEFAULT_MODEL


def find_claude():
    configured = os.environ.get('CLAUDE_CLI_PATH')
    candidates = [configured] if configured else [
        shutil.which('claude'), str(Path.home() / '.local/bin/claude'),
        '/opt/homebrew/bin/claude', '/usr/local/bin/claude',
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError('Claude Code was not found. Install Claude Code and run claude auth login.')


def claude_input(messages):
    content = []
    for message in messages:
        parts = message.get('content', '')
        if isinstance(parts, str):
            content.append({'type': 'text', 'text': parts})
            continue
        for part in parts:
            if part.get('type') == 'text':
                content.append({'type': 'text', 'text': part['text']})
            elif part.get('type') == 'image_url':
                url = part['image_url']['url']
                header, separator, data = url.partition(',')
                media_type = header[5:-7]
                if not separator or not header.startswith('data:') or not header.endswith(';base64') or media_type not in ('image/jpeg', 'image/png', 'image/gif', 'image/webp'):
                    raise ValueError('Claude screenshots must be inline PNG, JPEG, GIF, or WebP images')
                content.append({'type': 'image', 'source': {'type': 'base64', 'media_type': media_type, 'data': data}})
            else:
                raise ValueError('Unsupported Claude input type')
    if not content:
        raise ValueError('Claude needs a question or screenshot')
    return {'type': 'user', 'message': {'role': 'user', 'content': content}}


@asynccontextmanager
async def claude_process(arguments):
    process = None
    with tempfile.TemporaryDirectory(prefix='aura-claude-') as directory:
        try:
            process = await asyncio.create_subprocess_exec(
                find_claude(), *arguments, cwd=directory,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=8 * 1024 * 1024,
            )
            yield process
        finally:
            if process:
                if process.returncode is None:
                    try:
                        process.terminate()
                    except ProcessLookupError:
                        pass
                try:
                    await asyncio.wait_for(process.wait(), timeout=2)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()


class ClaudeClient:
    request_timeout = 120

    def __init__(self):
        self.models = SimpleNamespace(list=self.list_models)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def status(self):
        async with claude_process(['auth', 'status']) as process:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=15)
            if process.returncode:
                raise RuntimeError('Claude Code is not signed in. Run claude auth login.')
            status = json.loads(stdout)
            if not status.get('loggedIn'):
                raise RuntimeError('Claude Code is not signed in. Run claude auth login.')
            # Expose no email, token, project paths, or authentication files.
            return {'connected': True, 'auth_mode': status.get('authMethod'),
                    'models': [{'id': CLAUDE_DEFAULT_MODEL}]}

    async def list_models(self):
        status = await self.status()
        return SimpleNamespace(data=status['models'])

    async def answer(self, messages, model):
        payload = (json.dumps(claude_input(messages)) + '\n').encode()
        arguments = [
            '--safe-mode', '--print', '--input-format', 'stream-json',
            '--output-format', 'stream-json', '--verbose', '--include-partial-messages',
            '--no-session-persistence', '--tools', '', '--strict-mcp-config',
            '--mcp-config', '{"mcpServers":{}}', '--disable-slash-commands',
            '--system-prompt', 'You are Aura, a question-answering assistant. Answer using only the supplied context and images. Return the answer directly without tools or local file access.',
        ]
        if model != CLAUDE_DEFAULT_MODEL:
            arguments.extend(['--model', model])
        deadline = time.monotonic() + self.request_timeout
        async with claude_process(arguments) as process:
            process.stdin.write(payload)
            await process.stdin.drain()
            process.stdin.close()
            emitted = ''
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise asyncio.TimeoutError('Claude response timed out')
                line = await asyncio.wait_for(process.stdout.readline(), timeout=remaining)
                if not line:
                    raise RuntimeError('Claude exited before completing its answer. Check claude auth status and update Claude Code.')
                event = json.loads(line)
                if event.get('type') == 'stream_event':
                    delta = event.get('event', {}).get('delta', {})
                    if delta.get('type') == 'text_delta' and delta.get('text'):
                        emitted += delta['text']
                        yield delta['text']
                elif event.get('type') == 'result':
                    if event.get('is_error') or event.get('subtype') != 'success':
                        raise RuntimeError(event.get('result') or '; '.join(event.get('errors') or []) or 'Claude request failed')
                    remaining = max(0.01, deadline - time.monotonic())
                    await asyncio.wait_for(process.wait(), timeout=remaining)
                    if process.returncode:
                        raise RuntimeError('Claude did not exit successfully')
                    result = event.get('result', '')
                    if not emitted:
                        if not result.strip():
                            raise RuntimeError('Claude returned an empty answer')
                        yield result
                    elif result.startswith(emitted) and len(result) > len(emitted):
                        yield result[len(emitted):]
                    return

    async def create(self, messages, model=CLAUDE_DEFAULT_MODEL, stream=False, **_):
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
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=answer))])
