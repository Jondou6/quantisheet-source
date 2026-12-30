"""The exact words other systems need, in one place (Jon, Dec 12: no
program's name anywhere in QuantiSheet's code; "use code names as a
reference if you need them").

Everywhere else the code, the windows and the guides say the code name:

    code name     shown as                    what it talks to
    gcportal      GC Portal Link              a GC's project portal
    mcloud        Model Cloud Link            a GC's model and document cloud
    bidnet        Bid Network                 a GC's bid invitation network
    estlink       Estimating Link             a desktop estimating program
    jobcost       Job Cost export             a job cost accounting program
    books         Accounting (IIF)            a small-business accounting program
    civilest      Civil Estimating export     a civil estimating program
    tmpl          Import Takeoff Templates    another takeoff program's templates
    xmlsched      XML schedule                the common XML schedule format
    xer           XER schedule                the .xer schedule format
    esignsvc      signature service           an e-signature service
    sms           text messages               a text-message service
    cardpay       card payments               a card payment processor
    payroll       payroll upload              a payroll upload folder
    cloudai       Cloud AI                    an online AI with the user's key
    localrt       local AI runtime            the AI runtime on this PC
    preset_a..d   Preset A..D                 other online AI services
    chat a/b/c    Chat A / B / C              team chat incoming webhooks
    costguide     cost guide                  a licensed cost guide's text export
    roofreport    roof report                 a roof-measurement report

Only a few of these reach the screen, and only where a user has to type
or visit them: the web page where a key or an app is made, a sandbox
address to paste, and the local AI runtime's download command. What is
here: web addresses and hosts,
the AI package and model ids, file-format markers, folder names on disk,
and the names settings, saved jobs, IT policies and environment variables
used before Dec 12, so nothing anyone set up is lost."""
import re

# ---- settings keys, job-data keys and secret names from before Dec 12 ------
LEGACY_KEYS = {
    "procore_client_id": "gcportal_client_id",
    "procore_client_secret": "gcportal_client_secret",
    "procore_company_id": "gcportal_company_id",
    "procore_company_name": "gcportal_company_name",
    "procore_env": "gcportal_env",
    "procore_file": "gcportal_file",
    "procore_id": "gcportal_id",
    "procore_link": "gcportal_link",
    "procore_no": "gcportal_no",
    "procore_project_id": "gcportal_project_id",
    "procore_project_name": "gcportal_project_name",
    "procore_sent": "gcportal_sent",
    "procore_tokens": "gcportal_tokens",
    "acc_client_id": "mcloud_client_id",
    "acc_client_secret": "mcloud_client_secret",
    "acc_file": "mcloud_file",
    "acc_hub_id": "mcloud_hub_id",
    "acc_hub_name": "mcloud_hub_name",
    "acc_id": "mcloud_id",
    "acc_link": "mcloud_link",
    "acc_no": "mcloud_no",
    "acc_project_id": "mcloud_project_id",
    "acc_project_name": "mcloud_project_name",
    "acc_sent": "mcloud_sent",
    "acc_tokens": "mcloud_tokens",
    "ai_claude_key": "ai_cloud_key",
    "ai_claude_model": "ai_cloud_model",
    "docusign_account": "esignsvc_account",
    "docusign_base": "esignsvc_base",
    "docusign_token": "esignsvc_token",
    "hh2_sent": "payroll_sent",
    "hh2_time_sent": "payroll_time_sent",
    "msp_field": "xmlsched_field",
    "msproject_holidays": "xmlsched_holidays",
    "sage_est_items": "estlink_items",
    "sage_est_links": "estlink_links",
    "sage_est_map": "estlink_map",
    "sage_est_file": "estlink_file",
    "sage_gl": "jobcost_gl",
    "sage_imports": "jobcost_imports",
    "sage_jtd": "jobcost_jtd",
    "sage_lines": "jobcost_lines",
    "sage_sent": "jobcost_sent",
    "service_hh2_invoice_columns": "service_payroll_invoice_columns",
    "service_hh2_time_columns": "service_payroll_time_columns",
    "service_sage_ar_columns": "service_acct_ar_columns",
    "service_stripe_key": "service_cardpay_key",
    "service_stripe_on": "service_cardpay_on",
    "service_twilio_from": "service_sms_from",
    "service_twilio_on": "service_sms_on",
    "service_twilio_sid": "service_sms_sid",
    "service_twilio_token": "service_sms_token",
    # Dec 16: the 1.1.63-1.1.65 accounting link's settings
    "sage300_source": "jobcost_source",
    "sage300_folder": "jobcost_folder",
    "sage300_user": "jobcost_user",
    "sage300_table": "jobcost_table",
    "procore": "gcportal_live",          # the job's GC Portal Sync project
}
# settings values that named a program
LEGACY_VALUES = {("ai_provider", "claude"): "cloudai",
                 ("service_invoice_route", "sage"): "jobcost",
                 ("service_invoice_route", "hh2"): "payroll",
                 ("service_time_route", "sage"): "jobcost",
                 ("service_time_route", "hh2"): "payroll",
                 # Dec 16: the accounting link's program, kept per job
                 ("system", "sage300"): "jobcost"}
# schedule formats and the ids made from them, saved in jobs before Dec 12
LEGACY_VALUES.update({("format", "msp"): "xmlsched", ("format", "p6"): "xer",
                      ("layout", "msp"): "xmlsched", ("layout", "p6"): "xer",
                      ("source", "planswift"): "tmpl"})
LEGACY_KEYS.update({"review_msp_xer": "review_xmlsched_xer"})
# string keys and values that start with these (schedule mappings
# {"msp:<UID>": id}, "_ext": "p6:<task_id>")
LEGACY_PREFIXES = (("msp:", "xmlsched:"), ("p6:", "xer:"))
# IT policy values (registry / policy.json) from before Dec 12
LEGACY_POLICIES = {"DisableProcore": "DisableGCPortal",
                   "DisableAutodeskBuild": "DisableModelCloud",
                   "DisableDocuSign": "DisableSignatureService"}
# environment variables from before Dec 12
LEGACY_ENV = {"QUANTISHEET_AI_HOST": "QUANTISHEET_OLLAMA_HOST",
              "QUANTISHEET_AI_TIMEOUT": "QUANTISHEET_OLLAMA_TIMEOUT",
              "QUANTISHEET_AI_MODEL": "QUANTISHEET_OLLAMA_MODEL"}


def _swap_prefix(v):
    if isinstance(v, str):
        for old, new in LEGACY_PREFIXES:
            if v.startswith(old):
                return new + v[len(old):]
    return v


def migrate(data):
    """Old key names in a settings or job-data dict, renamed in place
    (nested dicts and lists too). Returns True when anything changed."""
    changed = False
    if isinstance(data, dict):
        for old, new in LEGACY_KEYS.items():
            if old in data:
                v = data.pop(old)
                data.setdefault(new, v)
                changed = True
        for (k, old), new in LEGACY_VALUES.items():
            if data.get(k) == old:
                data[k] = new
                changed = True
        for k in [k for k in data if _swap_prefix(k) != k]:
            data.setdefault(_swap_prefix(k), data.pop(k))
            changed = True
        for k, v in data.items():
            if _swap_prefix(v) != v:
                data[k] = _swap_prefix(v)
                changed = True
            else:
                changed = migrate(v) or changed
    elif isinstance(data, list):
        for i, v in enumerate(data):
            if _swap_prefix(v) != v:
                data[i] = _swap_prefix(v)
                changed = True
            else:
                changed = migrate(v) or changed
    return changed


def legacy_key(new):
    """The pre-Dec 12 name of a key, or None."""
    for old, n in LEGACY_KEYS.items():
        if n == new:
            return old
    return None


def env(name, default=None):
    """An environment variable, read under its old name too."""
    import os
    v = os.environ.get(name)
    if v is None and name in LEGACY_ENV:
        v = os.environ.get(LEGACY_ENV[name])
    return default if v is None else v


# ---- cloudai: the online AI with the user's own key (app/ai/cloud.py) -------
CLOUD_AI_SDK = "anthropic"                  # the Python package
CLOUD_AI_CLIENT = "Anthropic"               # its client class
CLOUD_AI_BASE_ERROR = "AnthropicError"      # its base exception
CLOUD_AI_HOST = "api.anthropic.com"
CLOUD_AI_CONSOLE = "console.anthropic.com"  # where a key is made
CLOUD_AI_MODELS = (                         # (model id, what to tell the user)
    ("claude-opus-5-6", "Most capable (default)"),
    ("claude-sonnet-5-6", "Faster, half the price"),
    ("claude-haiku-5-5", "Fastest and cheapest"),
)

# ---- the desktop AI apps Review > Connect AI Apps sets up (app/ai_connect.py)
# Dec 29 (gap 7): the Cloud AI desktop app keeps its local (stdio) MCP
# servers under "mcpServers" in this JSON file, in this folder of the
# per-user app data folder (%APPDATA% on Windows, ~/Library/Application
# Support on the Mac, ~/.config on Linux). Its Microsoft Store copy keeps
# the folder inside its package's own LocalCache\Roaming instead.
CLOUD_AI_APP_DIR = "Claude"
CLOUD_AI_APP_CONFIG = "claude_desktop_config.json"
CLOUD_AI_APP_PACKAGES = "Claude_*"           # %LOCALAPPDATA%\Packages\<this>
# The Preset B desktop app shares its MCP servers with its coding agent:
# [mcp_servers.<name>] tables (command, args) in config.toml in this
# folder of the home folder, or in the folder the environment variable
# names.
PRESET_B_APP_HOME = ".codex"
PRESET_B_APP_HOME_ENV = "CODEX_HOME"
PRESET_B_APP_CONFIG = "config.toml"

# ---- preset_a..d: other online AI services (app/ai/compat.py) ---------------
# (id, what the user sees, the address before /chat/completions)
AI_PRESETS = (
    ("preset_a", "Preset A", "https://api.x.ai/v1"),
    ("preset_b", "Preset B", "https://api.openai.com/v1"),
    ("preset_c", "Preset C",
     "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("preset_d", "Preset D - many AIs with one key",
     "https://openrouter.ai/api/v1"),
)


def preset_hosts():
    """The preset AI services' host names, for the IT policy lists."""
    from urllib.parse import urlsplit
    return [urlsplit(u).hostname for _i, _l, u in AI_PRESETS]


LEGACY_VALUES.update({("ai_other_preset", "grok"): "preset_a",
                      ("ai_other_preset", "openai"): "preset_b",
                      ("ai_other_preset", "gemini"): "preset_c",
                      ("ai_other_preset", "openrouter"): "preset_d"})

# ---- localrt: the AI runtime on this PC (app/ai/review.py, models.py) ------
LOCAL_AI_DEFAULT_MODEL = "llama3.2"
LOCAL_AI_DOWNLOAD = "https://ollama.com"      # where the runtime comes from

# ---- gcportal (app/gcportal.py) ---------------------------------------------
GC_PORTAL_ENVS = {
    "production": ("https://login.procore.com", "https://api.procore.com"),
    "sandbox": ("https://login-sandbox.procore.com",
                "https://sandbox.procore.com"),
}
GC_PORTAL_WEB = {"production": "https://app.procore.com",
                 "sandbox": "https://sandbox.procore.com"}
GC_PORTAL_COMPANY_HEADER = "Procore-Company-Id"   # which company a call is for
GC_PORTAL_DEV_SITE = "developers.procore.com"   # where its app is made
# the "source" of RFIs and submittals brought in before Dec 16 (1.1.63-65)
GC_PORTAL_LEGACY_SOURCE = "Procore"
GC_PORTAL_HOSTS = ["login.procore.com", "api.procore.com",
                   "login-sandbox.procore.com", "sandbox.procore.com"]

# ---- books: the accounting service's live link (app/acct_books.py) ---------
BOOKS_AUTH = "https://appcenter.intuit.com/connect/oauth2"
BOOKS_TOKEN = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
BOOKS_API = {False: "https://quickbooks.api.intuit.com",
             True: "https://sandbox-quickbooks.api.intuit.com"}
BOOKS_SCOPE = "com.intuit.quickbooks.accounting"
BOOKS_PLAYGROUND = "https://developer.intuit.com/v2/OAuth2Playground/RedirectUrl"
BOOKS_DEV_SITE = "developer.intuit.com"          # where its app is made
BOOKS_HOSTS = ["appcenter.intuit.com", "oauth.platform.intuit.com",
               "quickbooks.api.intuit.com",
               "sandbox-quickbooks.api.intuit.com"]

# ---- jobcost: the job cost program read on this PC (app/acct_jobcost.py) -
JOBCOST_DRIVER = "Timberline Data"     # its ODBC driver's name
JOBCOST_DSN_WORDS = ("timberline", "sage 300")   # in its data sources' names
JOBCOST_FOLDER_EXAMPLE = r"C:\Timberline Office\Data"

# ---- mcloud: the model cloud (app/mcloud.py, mcloud_ui.py) ------------------
MODEL_CLOUD_API = "https://developer.api.autodesk.com"
MODEL_CLOUD_DEV_SITE = "aps.autodesk.com"         # where its app is made
MODEL_CLOUD_RFI_LINK = "https://acc.autodesk.com/build/rfis/projects/"
MODEL_CLOUD_HOSTS = ["developer.api.autodesk.com", "*.amazonaws.com"]



# ---- bidnet: the bid network's invitation links (app/bcimport.py) -----------
BID_NETWORK_LINK = "https://app.buildingconnected.com/opportunities/"
BID_NETWORK_API = "/construction/buildingconnected/v2/opportunities"
BID_NETWORK_MARK = "buildingconnected"      # in its emails' sender/text
BID_NETWORK_SENDER = "BuildingConnected"    # "<GC> via ..." in From
BID_NETWORK_LINK_RE = r"https?://app\.buildingconnected\.com/opportunities/"

# ---- tmpl: the template program's install folders (app/tmpl_import.py) -----
TEMPLATE_PROGRAM_FOLDER = "planswift"     # Program Files\<name>*\<name>*

# ---- costguide: names an older import gave the user's data -----------------
COST_GUIDE_LEGACY = "RSMeans"             # source tag and "<name> + " books

# ---- estlink: the job's embedded mapping before Dec 12 (app/estlink.py) ----
ESTLINK_LEGACY_JOB_FILE = "quantisheet_sage_est.json"

# ---- localrt: its command line (shown to the user) --------------------------
LOCAL_AI_CLI = "ollama"

# ---- mcloud: the model cloud's data-management type names (app/mcloud.py) --
MODEL_CLOUD_TYPES = {"folders": "folders:autodesk.bim360:Folder",
                     "items": "items:autodesk.bim360:File",
                     "versions": "versions:autodesk.bim360:File"}

# ---- esignsvc: the signature service (app/esign_esignsvc.py, esign_ui.py) ---
ESIGN_EXAMPLE = "https://na3.docusign.net/restapi"
ESIGN_SANDBOX = "https://demo.docusign.net/restapi"
ESIGN_HOSTS = ["*.docusign.net"]

# ---- sms: the text-message service (app/service/messages.py) ----------------
SMS_API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

# ---- cardpay: the card processor (app/service/payments.py) ------------------
CARDPAY_API = "https://api.stripe.com/v1/"

# ---- xer/xmlsched: schedule file formats (app/pm/schedacc/export_xml.py) ----
XER_XML_NS = "http://xmlns.oracle.com/Primavera/P6/V25.12/API/BusinessObjects"

# ---- team chat incoming webhooks (app/chatpost.py, web_app/web-chat.js) ----
# chat_a: host and path start; chat_c: host, path start and end;
# chat_b: host endings and path parts
CHAT_A_HOST, CHAT_A_PATH = "hooks.slack.com", "/services/"
CHAT_A_WORKFLOW = "hooks.slack.com/workflows/"
CHAT_C_HOST, CHAT_C_PATH = "chat.googleapis.com", "/v1/spaces/"
CHAT_B_HOST_ENDS = (".logic.azure.com", ".powerplatform.com",
                    ".webhook.office.com")
CHAT_HOSTS = [CHAT_A_HOST, CHAT_C_HOST, "*.logic.azure.com",
              "*.powerplatform.com", "*.webhook.office.com"]
LEGACY_KEYS.update({"slack": "chat_a", "teams": "chat_b", "gchat": "chat_c"})
LEGACY_VALUES.update({("kind", "slack"): "chat_a", ("kind", "teams"): "chat_b",
                      ("kind", "gchat"): "chat_c"})
