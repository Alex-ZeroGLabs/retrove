"""Store account through an API key (optional).

Only needed for bought games: owned keys, their files and downloads.
The key stays in config.json and is only ever sent to the store's API.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.itch.io"
UA = "Mozilla/5.0 (compatible; Retrove/1.0; retro game library)"
DESKTOP_TRAITS = {"p_windows": "windows8", "p_osx": "apple", "p_linux": "tux", "p_android": "android"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(path, key, params=None):
    url = f"{API}/{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode())
        except ValueError:
            raise RuntimeError(f"API: error {e.code}") from None
    if data.get("errors"):
        raise RuntimeError("API: " + "; ".join(data["errors"]))
    return data


def profile(key):
    return _get("profile", key)["user"]


def owned_keys(key):
    """All owned game keys: {game_id: download_key_id}."""
    out, page = {}, 1
    while page < 200:
        data = _get("profile/owned-keys", key, {"page": page})
        keys = data.get("owned_keys") or []
        for k in keys:
            out[int(k["game_id"])] = int(k["id"])
        if len(keys) < int(data.get("per_page") or 50):
            break
        page += 1
        time.sleep(0.3)
    return out


def uploads(key, game_id, key_id=None):
    params = {"download_key_id": key_id} if key_id else None
    rows = _get(f"games/{game_id}/uploads", key, params).get("uploads") or []
    return [dict(id=int(u["id"]), name=u.get("filename") or u.get("display_name") or "file",
                 size=u.get("size") or 0,
                 desktop=sorted(DESKTOP_TRAITS[t] for t in (u.get("traits") or []) if t in DESKTOP_TRAITS))
            for u in rows]


def download_url(key, upload_id, key_id=None):
    """Temporary file URL (the redirect is followed by hand so the key is never forwarded)."""
    params = {"download_key_id": key_id} if key_id else {}
    url = f"{API}/uploads/{upload_id}/download" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "User-Agent": UA})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
            try:
                data = json.loads(body)
            except ValueError:
                data = {}
            if data.get("url"):
                return data["url"]
            raise RuntimeError("API: " + "; ".join(data.get("errors") or ["download refused"]))
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            return e.headers["Location"]
        raise RuntimeError(f"API: error {e.code} while downloading") from None
