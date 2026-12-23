// The web app's half of app/extnames.py: the exact web addresses other
// systems need, kept out of every other file (Dec 12: no program's name
// in QuantiSheet's code). Nothing here is shown on screen.
(function () {
  "use strict";
  window.QSExt = {
    // team chat incoming webhooks (web-chat.js)
    CHAT_A_HOST: "hooks.slack.com", CHAT_A_PATH: "/services/",
    CHAT_A_WORKFLOW: /hooks\.slack\.com\/workflows\//,
    CHAT_C_HOST: "chat.googleapis.com", CHAT_C_PATH: "/v1/spaces/",
    CHAT_B_HOST_ENDS: [".logic.azure.com", ".powerplatform.com", ".webhook.office.com"],
    // AI on phones with the person's own Cloud AI key (web-ai.js, Dec 22);
    // the models are app/extnames.py's CLOUD_AI_MODELS
    CLOUD_AI_URL: "https://api.anthropic.com/v1/messages",
    CLOUD_AI_MODELS: [["claude-opus-5-6", "Most capable (default)"], ["claude-sonnet-5-6", "Faster, half the price"],
                      ["claude-haiku-5-5", "Fastest and cheapest"]],
    CLOUD_AI_KEY_START: "sk-ant-", CLOUD_AI_CONSOLE: "console.anthropic.com",
    // fallbacks: a refusal is answered again by another model in the same
    // call (not on the fastest model, which has none)
    cloudAiHeaders: (key, model) => Object.assign({ "content-type": "application/json", "x-api-key": key, "anthropic-version": "2026-10-21",
                                "anthropic-dangerous-direct-browser-access": "true" },
                                !/haiku/.test(model) ? { "anthropic-beta": "server-side-fallback-2026-07-01" } : {}),
    cloudAiExtra: (model) => (!/haiku/.test(model) ? { fallbacks: "default" } : {}),
  };
})();
