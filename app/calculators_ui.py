"""Moved to the shared quanticalc package (quanticalc.ui.calculators_ui, Dec 19) so
QuantiSheet and QuantiCalc show the same calculators. This name stays and
is the same module object; calc_host plugs in QuantiSheet's theme,
takeoff, roof reports and estimate."""
import sys

from . import calc_host  # noqa: F401  (installs QuantiSheet as the host)
from quanticalc.ui import calculators_ui as _m

sys.modules[__name__] = _m
