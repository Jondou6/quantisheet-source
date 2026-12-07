# Adds the account holder's existing TestFlight tester record to the existing
# internal group "QuantiSheet Internal" (build 6 is already in that group).
# Reversible: DELETE the same relationship. Prints no emails or secrets.
import base64, os, sys, time
import jwt, requests

GROUP = "f67e6e33-002c-4241-9b0f-c8bcec926c92"
TESTER = "c16eda25-19f1-408d-9ce5-0e024a32b297"
USER = "b368320e-6571-4bb3-9b50-51b8a141c774"
BUILD = "1b817afc-d218-48b7-a09d-3fe5ebae28e4"
B = "https://api.appstoreconnect.apple.com"

key = base64.b64decode(os.environ["NOTARY_KEY_P8_BASE64"]).decode()
tok = jwt.encode({"iss": os.environ["NOTARY_ISSUER_ID"], "iat": int(time.time()),
                  "exp": int(time.time()) + 900, "aud": "appstoreconnect-v1"},
                 key, algorithm="ES256", headers={"kid": os.environ["NOTARY_KEY_ID"], "typ": "JWT"})
H = {"Authorization": "Bearer " + tok, "Content-Type": "application/json"}

def req(m, path, **kw):
    r = requests.request(m, B + path, headers=H, timeout=60, **kw)
    try:
        j = r.json()
    except Exception:
        j = {}
    errs = [(e.get("code"), (e.get("detail") or "")[:300]) for e in j.get("errors", [])]
    return r.status_code, j, errs

# 1. Safety check: tester email equals the account holder's ASC username
_, u, _ = req("GET", f"/v1/users/{USER}")
_, t, _ = req("GET", f"/v1/betaTesters/{TESTER}")
ue = (u.get("data", {}).get("attributes", {}).get("username") or "").strip().lower()
te = (t.get("data", {}).get("attributes", {}).get("email") or "").strip().lower()
print("tester email equals account holder username:", bool(ue) and ue == te)
if not (ue and ue == te):
    sys.exit("STOP: tester is not the ASC account holder")

# 2. Add tester to the internal group
code, j, errs = req("POST", f"/v1/betaGroups/{GROUP}/relationships/betaTesters",
                    json={"data": [{"type": "betaTesters", "id": TESTER}]})
print("add to internal group -> HTTP", code, errs)

# 3. Verify
code, j, errs = req("GET", f"/v1/betaGroups/{GROUP}/betaTesters", params={"limit": 50})
print("internal group testers now:", [(x["id"] == TESTER, x["attributes"].get("state")) for x in j.get("data", [])], errs)
code, j, errs = req("GET", f"/v1/betaGroups/{GROUP}/builds", params={"limit": 50})
print("internal group builds:", sorted(x["attributes"].get("version") for x in j.get("data", [])), errs)
code, j, errs = req("GET", f"/v1/betaTesters/{TESTER}/betaGroups")
print("tester groups now:", [x["attributes"].get("name") for x in j.get("data", [])], errs)
