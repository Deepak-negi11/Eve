"""Deterministic stdio peer for testing the Codex protocol adapter."""

import json
import sys


def emit(message):
    print(json.dumps(message), flush=True)


for line in sys.stdin:
    request = json.loads(line)
    method = request.get('method')
    if method == 'initialized':
        continue
    result = {}
    if method == 'account/read':
        result = {'account': {'type': 'chatgpt', 'email': 'private@example.invalid'}}
    elif method == 'model/list':
        result = {'data': [{'id': 'test-model'}]}
    elif method == 'thread/start':
        if not isinstance(request['params'].get('ephemeral'), bool) or request['params'].get('sandbox') != 'read-only':
            emit({'id': request['id'], 'error': {'message': 'Expected explicit read-only thread request'}})
            continue
        result = {'thread': {'id': 'thread-1'}}
    elif method == 'thread/resume':
        result = {'thread': {'id': request['params']['threadId']}}
        if request['params'].get('excludeTurns') is not True:
            result['thread']['turns'] = [{'historicalImage': 'x' * (9 * 1024 * 1024)}]
    elif method == 'turn/start':
        result = {'turn': {'id': 'turn-1'}}
    emit({'id': request['id'], 'result': result})
    if method != 'turn/start':
        continue
    text = request['params']['input'][0].get('text', '')
    if text == 'disconnect':
        sys.exit(0)
    if text == 'timeout':
        continue
    if text == 'large-event':
        emit({'method': 'diagnostic/large', 'params': {'padding': 'x' * (9 * 1024 * 1024)}})
    params = {'threadId': 'thread-1', 'turnId': 'turn-1'}
    for item_id, phase, content in [('comment', 'commentary', 'Internal progress'), ('answer', 'final_answer', 'Hello from Codex')]:
        item = {'id': item_id, 'type': 'agentMessage', 'phase': phase, 'text': content}
        emit({'method': 'item/started', 'params': {**params, 'item': item}})
        if text != 'no-deltas':
            emit({'method': 'item/agentMessage/delta', 'params': {**params, 'itemId': item_id, 'delta': content}})
        emit({'method': 'item/completed', 'params': {**params, 'item': item}})
    status = 'failed' if text == 'fail' else 'completed'
    emit({'method': 'turn/completed', 'params': {**params, 'turn': {'id': 'turn-1', 'status': status, 'error': {'message': 'Usage limit reached'} if status == 'failed' else None}}})
