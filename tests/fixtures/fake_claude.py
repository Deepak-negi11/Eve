import json
import sys
import time


def emit(message):
    print(json.dumps(message), flush=True)


if sys.argv[1:3] == ['auth', 'status']:
    emit({'loggedIn': True, 'authMethod': 'oauth_token', 'email': 'private@example.invalid'})
    sys.exit(0)

if '--no-session-persistence' not in sys.argv or '--safe-mode' not in sys.argv:
    sys.exit(2)
if sys.argv[sys.argv.index('--tools') + 1] != '':
    sys.exit(3)
payload = json.loads(sys.stdin.readline())
question = payload['message']['content'][0]['text']
if question == 'timeout':
    time.sleep(60)
if question == 'disconnect':
    sys.exit(1)
if question != 'no-deltas':
    for part in ['Hello ', 'from Claude']:
        emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': part}}})
emit({'type': 'result', 'subtype': 'error_during_execution' if question == 'fail' else 'success',
      'is_error': question == 'fail', 'result': 'Usage limit reached' if question == 'fail' else 'Hello from Claude'})
