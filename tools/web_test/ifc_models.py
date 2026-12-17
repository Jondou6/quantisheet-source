"""The made-up IFC models the web test opens (tools/web_test/ifc_run.js):

    python3 tools/web_test/ifc_models.py OUT_DIR
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))))
sys.path[:0] = [os.path.join(ROOT, "tests"), ROOT]

import test_ifc_clash_dec12 as tc  # noqa: E402
import test_ifc_shapes_dec12 as ts  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else "models"
os.makedirs(out, exist_ok=True)
for name, text in (("shapes.ifc", ts.MODEL), ("struct.ifc", tc.STRUCT),
                   ("mep.ifc", tc.MEP)):
    with open(os.path.join(out, name), "w", encoding="utf-8") as f:
        f.write(text)
print(out)
