#!/usr/bin/env python
import argparse
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
import render

MAX_STATE = 16 * 1024 * 1024
ACTIVITY_LIMIT = 24
COMPLETION_LIMIT = 100


def read_json(path, limit):
    return json.loads(render.read(path, limit).decode("utf-8-sig"))


def read_state(path):
    state = read_json(path, MAX_STATE)
    if not isinstance(state, dict) or not {"version", "reportVersion", "report", "cue"} <= state.keys():
        raise ValueError("Not a Cold Read live state file")
    return state


def write_state(path, state):
    data = json.dumps(state, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    if len(data) > MAX_STATE:
        raise ValueError("Live state exceeds its byte limit")
    return atomic_write(path, data)


def atomic_write(path, contents):
    # One local editor issues commands sequentially. Readers see only complete versions.
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".cold-read-", dir=path.parent)
    pending = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(contents)
        for attempt in range(5):
            try:
                os.replace(pending, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.03)
    finally:
        pending.unlink(missing_ok=True)
    print(f"WROTE {path.resolve().as_posix()}", flush=True)


def activities(state):
    """Read both the dock format and the demo's previous single-cue format."""
    if "activity" in state:
        return state["activity"]
    cue = state.get("cue")
    return [{"id": cue["id"], "kind": "cue", "cue": cue}] if cue else []


def add_activity(state, kind, **fields):
    entry = {"id": state["version"], "kind": kind, **fields}
    state["activity"] = (activities(state) + [entry])[-ACTIVITY_LIMIT:]


def publish(args):
    report = render.build(render.read(args.patch, 2_097_152), read_json(args.review, 262_144))
    old = read_state(args.state) if args.state.exists() else None
    version = old["version"] + 1 if old else 1
    cue = old["cue"] if old and old["report"]["digest"] == report["digest"] else None
    state = {"version": version, "reportVersion": version, "report": report, "cue": cue,
             "activity": activities(old) if old else [], "completed": old.get("completed", []) if old else []}
    if args.complete:
        if not old or args.from_report_version != old["reportVersion"]:
            raise ValueError("Completion must name the currently published report version")
        prior = old["report"]
        if report["digest"] == prior["digest"]:
            raise ValueError("Completion requires a different draft patch")
        finding = next((f for f in prior["findings"] if f["id"] == args.complete), None)
        if finding is None:
            raise ValueError("Finding was not in the previous active report")
        stable = render.is_finding_id(finding["id"])
        if any((stable and f["id"] == finding["id"]) or
               (f["file"], f["title"]) == (finding["file"], finding["title"])
               for f in report["findings"]):
            raise ValueError("Finding is still active in the new report")
        if len(state["completed"]) >= COMPLETION_LIMIT:
            raise ValueError("Completion history is full; save this session and start a new one")
        note = render.string(args.completion_note, 300).strip()
        state["completed"].append({"id": version, "finding": finding, "note": note,
                                   "sourceDigest": prior["digest"], "draftDigest": report["digest"]})
        label = f"{finding['id']} · {finding['title']}" if stable else finding["title"]
        add_activity(state, "completion", text=label, detail=note)
    write_state(args.state, state)
    print(f"PUBLISHED {version} | patch {report['digest'][:12]} | {len(report['files'])} files")


def cue(args):
    state = read_state(args.state)
    report = state["report"]
    if args.line is not None and (args.line < 1 or not args.path):
        raise ValueError("A line cue needs an exact patch path and a positive line number")
    if args.path and args.view != "files":
        raise ValueError("Use --view files for a file or line cue")
    if args.view == "files" and (not args.path or args.section):
        raise ValueError("A Files cue needs --file; --section is for Review")
    state["version"] += 1
    target = {"id": state["version"], "digest": report["digest"], "view": args.view,
              "note": render.string(args.note, 300).strip()}
    if args.view == "review":
        section = args.section or "summary"
        if section == "checks" and not any(report[k] for k in ("beforeApproval", "checked", "notChecked")):
            raise ValueError("This review has no decision checks")
        target.update(section=section, label={"summary": "Review · Summary", "checks": "Review · Decision checks",
                                             "findings": "Review · Findings"}[section])
    else:
        file = next((file for file in report["files"] if file["path"] == args.path), None)
        if file is None:
            raise ValueError("No such file in the published patch")
        target.update(fileId=file["id"], label=file["path"])
        if args.line is not None:
            rows = [row for row in file["rows"] if row.get(args.side) == args.line]
            if len(rows) != 1:
                raise ValueError("Focus must resolve to one visible line in the published diff")
            target.update(anchor=rows[0]["id"], label=f"{file['path']}:{args.line}" +
                          (" (old)" if args.side == "old" else ""))
    add_activity(state, "cue", cue=target)
    state["cue"] = target
    write_state(args.state, state)
    print(f"FOCUS {target['id']} | {target['label']}")


def clear(args):
    state = read_state(args.state)
    state["activity"] = activities(state)
    state["version"] += 1
    state["cue"] = None
    write_state(args.state, state)


def message(args):
    state = read_state(args.state)
    state["version"] += 1
    add_activity(state, "message", text=render.string(args.text, 300).strip())
    write_state(args.state, state)
    print(f"MESSAGE {state['version']}")


class DeskServer(ThreadingHTTPServer):
    daemon_threads = True
    timeout = 0.5

    def __init__(self, address, state):
        self.state_path = state
        self.cache_key = None
        self.cache_lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(12)
        self.live = [(HERE.parent / "assets" / name).read_text(encoding="utf-8") for name in ("live.css", "live.html", "live.js")]
        super().__init__(address, DeskRequest)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}"

    def snapshot(self):
        with self.cache_lock:
            stat = self.state_path.stat()
            key = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if key != self.cache_key:
                raw = render.read(self.state_path, MAX_STATE)
                state = json.loads(raw)
                self.cached = (state, raw, f'"desk-{state["version"]}"')
                self.cache_key = key
            return self.cached

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            request.settimeout(4)
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class DeskRequest(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def response(self, status, body=b"", content_type="text/plain; charset=utf-8", etag=None):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if etag:
            self.send_header("ETag", etag)
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def do_GET(self):
        server = self.server
        origins = self.headers.get_all("Origin", [])
        site = self.headers.get("Sec-Fetch-Site")
        if (self.headers.get_all("Host", []) != [server.host]
                or any(origin != server.url for origin in origins)
                or site not in (None, "none", "same-origin")):
            self.response(403, b"Local desk, same origin only.\n")
            return
        if self.path not in ("/", "/state.json"):
            self.response(404, b"No such desk route.\n")
            return
        try:
            state, raw, etag = server.snapshot()
            if self.path == "/state.json":
                if self.headers.get("If-None-Match") == etag:
                    self.response(304, etag=etag)
                else:
                    self.response(200, raw, "application/json; charset=utf-8", etag=etag)
                return
            css, markup, script = server.live
            boot = f'<template id="live-boot">{int(state["reportVersion"])}</template>'
            page = render.document(state["report"], live=(css, markup + boot, script)).encode("utf-8")
        except (OSError, ValueError, KeyError, TypeError):
            self.response(503, b"Review snapshot unavailable.\n")
            return
        self.response(200, page, "text/html; charset=utf-8")

    do_HEAD = do_GET

    def method_denied(self):
        self.response(405, b"Read-only browser surface.\n")

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = method_denied


def serve(args):
    if not 1 <= args.seconds <= 3600:
        raise ValueError("Choose a lifetime from 1 to 3600 seconds")
    read_state(args.state)
    expires = datetime.now(UTC) + timedelta(seconds=args.seconds)
    deadline = time.monotonic() + args.seconds
    with DeskServer(("127.0.0.1", args.port), args.state) as server:
        if args.ready:
            atomic_write(args.ready, json.dumps({"url": server.url, "expiresUtc": expires.isoformat()},
                                                indent=2).encode("utf-8") + b"\n")
        print(f"READY {server.url}/ | expires {expires.isoformat()}", flush=True)
        while time.monotonic() < deadline:
            server.handle_request()
    print("Desk lifetime ended.", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Publish and point at a bounded, loopback-only Cold Read desk.")
    parser.add_argument("--state", required=True, type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    pub = actions.add_parser("publish")
    pub.add_argument("--patch", required=True, type=Path)
    pub.add_argument("--review", required=True, type=Path)
    pub.add_argument("--complete", metavar="FINDING_ID")
    pub.add_argument("--from-report-version", type=int)
    pub.add_argument("--completion-note")
    pub.set_defaults(run=publish)
    note = actions.add_parser("message")
    note.add_argument("--text", required=True)
    note.set_defaults(run=message)
    point = actions.add_parser("cue")
    point.add_argument("--view", choices=("review", "files"), required=True)
    point.add_argument("--section", choices=("summary", "checks", "findings"))
    point.add_argument("--file", dest="path")
    point.add_argument("--side", choices=("new", "old"), default="new")
    point.add_argument("--line", type=int)
    point.add_argument("--note", required=True)
    point.set_defaults(run=cue)
    reset = actions.add_parser("clear")
    reset.set_defaults(run=clear)
    start = actions.add_parser("serve")
    start.add_argument("--port", default=0, type=int)
    start.add_argument("--seconds", default=1800, type=int)
    start.add_argument("--ready", type=Path)
    start.set_defaults(run=serve)
    args = parser.parse_args()
    args.state = args.state.resolve()
    if args.action == "publish":
        completion_fields = (args.complete, args.from_report_version, args.completion_note)
        if any(value is not None for value in completion_fields) and any(value is None for value in completion_fields):
            parser.error("--complete, --from-report-version and --completion-note must be used together")
    if args.action == "serve" and args.ready and args.ready.resolve() == args.state:
        parser.error("Ready receipt and state file must be different")
    try:
        args.run(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Cold Read: {error}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
