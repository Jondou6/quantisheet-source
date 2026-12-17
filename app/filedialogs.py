"""Open and Save boxes start in the folder you used last (not the
program's install folder, where an empty start folder put them) and
remember where you went. Installed once at start-up for every
QFileDialog.get... call in the program (it patches QFileDialog itself, so
any library's box opened from here gets the same start folder)."""
import functools
import os

from PySide6.QtWidgets import QFileDialog

from . import settings

_DONE = False
# files picked in a Save box this session, newest first (reports, Excel,
# CSV...): File > Save to Dropbox As... offers them (dropbox_ui)
SAVED = []


def _start_dir(d):
    d = d or ""
    if not d:
        return settings.last_dir()
    if not os.path.isabs(d):            # a file name or a relative path:
        return os.path.join(settings.last_dir(), d)   # not the install folder
    return d


def _remember(result):
    first = result[0] if isinstance(result, tuple) else result
    if isinstance(first, list):
        first = first[0] if first else ""
    if isinstance(first, str) and first:
        d = first if os.path.isdir(first) else os.path.dirname(first)
        if d and os.path.isdir(d) and not settings._is_temp(d):
            settings.set("last_dir", d)
    return result


_ARGS = ("parent", "caption", "dir")       # the first three, in order


def _remember_saved(result):
    first = result[0] if isinstance(result, tuple) else result
    if isinstance(first, str) and first:
        p = os.path.abspath(first)
        SAVED[:] = [p] + [x for x in SAVED if os.path.normcase(x) !=
                          os.path.normcase(p)][:29]
    return result


def _bookmark(result, saving=False):
    """Mac App Store copy: take the access macOS gave with what was
    picked back from Qt, which keeps it for QFile only (Apple's review,
    Dec 13: MuPDF and Python couldn't read the file), and keep it after a
    restart (app/macstore.py). Elsewhere nothing happens."""
    try:
        from . import macstore
        if not macstore.is_store_build():
            return
        first = result[0] if isinstance(result, tuple) else result
        paths = [p for p in (first if isinstance(first, list) else [first])
                 if isinstance(p, str) and p]
        for p in paths:
            try:
                macstore.borrow_qt_access(p, create=saving)
            except Exception:                             # noqa: BLE001
                pass
        macstore.remember(paths)
    except Exception:                                     # noqa: BLE001
        pass


def recent_saves():
    """Files saved through a Save box this session that still exist."""
    return [p for p in SAVED if os.path.isfile(p)]


def _wrap(fn, dir_pos, saving=False):
    """Calls with any mix of positional and keyword parent / caption / dir
    (review F14: caption= with no dir used to pass caption twice)."""
    @functools.wraps(fn)
    def call(*args, **kw):
        args = list(args)
        head = args[:3]
        while len(head) < 3:                 # fill from keywords, in order
            name = _ARGS[len(head)]
            if name in kw:
                head.append(kw.pop(name))
            elif name == "parent":
                head.append(None)
            else:
                head.append("")
        head[dir_pos] = _start_dir(head[dir_pos])
        out = _remember(fn(*head, *args[3:], **kw))
        _bookmark(out, saving)
        return _remember_saved(out) if saving else out
    call._quantisheet = True
    return call


PORTAL = "org.freedesktop.portal.Desktop"


def portal_wanted(env=None):
    """Linux: will Qt send Open and Save boxes to the desktop's portal?
    It does inside a snap or Flatpak, and when the launcher asks for it
    (packaging/linux/snap-launcher.sh)."""
    env = os.environ if env is None else env
    return bool(env.get("QT_QPA_PLATFORMTHEME", "").startswith(
        "xdgdesktopportal") or env.get("SNAP")
        or os.path.exists("/.flatpak-info"))


def portal_there():
    """Is the portal on this desktop's bus (running, or startable)?"""
    try:
        from PySide6.QtDBus import QDBusConnection
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            return False
        face = bus.interface()
        if face.isServiceRegistered(PORTAL).value():
            return True
        return PORTAL in face.activatableServiceNames().value()
    except Exception:                                     # noqa: BLE001
        return False


def use_own_boxes_without_portal(platform=None, wanted=None, there=None,
                                 set_attribute=None):
    """Linux (Chief's snap test, Dec 9): the snap sends Open and Save to
    the desktop's portal, and on a desktop without one they failed
    (QDBusError: org.freedesktop.portal.Desktop was not provided). There,
    QuantiSheet uses Qt's own boxes instead. Returns True when it
    switched."""
    import sys
    if not (platform or sys.platform).startswith("linux"):
        return False
    if not (portal_wanted if wanted is None else wanted)():
        return False
    if (portal_there if there is None else there)():
        return False
    if set_attribute is None:
        from PySide6.QtCore import QCoreApplication, Qt
        set_attribute = lambda: QCoreApplication.setAttribute(   # noqa: E731
            Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    set_attribute()
    import logging
    logging.getLogger("quantisheet").warning(
        "no desktop portal on this system: using QuantiSheet's own Open "
        "and Save boxes")
    return True


def install():
    global _DONE
    if _DONE:
        return
    use_own_boxes_without_portal()
    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName",
                 "getExistingDirectory"):
        fn = getattr(QFileDialog, name)
        if getattr(fn, "_quantisheet", False):
            continue
        setattr(QFileDialog, name, staticmethod(
            _wrap(fn, 2, saving=name == "getSaveFileName")))
    _DONE = True
