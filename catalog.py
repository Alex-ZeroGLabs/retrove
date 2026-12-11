"""Game catalogue from the online store: tag listings, game pages, files.

Everything is cached in the data folder: SQLite index, covers, game files.
Requests to the store are spaced out so the site is never hammered.
"""
import collections
import html
import http.cookiejar
import io
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import struct
import zipfile
from html.parser import HTMLParser

import paths
import platforms as P

DATA = paths.DATA
GAMES_DIR = paths.GAMES
COVERS_DIR = paths.COVERS
DB_PATH = paths.DB
SITE = "https://itch.io"
UA = "Mozilla/5.0 (compatible; Retrove/1.0; retro game library)"

LIST_TTL = 12 * 3600          # platform index: refreshed every 12 hours
DETAIL_TTL = 7 * 24 * 3600    # game pages: every week
MAX_DOWNLOAD = 1024 * 1024 * 1024    # big zips often carry manuals, art and music too
MAX_UNPACK = 1024 * 1024 * 1024
DESKTOP_ICONS = {"windows8", "apple", "tux", "android"}

_lock = threading.Lock()
_net_lock = threading.Lock()
_last_request = [0.0]
_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


# ----------------------------------------------------------------- database

def db():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS games(
            id INTEGER PRIMARY KEY, title TEXT, url TEXT, author TEXT, author_url TEXT,
            cover TEXT, cover_color TEXT, short TEXT, genre TEXT, price TEXT,
            free INTEGER, web INTEGER, desktop TEXT, updated REAL);
        CREATE TABLE IF NOT EXISTS members(
            platform TEXT, game_id INTEGER, seen REAL, PRIMARY KEY(platform, game_id));
        CREATE INDEX IF NOT EXISTS members_game ON members(game_id);
        CREATE INDEX IF NOT EXISTS games_title ON games(title COLLATE NOCASE);
        CREATE TABLE IF NOT EXISTS sync_state(
            platform TEXT PRIMARY KEY, updated REAL, complete INTEGER);
        CREATE TABLE IF NOT EXISTS details(game_id INTEGER PRIMARY KEY, data TEXT, fetched REAL);
        CREATE TABLE IF NOT EXISTS prepared(
            game_id INTEGER, platform TEXT, data TEXT, fetched REAL,
            PRIMARY KEY(game_id, platform));
        CREATE TABLE IF NOT EXISTS played(
            game_id INTEGER, platform TEXT, file TEXT, at REAL, PRIMARY KEY(game_id, platform));
        CREATE TABLE IF NOT EXISTS owned(game_id INTEGER PRIMARY KEY, key_id INTEGER);
        CREATE TABLE IF NOT EXISTS favorites(game_id INTEGER PRIMARY KEY, platform TEXT, at REAL);
        CREATE TABLE IF NOT EXISTS playcheck(game_id INTEGER, platform TEXT, status TEXT, reason TEXT,
            checked REAL, PRIMARY KEY(game_id, platform));
        """)


# ------------------------------------------------------------------ network

def fetch(url, data=None, headers=None, raw=False, limit=None):
    """GET or POST with shared cookies; at most one request every 0.4 s."""
    with _net_lock:
        wait = 0.4 - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, **(headers or {})})
    for attempt in range(3):
        try:
            with _opener.open(req, timeout=40) as r:
                if raw:
                    size = int(r.headers.get("Content-Length") or 0)
                    if limit and size > limit:
                        raise ValueError(f"file too large ({size // 1048576} MB)")
                    buf = io.BytesIO()
                    while True:
                        chunk = r.read(65536)
                        if not chunk:
                            break
                        buf.write(chunk)
                        if limit and buf.tell() > limit:
                            raise ValueError("file too large")
                    return buf.getvalue(), r.headers
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 410) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(1.5 * (attempt + 1))


PROGRESS = {}   # game id -> {"done": bytes, "total": bytes, "step": "looking"|"downloading"|"unpacking"}


def fetch_to_file(url, path, limit, progress=None):
    """Download straight to disk (large zips never sit in memory)."""
    with _net_lock:
        wait = 0.4 - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with _opener.open(req, timeout=60) as r, open(path, "wb") as f:
                size = int(r.headers.get("Content-Length") or 0)
                if size > limit:
                    raise ValueError(f"file too large ({size // 1048576} MB)")
                done = 0
                if progress is not None:
                    progress.update(done=0, total=size, step="downloading")
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        return path
                    done += len(chunk)
                    if done > limit:
                        raise ValueError("file too large")
                    f.write(chunk)
                    if progress is not None:
                        progress["done"] = done
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 410) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(1.5 * (attempt + 1))


# ------------------------------------------------------------ listings

class CellParser(HTMLParser):
    """Reads the game cells of a tag listing."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.games, self.cur, self.field, self.depth = [], None, None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "div" and "game_cell" in cls.split() and a.get("data-game_id"):
            self.cur = dict(id=int(a["data-game_id"]), title="", url="", author="", author_url="",
                            cover="", cover_color="", short="", genre="", price="", web=0,
                            desktop=[])
            self.games.append(self.cur)
            return
        g = self.cur
        if g is None:
            return
        if tag == "div" and "game_thumb" in cls:
            m = re.search(r"background-color:\s*(#[0-9a-fA-F]{3,8})", a.get("style", "") or "")
            if m:
                g["cover_color"] = m.group(1)
        elif tag == "img" and not g["cover"]:
            g["cover"] = a.get("data-lazy_src") or a.get("src") or ""
        elif tag == "a" and "title" in cls.split() and "game_link" in cls:
            g["url"] = a.get("href", "")
            self.field = "title"
        elif tag == "div" and "game_text" in cls:
            g["short"] = a.get("title", "")
        elif tag == "div" and cls == "game_author":
            self.field = "author"
        elif tag == "a" and self.field == "author":
            g["author_url"] = a.get("href", "")
        elif tag == "div" and cls == "game_genre":
            self.field = "genre"
        elif tag == "div" and cls == "price_value":
            self.field = "price"
        elif tag == "span" and "web_flag" in cls:
            g["web"] = 1
        elif tag == "span" and cls.startswith("icon icon-"):
            icon = cls.split("icon-", 1)[1]
            if icon in DESKTOP_ICONS:
                g["desktop"].append(icon)

    def handle_endtag(self, tag):
        if tag in ("a", "div") and self.field in ("title", "genre", "price") or \
                (tag == "div" and self.field == "author"):
            self.field = None

    def handle_data(self, data):
        if self.cur is None or not self.field:
            return
        self.cur[self.field] = (self.cur[self.field] + data).strip()


def tag_url(tag, mode, page):
    base = {"free": f"/games/free/tag-{tag}", "popular": f"/games/tag-{tag}",
            "newest": f"/games/newest/tag-{tag}", "rated": f"/games/top-rated/tag-{tag}",
            "web": f"/games/html5/tag-{tag}"}[mode]
    return f"{SITE}{base}?format=json&page={page}"


def fetch_tag_page(tag, mode, page):
    try:
        d = json.loads(fetch(tag_url(tag, mode, page)))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return [], False
        raise
    p = CellParser()
    p.feed(d.get("content", ""))
    return p.games, d.get("num_items", 0) >= 30


def save_game(con, g):
    free = 1 if not g["price"] else 0
    con.execute("""INSERT INTO games(id,title,url,author,author_url,cover,cover_color,short,genre,
                   price,free,web,desktop,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET title=excluded.title,url=excluded.url,
                   author=excluded.author,author_url=excluded.author_url,cover=excluded.cover,
                   cover_color=excluded.cover_color,short=excluded.short,genre=excluded.genre,
                   price=excluded.price,free=excluded.free,web=excluded.web,
                   desktop=excluded.desktop,updated=excluded.updated""",
                (g["id"], g["title"], g["url"], g["author"], g["author_url"], g["cover"],
                 g["cover_color"], g["short"], g["genre"], g["price"], free, g["web"],
                 ",".join(sorted(set(g["desktop"]))), time.time()))


def game_row(r):
    d = dict(r)
    d["desktop"] = [x for x in (d.get("desktop") or "").split(",") if x]
    return d


# ------------------------------------------------- full index per platform
# The store cannot sort by name, so A-Z needs the whole list. It is collected in
# the background, newest first, the first time a platform is opened, and refreshed
# every 12 hours, stopping as soon as a page brings nothing new.

MAX_PAGES = 200            # the site answers 404 past this page
_syncing = {}              # platform -> {"pages": n, "found": n}
_sync_lock = threading.Lock()


def _save_members(platform_key, games):
    new = 0
    with db() as con:
        for g in games:
            save_game(con, g)
            cur = con.execute("INSERT OR IGNORE INTO members VALUES(?,?,?)",
                              (platform_key, g["id"], time.time()))
            new += cur.rowcount
    return new


def _sync(platform_key):
    plat = P.BY_KEY[platform_key]
    with db() as con:
        st = con.execute("SELECT * FROM sync_state WHERE platform=?", (platform_key,)).fetchone()
    full_before = bool(st and st["complete"])
    prog = _syncing[platform_key]
    try:
        for tag in plat["tags"]:
            modes = ["newest"]
            page = 1
            while modes:
                mode = modes[0]
                games, more = fetch_tag_page(tag, mode, page)
                new = _save_members(platform_key, games)
                prog["pages"] += 1
                prog["found"] = count_members(platform_key)
                # refresh: one page without news is enough
                stop = full_before and new == 0 and mode == "newest"
                if not more or stop or page >= MAX_PAGES:
                    if mode == "newest" and page >= MAX_PAGES and more:
                        modes.append("popular")   # list truncated: complete it from another sort
                    modes.pop(0)
                    page = 1
                    continue
                page += 1
        with db() as con:
            con.execute("INSERT OR REPLACE INTO sync_state VALUES(?,?,?)",
                        (platform_key, time.time(), 1))
    except Exception:  # noqa: BLE001 — retried on next visit
        import traceback
        traceback.print_exc()
    finally:
        with _sync_lock:
            _syncing.pop(platform_key, None)


def ensure_sync(platform_key, force=False):
    """Start the background collection if the index is missing or old."""
    with db() as con:
        st = con.execute("SELECT * FROM sync_state WHERE platform=?", (platform_key,)).fetchone()
    stale = not st or not st["complete"] or time.time() - st["updated"] > LIST_TTL
    with _sync_lock:
        if platform_key in _syncing or not (stale or force):
            return
        _syncing[platform_key] = {"pages": 0, "found": count_members(platform_key)}
    threading.Thread(target=_sync, args=(platform_key,), daemon=True).start()


def count_members(platform_key, free_only=False):
    sql = "SELECT COUNT(*) FROM members m JOIN games g ON g.id=m.game_id WHERE m.platform=?"
    if free_only:
        sql += " AND g.free=1"
    with db() as con:
        return con.execute(sql, (platform_key,)).fetchone()[0]


def sync_status(platform_key):
    with db() as con:
        st = con.execute("SELECT * FROM sync_state WHERE platform=?", (platform_key,)).fetchone()
    prog = _syncing.get(platform_key)
    return {"syncing": bool(prog), "complete": bool(st and st["complete"]),
            "updated": st["updated"] if st else None,
            "pages": prog["pages"] if prog else 0}


def query(platform_key, sort="new", free_only=True, offset=0, limit=48, q=""):
    """A slice of the local index, sorted by name or by release."""
    where = ["m.platform=?"]
    args = [platform_key]
    if free_only:
        where.append("(g.free=1 OR g.id IN (SELECT game_id FROM owned))")
    if q:
        like = f"%{q.lower()}%"
        where.append("(lower(g.title) LIKE ? OR lower(g.author) LIKE ? OR lower(g.short) LIKE ?)")
        args += [like, like, like]
    # store ids follow creation order: the highest is the latest release
    order = "g.title COLLATE NOCASE, g.id" if sort == "az" else "g.id DESC"
    sql = (f"SELECT g.*, o.key_id IS NOT NULL AS owned, pc.status AS check_status"
           f" FROM members m JOIN games g ON g.id=m.game_id"
           f" LEFT JOIN owned o ON o.game_id=g.id"
           f" LEFT JOIN playcheck pc ON pc.game_id=g.id AND pc.platform=m.platform"
           f" WHERE {' AND '.join(where)}"
           f" ORDER BY {order} LIMIT ? OFFSET ?")
    with db() as con:
        rows = con.execute(sql, args + [limit, offset]).fetchall()
        total = con.execute(f"SELECT COUNT(*) FROM members m JOIN games g ON g.id=m.game_id "
                            f"WHERE {' AND '.join(where)}", args).fetchone()[0]
    return {"games": [game_row(r) for r in rows], "total": total, "offset": offset}


def search_local(q, limit=120):
    like = f"%{q.lower()}%"
    sql = """SELECT g.*, MIN(m.platform) AS platform FROM games g JOIN members m ON m.game_id=g.id
             WHERE lower(g.title) LIKE ? OR lower(g.author) LIKE ?
             GROUP BY g.id ORDER BY g.title COLLATE NOCASE LIMIT ?"""
    with db() as con:
        return [game_row(r) for r in con.execute(sql, (like, like, limit)).fetchall()]


def get_game(game_id):
    with db() as con:
        r = con.execute("""SELECT g.*, o.key_id AS key_id FROM games g
                           LEFT JOIN owned o ON o.game_id=g.id WHERE g.id=?""", (game_id,)).fetchone()
        if not r:
            return None
        g = game_row(r)
        g["owned"] = g["key_id"] is not None
        plats = [x["platform"] for x in con.execute(
            "SELECT platform FROM members WHERE game_id=?", (game_id,))]
        g["platforms"] = plats
        g["favorite"] = bool(con.execute("SELECT 1 FROM favorites WHERE game_id=?",
                                         (game_id,)).fetchone())
    return g


# ------------------------------------------------------------- game pages

def _text_from_html(fragment, limit=1600):
    fragment = re.sub(r"(?is)<(script|style).*?</\1>", "", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"(?i)</(p|h\d|li|div)>", "\n", fragment)
    text = html.unescape(re.sub(r"<[^>]+>", "", fragment))
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    return text[:limit].rsplit(" ", 1)[0] + "…" if len(text) > limit else text


def _upload_rows(page_html):
    """Files listed on a page (game or download): id, name, size, systems."""
    out = []
    for m in re.finditer(r'<div class="upload">(.*?)</div></div></div>', page_html, re.S):
        block = m.group(1)
        idm = re.search(r'data-upload_id="(\d+)"', block)
        name = re.search(r'<strong[^>]*title="([^"]+)"', block)
        size = re.search(r'class="file_size"><span>([^<]+)<', block)
        icons = set(re.findall(r'icon-([a-z0-9]+)', block)) & DESKTOP_ICONS
        if name:
            out.append(dict(id=int(idm.group(1)) if idm else None,
                            name=html.unescape(name.group(1)),
                            size=size.group(1) if size else "", desktop=sorted(icons)))
    return out


def cached_details(game_id):
    """The game page's details if they were read before (however old), else None."""
    with db() as con:
        r = con.execute("SELECT data FROM details WHERE game_id=?", (game_id,)).fetchone()
    return json.loads(r["data"]) if r else None


def details(game_id, refresh=False):
    g = get_game(game_id)
    if not g:
        raise KeyError("unknown game")
    with db() as con:
        r = con.execute("SELECT * FROM details WHERE game_id=?", (game_id,)).fetchone()
    if r and not refresh and time.time() - r["fetched"] < DETAIL_TTL:
        return json.loads(r["data"])
    page = fetch(g["url"])
    desc = ""
    m = re.search(r'<div class="formatted_description user_formatted">(.*?)</div>\s*'
                  r'(?:<div class="more_information|<div class="game_info|<div class="buy_row|'
                  r'<div class="row purchase|<div id="download")', page, re.S)
    if m:
        desc = _text_from_html(m.group(1))
    shots = re.findall(r'data-image_lightbox="true" href="([^"]+)"', page)[:8]
    iframe = None
    mi = re.search(r'data-iframe="([^"]+)"', page)
    if mi:
        src = re.search(r'src="([^"]+)"', html.unescape(mi.group(1)))
        iframe = src.group(1) if src else None
    size = re.search(r'data-width="(\d+)"[^>]*data-height="(\d+)"', page)
    paid = bool(re.search(r'"min_price":\s*[1-9]', page))
    info = {}
    for row in re.finditer(r"<tr><td>([^<]+)</td><td>(.*?)</td></tr>", page, re.S):
        info[row.group(1).strip()] = _text_from_html(row.group(2), 200).replace("\n", " ")
    data = dict(description=desc, screenshots=shots, web_url=iframe,
                web_size=[int(size.group(1)), int(size.group(2))] if size else None,
                paid=paid, files=_upload_rows(page), info=info)
    with db() as con:
        con.execute("INSERT OR REPLACE INTO details VALUES(?,?,?)",
                    (game_id, json.dumps(data), time.time()))
    return data


# ------------------------------------------------------------- downloads

def _csrf(page):
    m = re.search(r'name="csrf_token" value="([^"]+)"', page)
    return m.group(1) if m else ""


def _download_page(game_url):
    """Download page of a free game (with its file ids)."""
    page = fetch(game_url)
    rows = _upload_rows(page)
    if rows and all(r["id"] for r in rows):
        return page, rows
    slug_url = game_url.rstrip("/")
    try:
        resp = json.loads(fetch(slug_url + "/download_url", data={"csrf_token": _csrf(page)},
                                headers={"X-Requested-With": "XMLHttpRequest"}))
    except urllib.error.HTTPError:
        raise RuntimeError("this game cannot be downloaded for free")
    if not resp.get("url"):
        raise RuntimeError("this is a paid game: buy it on its store page")
    dl = fetch(resp["url"])
    return dl, _upload_rows(dl)


def _file_url(game_url, page, upload_id):
    resp = json.loads(fetch(f"{game_url.rstrip('/')}/file/{upload_id}?source=game_download",
                            data={"csrf_token": _csrf(page)},
                            headers={"X-Requested-With": "XMLHttpRequest"}))
    if resp.get("external"):
        raise RuntimeError("the file is hosted outside the store")
    if not resp.get("url"):
        raise RuntimeError("; ".join(resp.get("errors") or ["download refused"]))
    return resp["url"]


ARCHIVES = ("7z", "rar")      # opened by the emulator itself in the browser


def _score_upload(u, exts, all_exts, key=None):
    name = u["name"].lower()
    ext = P.ext_of(name)
    if _is_doc(name):
        return -1
    hint = P.machine_hint(name, key) if key else 0
    s = 50 * hint
    if ext in exts:
        s += 100 - exts.index(ext)
        if ext in P.WEAK_EXTS:
            s -= 30
    elif ext == "zip":
        s += 40
    elif ext in ARCHIVES:
        s += 25
    elif ext in all_exts:
        s += 20
    elif ext == "" and u.get("size") and not u.get("desktop"):
        s += 15 if hint >= 0 else -100       # a file with no type in its name: look at its content
    else:
        return -1
    if u["desktop"] and ext not in exts:
        s -= 60
    for word in ("rom", "disk", "tape", "cart", "emul", "real", "original"):
        if word in name:
            s += 8
    for word in ("source", "src", "manual", "ost", "soundtrack", "pdf", "artwork", "win", "mac",
                 "linux", "android", "exe"):
        if word in name:
            s -= 25
    return s


def _safe_name(name):
    name = os.path.basename(name.replace("\\", "/")).strip()
    name = re.sub(r"[^\w.\- ()+\[\]&,!']", "_", name).strip(" .")
    return name or "file"


def _unpack(src, dest, exts, depth=0, key=None):
    """Extract playable files from a zip, given as bytes or a file path
    (also zips inside zips, one level). Everything else in it is skipped. When the
    archive holds versions for several machines, only this machine's are kept."""
    found, total = [], 0
    try:
        z = zipfile.ZipFile(io.BytesIO(src) if isinstance(src, bytes) else src)
    except zipfile.BadZipFile:
        return found
    infos = z.infolist()
    if key:
        playable = [i.filename for i in infos if P.ext_of(i.filename) in exts and not i.is_dir()]
        keep = set(P.for_machine(playable, key))
        infos = [i for i in infos if P.ext_of(i.filename) not in exts or i.filename in keep]
    for info in infos:
        if info.is_dir() or "__MACOSX" in info.filename:
            continue
        ext = P.ext_of(info.filename)
        total += info.file_size
        if _is_doc(info.filename, info.file_size):
            continue
        if total > MAX_UNPACK:
            break
        if ext in exts:
            name = _safe_name(info.filename)
            with open(os.path.join(dest, name), "wb") as f:
                f.write(z.read(info))
            found.append(name)
        elif ext == "zip" and depth == 0:
            found += _unpack(z.read(info), dest, exts, depth + 1, key)
    return found


def remote_zip_names(url):
    """File names inside a remote zip, read from its central directory with two
    small ranged requests instead of downloading the whole archive. None if the
    server does not allow it or the file is not a zip."""
    try:
        tail, h = fetch(url, raw=True, headers={"Range": "bytes=-65557"}, limit=70000)
        cr = h.get("Content-Range") or ""
        if "/" not in cr:
            return None
        total = int(cr.rsplit("/", 1)[1])
        start = total - len(tail)
        i = tail.rfind(b"PK\x05\x06")
        if i < 0:
            return None
        cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
        if 0xFFFFFFFF in (cd_size, cd_off):                     # zip64
            j = tail.rfind(b"PK\x06\x06")
            if j < 0:
                return None
            cd_size, cd_off = struct.unpack("<QQ", tail[j + 40:j + 56])
        if cd_off >= start:
            cd = tail[cd_off - start:cd_off - start + cd_size]
        else:
            cd, _ = fetch(url, raw=True, headers={"Range": f"bytes={cd_off}-{cd_off + cd_size - 1}"},
                          limit=16 * 1024 * 1024)
        names, p = [], 0
        while p + 46 <= len(cd) and cd[p:p + 4] == b"PK\x01\x02":
            n, e, c = struct.unpack("<HHH", cd[p + 28:p + 34])
            names.append(cd[p + 46:p + 46 + n].decode("utf-8", "replace"))
            p += 46 + n + e + c
        return names
    except Exception:  # noqa: BLE001 - any failure just means "look after download"
        return None


DOC_NAMES = re.compile(r"(^|/)(readme|read_me|credits|license|licence|copying|changelog|changes|"
                       r"history|notes|notices|third.party|eula|privacy|manual|instructions|authors|todo)[^/]*$", re.I)


def _is_doc(name, size=None):
    """Text that comes with a game (README.md, CREDITS.md...), never a game file.
    .md is also a Mega Drive ROM type, so small .md files count as text too."""
    if DOC_NAMES.search(name):
        return True
    return P.ext_of(name) == "md" and size is not None and size < 64 * 1024


def _inner_kind(names, exts, key=None):
    """What a zip holds, from its file names."""
    files = [n for n in names if not n.endswith("/") and "__MACOSX" not in n and not _is_doc(n)]
    playable = [n for n in files if P.ext_of(n) in exts]
    if key:
        playable = P.for_machine(playable, key)
    # a common type (.prg, .tap, .bin) counts as sure when the file names this machine
    named = {n for n in playable if key and P.machine_hint(n.rsplit("/", 1)[-1], key) > 0}
    strong = [n for n in playable if P.ext_of(n) not in P.WEAK_EXTS or n in named]
    weak = [n for n in playable if n not in strong]
    nested = [n for n in files if P.ext_of(n) == "zip"]
    web = any(n.count("/") <= 1 and n.lower().endswith("index.html") for n in files)
    return dict(strong=strong, weak=weak, nested=nested, web=web,
                exts=sorted({P.ext_of(n) for n in files if P.ext_of(n)}))


def sniff_ext(path, key):
    """The file type of a download whose name does not say it, from its content."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(0x10000)
    at = lambda off, sig: head[off:off + len(sig)] == sig  # noqa: E731
    if at(0, b"PK\x03\x04"):
        return "zip"
    if at(0, b"Rar!"):
        return "rar"
    if at(0, b"7z\xbc\xaf"):
        return "7z"
    if at(0, b"NES\x1a"):
        return "nes"
    if at(0, b"MV - CPC") or at(0, b"EXTENDED CPC"):
        return "dsk"
    if at(0, b"ZXTape!"):
        return "cdt" if key == "cpc" else "tzx"
    if at(0, b"C64 CARTRIDGE") or at(0, b"C64 tape image"):
        return "crt" if head[1] == ord("6") and at(0, b"C64 CARTRIDGE") else "t64"
    if at(0x104, b"\xce\xed\x66\x66"):
        return "gbc" if len(head) > 0x143 and head[0x143] & 0x80 else "gb"
    if at(4, b"\x24\xff\xae\x51"):
        return "gba"
    for off in (0x7ff0, 0x3ff0, 0x1ff0):
        if at(off, b"TMR SEGA"):
            return "gg" if key == "gg" else "sms"
    if at(0x100, b"SEGA"):
        return "md"
    if at(1, b"ATARI7800"):
        return "a78"
    if at(0, b"COPYRIGHT BY SNK") or at(0, b" LICENSED BY SNK"):
        return "ngc" if len(head) > 0x23 and head[0x23] == 0x10 else "ngp"
    if size in (901120, 1802240) or (at(0, b"DOS") and size % 11264 == 0):
        return "adf"
    if size in (174848, 175531, 196608, 197376):
        return "d64"
    # raw cartridge dumps with no header: trust the machine and the size
    pow2 = size & (size - 1) == 0
    if key == "a2600" and size in (2048, 4096, 8192, 12288, 16384, 32768, 65536):
        return "a26"
    if key in ("pce", "vb", "ws") and (pow2 or size % 8192 == 0) and size >= 8192:
        return {"pce": "pce", "vb": "vb", "ws": "ws"}[key]
    if key == "snes" and size % 32768 in (0, 512) and size >= 131072:
        return "sfc"
    if key == "jaguar" and size >= 131072:
        return "j64"
    return None


def web_rom(game_id, key, dest):
    """Many authors put their game on the store only as a page playable in the browser,
    built with a ready-made emulator: GB Studio (binjgb), WebMSX or EmulatorJS. The
    ROM then sits next to that page and can be fetched directly. Returns file names."""
    try:
        url = details(game_id).get("web_url")
    except Exception:  # noqa: BLE001
        return []
    if not url:
        return []
    base = url.split("?")[0].rsplit("/", 1)[0] + "/"
    try:
        html = fetch(url)
    except Exception:  # noqa: BLE001
        return []
    tries = []
    if "binjgb" in html and key in ("gb", "gba"):
        tries += ["rom/game.gbc", "rom/game.gb"]
    if "wmsx.js" in html and key == "msx":
        try:
            js = fetch(base + "wmsx.js")
            tries += [v for _, v in re.findall(
                r'(CARTRIDGE1_URL|CARTRIDGE2_URL|DISKA_URL|DISKB_URL|TAPE_URL)\s*:\s*"([^"]+)"', js) if v]
        except Exception:  # noqa: BLE001
            pass
    tries += re.findall(r'EJS_gameUrl\s*=\s*["\']([^"\']+)["\']', html)
    plat = P.BY_KEY[key]
    for rel in tries:
        if rel.startswith("http") and "itch.zone" not in rel:
            continue
        part = os.path.join(dest, ".web.part")
        try:
            fetch_to_file(urllib.parse.urljoin(base, rel), part, MAX_DOWNLOAD)
        except Exception:  # noqa: BLE001
            continue
        kind = P.ext_of(rel) if P.ext_of(rel) in plat["exts"] + ["zip"] else sniff_ext(part, key)
        if kind == "zip":
            got = _unpack(part, dest, plat["exts"], key=key)
            os.remove(part)
            if got:
                return got
        elif kind in plat["exts"]:
            name = _safe_name(os.path.basename(rel).rsplit(".", 1)[0] or "game") + "." + kind
            os.replace(part, os.path.join(dest, name))
            return [name]
        elif os.path.exists(part):
            os.remove(part)
    return []


def _is_web_build(path):
    """True when a zip holds a game made for the browser (index.html at its top)."""
    try:
        names = zipfile.ZipFile(path).namelist()
    except zipfile.BadZipFile:
        return False
    return any(n.count("/") <= 1 and n.lower().endswith("index.html") for n in names)


def _rank_files(names, exts):
    def key(n):
        e = P.ext_of(n)
        low = n.lower()
        bonus = 0
        for bad in ("ntsc", "debug", "demo", "test", "beta"):
            if bad in low:
                bonus += 1
        natural = [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", low)]
        return (exts.index(e) if e in exts else 99, bonus, natural)
    return sorted(set(names), key=key)


def _size_bytes(text):
    """ "114 kB" -> 116736; unknown sizes count as large."""
    m = re.match(r"([\d.]+)\s*([kmg]?)b", (text or "").strip().lower())
    if not m:
        return 1 << 40
    return int(float(m.group(1)) * {"": 1, "k": 1024, "m": 1 << 20, "g": 1 << 30}[m.group(2)])


def choose_uploads(uploads, file_url, exts, all_exts, platform_key, peek_max=6):
    """Rank the uploads by what they really contain. Zips are looked into first
    (only their index is read), so a big archive without a file for this machine
    is never downloaded. Returns (ranked [(score, upload, signed_url)], web_build,
    names of files for other machines found inside zips, hosted-elsewhere flag)."""
    ranked, web_build, inner_other, peeked = [], False, [], 0
    external = False
    for u in uploads:
        if not u.get("id"):
            continue
        base = _score_upload(u, exts, all_exts, platform_key)
        ext = P.ext_of(u["name"])
        if ext in exts:
            if base >= 0:
                ranked.append((base, u, None))
            continue
        desktop_zip = False
        if u.get("desktop") and ext not in exts:          # a Windows/Mac/Linux build...
            if ext != "zip" or _size_bytes(u.get("size")) > 64 * 1024 * 1024:
                continue
            desktop_zip, base = True, 20                  # ...unless a small zip holds files for this machine too
        if ext == "" and not u.get("size"):
            # a named entry with no size is usually a link to another site
            try:
                file_url(u["id"])
            except RuntimeError as e:
                external = external or "outside" in str(e)
            continue
        if ext != "zip" or peeked >= peek_max:
            if base >= 0:
                ranked.append((base, u, None))
            continue
        if base < 0:
            continue
        peeked += 1
        try:
            url = file_url(u["id"])
        except RuntimeError as e:
            external = external or "outside" in str(e)
            continue
        names = remote_zip_names(url)
        if names is None:                       # could not look inside: try it as before
            ranked.append((base, u, url))
            continue
        k = _inner_kind(names, exts, platform_key)
        if k["strong"]:
            ranked.append((base + 60, u, url))
        elif desktop_zip:
            continue
        elif k["weak"]:
            ranked.append((base + 10, u, url))
        elif k["nested"]:
            ranked.append((base - 10, u, url))
        else:
            web_build = web_build or k["web"]
            inner_other += [n for n in names if P.ext_of(n) in all_exts
                            and P.ext_of(n) not in P.WEAK_EXTS and not _is_doc(n)]
    ranked.sort(key=lambda x: -x[0])
    return ranked, web_build, inner_other, external


def prepare(game_id, platform_key, refresh=False, _fallback=False):
    """Download (once) the playable file of a game for that platform."""
    PROGRESS[game_id] = {"done": 0, "total": 0, "step": "looking"}
    try:
        data = _prepare(game_id, platform_key, refresh, _fallback)
        _save_check(game_id, platform_key, "ok", "")
        return data
    except RuntimeError as e:
        msg = str(e)
        if "paid game" not in msg and "cannot be downloaded" not in msg:
            _save_check(game_id, platform_key, _status_of(msg), msg)
        raise
    finally:
        if not _fallback:
            PROGRESS.pop(game_id, None)


def _prepare(game_id, platform_key, refresh=False, _fallback=False):
    plat = P.BY_KEY[platform_key]
    with db() as con:
        r = con.execute("SELECT data FROM prepared WHERE game_id=? AND platform=?",
                        (game_id, platform_key)).fetchone()
    if r and not refresh:
        data = json.loads(r["data"])
        dest = os.path.join(GAMES_DIR, str(game_id))
        if all(os.path.exists(os.path.join(dest, f["name"])) for f in data["files"]):
            return data
    g = get_game(game_id)
    if not g:
        raise KeyError("unknown game")
    key = api_key()
    if not g["free"] and not g["owned"]:
        raise RuntimeError("this is a paid game: buy it on its store page"
                           + ("" if key else " (already bought it? add your API key in Settings)"))
    exts = plat["exts"]
    all_exts = {e for p in P.PLATFORMS for e in p["exts"]}
    if g["owned"] and key:
        import account
        uploads = account.uploads(key, game_id, g["key_id"])
        file_url = lambda uid: account.download_url(key, uid, g["key_id"])  # noqa: E731
    else:
        try:
            page, uploads = _download_page(g["url"])
            file_url = lambda uid: _file_url(g["url"], page, uid)  # noqa: E731
        except RuntimeError:
            if not key:
                raise
            import account
            uploads = account.uploads(key, game_id)
            file_url = lambda uid: account.download_url(key, uid)  # noqa: E731
    ranked, web_build, inner_other, external = choose_uploads(uploads, file_url, exts, all_exts, platform_key)
    dest = os.path.join(GAMES_DIR, str(game_id))
    os.makedirs(dest, exist_ok=True)
    found, tried = [], []
    for score, u, url in ranked[:4]:
        tried.append(u["name"])
        part = os.path.join(dest, ".download.part")
        try:
            prog = PROGRESS.setdefault(game_id, {})
            fetch_to_file(url or file_url(u["id"]), part, MAX_DOWNLOAD, prog)
            prog["step"] = "unpacking"
            ext = P.ext_of(u["name"])
            with open(part, "rb") as f:
                is_zip = f.read(2) == b"PK"
            sniffed = None
            if ext not in exts and ext != "zip" and not is_zip:
                sniffed = sniff_ext(part, platform_key)        # no type in the name, or a wrong one
            if sniffed in exts:
                stem = re.sub(r"\.[a-z0-9]{1,4}$", "", _safe_name(u["name"]), flags=re.I)
                name = f"{stem}.{sniffed}"
                os.replace(part, os.path.join(dest, name))
                found.append(name)
            elif sniffed in ARCHIVES and plat["player"] == "ejs":
                name = _safe_name(re.sub(r"\.(7z|rar)\b.*$", "", u["name"], flags=re.I)) + "." + sniffed
                os.replace(part, os.path.join(dest, name))
                found.append(name)
            elif ext == "zip" or is_zip and ext not in exts:
                got = _unpack(part, dest, exts, key=platform_key)
                found += got
                if not got and _is_web_build(part):
                    web_build = True
            elif ext == "md" and sniff_ext(part, platform_key) != "md":
                pass                                            # a Markdown text, not a Mega Drive ROM
            elif ext in exts:
                name = _safe_name(u["name"])
                if not name.lower().endswith("." + ext):        # "Game.vb (VB Game ROM)" -> "Game.vb"
                    name = re.split(r"\." + ext + r"(?![a-z0-9])", name, maxsplit=1, flags=re.I)[0] + "." + ext
                os.replace(part, os.path.join(dest, name))
                found.append(name)
        except ValueError:
            continue
        finally:
            if os.path.exists(part):
                os.remove(part)
        if any(P.ext_of(n) not in P.WEAK_EXTS and P.ext_of(n) not in ARCHIVES for n in found):
            break
    if not found:
        found = web_rom(game_id, platform_key, dest)
    if not found:
        names = [u["name"] for u in uploads] + inner_other
        other = [p for n in names for p in P.PLATFORMS
                 if p["key"] != platform_key and p["player"] and P.ext_of(n) in p["exts"]
                 and P.ext_of(n) not in P.WEAK_EXTS]
        if other and not _fallback:
            # mislabelled game: the file is for another machine, use that one
            data = prepare(game_id, other[0]["key"], refresh, _fallback=True)
            with db() as con:
                con.execute("INSERT OR REPLACE INTO prepared VALUES(?,?,?,?)",
                            (game_id, platform_key, json.dumps(data), time.time()))
            return data
        if web_build:
            raise RuntimeError("web_build")    # an HTML5 game in the zip, not a ROM
        if external:
            raise RuntimeError("the version for this machine is hosted outside itch.io: "
                               "download it from the game's store page")
        msg = "no file for the emulator was found"
        types = sorted({P.ext_of(u["name"]) for u in uploads if not u.get("desktop") and P.ext_of(u["name"])}
                       - {"pdf", "txt", "md", "png", "jpg", "zip"})
        if tried:
            msg += " (tried: " + ", ".join(tried) + ")"
        elif uploads and all(u.get("desktop") for u in uploads):
            msg += " (only Windows/Mac/Linux versions)"
        elif types:
            msg += " (the downloads are ." + ", .".join(types) + " files, for another machine)"
        elif not uploads:
            msg = "this game has no downloads"
        else:
            msg = "this game's downloads hold no file for this machine (it is probably a PC game)"
        raise RuntimeError(msg)
    files = [dict(name=n, size=os.path.getsize(os.path.join(dest, n)),
                  url=f"/files/{game_id}/{urllib.parse.quote(n)}")
             for n in _rank_files(found, exts)]
    data = dict(files=files, platform=platform_key)
    with db() as con:
        con.execute("INSERT OR REPLACE INTO prepared VALUES(?,?,?,?)",
                    (game_id, platform_key, json.dumps(data), time.time()))
    return data


# ------------------------------------------------------------ playability
# Many games carry a retro platform's tag but are PC, phone or browser games made to
# look old. While a list is on screen, its games are checked one by one in the
# background (only the store's file list and the zips' indexes are read, nothing is
# downloaded), and the result is kept, so the list can mark the ones with no file.

_check_queue = collections.deque()
_check_pending = set()
_check_lock = threading.Lock()
_check_running = [False]


def _status_of(msg):
    if msg == "web_build":
        return "web"
    if "outside itch.io" in msg:
        return "elsewhere"
    return "none"


def _save_check(game_id, platform_key, status, reason):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO playcheck VALUES(?,?,?,?,?)",
                    (game_id, platform_key, status, reason[:300], time.time()))


def checks(pairs):
    """Known results for [(game_id, platform)]: {game_id: status}."""
    out = {}
    with db() as con:
        for gid, plat in pairs:
            r = con.execute("SELECT status FROM playcheck WHERE game_id=? AND platform=?", (gid, plat)).fetchone()
            if r:
                out[gid] = r["status"]
    return out


def request_checks(pairs):
    """Queue the games not checked yet, the newest request first; returns what is known."""
    known = checks(pairs)
    with _check_lock:
        for gid, plat in reversed(pairs):
            if gid in known or (gid, plat) in _check_pending or plat not in P.BY_KEY:
                continue
            _check_pending.add((gid, plat))
            _check_queue.appendleft((gid, plat))
        if _check_queue and not _check_running[0]:
            _check_running[0] = True
            threading.Thread(target=_check_worker, daemon=True).start()
    return known


def _check_worker():
    while True:
        with _check_lock:
            if not _check_queue:
                _check_running[0] = False
                return
            gid, plat = _check_queue.popleft()
        try:
            status, reason = check_playable(gid, plat)
            if status:
                _save_check(gid, plat, status, reason)
        except Exception as e:  # noqa: BLE001 - network trouble: try again another time
            print("check", gid, plat, e)
        finally:
            with _check_lock:
                _check_pending.discard((gid, plat))


def check_playable(game_id, platform_key):
    """("ok"|"none"|"web"|"elsewhere", reason) without downloading the game, or (None, "")."""
    with db() as con:
        if con.execute("SELECT 1 FROM prepared WHERE game_id=? AND platform=?", (game_id, platform_key)).fetchone():
            return "ok", ""
    g = get_game(game_id)
    if not g or (not g["free"] and not g["owned"]):
        return "skip", "paid"                  # paid games are not looked into
    plat = P.BY_KEY[platform_key]
    if not plat["player"]:
        return "skip", "no emulator"
    try:
        page, uploads = _download_page(g["url"])
    except RuntimeError as e:
        return "none", str(e)
    all_exts = {e for p in P.PLATFORMS for e in p["exts"]}
    file_url = lambda uid: _file_url(g["url"], page, uid)  # noqa: E731
    ranked, web_build, inner_other, external = choose_uploads(uploads, file_url, plat["exts"], all_exts, platform_key)
    if ranked or inner_other:
        return "ok", ""
    if _web_rom_hint(game_id, platform_key):
        return "ok", "web build with a ROM"
    if external:
        return "elsewhere", "hosted outside itch.io"
    if web_build or g["web"]:
        return "web", "made for the browser"
    if not uploads:
        return "none", "no downloads"
    return "none", "no file for this machine"


def _web_rom_hint(game_id, key):
    try:
        url = details(game_id).get("web_url")
        if not url:
            return False
        html = fetch(url)
    except Exception:  # noqa: BLE001
        return False
    return ("binjgb" in html and key in ("gb", "gba")) or ("wmsx.js" in html and key == "msx") \
        or "EJS_gameUrl" in html


# ------------------------------------------------------------ covers

def cover_path(game_id):
    g = get_game(game_id)
    if not g or not g["cover"]:
        return None
    ext = ".gif" if ".gif" in g["cover"] else ".png" if ".png" in g["cover"] else ".jpg"
    path = os.path.join(COVERS_DIR, f"{game_id}{ext}")
    if not os.path.exists(path):
        blob, _ = fetch(g["cover"], raw=True, limit=8 * 1024 * 1024)
        tmp = path + ".part"
        with open(tmp, "wb") as f:
            f.write(blob)
        os.replace(tmp, path)
    return path


# --------------------------------------------------------------- account

_settings = {"api_key": ""}


def api_key():
    return _settings.get("api_key") or ""


def set_api_key(key):
    _settings["api_key"] = key or ""


def save_owned(mapping):
    with db() as con:
        con.execute("DELETE FROM owned")
        con.executemany("INSERT INTO owned VALUES(?,?)", mapping.items())


def count_owned():
    with db() as con:
        return con.execute("SELECT COUNT(*) FROM owned").fetchone()[0]


# -------------------------------------------------------- played, favourites

def mark_played(game_id, platform_key, file):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO played VALUES(?,?,?,?)",
                    (game_id, platform_key, file, time.time()))


def recent(limit=12):
    with db() as con:
        rows = con.execute("""SELECT g.*, p.platform AS platform, p.file AS file,
                              o.key_id IS NOT NULL AS owned FROM played p
                              JOIN games g ON g.id=p.game_id LEFT JOIN owned o ON o.game_id=g.id ORDER BY p.at DESC LIMIT ?""",
                           (limit,)).fetchall()
    return [game_row(r) for r in rows]


def latest(limit=36, per_platform=4):
    """The newest free games that have a cover, a few per platform, mixed so the
    home wall shows many machines at once."""
    with db() as con:
        rows = con.execute("""
            SELECT * FROM (
              SELECT g.*, m.platform AS platform, 0 AS owned, pc.status AS check_status,
                     ROW_NUMBER() OVER (PARTITION BY m.platform ORDER BY g.id DESC) AS rk
              FROM members m JOIN games g ON g.id=m.game_id
              LEFT JOIN playcheck pc ON pc.game_id=g.id AND pc.platform=m.platform
              WHERE g.free=1 AND g.cover IS NOT NULL AND g.cover != ''
                AND COALESCE(pc.status, 'ok') = 'ok')
            WHERE rk <= ? ORDER BY rk, id DESC LIMIT ?""", (per_platform, limit * 2)).fetchall()
    seen, out = set(), []
    for r in rows:                       # a game listed on two platforms appears once
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(game_row(r))
    return out[:limit]


def toggle_favorite(game_id, platform_key):
    with db() as con:
        if con.execute("SELECT 1 FROM favorites WHERE game_id=?", (game_id,)).fetchone():
            con.execute("DELETE FROM favorites WHERE game_id=?", (game_id,))
            return False
        con.execute("INSERT INTO favorites VALUES(?,?,?)", (game_id, platform_key, time.time()))
        return True


def favorites():
    with db() as con:
        rows = con.execute("""SELECT g.*, f.platform AS platform, o.key_id IS NOT NULL AS owned
                              FROM favorites f JOIN games g ON g.id=f.game_id
                              LEFT JOIN owned o ON o.game_id=g.id ORDER BY f.at DESC""").fetchall()
    return [game_row(r) for r in rows]


init_db()
