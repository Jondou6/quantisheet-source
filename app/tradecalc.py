"""Moved to the shared quanticalc package (quanticalc.engine.tradecalc, Dec 19)
so QuantiSheet and QuantiCalc run one engine: a fix there reaches both.
This name stays so `from . import tradecalc` and `from .tradecalc import ...` keep
working everywhere in QuantiSheet - it is the same module object."""
import sys

from quanticalc.engine import tradecalc as _m

sys.modules[__name__] = _m
