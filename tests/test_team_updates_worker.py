"""The private team-updates Worker (cloudflare/team-updates-worker.js, Dec
2: "Make it private. Final decision."), run in Node with a made-up key pair
and an in-memory bucket. Skips where Node isn't installed."""
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_worker_serves_team_builds_only():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed here")
    r = subprocess.run([node, os.path.join(ROOT, "cloudflare",
                                           "test_team_updates.mjs")],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "all ok" in r.stdout, r.stdout + r.stderr
