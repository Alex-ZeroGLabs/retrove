"""Retrove local web server: the API and the pages, on this computer only."""
import json
import mimetypes
import os
import re
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import account as A
import catalog as C
import config
import native as N
import paths
import platforms as P

WEBMSX_URL = "https://webmsx.org/"
CFG = config.load()
C.set_api_key(CFG.get("api_key", ""))
_account = {"user": None, "error": None, "checked": 0}
_webmsx_lock = threading.Lock()

# Windows may map these to odd types in its registry
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


def webmsx_path():
    """Local copy of WebMSX (a single page), downloaded the first time an MSX game runs."""
    path = os.path.join(paths.EMU, "webmsx.html")
    with _webmsx_lock:
        if not os.path.exists(path):
            page = C.fetch(WEBMSX_URL)
            with open(path + ".part", "w", encoding="utf-8") as f:
                f.write(page)
            os.replace(path + ".part", path)
    return path


def game_file(gid, name):
    """Real path of a downloaded game file (also accepts the Amiga model tag)."""
    base = os.path.realpath(os.path.join(paths.GAMES, str(gid)))
    full = os.path.realpath(os.path.join(base, name))
    if not full.startswith(base + os.sep):
        return None
    if not os.path.isfile(full) and P.AMIGA_TAG in name:
        full = os.path.realpath(os.path.join(base, name.replace(P.AMIGA_TAG, "")))
    return full if full.startswith(base + os.sep) and os.path.isfile(full) else None


class Handler(BaseHTTPRequestHandler):
    server_version = "Retrove/1.0"

    def log_message(self, fmt, *args):
        if "/api/" in self.path:
            sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    # ------------------------------------------------------------ responses
    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, cache="public, max-age=86400", ctype=None):
        if not path or not os.path.isfile(path):
            return self.send_error(404)
        size = os.path.getsize(path)
        ctype = ctype or mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        if self.command != "HEAD":
            with open(path, "rb") as f:
                while chunk := f.read(65536):
                    self.wfile.write(chunk)

    def send_bytes(self, blob, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(blob)

    def read_body(self, limit=2 * 1024 * 1024):
        size = int(self.headers.get("Content-Length") or 0)
        if size > limit:
            raise ValueError("upload too large")
        return self.rfile.read(size) if size else b""

    # ------------------------------------------------------------ routing
    def do_HEAD(self):
        self.route("GET")

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        url = urllib.parse.urlparse(self.path)
        q = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
        path = urllib.parse.unquote(url.path)
        try:
            for pattern, meth, fn in ROUTES:
                m = re.fullmatch(pattern, path)
                if m and meth == method:
                    return fn(self, q, *m.groups())
            self.send_error(404)
        except KeyError as e:
            self.send_json({"error": str(e).strip("'")}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001 — shown in the interface
            traceback.print_exc()
            self.send_json({"error": str(e) or e.__class__.__name__}, 500)

    # ------------------------------------------------------------ pages
    def page_static(self, q, name="index.html"):
        name = name or "index.html"
        full = os.path.realpath(os.path.join(paths.STATIC, name))
        if not full.startswith(os.path.realpath(paths.STATIC) + os.sep):
            return self.send_error(403)
        self.send_file(full, cache="no-cache")

    def page_cover(self, q, gid):
        self.send_file(C.cover_path(int(gid)), cache="public, max-age=2592000")

    def page_rom(self, q, gid, name):
        self.send_file(game_file(gid, name), ctype="application/octet-stream")

    def page_bios(self, q):
        self.send_bytes(N.bios_zip(CFG), "application/zip")

    def page_webmsx(self, q):
        self.send_file(webmsx_path(), cache="public, max-age=604800",
                       ctype="text/html; charset=utf-8")

    # ------------------------------------------------------------ API: browsing
    def api_platforms(self, q):
        out = []
        for p in P.PLATFORMS:
            d = P.public(p)
            d["native"] = N.available(CFG, p["key"])
            d["count"] = C.count_members(p["key"])
            out.append(d)
        self.send_json(out)

    def api_games(self, q):
        plat = q.get("platform", "")
        if plat not in P.BY_KEY:
            raise KeyError("unknown platform")
        C.ensure_sync(plat, force=q.get("refresh") == "1")
        sort = "az" if q.get("sort") == "az" else "new"
        free_only = q.get("filter", "free") != "all"
        offset = max(0, int(q.get("offset", 0)))
        limit = max(1, min(120, int(q.get("limit", 48))))
        out = C.query(plat, sort, free_only, offset, limit, q.get("q", "").strip())
        out.update(C.sync_status(plat))
        self.send_json(out)

    def api_search(self, q):
        text = q.get("q", "").strip()
        if len(text) < 2:
            return self.send_json({"games": []})
        self.send_json({"games": C.search_local(text)})

    def api_home(self, q):
        latest = C.latest()
        # the banner shows the first games: look into them first, so a PC game in
        # retro style drops out of the home by the next visit
        C.request_checks([(g["id"], g["platform"]) for g in latest if not g.get("check_status")])
        self.send_json({"recent": C.recent(), "favorites": C.favorites(), "latest": latest})

    def api_game(self, q, gid):
        g = C.get_game(int(gid))
        if not g:
            raise KeyError("unknown game")
        if q.get("quick") == "1":
            # answer at once from what is stored; the page asks again for the store's details
            g["details"] = C.cached_details(int(gid))
            g["details_pending"] = g["details"] is None
        else:
            try:
                g["details"] = C.details(int(gid), refresh=q.get("refresh") == "1")
            except Exception as e:  # noqa: BLE001
                g["details"] = None
                g["details_error"] = str(e)
        with C.db() as con:
            g["prepared"] = {r["platform"]: json.loads(r["data"]) for r in con.execute(
                "SELECT platform, data FROM prepared WHERE game_id=?", (int(gid),))}
            g["checks"] = {r["platform"]: r["status"] for r in con.execute(
                "SELECT platform, status FROM playcheck WHERE game_id=?", (int(gid),))}
        g["has_kickstart"] = bool(N.find_kickstarts(CFG))
        g.pop("key_id", None)
        self.send_json(g)

    # ------------------------------------------------------------ API: playing
    def api_prepare(self, q, gid):
        plat = q.get("platform", "")
        if plat not in P.BY_KEY:
            raise KeyError("unknown platform")
        try:
            self.send_json(C.prepare(int(gid), plat, refresh=q.get("refresh") == "1"))
        except RuntimeError as e:
            self.send_json({"error": str(e)}, 422)

    def api_check(self, q):
        body = json.loads(self.read_body() or b"{}")
        pairs = [(int(g), str(p)) for g, p in body.get("games", [])[:200]]
        self.send_json({"checks": C.request_checks(pairs)})

    def api_progress(self, q, gid):
        self.send_json(C.PROGRESS.get(int(gid)) or {})

    def api_play(self, q, gid):
        """Everything the player page needs to start one file."""
        plat, name = q.get("platform", ""), q.get("file", "")
        if plat not in P.BY_KEY or not game_file(gid, name):
            raise KeyError("file not found: press Play first")
        g = C.get_game(int(gid)) or {}
        opts = P.launch_options(plat, g, name)
        if opts.get("unsupported"):
            return self.send_json({"error": "unsupported", "reason": opts["unsupported"]}, 409)
        if P.BY_KEY[plat].get("needs_kickstart") and not N.find_kickstarts(CFG):
            return self.send_json({"error": "kickstart_missing"}, 409)
        opts["url"] = f"/files/{gid}/{urllib.parse.quote(opts.pop('serve_as'))}"
        C.mark_played(int(gid), plat, name)
        self.send_json(opts)

    def api_launch(self, q, gid):
        plat, name = q.get("platform", ""), q.get("file", "")
        full = game_file(gid, name)
        if not full:
            raise KeyError("file not found: press Play first")
        try:
            label = N.launch(CFG, plat, full)
        except RuntimeError as e:
            return self.send_json({"error": str(e)}, 422)
        C.mark_played(int(gid), plat, name)
        self.send_json({"ok": True, "emulator": label})

    def api_favorite(self, q, gid):
        self.send_json({"favorite": C.toggle_favorite(int(gid), q.get("platform", ""))})

    # ------------------------------------------------------------ API: settings
    def account_info(self, recheck=False):
        key = C.api_key()
        if key and (recheck or time.time() - _account["checked"] > 6 * 3600):
            _account["checked"] = time.time()
            try:
                _account["user"] = A.profile(key).get("username")
                _account["error"] = None
                C.save_owned(A.owned_keys(key))
            except Exception as e:  # noqa: BLE001
                _account["user"], _account["error"] = None, str(e)
        return {"has_key": bool(key), "user": _account["user"] if key else None,
                "error": _account["error"] if key else None,
                "owned": C.count_owned() if key else 0}

    def settings_info(self, recheck=False):
        return {"account": self.account_info(recheck), "extras": N.status(CFG),
                "data_dir": paths.DATA}

    def api_settings(self, q):
        self.send_json(self.settings_info())

    def api_settings_save(self, q):
        body = json.loads(self.read_body() or b"{}")
        recheck = False
        if "api_key" in body:
            key = str(body["api_key"]).strip()
            CFG["api_key"] = key
            C.set_api_key(key)
            recheck = True
            if not key:
                C.save_owned({})
                _account.update(user=None, error=None, checked=0)
        for k in ("vice_dir", "fsuae", "kickstart_dir"):
            if k in body:
                CFG[k] = str(body[k]).strip()
        N._kick_cache.clear()
        config.save(CFG)
        self.send_json(self.settings_info(recheck))

    def api_kickstart(self, q):
        try:
            label = N.add_kickstart(self.read_body())
        except ValueError as e:
            return self.send_json({"error": str(e)}, 422)
        self.send_json({"ok": True, "added": label, "extras": N.status(CFG)})


ROUTES = [
    (r"/api/platforms", "GET", Handler.api_platforms),
    (r"/api/games", "GET", Handler.api_games),
    (r"/api/search", "GET", Handler.api_search),
    (r"/api/home", "GET", Handler.api_home),
    (r"/api/game/(\d+)", "GET", Handler.api_game),
    (r"/api/prepare/(\d+)", "POST", Handler.api_prepare),
    (r"/api/progress/(\d+)", "GET", Handler.api_progress),
    (r"/api/check", "POST", Handler.api_check),
    (r"/api/play/(\d+)", "POST", Handler.api_play),
    (r"/api/launch/(\d+)", "POST", Handler.api_launch),
    (r"/api/favorite/(\d+)", "POST", Handler.api_favorite),
    (r"/api/settings", "GET", Handler.api_settings),
    (r"/api/settings", "POST", Handler.api_settings_save),
    (r"/api/kickstart", "POST", Handler.api_kickstart),
    (r"/cover/(\d+)", "GET", Handler.page_cover),
    (r"/files/(\d+)/([^/]+)", "GET", Handler.page_rom),
    (r"/bios/amiga\.zip", "GET", Handler.page_bios),
    (r"/emu/webmsx\.html", "GET", Handler.page_webmsx),
    (r"/(?:static/)?((?:icons/(?:trim/)?|logos/)?[\w.\-]*)", "GET", Handler.page_static),
]


def make_server(port=None):
    """Bind to the configured port, or the next free one."""
    host = CFG.get("bind", "127.0.0.1")
    first = int(port or CFG.get("port", 8777))
    for p in range(first, first + 40):
        try:
            srv = ThreadingHTTPServer((host, p), Handler)
            srv.daemon_threads = True
            return srv, f"http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{p}"
        except OSError:
            continue
    raise RuntimeError("no free port found")
