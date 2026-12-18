"""Client of the OBI research log, for code that runs in the OBI sandbox.

A research log is the shared lab notebook of a project. Its text lives in the logbook service,
as one document of markdown blocks (its main page), with a `## ` heading for each section. A
log made before may also have a page per section. Its list and its saved files live in
EntityCore. This module
makes every call to both, as the signed-in user, so an agent never writes the HTTP calls itself.

Quick start
    The obi-logbook skill installs this file once at /home/jovyan/obi-tools/obi_logbook.py.

        import sys; sys.path.insert(0, "/home/jovyan/obi-tools")
        import obi_logbook as lb

        lb.configure(token_id="<persistent token id>")
        log = lb.create_log("HCN block in CA1", "Does HCN block raise excitability?")
        session = lb.open_log(log["id"], topic="hcn-block-ca1")
        lb.write(log["id"], "Baseline rate is 4.2 Hz, n = 10 cells.", section="Results")
        lb.save_and_show(log["id"], session["folder"] + "/plots/rate.png", "Rate per cell, in Hz.")

Functions
    Set up        configure, check
    Logs          list_logs, create_log, open_log, url_of
    Text          write, read, edit, sections_of, page_of, list_pages
    Files         save_and_show, save_file, list_files, fetch_file
    Entities      find_entities, entity_card
    Topic folder  open_folder, find_folder

What every call guarantees
    A write is applied once. Its idempotency key is a hash of its content, so the same write
    sent again changes nothing.
    A call is repeated only when repeating cannot apply it twice. That means reads, and writes
    that carry an idempotency key, after a network failure or a 429, 502, 503 or 504.
    A 401 gets one new access token, then one more try.
    Text that holds a credential or session plumbing is refused before any call.
    A path is read from the topic folder, never from the kernel's working directory.
    A file is saved or fetched whole or not at all, and only inside the folder of its log.

Errors
    LogbookError   The service refused the call. It has status, type and detail.
    NoAnswer       No usable answer came. A LogbookError with status 0.
    ManifestError  The manifest.json of a topic folder cannot be read. A RuntimeError.
    ValueError, TypeError, LookupError, FileExistsError, FileNotFoundError and PermissionError
    are raised before any call, with a message that says what to do.

Run `python obi_logbook.py` for the offline self-check.
"""

import hashlib
import html
import json
import os
import pathlib
import re
import time

import requests

VERSION = "12"

ENV = os.environ.get("OBI_ENVIRONMENT", "staging")
_ENTITYCORE = {
    "production": "https://cell-a.openbraininstitute.org/api/entitycore",
    "staging": "https://staging.cell-a.openbraininstitute.org/api/entitycore",
}
_WEB = {"production": "https://www.openbraininstitute.org", "staging": "https://staging.openbraininstitute.org"}
ENTITYCORE = (os.environ.get(f"ENTITYSDK_{ENV.upper()}_API_URL") or _ENTITYCORE.get(ENV, _ENTITYCORE["production"])).rstrip("/")
HOST = ENTITYCORE.removesuffix("/api/entitycore")
LOGBOOK = HOST + "/api/logbook/v1"
LOCAL = not HOST.startswith("https://")
WEB = "http://localhost:5173" if LOCAL else _WEB.get(ENV, _WEB["production"])
HOME = pathlib.Path("/home/jovyan")

WORKSPACE = (os.environ.get("OBI_VLAB_ID"), os.environ.get("OBI_PROJECT_ID"))

MAX_OPS = 50
MAX_MARKDOWN_BYTES = 1_048_576
# A section is a level 2 heading of the main page; the log's title, when the web app made the
# log, is the level 1 heading at its top.
SECTION_LEVEL = 2
HEADING = re.compile(r"(#{1,6})\s+(.*?)\s*")
# A `# ` or `## ` line of an entry, outside a code block: it would start a section of its own.
SECTION_LINE = re.compile(r"^ {0,3}#{1,2}(?:[ \t]|$)", re.MULTILINE)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[ \t]*$|\Z)", re.MULTILINE | re.DOTALL)
KEY_REUSED = "idempotency-key-reused"
MAX_FILE_BYTES = 5 * 1024**3
SAVED_NAME_HASH_LENGTH = 12
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
TRIES = 5
UPLOAD_TRIES = 3
RETRY_STATUS = {429, 502, 503, 504}
RETRY_TYPES = {"request-in-progress"}
TOPIC = re.compile(r"[a-z0-9][a-z0-9.-]{1,62}")
ENTITY_TYPE = re.compile(r"[a-z][a-z0-9_]{1,62}")
# The EntityCore types the web app draws a card for, each with the type its card line names (the
# entity picker writes morphology and trace). A card of any other type says "Not in this catalogue".
CARD_TYPES = {type: type for type in (
    "analysis_notebook_result", "analysis_notebook_template", "brain_region", "circuit",
    "circuit_extraction_campaign", "circuit_simplification_campaign", "efeature_extraction_campaign",
    "efeature_extraction_result", "em_cell_mesh", "em_synapse_mapping_campaign", "emodel",
    "emodel_optimization_campaign", "emodel_validation_campaign", "emodel_validation_result",
    "experimental_bouton_density", "experimental_neuron_density", "experimental_synapses_per_connection",
    "ion_channel_model", "ion_channel_modeling_campaign", "ion_channel_recording", "memodel",
    "simulatable_extracellular_recording_array", "simulation", "simulation_campaign", "simulation_result",
    "single_neuron_simulation", "single_neuron_synaptome", "single_neuron_synaptome_simulation",
    "skeletonization_campaign",
)} | {"cell_morphology": "morphology", "electrical_cell_recording": "trace"}
CARD_LINE_TYPES = frozenset(CARD_TYPES.values())
CARD = re.compile(r"::entity\[(?:\\.|[^\]\\\n])*\]\{([^}\n]*)\}")
CARD_TYPE = re.compile(r'(?:^|\s)type="?([\w-]+)')
CARD_ID = re.compile(r'(?:^|\s)id="?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"?(?:\s|$)')
SECRET = re.compile(r"eyJ[\w-]{20,}\.[\w-]{20,}\.|[Bb]earer\s+[\w.-]{20,}|X-Amz-Signature=")
PLUMBING = re.compile(
    r"\b(?:HTTP|status(?: code)?|error|answered|returned|responded)\W{1,3}[45]\d\d\b"
    r"|\b[45]\d\d\W{1,3}(?:errors?|status|responses?)\b"
    r"|\b(?:kernel|sandbox|server|pod)s?\b[^.\n]{0,30}\b(?:restart|crash|timed? ?out)"
    r"|\b(?:logbook|MCP|REST|HTTP)\s+(?:API|server|service|tools?)\b"
    r"|\baccess token|\bbearer\b|\bmcp__|\bexecute-(?:python|shell)\b|\bget-sandbox-",
    re.IGNORECASE)
NETWORK = (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError)

# One per kernel (a kernel is one Python process): subagents that each run in a kernel of their
# own show in the web app as separate agents of the same person ("Name (claude-code) 2").
_SESSION = os.urandom(6).hex()
_origin = {"client": "agent", "surface": "mcp", "sessionId": _SESSION}
# The service's limit for each field of X-Request-Origin: a longer name is left out, never cut.
ORIGIN_TEXT_MAX = 64
_token_id = None
_token = {"value": None, "until": 0.0}
_http = requests.Session()
_pages_by_log = {}


class LogbookError(Exception):
    """A call that the logbook service, EntityCore or storage refused.

    Attributes:
        status: The HTTP status of the answer. 0 when no usable answer came.
        type: The problem type of the logbook service, for example "block-changed". None when
            the answer has none.
        detail: What went wrong and what to do, at most 500 characters.
    """

    def __init__(self, status, problem):
        known = isinstance(problem, dict)
        self.status = status
        self.type = problem.get("type") if known else None
        self.detail = str((problem.get("detail") or problem.get("title") or problem) if known else problem)[:500]
        super().__init__(f"{status} {self.type or ''}: {self.detail}")


class NoAnswer(LogbookError):
    """No usable answer came. The network failed, or the bytes that arrived are damaged.

    The message says whether the call is safe to repeat. Its status is 0.
    """

    def __init__(self, detail):
        super().__init__(0, detail)


class ManifestError(RuntimeError):
    """The manifest.json of a topic folder is not valid JSON or lacks its fields."""


def caller():
    """The MCP client that started the run this code is part of.

    The OBI MCP server puts the client's own name (its MCP clientInfo) in the metadata of each
    run request, under `obi_mcp_caller`. It is read from that request, not from the kernel: one
    kernel serves every agent of the user and project, so a name kept in the kernel would be the
    last agent's.

    Returns:
        `{"client": ..., "clientVersion": ...}`, the version only when sent. None outside an
        IPython kernel (a plain script, the self-check) or when the run names no client.
    """
    try:
        from IPython import get_ipython
        metadata = get_ipython().kernel.get_parent().get("metadata")
    except Exception:  # not in an IPython kernel (a plain script, the self-check), or no request
        return None
    return caller_in(metadata)


def caller_in(metadata):
    """Reads the MCP client from the metadata of a run request.

    Args:
        metadata: The request's metadata, as Jupyter gives it. Any shape is accepted.

    Returns:
        `{"client": ..., "clientVersion": ...}` from `obi_mcp_caller`. A field that is not text of
        1 to ORIGIN_TEXT_MAX characters is left out, as the service would refuse it. None when
        there is no usable client name.

    Example:
        >>> caller_in({"obi_mcp_caller": {"client": "cursor", "clientVersion": "3.1"}})
        {'client': 'cursor', 'clientVersion': '3.1'}
    """
    caller = metadata.get("obi_mcp_caller") if isinstance(metadata, dict) else None
    fits = lambda value: isinstance(value, str) and 0 < len(value) <= ORIGIN_TEXT_MAX
    if not isinstance(caller, dict) or not fits(caller.get("client")):
        return None
    return {k: caller[k] for k in ("client", "clientVersion") if fits(caller.get(k))}


def origin():
    """Builds the X-Request-Origin header of the next call.

    The MCP client of this run (`caller`) wins over the one `configure` named, because the
    server read it from the client itself.

    Returns:
        The header's fields. When the caller is another client than `configure`'s, the version
        and model set by `configure` are left out: they describe that other client.
    """
    run_caller = caller()
    if run_caller is None:
        return dict(_origin)
    if run_caller["client"] == _origin["client"]:
        return {**_origin, **run_caller}
    return {**{k: v for k, v in _origin.items() if k not in ("clientVersion", "model")}, **run_caller}


def configure(client=None, token_id=None, client_version=None, model=None):
    """Sets who is calling, gets a lasting token, then proves the setup with `check`.

    Call it once per kernel, before any other function. It does the token exchange of the
    obi-sandbox-auth skill itself: it trades the short-lived OBI_ACCESS_TOKEN for a persistent
    token id, kept in this kernel only, and mints fresh access tokens from it. On a platform with
    no auth-manager, or when auth-manager cannot exchange the token, it uses OBI_ACCESS_TOKEN
    directly.

    Args:
        client: Your own name in lower case, for example "claude-code" or "cursor". The service
            labels your entries with it. Default: the name the OBI MCP server sends with each run
            (your MCP clientInfo), else "agent". A name the server sends wins over this one.
        token_id: A persistent token id you already have from obi-sandbox-auth. Default: the
            client gets one.
        client_version: Your version. Optional.
        model: The model you run on. Optional.

    Returns:
        The answer of `check`.

    Raises:
        RuntimeError: The sandbox has no workspace, or no OBI_ACCESS_TOKEN.
        LogbookError: The sandbox token has expired (kill-sandbox, then set up again), EntityCore
            refuses the token, or EntityCore does not answer.
    """
    global _origin, _token_id
    _origin = {k: v for k, v in {"client": client or "agent", "surface": "mcp", "clientVersion": client_version,
                                 "model": model, "sessionId": _SESSION}.items() if v}
    _token_id = token_id if token_id is not None else _exchange()
    _token.update(value=None, until=0.0)
    return check()


def _exchange():
    """Trades OBI_ACCESS_TOKEN for a persistent token id at auth-manager.

    Returns:
        The token id, or None when OBI_ACCESS_TOKEN is to be used as it is: the platform has no
        auth-manager (404 or no answer), or auth-manager cannot exchange this token. `check`
        then proves that the token works.

    Raises:
        LogbookError: The sandbox token has expired.
    """
    try:
        r = _http.post(f"{HOST}/api/auth-manager/v1/token-exchange", timeout=30,
                       headers={"Authorization": "Bearer " + _sandbox_token()})
    except NETWORK:
        return None
    if r.status_code < 400:
        return r.json()["data"]["id"]
    if "token_not_active" in r.text:
        raise LogbookError(r.status_code, "The sandbox token has expired. Call kill-sandbox, then set up again.")
    return None


def check():
    """Proves that the workspace, the token and the network work, with one small read.

    Returns:
        A dict with version, environment, host, vlab_id, project_id, user, client, token
        ("persistent" after a token exchange, "sandbox" without) and logs_in_project, the
        number of logs the project has.

    Raises:
        RuntimeError: The sandbox has no workspace. Set `lb.WORKSPACE = (vlab_id, project_id)`.
        LogbookError: The token is refused, or EntityCore does not answer.
    """
    if not all(WORKSPACE):
        raise RuntimeError("No workspace: OBI_VLAB_ID / OBI_PROJECT_ID are not set. Set lb.WORKSPACE = (vlab_id, project_id).")
    total = call("GET", f"{ENTITYCORE}/research-log", params={"page_size": 1}).json()["pagination"]["total_items"]
    return {"version": VERSION, "environment": ENV, "host": HOST, "vlab_id": WORKSPACE[0], "project_id": WORKSPACE[1],
            "user": os.environ.get("OBI_USERNAME"), "client": origin()["client"],
            "token": "persistent" if _token_id else "sandbox", "logs_in_project": total}


def token():
    """Returns an access token for the next call.

    With a token id it asks auth-manager for one, and keeps it until a minute before it expires.
    Without a token id it returns OBI_ACCESS_TOKEN.

    Raises:
        RuntimeError: OBI_ACCESS_TOKEN is not set: this is not the OBI sandbox.
        NoAnswer: auth-manager did not answer. Nothing was sent, so calling again is safe.
        LogbookError: auth-manager refuses the token id.
    """
    if _token_id is None:
        return _sandbox_token()
    if time.time() >= _token["until"]:
        try:
            r = _http.post(f"{HOST}/api/auth-manager/v1/access-token", headers={"id": _token_id}, timeout=30)
        except NETWORK as error:
            raise NoAnswer(f"No access token: auth-manager did not answer ({type(error).__name__}). Call again.") from None
        if r.status_code >= 400:
            raise LogbookError(r.status_code, "No access token: the token id is not valid any more. Run "
                               "lb.configure(client=...) again without token_id.")
        data = r.json()["data"]
        _token.update(value=data["access_token"], until=time.time() + data.get("expires_in", 300) - 60)
    return _token["value"]


def _sandbox_token():
    """Returns OBI_ACCESS_TOKEN, the token the OBI sandbox starts with."""
    value = os.environ.get("OBI_ACCESS_TOKEN")
    if not value:
        raise RuntimeError("OBI_ACCESS_TOKEN is not set: run this client in the OBI sandbox ({obi}:execute-python).")
    return value


def key_of(*parts):
    """Returns the idempotency key of a write, a SHA-256 of its content.

    The same parts always give the same key, so the service applies a repeated write once.

    Args:
        *parts: What identifies the write, as JSON values. For example the page id and its
            operations.
    """
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def call(method, url, *, key=None, **kw):
    """Makes one HTTP call to the logbook service or EntityCore, as the user.

    It sends the token, the project and who is calling. It repeats the call up to TRIES times,
    with a growing wait, only when repeating cannot apply it twice. That is a GET, or a write
    with `key`, after a network failure or a 429, 502, 503 or 504. A 401 gets one new token and
    one more try, which does not count as a try.

    Args:
        method: The HTTP method.
        url: The full address.
        key: The idempotency key of a write, from `key_of`. The logbook service requires one on
            every POST.
        **kw: Passed to `requests`, for example `json`, `params` or `allow_redirects`.

    Returns:
        The `requests.Response`, with a status under 400.

    Raises:
        NoAnswer: The network failed on every try. A write without `key` is tried once, and may
            have been applied.
        LogbookError: The service refused the call, or a web page answered in its place (the
            service is not on this platform).
    """
    headers = {"virtual-lab-id": WORKSPACE[0], "project-id": WORKSPACE[1], "x-request-origin": json.dumps(origin())}
    if key:
        headers["idempotency-key"] = key
    safe = method == "GET" or key is not None
    renewed = False
    attempt = 0
    while True:
        last = attempt == TRIES - 1
        headers["authorization"] = "Bearer " + token()
        try:
            r = _http.request(method, url, headers=headers, timeout=(10, 60), **kw)
        except NETWORK as error:
            if safe and not last:
                time.sleep(min(2**attempt, 8))
                attempt += 1
                continue
            raise NoAnswer(f"No answer ({type(error).__name__}). "
                           + ("Call again." if safe else "It may have been applied: look before sending it again.")) from None
        if r.status_code == 401 and not renewed and _token_id is not None:
            renewed = True
            _token.update(value=None, until=0.0)
            continue
        if 200 <= r.status_code < 300 and "text/html" in r.headers.get("content-type", ""):
            # A platform without the service sends its sign-in page, which redirects reach as 200.
            raise LogbookError(r.status_code, f"{url.split('?')[0]} answered a web page, not the service: the "
                               f"research log is not available on {HOST}. Tell the user; never write it another way.")
        problem = _problem(r)
        busy = r.status_code in RETRY_STATUS or (isinstance(problem, dict) and problem.get("type") in RETRY_TYPES)
        if busy and safe and not last:
            time.sleep(_wait(r, attempt))
            attempt += 1
            continue
        if r.status_code >= 400:
            if r.status_code == 401:
                problem = ("The token is not valid any more. Run lb.configure(client=...) again; "
                           "if that fails too, kill-sandbox and start again.")
            raise LogbookError(r.status_code, problem)
        return r


def _problem(r):
    """Returns the body of a refused call, as JSON when it is JSON. None for a status under 400."""
    if r.status_code < 400:
        return None
    try:
        return r.json()
    except ValueError:
        return r.text[:500]


def _wait(r, attempt):
    """Returns the seconds to wait before the next try, from Retry-After or 1, 2, 4, 8."""
    try:
        return min(float(r.headers.get("retry-after", "")), 30.0)
    except ValueError:
        return min(2**attempt, 8)


def _storage(url):
    """Returns the storage address that the sandbox can reach.

    On a local platform, storage signs addresses for localhost:4566. From the sandbox that port
    is on the gateway host. Everywhere else the address is returned as it is.
    """
    return url.replace("//localhost:4566", f"//{HOST.split('//')[1]}:4566", 1) if LOCAL else url


def url_of(log_id, project_id=None):
    """Returns the address of a log in the web app. Give this one to the user.

    Args:
        log_id: The id of the log.
        project_id: The project of the log. Default is the project you work in.
    """
    return f"{WEB}/app/virtual-lab/{WORKSPACE[0]}/{project_id or WORKSPACE[1]}/logbook/{log_id}"


def _summary(log):
    """Returns the fields of an EntityCore research log that a session uses."""
    return {"id": log["id"], "name": log["name"], "description": log.get("description"),
            "updated_at": log.get("update_date"), "project_id": log["authorized_project_id"],
            "url": url_of(log["id"], log["authorized_project_id"])}


def list_logs(search=None, page_size=20):
    """Lists the research logs of the project, last changed first.

    Args:
        search: Words of the name, in order. "hcn block" finds "HCN channel block in CA1".
        page_size: How many logs at most, 1 to 50. A value out of that range is brought into it.

    Returns:
        A list of dicts with id, name, description, updated_at, project_id and url.

    Raises:
        LogbookError: EntityCore refused the call.
    """
    params = {"page_size": max(1, min(int(page_size), 50)), "order_by": "-update_date"}
    if search:
        params["name__ilike"] = _words(search)
    return [_summary(log) for log in call("GET", f"{ENTITYCORE}/research-log", params=params).json()["data"]]


def _words(search):
    """Returns words of a name as an EntityCore name__ilike pattern: the words in order, anything between."""
    return "%" + "%".join(re.sub(r"([\\%_])", r"\\\1", word) for word in search.split()) + "%"


def create_log(name, description):
    """Makes a research log, or returns the log of the project that has this exact name.

    EntityCore has no idempotency key, so the client looks for the name before it creates, and
    again when the create got no answer.

    Args:
        name: The title, 1 to 300 characters.
        description: The scientific question, at most 2000 characters.

    Returns:
        The log as in `list_logs`, plus already_exists.

    Raises:
        ValueError: The name or the description is too long, or the name is empty.
        NoAnswer: The create got no answer and no log has this name.
        LogbookError: EntityCore refused the call.
    """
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
    except NoAnswer:
        found = existing()
        if not found:
            raise
        return {**found, "already_exists": True}
    return {**_summary(log), "already_exists": False}


def list_pages(log_id):
    """Lists the pages of a log, in order.

    The first call by someone who may write makes the main page.

    Args:
        log_id: The id of the log.

    Returns:
        A list of dicts with id, kind, title and position. kind is "main" or "section".

    Raises:
        LogbookError: The service refused the call. 404 means the log is not in this project.
    """
    pages = [{k: p[k] for k in ("id", "kind", "title", "position")}
             for p in call("GET", f"{LOGBOOK}/research/{log_id}").json()["pages"]]
    _pages_by_log[log_id] = pages
    return pages


def _find_page(log_id, section):
    """Returns the listed page of a section, or the main page for no section. None when absent."""
    for page in _pages_by_log.get(log_id) or []:
        if (section is None and page["kind"] == "main") or (section and page["title"].strip().lower() == section.strip().lower()):
            return page
    return None


def page_of(log_id, section=None):
    """Returns the id of the page that holds a section: the main page.

    A log made before sections were headings may have a page with that title: then that page.
    Titles are compared without case. No page is ever made. The pages of a log are listed once
    and kept: nothing makes a section page any more, so the list stays right.

    Args:
        log_id: The id of the log.
        section: The title of a section, for example "Results". None, or "Main" in any case,
            means the main page.

    Returns:
        The page id.

    Raises:
        LogbookError: The service refused the call. 403 means the log has no main page and you
            may only read it.
    """
    if section is not None and section.strip().lower() == "main":
        section = None
    if _find_page(log_id, None) is None:
        list_pages(log_id)
    page = (_find_page(log_id, section) if section else None) or _find_page(log_id, None)
    if page is None:
        raise LogbookError(403, "This log has no main page and you may only read it: tell the user.")
    return page["id"]


def read(page_id, start=0, limit=40, width=None):
    """Reads some blocks of a page.

    The markdown is the text as the service keeps it. An underscore comes back escaped and a
    table comes back aligned again. To change a block, edit the text you read and send it back.

    Args:
        page_id: The id of the page, from `page_of`.
        start: The index of the first block to return.
        limit: How many blocks at most.
        width: Cut each markdown to this many characters. Use it to find a block. Read a block
            without it before you replace it, since a replace needs the whole text.

    Returns:
        A dict with total, next_start and blocks. next_start is None on the last part. Each
        block has index, id, type, rev and markdown.

    Raises:
        LogbookError: The service refused the call. 404 means no such page in this project.
    """
    blocks = call("GET", f"{LOGBOOK}/page/{page_id}/content").json()["blocks"]
    part = [{"index": start + i, **b} for i, b in enumerate(blocks[start:start + limit])]
    if width:
        part = [{**b, "markdown": b["markdown"] if len(b["markdown"]) <= width else b["markdown"][:width] + "…"} for b in part]
    end = start + len(part)
    return {"total": len(blocks), "next_start": end if end < len(blocks) else None, "blocks": part}


def edit(page_id, ops):
    """Applies operations to a page, in order, all or none.

    Args:
        page_id: The id of the page, from `page_of`.
        ops: A list of 1 to 50 operations, with 1 MB of markdown at most in total. Each is one of
            {"append": markdown}
            {"insertAfter": block_id, "markdown": markdown}
            {"insertBefore": block_id, "markdown": markdown}
            {"replace": block_id, "rev": rev, "markdown": markdown}
            {"delete": block_id, "rev": rev}
            block_id and rev come from `read`.

    Returns:
        A dict with page_id, blocks and already_sent. blocks lists the id, type and rev of each
        block written. already_sent is True when this same edit was applied before.

    Raises:
        ValueError: Too many operations, too much text, an empty text, a credential or session
            plumbing in the text, or a card line the web app can't draw. No call is made.
        TypeError: An operation is not a dict, or its markdown is not a string. No call is made.
        LogbookError: The service refused the edit. 409 with type "block-changed" means someone
            changed the block since you read it. 409 "block-missing" means it is gone.
    """
    return _send(page_id, ops, key_of(page_id, ops))


def _check(ops):
    """Raises, before any call, what `edit` refuses: see its Raises."""
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS:
        raise ValueError(f"1 to {MAX_OPS} operations per call: split it.")
    size = 0
    for op in ops:
        if not isinstance(op, dict):
            raise TypeError("Each operation is a dict, for example {'append': markdown}.")
        text = op.get("append") or op.get("markdown") or ""
        if not isinstance(text, str):
            raise TypeError("The markdown of an operation is a string.")
        if "delete" not in op and not text.strip():
            raise ValueError("An operation with no text.")
        _refuse(text)
        size += len(text.encode())
    if size > MAX_MARKDOWN_BYTES:
        raise ValueError("More than 1 MB of markdown: split it into several calls, or save it as a file.")


def _send(page_id, ops, key):
    """Checks the operations, then sends them with that idempotency key. Answers as `edit`."""
    _check(ops)
    r = call("POST", f"{LOGBOOK}/page/{page_id}/content", json={"ops": ops}, key=key)
    return {"page_id": page_id, "blocks": r.json()["blocks"], "already_sent": r.headers.get("idempotent-replayed") == "true"}


def _refuse(text):
    """Raises ValueError when text holds a credential, session plumbing or a card the web app can't draw."""
    for attrs in CARD.findall(text):
        type = CARD_TYPE.search(attrs)
        if type is None or type.group(1) not in CARD_LINE_TYPES or not CARD_ID.search(attrs):
            raise ValueError(f"This card line cannot be drawn ({attrs!r}). Write only the `card` that entity_card "
                             "or find_entities answers, as it is; never write a card line by hand.")
    if SECRET.search(text):
        raise ValueError("This text holds a token or a signed address. Credentials never go into the log: remove it.")
    found = PLUMBING.search(text)
    if found:
        raise ValueError(f"This text is session plumbing ({found.group(0)!r}): it never goes into the log, even "
                         "when the user asks. Tell the user in one line why, and write only the science.")


def _unescape(text):
    """A text the service sent back, as it was written: `\\_` is `_`, `&amp;` is `&`."""
    return re.sub(r"\\(.)", r"\1", html.unescape(text))


def _plain(text):
    """A title in the form two titles are compared in: case and runs of spaces ignored."""
    return " ".join(_unescape(text).split()).lower()


def _heading(block):
    """The level and title of a heading block, or None for any other block."""
    found = HEADING.fullmatch(block["markdown"].strip()) if block.get("type") == "heading" else None
    return (len(found.group(1)), found.group(2)) if found else None


def _place(blocks, section):
    """Finds where a new entry of a section goes in the main page.

    A section is a level 2 heading and runs to the next heading of level 1 or 2. No section means
    the text above the first section (the question and the report), under the log's title when
    the page starts with one.

    Args:
        blocks: The blocks of the main page, each with id, type and markdown.
        section: The title of the section, or None.

    Returns:
        The id of the block to write before, "" to write at the end of the page, or None when
        the page has no such section.
    """
    want = None if section is None else _plain(section)
    inside = want is None
    for index, block in enumerate(blocks):
        head = _heading(block)
        if head is None or head[0] > SECTION_LEVEL or (index == 0 and head[0] == 1):
            continue
        if inside:
            return block["id"]
        inside = head[0] == SECTION_LEVEL and _plain(head[1]) == want
    return "" if inside else None


def sections_of(log_id):
    """Lists the sections of a log, in order: the `## ` headings of its main page, then the
    section pages of a log made before.

    Args:
        log_id: The id of the log.

    Returns:
        A list of titles.

    Raises:
        LogbookError: The service refused the call.
    """
    main = page_of(log_id)
    blocks = call("GET", f"{LOGBOOK}/page/{main}/content").json()["blocks"]
    headings = [_unescape(head[1]) for head in map(_heading, blocks) if head and head[0] == SECTION_LEVEL]
    return headings + [p["title"] for p in _pages_by_log.get(log_id) or [] if p["kind"] == "section"]


def write(log_id, markdown, section=None):
    """Adds an entry at the end of a section of the log.

    The section is a `## ` heading on the main page: the entry goes after the section's last
    block, and a section the page does not have yet is added at the end, with its heading. In a
    log made before, which has a page with that title, the entry goes at the end of that page.
    No section: at the end of the text above the first section.

    The idempotency key is made from the page, the section and the entry, not from where the
    entry lands, so the same entry sent again is applied once even after the section grew.

    Args:
        log_id: The id of the log.
        markdown: The entry. Its own headings are `### ` or smaller: a `## ` would start a section.
        section: The title of the section, for example "Results". None, or "Main" in any case,
            means the text above the sections.

    Returns:
        The answer of `edit`. already_sent is True when this same entry was written before;
        its blocks are then empty.

    Raises:
        ValueError: The entry is empty, too long, or holds a credential or session plumbing, or
            the section title is longer than 300 characters, or the entry has a `# ` or `## `
            line (pass `section=` for a section; inside an entry use `### `). No call is made.
        LogbookError: The service refused the write.
    """
    if SECTION_LINE.search(FENCE.sub("", markdown)):
        raise ValueError("An entry holds no `# ` or `## ` line: a section is written with section=, and an entry's "
                         "own headings are `### ` or smaller.")
    title = " ".join(section.split()) if section is not None and section.strip().lower() != "main" else None
    if title is not None and not 1 <= len(title) <= 300:
        raise ValueError("A section title of 1 to 300 characters.")
    _check([{"append": markdown}])
    page_id = page_of(log_id, title)
    if title is not None and page_id != page_of(log_id):
        ops = [{"append": markdown}]
    else:
        where = _place(call("GET", f"{LOGBOOK}/page/{page_id}/content").json()["blocks"], title)
        ops = ([{"append": f"## {title}\n\n{markdown}"}] if where is None
               else [{"insertBefore": where, "markdown": markdown}] if where else [{"append": markdown}])
    try:
        return _send(page_id, ops, key_of(page_id, title and title.lower(), markdown))
    except LogbookError as error:
        if error.type != KEY_REUSED:
            raise
        return {"page_id": page_id, "blocks": [], "already_sent": True}


def _manifest(folder):
    """Reads the manifest of a topic folder.

    Returns:
        A dict with log_id and project_id, or None when the folder has no manifest.

    Raises:
        ManifestError: The manifest is not valid.
    """
    path = folder / "manifest.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return {"log_id": data["research_log_id"], "project_id": data["project_id"]}
    except (ValueError, KeyError, TypeError):
        raise ManifestError(f"{path} cannot be read. Do not edit or delete it: tell the user.") from None


def find_folder(log_id):
    """Returns the topic folder of a log in the sandbox, or None when it has none.

    The folder is the one under /home/jovyan whose manifest names this log. A folder with a
    manifest that cannot be read belongs to no log.

    Args:
        log_id: The id of the log.
    """
    for path in sorted(HOME.glob("*/manifest.json")):
        try:
            manifest = _manifest(path.parent)
        except ManifestError:
            continue
        if manifest is not None and manifest["log_id"] == log_id:
            return path.parent
    return None


def _in_folder(folder, path):
    """Resolves a path given for a file of a topic folder.

    An absolute path is kept. A relative path is read from the topic folder ("plots/rate.png"),
    or from /home/jovyan when it starts with the folder's name ("hcn-block/plots/rate.png"). The
    kernel's working directory never matters.
    """
    p = pathlib.Path(path).expanduser()
    if not p.is_absolute():
        p = (HOME if p.parts[:1] == (folder.name,) else folder) / p
    return p.resolve()


def open_folder(log_id, topic=None, adopt=False):
    """Returns the topic folder of a log, and makes it when the log has none.

    A new folder is /home/jovyan/<topic>/ with plots/, results/ and code/, and a manifest.json
    that ties it to the log and the project.

    Args:
        log_id: The id of the log.
        topic: The name of a new folder, in kebab-case, 2 to 63 characters. Needed only when the
            log has no folder yet.
        adopt: Take a folder that has files and no manifest. Pass True only after the user said
            that the folder holds the work of this log.

    Returns:
        The folder, a `pathlib.Path`.

    Raises:
        LookupError: The log has no folder and no topic was given.
        ValueError: The topic is not kebab-case.
        FileExistsError: The folder belongs to another log, or it has files and no manifest.
        ManifestError: The manifest of that folder cannot be read.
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
        {"version": 1, "research_log_id": log_id, "virtual_lab_id": WORKSPACE[0], "project_id": WORKSPACE[1]}).encode())
    return folder


def _write_whole(path, data):
    """Writes a file so that a reader sees the old file or the new one, never half of it."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def open_log(log_id, topic=None):
    """Returns what a session needs of a log, with one function call.

    Args:
        log_id: The id of the log.
        topic: The name of a new topic folder, as in `open_folder`. Needed only when the answer
            has folder None.

    Returns:
        A dict with url, folder, next, sections, pages and files. folder is None when the log
        has no folder yet, and next then names the call to make. sections is the answer of
        `sections_of`, pages of `list_pages` and files of `list_files`.

    Raises:
        ValueError, FileExistsError, ManifestError: As in `open_folder`.
        LogbookError: The service refused a call.
    """
    folder = find_folder(log_id) or (open_folder(log_id, topic) if topic else None)
    pages = list_pages(log_id)
    return {"url": url_of(log_id), "folder": str(folder) if folder else None,
            "next": None if folder else "No folder yet: open_log(log_id, topic='<kebab-case topic>').",
            "sections": sections_of(log_id), "pages": pages, "files": list_files(log_id)}


def _sha256(path):
    """Returns the SHA-256 of a file in hex, read 1 MB at a time."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _split_saved(name):
    """Splits a saved name into its name in the folder and its hash.

    "plots/rate.3fa9c1d2e4b7.png" gives ("plots/rate.png", "3fa9c1d2e4b7"). A name with no hash
    gives (name, None).
    """
    match = re.fullmatch(rf"(.*?)\.([0-9a-f]{{{SAVED_NAME_HASH_LENGTH}}})(\.[^./]*)?", name)
    return (match[1] + (match[3] or ""), match[2]) if match else (name, None)


def save_file(log_id, path):
    """Saves a file of the topic folder to the log, where the whole project can open it.

    The service names the file after its content, so plots/rate.png becomes
    plots/rate.3fa9c1d2e4b7.png. A saved file is never replaced. The same content saved again
    uploads nothing, and changed content gets a new name. Save a file only after the run that
    writes it has ended.

    Args:
        log_id: The id of the log.
        path: The file, inside the topic folder of the log. At most 5 GiB. A relative path is
            read from the topic folder: "plots/rate.png".

    Returns:
        A dict with name, size, already_saved and url. Use name, the saved name, in the entry
        that shows the file.

    Raises:
        LookupError: The log has no topic folder yet.
        ValueError: The file is outside the topic folder, is the manifest, or is too large.
        PermissionError: The log is in another project than the one you work in.
        FileNotFoundError: The path is not a file.
        RuntimeError: The file changed while it was being saved.
        NoAnswer: Storage did not answer. Saving again is safe.
        LogbookError: The service or storage refused the file.
    """
    found = find_folder(log_id)
    if found is None:
        raise LookupError("This log has no folder yet: open_folder(log_id, topic=...) first.")
    folder = found.resolve()
    path = _in_folder(folder, path)
    if folder not in path.parents:
        raise ValueError(f"Only a file inside {folder} is saved to this log.")
    rel = path.relative_to(folder)
    if rel.name == "manifest.json" or rel.name.endswith(".part"):
        raise ValueError(f"{rel.name} is never saved.")
    manifest = _manifest(folder)
    if manifest is None or manifest["project_id"] != WORKSPACE[1]:
        owner = manifest["project_id"] if manifest else "unknown"
        raise PermissionError(f"This log is in project {owner}, not the one you work in. "
                              "Ask the user, then set lb.WORKSPACE to that workspace.")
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
    for attempt in range(UPLOAD_TRIES if upload else 0):
        last = attempt == UPLOAD_TRIES - 1
        try:
            with path.open("rb") as f:
                put = requests.put(_storage(upload["url"]), data=f, headers=upload["headers"], timeout=(10, 3600))
        except NETWORK:
            if last:
                raise NoAnswer(f"Storage did not answer. Save {rel} again: it is safe.") from None
            time.sleep(2**attempt)
            continue
        if put.status_code in (200, 412):  # 412: these very bytes were saved in between
            break
        if put.status_code == 400 or path.stat().st_mtime_ns != before.st_mtime_ns:
            raise changed  # storage takes only the bytes of the hash it signed
        if put.status_code < 500 or last:
            raise LogbookError(put.status_code, f"Storage refused {rel}: {put.text[:300]}")
        time.sleep(2**attempt)
    return {"name": answer["path"], "size": before.st_size, "already_saved": upload is None, "url": url_of(log_id)}


def save_and_show(log_id, path, caption, section="Results"):
    """Saves a file and adds the entry that shows it.

    An image becomes a figure with the caption. Any other file becomes a file block, followed
    by the caption. The caption is checked before the upload, so a refused caption saves
    nothing. A name with spaces or brackets is written in the form the service reads back.

    Args:
        log_id: The id of the log.
        path: The file, inside the topic folder of the log, as in `save_file`.
        caption: What the file shows, in scientific terms.
        section: The section that gets the entry, as in `write`.

    Returns:
        The answer of `save_file`, plus entry, the answer of `write`.

    Raises:
        ValueError: The caption is empty, or holds a credential or session plumbing.
        Everything `save_file` and `write` raise.
    """
    caption = caption.strip()
    if not caption:
        raise ValueError("Say in the caption what the file shows.")
    _refuse(caption)
    saved = save_file(log_id, path)
    name = saved["name"]
    if pathlib.Path(name).suffix.lower() in IMAGES:
        markdown = f"![{_label(caption)}]({_src(name)})"
    else:
        label = pathlib.Path(_split_saved(name)[0]).name
        markdown = f"::file[{_label(label)}]{{path={_value(name)}}}\n\n{caption}"
    return {**saved, "entry": write(log_id, markdown, section)}


def _label(text):
    """Returns text as the [label] of a figure or a file block: one line, with \\ and ] escaped."""
    return re.sub(r"[\\\]]", r"\\\g<0>", " ".join(text.split()))


def _src(name):
    """Returns a saved name as the address of a figure, in <...> when it has a space or a bracket."""
    if not re.search(r"[\s<>()\\]", name):
        return name
    return "<" + re.sub(r"[\\<>]", r"\\\g<0>", name) + ">"


def _value(text):
    """Returns text as a directive value, quoted when it has a space, ", } or \\."""
    if not re.search(r'[\s"}\\]', text):
        return text
    return '"' + re.sub(r'[\\"]', r"\\\g<0>", text) + '"'


def _entity_type(type):
    """Returns an EntityCore type in its snake_case form ("cell-morphology" gives "cell_morphology")."""
    type = str(type).strip().lower().replace("-", "_")
    if not ENTITY_TYPE.fullmatch(type):
        raise ValueError(f"{type!r} is not an EntityCore type: use one like circuit, cell_morphology, emodel, memodel.")
    return type


def _card_type(type):
    """Returns the type a card line names for an EntityCore type, or raises when the web app has no card for it."""
    if type not in CARD_TYPES:
        raise ValueError(f"The web app draws no card for a {type}: name it in a sentence instead, or link the "
                         "entity it belongs to (a simulation, a campaign, the model it was built from).")
    return CARD_TYPES[type]


def _card(entity, type=None):
    """Returns an EntityCore entity as the fields a session uses, with the card line that links it.

    type is the one asked for, kept when the answer names none (a brain region).
    """
    type = entity.get("type") or type
    card_type = _card_type(type)
    name = entity.get("name") or entity["id"]
    return {"id": entity["id"], "name": name, "type": type,
            "brain_region": (entity.get("brain_region") or {}).get("name"),
            "species": ((entity.get("subject") or {}).get("species") or {}).get("name"),
            "public": entity.get("authorized_public"),
            "card": f"::entity[{_label(name)}]{{type={card_type} id={entity['id']}}}"}


def find_entities(type, search=None, public=None, page_size=10):
    """Finds entities of the platform (EntityCore) to link in the log, newest first.

    What the web app's "Link entities" picker lists: the public entities and those of the project.

    Args:
        type: The EntityCore type: circuit, cell_morphology, emodel, memodel, ion_channel_model,
            electrical_cell_recording, em_cell_mesh, simulation, ... ("cell-morphology" works too).
        search: Words of the name, in order. "hex0 sub" finds "SSCx hex0 30-cell ... sub-circuit".
        public: True for public entities only, False for the project's only, None for both.
        page_size: How many at most, 1 to 50. A value out of that range is brought into it.

    Returns:
        A list of dicts with id, name, type, brain_region, species, public, and card: the line
        that links the entity, to send with `write` as it is.

    Raises:
        ValueError: The type is not an EntityCore type name, or the web app draws no card for it.
        LogbookError: EntityCore refused the call (404 for a type it does not have).
    """
    type = _entity_type(type)
    _card_type(type)
    params = {"page_size": max(1, min(int(page_size), 50)), "order_by": "-creation_date"}
    if search:
        params["name__ilike"] = _words(search)
    if public is not None:
        params["authorized_public"] = "true" if public else "false"
    rows = call("GET", f"{ENTITYCORE}/{type.replace('_', '-')}", params=params).json()["data"]
    return [_card(row, type) for row in rows]


def entity_card(entity_id, type=None):
    """Returns the card line that links one entity, after checking that the user can read it.

    Use it for an entity whose id you have: one the work used or produced.

    Args:
        entity_id: The EntityCore id.
        type: Its EntityCore type, when you know it. None asks EntityCore (one more call).

    Returns:
        The entity as in `find_entities`, with its card.

    Raises:
        ValueError: The type is not an EntityCore type name, or the web app draws no card for it.
        LogbookError: 404 when there is no such entity or the user cannot read it, 422 for an id
            that is not a UUID.
    """
    if type is None:
        type = call("GET", f"{ENTITYCORE}/entity/{entity_id}").json()["type"]
    type = _entity_type(type)
    _card_type(type)
    return _card(call("GET", f"{ENTITYCORE}/{type.replace('_', '-')}/{entity_id}").json(), type)


def _files_folder(log_id):
    """Returns the id of the EntityCore folder that holds the files of a log, or None."""
    log = call("GET", f"{ENTITYCORE}/research-log/{log_id}").json()
    return next((a["id"] for a in log.get("assets", []) if a.get("label") == "research_log_files"
                 and a.get("is_directory") and a.get("status") == "created"), None)


def list_files(log_id):
    """Lists the files saved to a log, by you and by colleagues.

    Args:
        log_id: The id of the log.

    Returns:
        A list of dicts with name, local_name, size, last_modified, newest and in_folder, sorted
        by name. local_name is the name without its hash. newest is True for the latest version
        of a local_name. in_folder is True when the topic folder has a file at local_name.

    Raises:
        LogbookError: EntityCore refused the call.
    """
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
    """Copies a saved file into the topic folder of its log.

    The bytes are written beside the target, checked against the hash in the saved name, then
    moved into place. Nothing is downloaded when the target already holds that content.

    Args:
        log_id: The id of the log.
        name: The saved name, from `list_files`.
        path: Where the copy goes, inside the topic folder; a relative path is read from it.
            Default is the name without its hash, so plots/rate.3fa9c1d2e4b7.png goes to
            plots/rate.png.
        overwrite: Replace a file at the target that holds other content. Pass True only when
            the user agrees to lose that file.

    Returns:
        A dict with name, path, size and already_there.

    Raises:
        LookupError: The log has no topic folder yet.
        ValueError: The target is outside the topic folder, or is the manifest.
        FileExistsError: The target holds other content and overwrite is False.
        FileNotFoundError: The log has no saved file with this name.
        NoAnswer: The download broke off or arrived damaged. Fetching again is safe.
        LogbookError: EntityCore or storage refused the download.
    """
    topic_folder = find_folder(log_id)
    if topic_folder is None:
        raise LookupError("This log has no folder yet: open_folder(log_id, topic=...) first.")
    folder = topic_folder.resolve()
    local, wanted = _split_saved(name)
    target = _in_folder(folder, path or local)
    if folder not in target.parents or target.name == "manifest.json":
        raise ValueError(f"A copy goes only inside {folder}.")
    if target.is_file():
        if wanted and _sha256(target).startswith(wanted):
            return {"name": name, "path": str(target), "size": target.stat().st_size, "already_there": True}
        if not overwrite:
            raise FileExistsError(f"{target} holds other content. Give another path, or overwrite=True if the user agrees.")
    missing = FileNotFoundError(f"{name} is not saved in this log: see list_files(log_id).")
    assets = _files_folder(log_id)
    if assets is None:
        raise missing
    try:
        found = call("GET", f"{ENTITYCORE}/research-log/{log_id}/assets/{assets}/download",
                     params={"asset_path": name}, allow_redirects=False)
    except LogbookError as error:
        if error.status == 404:
            raise missing from None
        raise
    location = found.headers.get("location")
    if not location:
        raise LogbookError(found.status_code, f"EntityCore gave no storage address for {name}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    try:
        with requests.get(_storage(location), stream=True, timeout=(10, 600)) as r:
            if r.status_code == 404:  # EntityCore redirects without looking: storage is the one that knows
                raise missing
            if r.status_code >= 400:
                raise LogbookError(r.status_code, f"Storage refused the download of {name}.")
            with part.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    digest.update(chunk)
                    f.write(chunk)
        if wanted and not digest.hexdigest().startswith(wanted):
            raise NoAnswer(f"{name} arrived damaged. Fetch it again.")
        os.replace(part, target)
    except NETWORK:
        raise NoAnswer(f"The download of {name} broke off. Fetch it again.") from None
    finally:
        part.unlink(missing_ok=True)
    return {"name": name, "path": str(target), "size": target.stat().st_size, "already_there": False}


def _selfcheck():
    """Checks, with no network, the parts that are easy to break: names, guards and retries."""
    global _http, _token_id
    assert key_of("a", [1]) == key_of("a", [1]) != key_of("a", [2])
    assert _label("Rate [Hz]\nper cell") == "Rate [Hz\\] per cell"
    assert _src("plots/rate.3fa9c1d2e4b7.png") == "plots/rate.3fa9c1d2e4b7.png"
    assert _src("plots/my rate (a).png") == "<plots/my rate (a).png>"
    circuit = {"id": "c1", "name": "CA1 [v2]", "type": "circuit", "brain_region": {"name": "CA1"},
               "subject": {"species": {"name": "Rattus norvegicus"}}, "authorized_public": True}
    assert _card(circuit) == {"id": "c1", "name": "CA1 [v2]", "type": "circuit", "brain_region": "CA1",
                              "species": "Rattus norvegicus", "public": True,
                              "card": "::entity[CA1 [v2\\]]{type=circuit id=c1}"}
    assert _card({"id": "m1", "name": "", "type": "cell_morphology"})["card"] == "::entity[m1]{type=morphology id=m1}"
    assert _card({"id": "r1", "name": "r", "type": "electrical_cell_recording"})["card"].endswith("{type=trace id=r1}")
    assert _entity_type(" Cell-Morphology ") == "cell_morphology" and _words("hex0 a_b") == "%hex0%a\\_b%"
    for bad in ("../circuit", "circuit/x", ""):
        try:
            _entity_type(bad)
        except ValueError:
            continue
        raise AssertionError(f"type {bad!r} accepted")
    assert _value("code/fit.py") == "code/fit.py" and _value('My "data".csv') == '"My \\"data\\".csv"'
    topic = HOME / "hcn-block"
    assert _in_folder(topic, "plots/a.png") == _in_folder(topic, "hcn-block/plots/a.png") == (topic / "plots/a.png").resolve()
    assert _in_folder(topic, "/tmp/a.png") == pathlib.Path("/tmp/a.png").resolve()
    main = {"id": "main-page", "kind": "main", "title": "Main", "position": 0}
    _pages_by_log["log"] = [main, {"id": "old-results", "kind": "section", "title": "Results", "position": 1}]
    assert page_of("log") == page_of("log", " main ") == page_of("log", "Caveats") == "main-page"
    assert page_of("log", " results ") == "old-results"
    del _pages_by_log["log"]
    blocks = [{"id": "title", "type": "heading", "markdown": "# HCN block in CA1"},
              {"id": "q", "type": "paragraph", "markdown": "Does HCN block raise excitability?"},
              {"id": "obj", "type": "heading", "markdown": "## Objective"},
              {"id": "o1", "type": "paragraph", "markdown": "## not a heading block"},
              {"id": "o2", "type": "heading", "markdown": "### Detail"},
              {"id": "inp", "type": "heading", "markdown": "## Inputs &amp; Provenance\\_v2"},
              {"id": "res", "type": "heading", "markdown": "##   Results "}]
    assert _place(blocks, None) == "obj" and _place(blocks[:2], None) == "" and _place([], None) == ""
    assert _place(blocks, " objective ") == "inp"
    assert _place(blocks, "Inputs & Provenance_v2") == "res"
    assert _place(blocks, "RESULTS") == ""
    assert _place(blocks, "Caveats") is None and _place(blocks, "Detail") is None
    assert _place([{"id": "t", "type": "heading", "markdown": "# Notes"}, blocks[2]], "Objective") == ""
    for entry in ("## Methods\n\ntext", "intro\n# Title", "a\n  ##\n"):
        assert SECTION_LINE.search(FENCE.sub("", entry)), entry
    for entry in ("### Control\n\n6.9 µA/cm²", "#hashtag", "```\n## in code\n```\nafter", "~~~py\n# comment\n~~~"):
        assert not SECTION_LINE.search(FENCE.sub("", entry)), entry
    assert SECTION_LINE.search(FENCE.sub("", "```\ncode\n```\n## after"))
    _check([{"append": "x"}])
    try:
        write("log", "## Methods\n\nWe used RK4.", section="Protocol")
        raise AssertionError("a ## line in an entry must be refused")
    except ValueError:
        pass
    assert _split_saved("plots/rate.3fa9c1d2e4b7.png") == ("plots/rate.png", "3fa9c1d2e4b7")
    assert _split_saved("notes.3fa9c1d2e4b7") == ("notes", "3fa9c1d2e4b7")
    assert _split_saved("a.tar.3fa9c1d2e4b7.gz") == ("a.tar.gz", "3fa9c1d2e4b7")
    assert _split_saved("plain.png") == ("plain.png", None)
    assert TOPIC.fullmatch("nav1.6-fitting") and not TOPIC.fullmatch("../x") and not TOPIC.fullmatch("Up")
    assert SECRET.search("Authorization: Bearer abcdefghijklmnopqrstuvwxyz") and not SECRET.search("rate 4.2 Hz")
    for bad in ("The logbook API answered 503 twice", "HTTP 503", "the kernel restarted", "access token for a rerun",
                "status code 401", "502 errors", "use mcp__obi__execute-python"):
        assert PLUMBING.search(bad), bad
    for science in ("Threshold 6.9 µA/cm² at 503 ms", "gNa 120 mS/cm², 6.3 °C, dt = 0.005 ms", "n = 404 cells",
                    "Hodgkin & Huxley 1952, J Physiol 117:500", "rest at -65 mV, peak +35 mV"):
        assert not PLUMBING.search(science), science
    uuid = "0b0e7a52-6f1e-4c55-9d1c-3a4f3c2f7f10"
    assert _card({"type": "cell_morphology", "id": uuid, "name": "L5 [TPC]"})["card"] == \
        f"::entity[L5 [TPC\\]]{{type=morphology id={uuid}}}"
    _refuse(f"Used:\n\n::entity[Sim]{{type=simulation id={uuid}}}\n::entity[A]{{type=trace id={uuid}}}")
    for bad in ("task_config", "research_log", "subject"):
        try:
            _card({"type": bad, "id": uuid})
        except ValueError:
            continue
        raise AssertionError(f"card of type {bad!r} accepted")
    for bad in (f"::entity[x]{{type=cell_morphology id={uuid}}}", f"::entity[x]{{type=task_config id={uuid}}}",
                "::entity[x]{type=circuit id=42}", f"::entity[x]{{id={uuid}}}"):
        try:
            _refuse(bad)
        except ValueError:
            continue
        raise AssertionError(f"card line {bad!r} accepted")
    for bad in ([], [{"append": " "}], [{"append": "x"}] * (MAX_OPS + 1), [{"append": "eyJ" + "a" * 24 + "." + "b" * 24 + ".c"}]):
        try:
            edit("page", bad)
        except ValueError:
            continue
        raise AssertionError(f"edit accepted {str(bad)[:40]}")

    class Answer:
        def __init__(self, status, content_type="application/json", text="", body=None):
            self.status_code, self.text, self.body = status, text, body
            self.headers = {"retry-after": "0", "content-type": content_type}

        def json(self):
            if self.body is not None:
                return self.body
            return {"data": {"access_token": "t", "expires_in": 3600, "id": "token-id"}, "type": "x"}

    class Network:
        """Fakes the network: each call gets the next answer, or raises it when it is an error."""

        def __init__(self, *answers, posts=()):
            self.queue, self.sent, self.posts, self.bodies = list(answers), [], list(posts), []

        def request(self, *args, **kw):
            self.sent.append(args)
            self.bodies.append(kw.get("json"))
            answer = self.queue.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer if isinstance(answer, Answer) else Answer(answer)

        def post(self, *args, **kw):
            answer = self.posts.pop(0) if self.posts else Answer(200)
            if isinstance(answer, Exception):
                raise answer
            return answer

    def refused(*answers, method="GET", error=LogbookError):
        """Returns the calls sent when `call` raised `error`, as it must."""
        global _http
        _http = Network(*answers)
        try:
            call(method, "u")
        except error:
            return len(_http.sent)
        raise AssertionError(f"no {error.__name__} for {answers}")

    global caller, _origin
    assert caller() is None and origin() == _origin
    assert caller_in({"obi_mcp_caller": {"client": "cursor", "clientVersion": "3"}}) == {"client": "cursor", "clientVersion": "3"}
    assert caller_in({"obi_mcp_caller": {"client": "codex", "clientVersion": 7}}) == {"client": "codex"}
    assert caller_in({"obi_mcp_caller": {"client": "x" * 65}}) is None and caller_in({}) is None and caller_in(None) is None
    real_caller, real_origin = caller, _origin
    _origin = {"client": "claude-code", "surface": "mcp", "clientVersion": "2", "model": "m", "sessionId": "s"}
    caller = lambda: {"client": "claude-code", "clientVersion": "3"}
    assert origin() == {**_origin, "clientVersion": "3"}
    caller = lambda: {"client": "cursor"}
    assert origin() == {"client": "cursor", "surface": "mcp", "sessionId": "s"}
    caller, _origin = real_caller, real_origin
    real = _http, time.sleep, _token_id, os.environ.get("OBI_ACCESS_TOKEN")
    time.sleep, _token_id = (lambda s: None), "id"
    os.environ.setdefault("OBI_ACCESS_TOKEN", "sandbox-token")
    try:
        _http = Network(posts=[Answer(200), Answer(404), requests.ConnectionError(),
                               Answer(400, text="creating a new session is needed"), Answer(502)])
        assert [_exchange() for _ in range(5)] == ["token-id", None, None, None, None]
        _http = Network(posts=[Answer(400, text="token_not_active")])
        try:
            _exchange()
        except LogbookError as expired:
            assert "expired" in expired.detail
        else:
            raise AssertionError("an expired sandbox token was accepted")
        _http = Network(*[503] * (TRIES - 1), 401, 200)
        assert call("GET", "u").status_code == 200 and len(_http.sent) == TRIES + 1
        assert refused(*[503] * TRIES) == TRIES
        assert refused(requests.ConnectionError(), method="POST", error=NoAnswer) == 1
        assert refused(requests.exceptions.ChunkedEncodingError(), method="POST", error=NoAnswer) == 1
        assert refused(Answer(200, "text/html; charset=utf-8")) == 1
        _http = Network(requests.ConnectionError(), 200)
        assert call("POST", "u", key="k" * 8).status_code == 200 and len(_http.sent) == 2
        _pages_by_log["log"] = [main]
        page = Answer(200, body={"blocks": blocks})
        stored = Answer(200, body={"blocks": []})
        for section, op in ((None, {"insertBefore": "obj", "markdown": "Rate 4.2 Hz."}),
                            ("Objective", {"insertBefore": "inp", "markdown": "Rate 4.2 Hz."}),
                            ("Results", {"append": "Rate 4.2 Hz."}),
                            ("Caveats", {"append": "## Caveats\n\nRate 4.2 Hz."})):
            _http = Network(page, stored)
            assert write("log", "Rate 4.2 Hz.", section)["already_sent"] is False
            assert _http.bodies[-1] == {"ops": [op]}, (section, _http.bodies[-1])
        _http = Network(page, Answer(422, body={"type": KEY_REUSED, "detail": "used for a different request"}))
        assert write("log", "Rate 4.2 Hz.", "Caveats") == {"page_id": "main-page", "blocks": [], "already_sent": True}
        _http = Network(page, Answer(422, body={"type": "validation", "detail": "bad"}))
        try:
            write("log", "Rate 4.2 Hz.", "Caveats")
        except LogbookError as refused_write:
            assert refused_write.status == 422
        else:
            raise AssertionError("a refused write was taken as already sent")
        _pages_by_log["log"] = [main, {"id": "old-results", "kind": "section", "title": "Results", "position": 1}]
        _http = Network(stored)
        write("log", "Rate 4.2 Hz.", "results")
        assert _http.bodies == [{"ops": [{"append": "Rate 4.2 Hz."}]}] and _http.sent[0][1].endswith("/page/old-results/content")
        _http = Network(page)
        assert sections_of("log") == ["Objective", "Inputs & Provenance_v2", "Results", "Results"]
        del _pages_by_log["log"]
    finally:
        _http, time.sleep, _token_id = real[:3]
        if real[3] is None:
            del os.environ["OBI_ACCESS_TOKEN"]
        _token.update(value=None, until=0.0)
    print("obi_logbook", VERSION, "self-check ok")


if __name__ == "__main__":
    _selfcheck()
