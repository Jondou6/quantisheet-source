"""Moved to the shared quanticalc package (quanticalc.engine.calcunits,
Dec 19). This name stays and is the same module object; QuantiSheet's
settings.py remembers the Imperial / Metric choice, as before."""
import sys

from quanticalc.engine import calcunits as _m


def _get(key):
    from . import settings
    return settings.get(key)


def _set(key, value):
    from . import settings
    settings.set(key, value)


_m.use_store(_get, _set)
sys.modules[__name__] = _m
