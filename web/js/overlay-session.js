// Startup settings come from the local codebase, never from a setup form.
export function configureOverlaySession(stateManager, capture, config) {
    stateManager.updateState({
        voiceEnabled: false,
        onboardingData: config.context,
        selectedProvider: config.provider,
        selectedVisionProvider: config.visionProvider,
        selectedSecondaryProvider: { name: null, model: null },
        selectedSecondaryVisionProvider: { name: null, model: null },
        selectedLanguages: config.languages || [],
        sessionReady: false
    });
    stateManager.getState().visionMode.isActive = true;
    capture.setVisionConfig(config.visionProvider.name, config.visionProvider.model, 4);
    capture.setProgrammingLanguages(config.languages || []);
}

export async function connectOverlaySession({ stateManager, capture, socket, config }) {
    configureOverlaySession(stateManager, capture, config);
    await socket.connect();
    await socket.startInterview();
    stateManager.updateState({ sessionReady: true });
}
