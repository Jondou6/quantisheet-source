"""Lily, the British voice that comes with QuantiSheet (Read Aloud, Dec 11:
Jon heard the samples and picked her; the computer's own voices sounded
too robotic). She is made on the computer itself, so nothing that is read
is sent anywhere. No Qt here; readaloud_ui.py plays what this makes.

The voice is Kokoro 82M 1.0 (Apache-2.0), voice "bf_lily", run by
onnxruntime (MIT) through kokoro-onnx (MIT); the words are turned into
sounds by espeak-ng (GPL-3, espeakng-loader + phonemizer-fork), which the
AGPL allows inside QuantiSheet (docs/LICENSE_DECISIONS.json).

    available()            -> True when Lily's files and parts are here
    why_not()              -> "" or why she can't be used, in plain words
    speak(text, speed)     -> (int16 mono samples as bytes, 24000)

Files (app/data/voice/): lily.npy is in the repository (her 510 x 256
style numbers); kokoro-v1.0.int8.onnx (92 MB) is fetched at build time by
tools/fetch_voice.py and is kept out of git.
"""
import logging
import os
import sys
import threading

log = logging.getLogger(__name__)

NAME = "Lily (British, comes with QuantiSheet)"
RATE = 24000
MODEL = "kokoro-v1.0.int8.onnx"
STYLE = "lily.npy"

_lock = threading.Lock()
_kokoro = None
_style = None
_failed = ""


def folder():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "app", "data", "voice")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "data", "voice")


def _files():
    d = folder()
    return os.path.join(d, MODEL), os.path.join(d, STYLE)


def why_not():
    """"" when Lily can be used; otherwise the reason, for the log and the
    Voice and Speed window."""
    if _failed:
        return _failed
    model, style = _files()
    if not os.path.isfile(model) or not os.path.isfile(style):
        return "Lily's voice file isn't in this copy of QuantiSheet."
    import importlib.util
    for mod in ("onnxruntime", "kokoro_onnx", "numpy"):
        try:
            if importlib.util.find_spec(mod) is None:
                return "The part that makes Lily's voice isn't in this copy."
        except Exception:                     # noqa: BLE001 - a broken part
            return "The part that makes Lily's voice isn't in this copy."
    return ""


def available():
    return not why_not()


def speed_for(rate):
    """Read Aloud's speed setting (-1 slowest .. 0 normal .. 1 fastest) as
    Lily's own speed (0.6 .. 1.0 .. 1.6)."""
    try:
        r = max(-1.0, min(1.0, float(rate or 0.0)))
    except (TypeError, ValueError):
        r = 0.0
    return round((1.0 + (0.6 * r if r > 0 else 0.4 * r)) * 100) / 100


def _load():
    """The voice, loaded once (about half a second)."""
    global _kokoro, _style, _failed
    with _lock:
        if _kokoro is not None:
            return _kokoro, _style
        if _failed:
            raise RuntimeError(_failed)
        try:
            import numpy as np
            from kokoro_onnx import Kokoro
            model, style = _files()
            # kokoro-onnx opens a voices file; Lily's own file is the only
            # voice, and her numbers are handed to create() directly
            k = Kokoro(model, style)
            st = np.load(style).astype("float32").reshape(-1, 1, 256)
            _kokoro, _style = k, st
            return _kokoro, _style
        except Exception as e:                # noqa: BLE001
            log.exception("Lily's voice didn't start")
            _failed = ("Lily's voice couldn't start on this computer "
                       f"({type(e).__name__}).")
            raise RuntimeError(_failed) from e


def speak(text, speed=1.0):
    """The words as sound: (bytes of 16-bit mono samples, 24000). Raises
    RuntimeError when Lily can't be used; b"" when there is nothing in the
    words to say."""
    import numpy as np
    k, style = _load()
    text = " ".join(str(text or "").split())
    if not text:
        return b"", RATE
    speed = max(0.5, min(2.0, float(speed or 1.0)))
    try:
        samples, rate = k.create(text, voice=style, speed=speed,
                                 lang="en-gb")
    except ValueError:                        # nothing sayable ("---")
        return b"", RATE
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    return pcm.tobytes(), int(rate)
