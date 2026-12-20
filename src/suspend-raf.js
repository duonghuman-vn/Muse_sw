"use strict";
/* Muse Desktop Shell — freeze requestAnimationFrame in hidden tabs.
 *
 * v2.1.0 (idea from the muse-switcher audit, written our own way):
 * background Space/chat tabs stay alive so drafts survive, but their
 * animation loops should not burn CPU while hidden. Rust calls
 * window.__museShellSetSuspended(true/false) from set_layout: visible
 * tab(s) run, hidden tabs queue RAF callbacks and flush them on show.
 * Only RAF is frozen — timers, fetch and the page itself keep working,
 * so nothing about the Muse session or data flow changes.
 */
(function () {
  if (window.__museShellSetSuspended) return;
  const nativeRaf = window.requestAnimationFrame.bind(window);
  const nativeCancel = window.cancelAnimationFrame.bind(window);
  let suspended = false;
  let nextId = 1;
  const queued = new Map(); // fake id -> callback

  window.requestAnimationFrame = function (cb) {
    if (!suspended) return nativeRaf(cb);
    const id = nextId++;
    queued.set(id, cb);
    return id;
  };
  window.cancelAnimationFrame = function (id) {
    if (queued.delete(id)) return;
    nativeCancel(id);
  };
  window.__museShellSetSuspended = function (on) {
    const next = !!on;
    if (next === suspended) return suspended;
    suspended = next;
    if (!suspended && queued.size) {
      const cbs = [...queued.values()];
      queued.clear();
      nativeRaf(ts => { for (const cb of cbs) { try { cb(ts); } catch (e) {} } });
    }
    return suspended;
  };
  window.__museShellSuspended = function () { return suspended; };
})();
