"""Pick an xcodebuild scheme from `xcodebuild -list` on stdin.

Prefers a scheme whose name contains 'Extension', else the first scheme.
"""
import sys


def pick(text):
    schemes, go = [], False
    for line in text.splitlines():
        s = line.strip()
        if s == "Schemes:":
            go = True
            continue
        if go:
            if not s or (s.endswith(":") and not line[:1].isspace()):
                break
            schemes.append(s)
    pref = [s for s in schemes if "xtension" in s]
    return (pref or schemes or [""])[0]


if __name__ == "__main__":
    print(pick(sys.stdin.read()))
