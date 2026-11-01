import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ProviderManager } from '../../web/js/provider-manager.js';

const elements = new Map();
globalThis.window = {};
globalThis.document = {
    getElementById: id => elements.get(id) || null,
    querySelectorAll: () => [],
    createElement: () => ({ style: {}, classList: { add() {}, remove() {} } }),
    head: { appendChild() {} }
};
const { StateManager } = await import('../../web/js/state-manager.js');

test('blank profile, focus, resume and job description allow onboarding', () => {
    elements.clear();
    elements.set('ai-provider-select', { value: 'Codex (Local)' });
    elements.set('ai-model-select', { value: 'codex-default' });
    globalThis.alert = message => assert.fail(message);
    const state = new StateManager();
    assert.equal(state.handleOnboarding(), true);
    assert.deepEqual(state.getState().onboardingData, {
        name: '', company: '', role: '', resume: '', focus: [], objectives: ''
    });
    assert.equal(state.getState().voiceEnabled, false);
});

test('voice is enabled only when explicitly checked', () => {
    elements.set('enable-voice-input', { checked: true });
    const state = new StateManager();
    assert.equal(state.handleOnboarding(), true);
    assert.equal(state.getState().voiceEnabled, true);
    elements.delete('enable-voice-input');
});

test('Codex is chosen when default provider has no key; optional fallbacks stay empty', () => {
    const manager = Object.create(ProviderManager.prototype);
    const select = () => ({ value: '', dispatchEvent() {} });
    manager.onboardingForm = {
        providerSelect: select(), modelSelect: select(), secondaryProviderSelect: select(),
        secondaryModelSelect: select(), visionProviderSelect: select(), visionModelSelect: select(),
        visionSecondaryProviderSelect: select(), visionSecondaryModelSelect: select()
    };
    manager.aiProviders = [
        { name: 'Unconfigured', defaultPrimary: true, configured: false, models: ['model'] },
        { name: 'Codex (Local)', configured: true, models: ['codex-default'], supportsVision: true, visionModels: ['codex-default'] }
    ];
    manager.setDefaultAIProvider();
    assert.equal(manager.onboardingForm.providerSelect.value, 'Codex (Local)');
    assert.equal(manager.onboardingForm.modelSelect.value, 'codex-default');
    assert.equal(manager.onboardingForm.visionProviderSelect.value, 'Codex (Local)');
    assert.equal(manager.onboardingForm.secondaryProviderSelect.value, '');
    assert.equal(manager.onboardingForm.visionSecondaryProviderSelect.value, '');
});

test('voice checks and failed optional providers do not block a screenshot session', () => {
    const check = ready => ({ querySelector: () => ({ textContent: ready ? '🟢' : '🔴' }) });
    const manager = Object.create(ProviderManager.prototype);
    const state = { voiceEnabled: false };
    manager.stateManager = { getState: () => state };
    manager.checks = { backend: check(true), aiProvider: check(true), micPermission: check(false),
        micSelection: check(false), deepgram: check(false), aiSecondaryProvider: check(false),
        visionProvider: check(false), visionSecondaryProvider: check(false) };
    const button = { disabled: true };
    elements.set('start-interview-button', button);
    assert.equal(manager.checkAllSystemsGo(), true);
    assert.equal(button.disabled, false);
    state.voiceEnabled = true;
    assert.equal(manager.checkAllSystemsGo(), false);
    assert.equal(button.disabled, true);
});

function voiceManager(voiceEnabled = true) {
    const manager = Object.create(ProviderManager.prototype);
    const state = { voiceEnabled };
    manager.stateManager = {
        getState: () => state,
        updateState: update => Object.assign(state, update)
    };
    const check = ready => ({ style: {}, querySelector: () => ({ textContent: ready ? '🟢' : '🔴' }) });
    manager.checks = { backend: check(true), aiProvider: check(true), deepgram: check(false),
        micPermission: check(false), micSelection: check(false) };
    manager.webSocketHandler = { updateCheckStatus() {}, checkAllSystemsGo: () => manager.checkAllSystemsGo(),
        sendMessage: () => assert.fail('No Deepgram verification should be sent with voice off') };
    elements.set('enable-voice-input', { checked: true, disabled: false });
    elements.set('voice-setup-note', { textContent: '' });
    elements.set('start-interview-button', { disabled: true });
    return { manager, state };
}

test('missing Deepgram key clears restored voice selection and hides voice checks', () => {
    const { manager, state } = voiceManager();
    manager.configureVoiceOption(false);
    assert.equal(state.voiceEnabled, false);
    assert.equal(elements.get('enable-voice-input').checked, false);
    assert.equal(elements.get('enable-voice-input').disabled, true);
    assert.equal(manager.checks.deepgram.style.display, 'none');
    assert.equal(manager.checks.micPermission.style.display, 'none');
    assert.equal(manager.checks.micSelection.style.display, 'none');
    assert.equal(manager.checkAllSystemsGo(), true);
    manager.verifyDeepgram();
});

test('invalid Deepgram response falls back to screenshots and enables Start', () => {
    const { manager, state } = voiceManager();
    manager.handleApiKeyStatus({ service: 'deepgram', valid: false });
    assert.equal(state.voiceEnabled, false);
    assert.equal(elements.get('start-interview-button').disabled, false);
    assert.equal(manager.checks.deepgram.style.display, 'none');
    assert.match(elements.get('voice-setup-note').textContent, /without a Deepgram key/);
    manager.handleApiKeyStatus({ service: 'deepgram', valid: true });
    assert.equal(state.voiceEnabled, false);
});

test('voice remains off by default even when a Deepgram key is available', () => {
    const { manager, state } = voiceManager();
    manager.configureVoiceOption(true);
    assert.equal(elements.get('enable-voice-input').disabled, false);
    assert.equal(elements.get('enable-voice-input').checked, false);
    assert.equal(state.voiceEnabled, false);
});


test('screenshot shortcut automatically enables vision mode before capture', async () => {
    const state = new StateManager();
    state.isLiveInterviewActive = () => true;
    state.appState.selectedVisionProvider = { name: 'Codex (Local)', model: 'codex-default' };
    const { default: service } = await import('../../web/js/screenshot-service.js');
    const original = { setVisionConfig: service.setVisionConfig, setProgrammingLanguages: service.setProgrammingLanguages,
        showVisionMode: service.showVisionMode, captureScreenshot: service.captureScreenshot };
    let captures = 0;
    service.setVisionConfig = () => {};
    service.setProgrammingLanguages = () => {};
    service.showVisionMode = () => {};
    service.captureScreenshot = async () => { captures++; return true; };
    try {
        assert.equal(await state.captureScreenshot(), true);
        assert.equal(state.appState.visionMode.isActive, true);
        assert.equal(captures, 1);
        state.lastScreenshotTime = 0;
        assert.equal(await state.captureScreenshot(), true);
        assert.equal(state.appState.visionMode.isActive, true);
        assert.equal(captures, 2);
    } finally {
        Object.assign(service, original);
    }
});
