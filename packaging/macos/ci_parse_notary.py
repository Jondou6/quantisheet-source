"""Print NOTARY_STATUS= and NOTARY_ID= shell assignments from notarytool JSON."""
import json
import shlex
import sys


def parse(text):
    start, end = text.rfind("{"), text.rfind("}")
    data = json.loads(text[start:end + 1]) if start >= 0 and end > start else {}
    return str(data.get("status") or ""), str(data.get("id") or "")


if __name__ == "__main__":
    text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    status, sub_id = parse(text)
    print("NOTARY_STATUS=" + shlex.quote(status))
    print("NOTARY_ID=" + shlex.quote(sub_id))
