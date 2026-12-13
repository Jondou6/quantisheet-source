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
  };
})();
