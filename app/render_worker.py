"""The window's side of the drawing process (app/render_proc.py).

One drawing process for the whole program, started the first time it's
needed. Requests go down a pipe; a reader thread waits for replies (the
wait lets go of Python's lock) and hands each one to the window thread,
where its callback runs. If the process can't start, or dies, every
caller falls back to drawing in the window as before.
"""
import itertools
import logging
import multiprocessing
import os
import threading

from PySide6.QtCore import QObject, Signal

from . import render_proc

log = logging.getLogger("quantisheet")

# QUANTISHEET_DRAW_PROCESS=0 draws everything in the window (the tests do,
# apart from the ones about the drawing process)
ENABLED = os.environ.get("QUANTISHEET_DRAW_PROCESS", "1") != "0"


class _Relay(QObject):
    reply = Signal(object)


class RenderWorker:
    def __init__(self):
        self.proc = None
        self.conn = None
        self.ok = False
        self._ids = itertools.count(1)
        self._wait = {}               # rid -> callback (window thread)
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._relay = _Relay()
        self._relay.reply.connect(self._deliver)
        self._reader = None
        self.failed = False
        self._failed_at = 0.0
        self._starts = 0
        self._gen = 0             # which process replies come from

    # ---- life ---------------------------------------------------------------
    RETRY_AFTER = 20.0        # seconds before starting a new process
    MAX_STARTS = 4            # per session: a process that keeps dying stops

    def start(self):
        import time
        if not ENABLED:
            return self.ok
        # Nov 5: a process killed or crashed is noticed here too, not only
        # when its pipe reports it - on Windows that report can come late
        # (another child process can hold the pipe open), and until then
        # every request was drawn in the window and no new process started
        if self.ok and self.alive():
            return True
        if self.failed:
            # it died (or never started): try again after a pause, a few
            # times per session, instead of drawing in the window for the
            # rest of the session (review 0.12.12 M1)
            if self._starts >= self.MAX_STARTS or \
                    time.monotonic() - self._failed_at < self.RETRY_AFTER:
                return False
            self.failed = False
            # self._ids keeps counting across restarts, so ids stay unique
            # (re-making the counter here could hand out a duplicate)
        self._starts += 1
        return self._start()

    def _start(self):
        try:
            ctx = multiprocessing.get_context("spawn")
            mine, theirs = ctx.Pipe()
            p = ctx.Process(target=render_proc._serve, args=(theirs,),
                            name="QuantiSheet-draw", daemon=True)
            p.start()
            theirs.close()
            self.proc, self.conn, self.ok = p, mine, True
            self._gen += 1
            self._reader = threading.Thread(target=self._read,
                                            args=(mine, self._gen),
                                            name="draw-replies", daemon=True)
            self._reader.start()
            log.info("drawing process started (pid %s)", p.pid)
        except Exception:                                 # noqa: BLE001
            log.warning("drawing process could not start; drawing in the "
                        "window instead", exc_info=True)
            import time
            self.failed = True
            self._failed_at = time.monotonic()
            self.ok = False
        return self.ok

    def stop(self):
        ok, self.ok = self.ok, False
        if not ok:
            return
        try:
            with self._send_lock:
                self.conn.send(("stop",))
        except Exception:                                 # noqa: BLE001
            pass
        try:
            self.proc.join(2)
            if self.proc.is_alive():
                self.proc.terminate()
        except Exception:                                 # noqa: BLE001
            pass

    def alive(self):
        if self.ok and (self.proc is None or not self.proc.is_alive()):
            self._died()                  # killed or crashed: stop using it
        return self.ok

    # ---- requests -----------------------------------------------------------
    def render(self, path, page, zoom, clip, thin, sig, callback):
        """Ask for the sheet (no markups) at `zoom`; `callback(reply)` runs
        on the window thread with ("img", ...) or ("err", ...) or None if
        the process went away. Returns the request id, or None when the
        caller should draw it itself."""
        if not path or not self.start() or not self.alive():
            return None
        rid = next(self._ids)
        with self._lock:
            self._wait[rid] = callback
        try:
            with self._send_lock:
                self.conn.send(("render", rid, path, page, zoom, clip,
                                bool(thin), sig))
        except Exception:                                 # noqa: BLE001
            with self._lock:
                self._wait.pop(rid, None)
            self._died()
            return None
        return rid

    def segments(self, path, page, sig, callback):
        """The drawing's lines on `page` (for snapping), read in the drawing
        process; `callback` gets ("segs", rid, sig, count, bytes)."""
        if not path or not self.start() or not self.alive():
            return None
        rid = next(self._ids)
        with self._lock:
            self._wait[rid] = callback
        try:
            with self._send_lock:
                self.conn.send(("segments", rid, path, page, sig))
        except Exception:                                 # noqa: BLE001
            with self._lock:
                self._wait.pop(rid, None)
            self._died()
            return None
        return rid

    def count(self, path, callback):
        """Page count of a PDF, opened in the drawing process (a 134 MB set
        took half a second in the window). `callback` gets
        ("count", rid, "12" | "?")."""
        return self._ask(("count", None, path), callback)

    def release(self, path, wait=0.0):
        """Have the drawing process close `path`. With `wait` (seconds),
        return only once it has (True), or when the time is up (False).
        Without a process there is nothing to release (True)."""
        if not path or not self.ok or self.conn is None or not self.alive():
            return True
        done = []
        rid = self._ask(("release", None, path), lambda m: done.append(m))
        if rid is None:
            return True
        if wait <= 0:
            return False
        import time
        from PySide6.QtCore import QCoreApplication, QEventLoop
        end = time.monotonic() + wait
        while not done and time.monotonic() < end and self.alive():
            QCoreApplication.processEvents(QEventLoop.AllEvents, 50)
            time.sleep(0.01)
        if not done:
            self.forget(rid)
        return bool(done) or not self.alive()

    def _ask(self, msg, callback):
        if not msg[-1] or not self.start() or not self.alive():
            return None                    # no file to ask about
        rid = next(self._ids)
        with self._lock:
            self._wait[rid] = callback
        try:
            with self._send_lock:
                self.conn.send((msg[0], rid) + tuple(msg[2:]))
        except Exception:                                 # noqa: BLE001
            with self._lock:
                self._wait.pop(rid, None)
            self._died()
            return None
        return rid

    def forget(self, rid):
        """The caller no longer wants this reply (tab closed, page left)."""
        self.forget_many([rid])

    def forget_many(self, rids):
        """Drop the replies and tell the process not to draw them if it
        hasn't started yet (Grok M10: paging 3 -> 11 used to draw all 8)."""
        rids = [r for r in rids if r is not None]
        if not rids:
            return
        parts = getattr(self, "_parts", None)
        if parts:
            # a sheet drawn in bands by the pool: forget every band
            mine = []
            for r in rids:
                job = parts.pop(r, None)
                if job is None:
                    mine.append(r)
                    continue
                job.cancelled = True
                for w, sub in job.subs:
                    if w is self:
                        mine.append(sub)
                    else:
                        w.forget_many([sub])
            rids = mine
            if not rids:
                return
        with self._lock:
            for rid in rids:
                self._wait.pop(rid, None)
        if self.ok and self.conn is not None:
            try:
                with self._send_lock:
                    self.conn.send(("cancel", list(rids)))
            except Exception:                             # noqa: BLE001
                pass

    # ---- replies ------------------------------------------------------------
    def _read(self, conn, gen):
        while True:
            try:
                msg = conn.recv()
            except (EOFError, OSError):
                break
            try:
                self._relay.reply.emit((gen, msg))
            except RuntimeError:                  # program shutting down
                return
        try:
            self._relay.reply.emit((gen, None))   # this process is gone
        except RuntimeError:
            pass

    def _died(self):
        import time
        if self.ok:
            log.warning("drawing process stopped; drawing in the window, "
                        "a new one starts in %.0f s", self.RETRY_AFTER)
            self._failed_at = time.monotonic()
        elif not self.failed:
            self._failed_at = time.monotonic()
        self.ok = False
        self.failed = True
        try:
            if self.proc is not None and self.proc.is_alive():
                self.proc.terminate()
        except Exception:                                 # noqa: BLE001
            pass
        # everyone still waiting gets "gone" (they draw it themselves) -
        # later, on the window thread, never in the middle of a request
        # Only the requests waiting right now: one made after a restart
        # but before the timer fires must keep its real reply (Venice N-6)
        with self._lock:
            waiting, self._wait = self._wait, {}
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self._flush(waiting))

    def _flush(self, waiting=None):
        if waiting is None:
            with self._lock:
                waiting, self._wait = self._wait, {}
        for cb in waiting.values():
            self._call(cb, None)

    def _deliver(self, item):
        gen, msg = item
        if msg is None:                           # a process went away
            if gen == self._gen and self.ok:      # the current one
                self._died()
            return                                # an old one: ignore
        with self._lock:
            cb = self._wait.pop(msg[1], None)
        if cb is not None:
            self._call(cb, msg)

    @staticmethod
    def _call(cb, msg):
        try:
            cb(msg)
        except Exception:                                 # noqa: BLE001
            log.exception("drawing reply handler failed")


_worker = None


def get():
    global _worker
    if _worker is None:
        _worker = RenderWorker()
        import atexit
        atexit.register(_worker.stop)
        atexit.register(stop_pool)
    return _worker


def page_sig(doc, pno):
    return render_proc.page_sig(doc, pno)


def release(path, wait=0.0):
    """Close `path` in the drawing processes, if any are running (never
    starts one). See RenderWorker.release."""
    if _worker is None:
        return True
    ok = True
    for w in [_worker] + _helpers:
        try:
            ok = w.release(path, wait) and ok
        except Exception:                                 # noqa: BLE001
            log.warning("drawing process didn't release %s", path,
                        exc_info=True)
            ok = False
    return ok


# ---- the pool (Dec 5) --------------------------------------------------------
# A sheet you jump to is drawn in horizontal bands by several drawing
# processes at once, and Find searches the set across them. One process
# drew a whole 1,000-sheet set's sheet alone: 330 ms a jump on Roger's PC
# against Revu's 210 ms. The helpers are the same drawing process; the
# first one (get()) still does everything else.

def _pool_size():
    v = os.environ.get("QUANTISHEET_DRAW_POOL", "")
    if v.strip().isdigit():
        return max(1, min(8, int(v)))
    cpus = os.cpu_count() or 2
    # leave a core for the window; four bands at most (each one also
    # builds the sheet's display list, so more stop paying)
    return max(1, min(4, cpus - 1))


_helpers = []


def pool(start=True):
    """The drawing processes to share work over: get() first. Helpers
    that can't start are left out; [] when there is no drawing process."""
    if not ENABLED:
        return []
    main = get()
    if not (main.start() if start else main.ok) or not main.alive():
        return []
    want = _pool_size() - 1
    while start and len(_helpers) < want:
        _helpers.append(RenderWorker())
    out = [main]
    for h in _helpers[:want]:
        try:
            if (h.start() if start else h.ok) and h.alive():
                out.append(h)
        except Exception:                                 # noqa: BLE001
            pass
    return out


def stop_pool():
    for h in _helpers:
        try:
            h.stop()
        except Exception:                                 # noqa: BLE001
            pass


def warm(path):
    """Open `path` in every drawing process now, so the first jump or
    Find doesn't wait for a 3.8 s open."""
    n = 0
    try:
        if not path or not ENABLED or not os.path.isfile(path):
            return 0
        for w in pool():
            if w._ask(("open", None, path), lambda m: None) is not None:
                n += 1
    except Exception:                                     # noqa: BLE001
        log.debug("drawing pool warm-up", exc_info=True)
    return n


class _Split:
    __slots__ = ("subs", "got", "need", "callback", "cancelled", "failed")

    def __init__(self, callback, need):
        self.subs, self.got, self.need = [], [], need
        self.callback, self.cancelled, self.failed = callback, False, False


BAND_MIN_PX = 600 * 400          # smaller sheets aren't worth splitting


def render_split(path, page, zoom, rect, thin, sig, callback):
    """Like RenderWorker.render for a whole sheet (no clip), drawn in bands
    by the pool and handed to `callback` as one ("img", ...) reply, the
    same as a single process sends. `rect` is the page's rect (fitz
    Page.rect). Returns the request id (forget it on the first
    worker), or None when the caller should draw it itself."""
    workers = pool()
    if not workers:
        return None
    main = workers[0]
    x0, y0, x1, y1 = rect
    W = (x1 - x0) * zoom
    H = (y1 - y0) * zoom
    n = len(workers)
    if n < 2 or W * H < BAND_MIN_PX:
        return main.render(path, page, zoom, None, thin, sig, callback)
    n = max(1, min(n, int(H // 64) or 1))
    import math
    top = math.floor(y0 * zoom + 1e-3)
    bot = math.ceil(y1 * zoom - 1e-3)
    rows = max(1, bot - top)
    cuts = [top + rows * k // n for k in range(n)] + [bot]
    cid = next(main._ids)
    job = _Split(callback, n)
    if not hasattr(main, "_parts"):
        main._parts = {}
    main._parts[cid] = job

    def reply(msg, k, cid=cid, job=job):
        if job.cancelled or job.failed:
            return
        ok = msg is not None and msg[0] == "img" and msg[5] and msg[6]
        if not ok:
            # one band couldn't (gone, an error, the page changed): pass
            # that reply on; the viewer then decides as it always has
            job.failed = True
            main._parts.pop(cid, None)
            for w, sub in job.subs:
                w.forget(sub)
            fix = msg if msg is None else (msg[0], cid) + tuple(msg[2:])
            main._call(job.callback, fix)
            return
        job.got.append(msg)
        if len(job.got) < job.need:
            return
        main._parts.pop(cid, None)
        main._call(job.callback, _join(cid, job.got))

    for k in range(n):
        ya, yb = cuts[k] / zoom, cuts[k + 1] / zoom
        clip = (x0, ya, x1, yb)
        w = workers[k]
        sub = w.render(path, page, zoom, clip, thin, sig,
                       lambda m, k=k: reply(m, k))
        if sub is None:                   # that one is gone: do it alone
            job.cancelled = True
            main._parts.pop(cid, None)
            for ww, ss in job.subs:
                ww.forget(ss)
            return main.render(path, page, zoom, None, thin, sig, callback)
        job.subs.append((w, sub))
    return cid


def _join(cid, parts):
    """The bands' ("img", ...) replies as one: rows copied into place by
    their origin, so a band rounded a row wider only overlaps."""
    parts = sorted(parts, key=lambda m: m[4])
    x = min(m[3] for m in parts)
    y = min(m[4] for m in parts)
    x1 = max(m[3] + m[5] for m in parts)
    y1 = max(m[4] + m[6] for m in parts)
    w, h = x1 - x, y1 - y
    stride = w * 3
    out = bytearray(stride * h)
    for m in parts:
        _, _, sig, bx, by, bw, bh, bstride, data = m
        mv = memoryview(data)
        off_x = (bx - x) * 3
        if bx == x and bw == w and bstride == stride:
            start = (by - y) * stride
            out[start:start + bh * stride] = mv[:bh * stride]
            continue
        for r in range(bh):
            d = (by - y + r) * stride + off_x
            out[d:d + bw * 3] = mv[r * bstride:r * bstride + bw * 3]
    return ("img", cid, parts[0][2], x, y, w, h, stride, bytes(out))


class Search:
    """Find over a file in the drawing processes: a few sheets per request,
    at most two requests waiting per process, so a sheet you jump to never
    queues behind a long search. `on_found(hits, labels, stale, pages)` runs on
    the window thread as each batch comes back, with the batch's pages
    last; `on_done()` at the end
    (also after cancel() - never). False from start() means no process:
    search in the window instead."""

    BATCH = 8
    IN_FLIGHT = 2

    def __init__(self, path, pages, term, case, sigs, on_found, on_done):
        self.path, self.term, self.case = path, term, case
        self.sigs = sigs or {}
        self.todo = list(pages)
        self.on_found, self.on_done = on_found, on_done
        self.flying = {}              # (worker, rid) -> pages
        self.cancelled = False
        self.workers = []

    def start(self):
        self.workers = pool()
        if not self.workers or not self.path:
            return False
        for w in self.workers:
            for _ in range(self.IN_FLIGHT):
                if not self._send(w):
                    break
        if not self.flying:
            return False
        return True

    def _send(self, w):
        if self.cancelled or not self.todo:
            return False
        chunk, self.todo = self.todo[:self.BATCH], self.todo[self.BATCH:]
        sigs = {p: self.sigs.get(p) for p in chunk}
        rid = w._ask(("search", None, self.path, chunk, self.term,
                      bool(self.case), sigs),
                     lambda m, w=w, c=chunk: self._reply(w, m, c))
        if rid is None:
            self.todo = chunk + self.todo         # someone else takes it
            return False
        self.flying[(w, rid)] = chunk
        return True

    def _reply(self, w, msg, chunk):
        if self.cancelled:
            return
        key = next((k for k in self.flying if k[0] is w and
                    msg is not None and k[1] == msg[1]), None)
        if key is None:
            key = next((k for k, v in self.flying.items() if v is chunk),
                       None)
        self.flying.pop(key, None)
        if msg is None or msg[0] != "found":
            # this process couldn't: the window searches these itself
            self.on_found([], {}, list(chunk), chunk)
        else:
            self.on_found(msg[2], msg[3], msg[4], chunk)
        if not self._send(w):
            # that process is gone or there's nothing left for it; give a
            # live one the rest
            for other in self.workers:
                if other is not w and other.ok and self.todo:
                    self._send(other)
        if not self.flying and not self.todo:
            done, self.on_done = self.on_done, None
            if done:
                done()
        elif not self.flying and self.todo:
            rest, self.todo = self.todo, []
            self.on_found([], {}, rest, rest)      # nobody left: window
            done, self.on_done = self.on_done, None
            if done:
                done()

    def cancel(self):
        self.cancelled = True
        for (w, rid) in list(self.flying):
            w.forget(rid)
        self.flying.clear()
        self.todo = []


def labels(path, pages, on_done, batch=25):
    """Sheet names ({(page xref, contents xrefs): label}) for `pages`,
    read across the drawing processes (the files are already open there:
    no extra 3.8 s open per reader). `on_done(found)` once, on the window
    thread. None when there's no drawing process."""
    workers = pool()
    if not workers or not path:
        return None
    pages = list(pages)
    found = {}
    state = {"left": 0}
    chunks = [pages[i:i + batch] for i in range(0, len(pages), batch)]
    queue = list(chunks)

    def send(w):
        while queue:
            c = queue.pop(0)
            rid = w._ask(("labels", None, path, c),
                         lambda m, w=w: got(w, m))
            if rid is not None:
                state["left"] += 1
                return True
        return False

    def got(w, m):
        state["left"] -= 1
        if m is not None and m[0] == "labels":
            found.update(m[2])
        send(w)
        if state["left"] == 0:
            on_done(found)

    for w in workers:
        send(w)
    if state["left"] == 0:
        return None
    return True
