// QuantiSheet for Android: runs first in the viewer page, just before
// native-bridge.js (the bridge shared with the iPhone and iPad app, copied
// from packaging/ipad at build time, unchanged).
//
// That bridge talks to its app through
//   window.webkit.messageHandlers.qs.postMessage({...})
// On Android the app's side is the QSAndroid object (MainActivity.Bridge),
// which takes text, so the same call is given here and passes JSON on.
(function () {
  "use strict";
  if (!window.QSAndroid || (window.webkit && window.webkit.messageHandlers &&
      window.webkit.messageHandlers.qs)) return;
  window.webkit = window.webkit || {};
  window.webkit.messageHandlers = window.webkit.messageHandlers || {};
  window.webkit.messageHandlers.qs = {
    postMessage: function (msg) {
      window.QSAndroid.postMessage(JSON.stringify(msg));
    }
  };
  window.__qsAndroid = true;
})();
