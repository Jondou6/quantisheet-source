"""Moved to the shared quanticalc package (quanticalc.engine.mepcalc, Dec 19)
so QuantiSheet and QuantiCalc run one engine: a fix there reaches both.
This name stays so `from . import mepcalc` and `from .mepcalc import ...` keep
working everywhere in QuantiSheet - it is the same module object."""
import sys

from quanticalc.engine import mepcalc as _m

sys.modules[__name__] = _m
