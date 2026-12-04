// Safari shim for the "direct line" to QuantiSheet (Dec 4, Mac port draft).
//
// The Chrome add-on (browser_extension/core.js, class Line) opens a
// long-lived port with chrome.runtime.connectNative("com.quantisheet.open").
// Safari has no connectNative for web extensions: the extension talks to
// the containing app's SafariWebExtensionHandler with
// browser.runtime.sendNativeMessage(message), one request -> one reply.
//
// This gives the same interface (ask(msg) -> Promise of the reply, close())
// on top of sendNativeMessage, so direct.js and the viewer don't change.
// Loaded only in the Safari build (the converter keeps one copy of the
// resources; this file is added there and core.js picks it when
// connectNative is missing).

class SafariLine {
  constructor() {
    this.dead = false;
    this.chain = Promise.resolve();
    this.api = (typeof browser !== "undefined") ? browser : chrome;
    if (!this.api.runtime || !this.api.runtime.sendNativeMessage) {
      this.dead = true;
    }
  }

  // Messages are sent one after another, in order, like a port.
  ask(msg) {
    const run = async () => {
      if (this.dead) return null;
      try {
        const r = await this.api.runtime.sendNativeMessage(msg);
        return r === undefined ? null : r;
      } catch (e) {
        return null;            // app not installed / handler failed
      }
    };
    const p = this.chain.then(run, run);
    this.chain = p.catch(() => null);
    return p;
  }

  close() {
    this.dead = true;
  }
}

if (typeof module !== "undefined") {
  module.exports = { SafariLine };
}
