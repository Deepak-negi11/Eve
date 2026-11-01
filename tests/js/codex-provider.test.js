import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { ConfigManager } from '../../web/js/config-manager.js';

test('Codex connection test works with no API key', async () => {
    globalThis.document = { getElementById: () => null };
    const requests = [];
    globalThis.fetch = async (url, options) => {
        requests.push({ url, body: JSON.parse(options.body) });
        return { json: async () => ({ success: true }) };
    };
    globalThis.alert = () => assert.fail('Codex must not ask for an API key');
    const timer = mock.method(globalThis, 'setTimeout', callback => callback());
    try {
        const manager = new ConfigManager({});
        const button = { textContent: 'Test Connection', disabled: false, style: {} };
        await manager.testProviderConnection({ name: 'Codex (Local)', baseURL: 'codex://local',
            apiKey: '', models: ['codex-default'], defaultModel: 'codex-default' }, button);
        assert.deepEqual(requests, [{ url: '/api/verify-provider', body: {
            name: 'Codex (Local)', model: 'codex-default'
        } }]);
        assert.equal(button.disabled, false);
    } finally {
        timer.mock.restore();
    }
});

test('Claude connection test works with no additional API key', async () => {
    globalThis.document = { getElementById: () => null };
    const requests = [];
    globalThis.fetch = async (url, options) => {
        requests.push(JSON.parse(options.body));
        return { json: async () => ({ success: true }) };
    };
    globalThis.alert = () => assert.fail('Local Claude must not ask for an API key');
    const timer = mock.method(globalThis, 'setTimeout', callback => callback());
    try {
        const manager = new ConfigManager({});
        await manager.testProviderConnection({ name: 'Claude (Local)', baseURL: 'claude://local', apiKey: '',
            models: ['claude-default'] }, { textContent: 'Test Connection', style: {} });
        assert.deepEqual(requests, [{ name: 'Claude (Local)', model: 'claude-default' }]);
    } finally {
        timer.mock.restore();
    }
});
