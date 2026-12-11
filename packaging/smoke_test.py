"""Start a packaged Retrove and check that it really works: the page is served
and one platform's list downloads over HTTPS (which proves the bundled
certificates are used). Standard library only.

    python packaging/smoke_test.py dist/Retrove.exe
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

PORT = 8790
URL = f"http://127.0.0.1:{PORT}"


def get(path, timeout=10):
    with urllib.request.urlopen(URL + path, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def wait_for(check, seconds, what):
    end = time.time() + seconds
    last = None
    while time.time() < end:
        try:
            if check():
                return
        except Exception as e:  # noqa: BLE001 — still starting
            last = e
        time.sleep(1)
    raise SystemExit(f"FAILED: {what} ({last})")


def main():
    exe = os.path.abspath(sys.argv[1])
    data = tempfile.mkdtemp(prefix="retrove-smoke-")
    env = dict(os.environ, RETROVE_DATA=data, RETROVE_NO_TERMINAL="1")
    env.pop("SSL_CERT_FILE", None)
    proc = subprocess.Popen([exe, "--no-browser", "--port", str(PORT)], env=env)
    try:
        wait_for(lambda: "<title>Retrove</title>" in get("/"), 60, "home page not served")
        print("ok: home page")
        if len(get("/app.js")) < 1000:
            raise SystemExit("FAILED: app.js missing from the package")
        plats = json.loads(get("/api/platforms"))
        print(f"ok: {len(plats)} platforms")
        key = "vic20" if any(p["key"] == "vic20" for p in plats) else plats[0]["key"]

        def listed():
            d = json.loads(get(f"/api/games?platform={key}", timeout=60))
            return d.get("total", 0) > 0
        wait_for(listed, 180, f"no {key} games downloaded (HTTPS or store problem)")
        print(f"ok: {key} games downloaded over HTTPS")
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    print("Smoke test passed.")


if __name__ == "__main__":
    main()
