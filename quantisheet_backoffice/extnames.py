"""The back office's half of app/extnames.py (it never imports QuantiSheet's
app package): the names a company file or settings saved before Dec 12
used for other programs (Jon, Dec 12: no program's name in the code; code
names instead). Nothing here is shown on screen.

    code name        what it was
    jobcost          the job cost accounting program (CRE edition)
    ERP B / ERP C    two construction ERPs
    Accounting       the small-business accounting program (IIF files)
    localrt          the local AI runtime
    chatcompat       a chat-completions server on this PC
"""

# store.py renames these in place when it opens an older company file
_ERP = {"Sage 300 CRE": "Job Cost (CRE)", "Vista": "ERP B",
        "Spectrum": "ERP C", "QuickBooks": "Accounting"}
LEGACY_DB_TABLES = {"sage_imports": "jobcost_imports",
                    "sage_lines": "jobcost_lines"}
LEGACY_DB_COLUMNS = {("accounts", "sage_gl"): "jobcost_gl"}
LEGACY_DB_VALUES = dict(
    [(("column_maps", "target", "sage"), "jobcost")] +
    [((t, "system", old), new) for t in ("connectors", "erp_runs",
                                          "erp_links", "erp_records")
     for old, new in _ERP.items()])

# payment methods a 1099-K covers, as people type them (ten99.py)
PAYMENT_NETWORKS = ("paypal",)

# Settings > AI runtime type (localai.py)
LEGACY_AI_API = {"ollama": "localrt", "openai": "chatcompat"}
