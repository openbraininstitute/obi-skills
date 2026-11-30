"""Client of the OBI research log, for code running in the OBI sandbox.

Installed once at /home/jovyan/obi-tools/obi_logbook.py (the obi-logbook skill says how), then:

    import sys; sys.path.insert(0, "/home/jovyan/obi-tools")
    import obi_logbook as lb
    lb.configure(client="claude-code")

Every write is safe to send again: its idempotency key is made from its content.
`python obi_logbook.py` runs the offline self-check.
"""

import hashlib
import json
import os
import pathlib
import re
import time

import requests

VERSION = "1"

ENV = os.environ.get("OBI_ENVIRONMENT", "production")
_ENTITYCORE = {
    "production": "https://cell-a.openbraininstitute.org/api/entitycore",
    "staging": "https://staging.cell-a.openbraininstitute.org/api/entitycore",
}
_WEB = {"production": "https://www.openbraininstitute.org", "staging": "https://staging.openbraininstitute.org"}
ENTITYCORE = (os.environ.get(f"ENTITYSDK_{ENV.upper()}_API_URL") or _ENTITYCORE.get(ENV, _ENTITYCORE["production"])).rstrip("/")
HOST = ENTITYCORE.removesuffix("/api/entitycore")
LOGBOOK = HOST + "/api/logbook/v1"
LOCAL = not HOST.startswith("https://")  # a developer's local platform: plain http through its gateway
WEB = "http://localhost:5173" if LOCAL else _WEB.get(ENV, _WEB["production"])
HOME = pathlib.Path("/home/jovyan")

# The project every call works in. Change it only on the user's yes: lb.PROJECT = (vlab_id, project_id).
PROJECT = (os.environ.get("OBI_VLAB_ID"), os.environ.get("OBI_PROJECT_ID"))

MAX_OPS = 50  # the service's limits; checked here so a refusal costs no call
MAX_MARKDOWN_BYTES = 1_048_576
MAX_FILE_BYTES = 5 * 1024**3
HASH_LENGTH = 12  # of the content hash in a saved name: rate.3fa9c1d2e4b7.png
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
TRIES = 5  # of one call: the first, then waits of 1, 2, 4, 8 s (or the service's Retry-After)
RETRY_STATUS = {429, 502, 503, 504}
RETRY_TYPES = {"request-in-progress"}  # the same call is still running: its answer comes on a later try
TOPIC = re.compile(r"[a-z0-9][a-z0-9.-]{1,62}")
# Credentials never go into the log: a JWT, a bearer header, a presigned address.
SECRET = re.compile(r"eyJ[\w-]{20,}\.[\w-]{20,}\.|[Bb]earer\s+[\w.-]{20,}|X-Amz-Signature=")

_origin = {"client": "agent", "surface": "mcp"}
_token_id = None
_token = {"value": None, "until": 0.0}
_http = requests.Session()  # one connection reused: no new TLS handshake per call
_pages = {}  # log id -> its pages, so a write does not list the pages again


class LogbookError(Exception):
    """A call the service refused. `.status`, `.type` (the service's problem type), `.detail`."""

    def __init__(self, status, problem):
        known = isinstance(problem, dict)
        self.status = status
        self.type = problem.get("type") if known else None
        self.detail = str((problem.get("detail") or problem.get("title") or problem) if known else problem)[:500]
        super().__init__(f"{status} {self.type or ''}: {self.detail}")


# ---------- setup ----------
def configure(client, token_id=None, client_version=None, model=None):
    """Call once per kernel. `client`: your own name (claude-code, cursor, ...). `token_id`: the
    persistent token id of obi-sandbox-auth; without it the sandbox's own short-lived token is used."""
    global _origin, _token_id
    _origin = {k: v for k, v in {"client": client, "surface": "mcp", "clientVersion": client_version, "model": model}.items() if v}
    _token_id = token_id
    _token.update(value=None, until=0.0)
    return check()


def check():
    """Proves the setup with one cheap read. Raises with what to do when it is not usable."""
    if not all(PROJECT):
        raise RuntimeError("No project: OBI_VLAB_ID / OBI_PROJECT_ID are not set. Set lb.PROJECT = (vlab_id, project_id).")
    total = call("GET", f"{ENTITYCORE}/research-log", params={"page_size": 1}).json()["pagination"]["total_items"]
    return {"version": VERSION, "environment": ENV, "host": HOST, "vlab_id": PROJECT[0], "project_id": PROJECT[1],
            "user": os.environ.get("OBI_USERNAME"), "client": _origin["client"], "logs_in_project": total}


def token():
    if _token_id is None:
        return os.environ["OBI_ACCESS_TOKEN"]
    if time.time() >= _token["until"]:
        r = _http.post(f"{HOST}/api/auth-manager/v1/access-token", headers={"id": _token_id}, timeout=30)
        if r.status_code >= 400:
            raise LogbookError(r.status_code, "No access token: the token id is not valid any more. Redo the token "
                               "exchange of obi-sandbox-auth, then lb.configure(...) again.")
        data = r.json()["data"]
        _token.update(value=data["access_token"], until=time.time() + data.get("expires_in", 300) - 60)
    return _token["value"]


def key_of(*parts):
    """An Idempotency-Key made from the content: the same call sent again is applied once."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def call(method, url, *, key=None, **kw):
    """One call to the logbook service or EntityCore.

    Sent again only when that cannot apply it twice (a read, or a write with an idempotency key):
    on a network failure and on 429/502/503/504. A 401 gets one new token. Anything else raises.
    """
    headers = {"virtual-lab-id": PROJECT[0], "project-id": PROJECT[1], "x-request-origin": json.dumps(_origin)}
    if key:
        headers["idempotency-key"] = key
    safe = method == "GET" or key is not None
    renewed = False
    for attempt in range(TRIES):
        last = attempt == TRIES - 1
        headers["authorization"] = "Bearer " + token()
        try:
            r = _http.request(method, url, headers=headers, timeout=(10, 60), **kw)
        except (requests.ConnectionError, requests.Timeout) as error:
            if safe and not last:
                time.sleep(min(2**attempt, 8))
                continue
            raise LogbookError(0, f"No answer ({type(error).__name__}). "
                               + ("Call again." if safe else "It may have been applied: look before sending it again.")) from None
        if r.status_code == 401 and not renewed and _token_id is not None:
            renewed = True
            _token.update(value=None, until=0.0)
            continue
        problem = _problem(r)
        busy = r.status_code in RETRY_STATUS or (isinstance(problem, dict) and problem.get("type") in RETRY_TYPES)
        if busy and safe and not last:
            time.sleep(_wait(r, attempt))
            continue
        if r.status_code >= 400:
            if r.status_code == 401:
                problem = ("The token is not valid any more. Do the token exchange of obi-sandbox-auth and "
                           "lb.configure(client, token_id=...); if that fails too, kill-sandbox and start again.")
            raise LogbookError(r.status_code, problem)
        return r
    raise LogbookError(0, "No usable answer.")  # not reached: the last try returns or raises


def _problem(r):
    if r.status_code < 400:
        return None
    try:
        return r.json()
    except ValueError:
        return r.text[:500]


def _wait(r, attempt):
    try:
        return min(float(r.headers.get("retry-after", "")), 30.0)
    except ValueError:
        return min(2**attempt, 8)


def _storage(url):
    """Local platform only: storage signs for localhost:4566, reached from the sandbox at the gateway's name."""
    return url.replace("//localhost:4566", f"//{HOST.split('//')[1]}:4566", 1) if LOCAL else url


def url_of(log_id, project_id=None):
    """The page of the log in the web app: what the user opens."""
    return f"{WEB}/app/virtual-lab/{PROJECT[0]}/{project_id or PROJECT[1]}/logbook/{log_id}"


# ---------- research logs (EntityCore) ----------
def _summary(log):
    return {"id": log["id"], "name": log["name"], "description": log.get("description"),
            "updated_at": log.get("update_date"), "project_id": log["authorized_project_id"],
            "url": url_of(log["id"], log["authorized_project_id"])}


def list_logs(search=None, page_size=20):
    """The logs of the project, last changed first. `search`: words of the name, in order."""
    params = {"page_size": page_size, "order_by": "-update_date"}
    if search:
        words = [re.sub(r"([\\%_])", r"\\\1", word) for word in search.split()]
        params["name__ilike"] = "%" + "%".join(words) + "%"
    return [_summary(log) for log in call("GET", f"{ENTITYCORE}/research-log", params=params).json()["data"]]


def create_log(name, description):
    """Makes a log, unless the project has one with this exact name: then answers that one."""
    name = name.strip()
    if not name or len(name) > 300 or len(description) > 2000:
        raise ValueError("A name of 1 to 300 characters and a description of at most 2000.")

    def existing():
        return next((log for log in list_logs(name, 50) if log["name"].strip().lower() == name.lower()), None)

    found = existing()
    if found:
        return {**found, "already_exists": True}
    try:
        log = call("POST", f"{ENTITYCORE}/research-log", json={"name": name, "description": description}).json()
    except LogbookError as error:
        found = existing() if error.status == 0 else None  # no answer: it may have been made
        if not found:
            raise
        return {**found, "already_exists": True}
    return {**_summary(log), "already_exists": False}


# ---------- pages and text (logbook service) ----------
def list_pages(log_id):
    """The pages in order: id, kind (main or section), title. The first call of a writer makes the main page."""
    pages = [{k: p[k] for k in ("id", "kind", "title", "position")}
             for p in call("GET", f"{LOGBOOK}/research/{log_id}").json()["pages"]]
    _pages[log_id] = pages
    return pages


def _find_page(log_id, section):
    for page in _pages.get(log_id) or []:
        if (section is None and page["kind"] == "main") or (section and page["title"].strip().lower() == section.strip().lower()):
            return page
    return None


def page_of(log_id, section=None):
    """The id of the main page (no section) or of the section page with that title; the section is made if missing."""
    page = _find_page(log_id, section) or (list_pages(log_id) and _find_page(log_id, section))
    if page:
        return page["id"]
    if section is None:
        raise LogbookError(403, "This log has no main page and you may only read it: tell the user.")
    title = section.strip()
    if not 1 <= len(title) <= 300:
        raise ValueError("A section title of 1 to 300 characters.")
    made = call("POST", f"{LOGBOOK}/research/{log_id}/page", json={"title": title, "kind": "section"},
                key=key_of(log_id, title.lower())).json()
    list_pages(log_id)
    return made["id"]


def read(page_id, start=0, limit=40, width=None):
    """Blocks `start` to `start + limit` of a page: index, id, type, rev, markdown.

    `width`: cut each markdown to that many characters, to find a block cheaply. Read without
    `width` the blocks you will replace: a replace needs the whole text.
    """
    blocks = call("GET", f"{LOGBOOK}/page/{page_id}/content").json()["blocks"]
    part = [{"index": start + i, **b} for i, b in enumerate(blocks[start:start + limit])]
    if width:
        part = [{**b, "markdown": b["markdown"] if len(b["markdown"]) <= width else b["markdown"][:width] + "…"} for b in part]
    end = start + len(part)
    return {"total": len(blocks), "next_start": end if end < len(blocks) else None, "blocks": part}


def edit(page_id, ops):
    """Applies 1 to 50 operations in order, all or none:

    {"append": md} | {"insertAfter": id, "markdown": md} | {"insertBefore": id, "markdown": md}
    | {"replace": id, "rev": rev, "markdown": md} | {"delete": id, "rev": rev}
    """
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS:
        raise ValueError(f"1 to {MAX_OPS} operations per call: split it.")
    size = 0
    for op in ops:
        text = op.get("append") or op.get("markdown") or ""
        if "delete" not in op and not text.strip():
            raise ValueError("An operation with no text.")
        if SECRET.search(text):
            raise ValueError("This text holds a token or a signed address. Credentials never go into the log: remove it.")
        size += len(text.encode())
    if size > MAX_MARKDOWN_BYTES:
        raise ValueError("More than 1 MB of markdown: split it into several calls, or save it as a file.")
    r = call("POST", f"{LOGBOOK}/page/{page_id}/content", json={"ops": ops}, key=key_of(page_id, ops))
    return {"page_id": page_id, "blocks": r.json()["blocks"], "already_sent": r.headers.get("idempotent-replayed") == "true"}


def write(log_id, markdown, section=None):
    """Adds an entry at the end of a section page (made if missing), or of the main page with no section."""
    return edit(page_of(log_id, section), [{"append": markdown}])


# ---------- the topic folder ----------
def _manifest(folder):
    path = folder / "manifest.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return {"log_id": data["research_log_id"], "project_id": data["project_id"]}
    except (ValueError, KeyError, TypeError):
        raise RuntimeError(f"{path} cannot be read. Do not edit or delete it: tell the user.") from None


def find_folder(log_id):
    """The folder of the log in the sandbox, or None."""
    for path in sorted(HOME.glob("*/manifest.json")):
        try:
            if _manifest(path.parent)["log_id"] == log_id:
                return path.parent
        except RuntimeError:
            continue  # another topic's broken manifest does not stop this log
    return None


def open_folder(log_id, topic=None, adopt=False):
    """The log's folder: the one it has, or a new /home/jovyan/<topic>/ with plots/, results/, code/.

    `adopt=True` only after the user said a folder with no manifest holds this log's work.
    """
    folder = find_folder(log_id)
    if folder:
        return folder
    if topic is None:
        raise LookupError("This log has no folder yet: call again with topic='<kebab-case topic>'.")
    if not TOPIC.fullmatch(topic):
        raise ValueError("A topic is kebab-case: lower-case letters, digits, '-' and '.', 2 to 63 characters.")
    folder = HOME / topic
    if _manifest(folder):
        raise FileExistsError(f"{folder} belongs to another research log: choose a more specific topic.")
    if folder.exists() and any(folder.iterdir()) and not adopt:
        raise FileExistsError(f"{folder} exists with no manifest. Ask the user whether it holds this log's work; "
                              "only on a yes, call again with adopt=True.")
    for sub in ("plots", "results", "code"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    _write_whole(folder / "manifest.json", json.dumps(
        {"version": 1, "research_log_id": log_id, "virtual_lab_id": PROJECT[0], "project_id": PROJECT[1]}).encode())
    return folder


def _write_whole(path, data):
    """Never leaves half a file: written beside it, then moved over it."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def open_log(log_id, topic=None):
    """Everything a session needs of a log, in one call: its url, folder, pages and saved files."""
    folder = find_folder(log_id) or (open_folder(log_id, topic) if topic else None)
    return {"url": url_of(log_id), "folder": str(folder) if folder else None,
            "next": None if folder else "No folder yet: open_log(log_id, topic='<kebab-case topic>').",
            "pages": list_pages(log_id), "files": list_files(log_id)}


# ---------- files (the log's files, in EntityCore) ----------
def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _split_saved(name):
    """plots/rate.3fa9c1d2e4b7.png -> (plots/rate.png, 3fa9c1d2e4b7). No hash part: (name, None)."""
    match = re.fullmatch(rf"(.*?)\.([0-9a-f]{{{HASH_LENGTH}}})(\.[^./]*)?", name)
    return (match[1] + (match[3] or ""), match[2]) if match else (name, None)


def save_file(log_id, path):
    """Saves a file of the log's folder to the log. Answers its saved name: use that exact name in the entry.

    Save only after the run that writes the file has ended. The same content saved again uploads nothing.
    """
    path = pathlib.Path(path).resolve()
    folder = find_folder(log_id)
    if folder is None:
        raise LookupError("This log has no folder yet: open_folder(log_id, topic=...) first.")
    if folder not in path.parents:
        raise ValueError(f"Only a file inside {folder} is saved to this log.")
    rel = path.relative_to(folder)
    if rel.name == "manifest.json" or rel.name.endswith(".part"):
        raise ValueError(f"{rel.name} is never saved.")
    if _manifest(folder)["project_id"] != PROJECT[1]:
        raise PermissionError(f"This log is in project {_manifest(folder)['project_id']}, not the one you work in. "
                              "Ask the user, then set lb.PROJECT to that project.")
    if not path.is_file():
        raise FileNotFoundError(f"{path} is not a file.")
    before = path.stat()
    if before.st_size > MAX_FILE_BYTES:
        raise ValueError("A saved file is at most 5 GiB.")
    body = {"name": path.name, "size": before.st_size, "sha256": _sha256(path)}
    if rel.parent != pathlib.Path("."):
        body["folder"] = rel.parent.as_posix()
    changed = RuntimeError(f"{rel} changed while it was being saved: a run is still writing it. "
                           "Wait until it has ended, then save it again.")
    if path.stat().st_mtime_ns != before.st_mtime_ns:
        raise changed
    answer = call("POST", f"{LOGBOOK}/research/{log_id}/upload", json=body, key=key_of(log_id, body)).json()
    upload = answer["upload"]
    for attempt in range(3 if upload else 0):
        try:
            with path.open("rb") as f:
                put = requests.put(_storage(upload["url"]), data=f, headers=upload["headers"], timeout=(10, 3600))
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 2:
                raise LogbookError(0, f"Storage did not answer. Save {rel} again: it is safe.") from None
            time.sleep(2**attempt)
            continue
        if put.status_code in (200, 412):  # 412: these very bytes were saved in between
            break
        if put.status_code == 400 or path.stat().st_mtime_ns != before.st_mtime_ns:
            raise changed  # storage takes only the bytes of the hash it signed
        if put.status_code < 500 or attempt == 2:
            raise LogbookError(put.status_code, f"Storage refused {rel}: {put.text[:300]}")
        time.sleep(2**attempt)
    return {"name": answer["path"], "size": before.st_size, "already_saved": upload is None, "url": url_of(log_id)}


def save_and_show(log_id, path, caption, section="Results"):
    """Saves a file and adds the entry that shows it, under `section`, with `caption` saying what it shows."""
    if not caption.strip():
        raise ValueError("Say in the caption what the file shows.")
    saved = save_file(log_id, path)
    label = pathlib.Path(path).name
    if pathlib.Path(path).suffix.lower() in IMAGES:
        markdown = f"![{caption.strip()}]({saved['name']})"
    else:
        markdown = f"::file[{label}]{{path={saved['name']}}}\n\n{caption.strip()}"
    return {**saved, "entry": write(log_id, markdown, section)}


def _files_folder(log_id):
    log = call("GET", f"{ENTITYCORE}/research-log/{log_id}").json()
    return next((a["id"] for a in log.get("assets", []) if a.get("label") == "research_log_files"
                 and a.get("is_directory") and a.get("status") == "created"), None)


def list_files(log_id):
    """The files saved to the log, a colleague's too: name, local_name, size, newest, in_folder."""
    assets = _files_folder(log_id)
    if assets is None:
        return []
    listing = call("GET", f"{ENTITYCORE}/research-log/{log_id}/assets/{assets}/list").json()["files"]
    folder = find_folder(log_id)
    files = [{"name": f["name"], "local_name": _split_saved(f["name"])[0], "size": f["size"],
              "last_modified": f["last_modified"]} for f in listing.values()]
    latest = {}
    for f in files:
        latest[f["local_name"]] = max(latest.get(f["local_name"], ""), f["last_modified"])
    for f in files:
        f["newest"] = f["last_modified"] == latest[f["local_name"]]
        f["in_folder"] = bool(folder and (folder / f["local_name"]).is_file())
    return sorted(files, key=lambda f: f["name"])


def fetch_file(log_id, name, path=None, overwrite=False):
    """Copies a saved file into the log's folder: plots/rate.<hash>.png goes to plots/rate.png.

    Nothing is downloaded when that file is there already. A different file at the target is kept
    unless `overwrite=True`.
    """
    folder = find_folder(log_id)
    if folder is None:
        raise LookupError("This log has no folder yet: open_folder(log_id, topic=...) first.")
    local, wanted = _split_saved(name)
    target = pathlib.Path(path).resolve() if path else folder / local
    if folder not in target.parents or target.name == "manifest.json":
        raise ValueError(f"A copy goes only inside {folder}.")
    if target.is_file():
        if wanted and _sha256(target).startswith(wanted):
            return {"name": name, "path": str(target), "size": target.stat().st_size, "already_there": True}
        if not overwrite:
            raise FileExistsError(f"{target} holds other content. Give another path, or overwrite=True if the user agrees.")
    assets = _files_folder(log_id)
    if assets is None:
        raise FileNotFoundError(f"{name} is not saved in this log: see list_files(log_id).")
    try:
        found = call("GET", f"{ENTITYCORE}/research-log/{log_id}/assets/{assets}/download",
                     params={"asset_path": name}, allow_redirects=False)
    except LogbookError as error:
        if error.status == 404:
            raise FileNotFoundError(f"{name} is not saved in this log: see list_files(log_id).") from None
        raise
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    try:
        with requests.get(_storage(found.headers["location"]), stream=True, timeout=(10, 600)) as r:
            if r.status_code == 404:  # EntityCore redirects without looking: storage is the one that knows
                raise FileNotFoundError(f"{name} is not saved in this log: see list_files(log_id).")
            if r.status_code >= 400:
                raise LogbookError(r.status_code, f"Storage refused the download of {name}.")
            with part.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    digest.update(chunk)
                    f.write(chunk)
        if wanted and not digest.hexdigest().startswith(wanted):
            raise LogbookError(0, f"{name} arrived damaged. Fetch it again.")
        os.replace(part, target)
    except (requests.ConnectionError, requests.Timeout):
        raise LogbookError(0, f"The download of {name} broke off. Fetch it again.") from None
    finally:
        part.unlink(missing_ok=True)
    return {"name": name, "path": str(target), "size": target.stat().st_size, "already_there": False}


def _selfcheck():
    assert key_of("a", [1]) == key_of("a", [1]) != key_of("a", [2])
    assert _split_saved("plots/rate.3fa9c1d2e4b7.png") == ("plots/rate.png", "3fa9c1d2e4b7")
    assert _split_saved("notes.3fa9c1d2e4b7") == ("notes", "3fa9c1d2e4b7")
    assert _split_saved("a.tar.3fa9c1d2e4b7.gz") == ("a.tar.gz", "3fa9c1d2e4b7")
    assert _split_saved("plain.png") == ("plain.png", None)
    assert TOPIC.fullmatch("nav1.6-fitting") and not TOPIC.fullmatch("../x") and not TOPIC.fullmatch("Up")
    assert SECRET.search("Authorization: Bearer abcdefghijklmnopqrstuvwxyz") and not SECRET.search("rate 4.2 Hz")
    for bad in ([], [{"append": " "}], [{"append": "x"}] * (MAX_OPS + 1), [{"append": "eyJ" + "a" * 24 + "." + "b" * 24 + ".c"}]):
        try:
            edit("page", bad)
        except ValueError:
            continue
        raise AssertionError(f"edit accepted {str(bad)[:40]}")
    print("obi_logbook", VERSION, "self-check ok")


if __name__ == "__main__":
    _selfcheck()
