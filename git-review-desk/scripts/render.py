#!/usr/bin/env python
import argparse
import base64
import hashlib
import html
import json
import re
from pathlib import Path

PRIORITY = ("critical", "must", "should", "nit")
HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*")
QUOTED = r'"(?:[^"\\]|\\.)*"'
ESCAPE = re.compile(rb'\\([0-7]{3}|[abtnvfr"\\])')
ESCAPES = {b"a": b"\a", b"b": b"\b", b"t": b"\t", b"n": b"\n", b"v": b"\v",
           b"f": b"\f", b"r": b"\r", b'"': b'"', b"\\": b"\\"}


def read(path, limit):
    with path.open("rb") as src:
        data = src.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name} exceeds the review bundle size limit")
    return data


def unquote(token):
    if not token.startswith('"'):
        return token
    def decode(match):
        piece = match[1]
        if len(piece) == 3:
            return bytes([int(piece, 8)])
        return ESCAPES[piece]
    return ESCAPE.sub(decode, token[1:-1].encode("utf-8")).decode("utf-8")


def path_from_header(header):
    if header.startswith('"'):
        pair = re.fullmatch(f"({QUOTED}) ({QUOTED})", header)
        if not pair:
            raise ValueError("Could not read the quoted Git path")
        before, after = map(unquote, pair.groups())
    else:
        split = len(header) // 2
        if header[split:split + 1] != " ":
            raise ValueError("Expected a standard Git diff header; capture with --no-renames")
        before, after = header[:split], header[split + 1:]
    if not before.startswith("a/") or after != "b/" + before[2:] or len(before) <= 2:
        raise ValueError("Expected a standard Git diff with a/ and b/ prefixes and no renames")
    return before[2:]


def parse_patch(patch):
    files, paths = [], set()
    current = None
    remaining_old = remaining_new = old = new = 0
    lines = patch.split("\n")
    if lines and not lines[-1]:
        lines.pop()
    if len(lines) > 25000:
        raise ValueError("Patch exceeds 25,000 lines; review a smaller range")
    for raw in lines:
        line = raw.removesuffix("\r")
        if line.startswith("diff --git "):
            if remaining_old or remaining_new:
                raise ValueError("A new file began inside an incomplete hunk")
            name = path_from_header(line[len("diff --git "):])
            if name in paths:
                raise ValueError("A path occurs twice; provide one unified patch")
            paths.add(name)
            current = {"id": f"f{len(files) + 1}", "path": name, "rows": [],
                       "plus": 0, "minus": 0, "metadata": []}
            files.append(current)
            continue
        if current is None:
            raise ValueError("Input must be a unified Git diff, not a Git log or email patch")
        rows = current["rows"]
        row = {"id": f'{current["id"]}-r{len(rows) + 1}', "text": line, "kind": "meta"}
        if line == r"\ No newline at end of file":
            rows.append(row)
            continue
        if remaining_old or remaining_new:
            mark = line[:1]
            if mark == " " and remaining_old and remaining_new:
                row.update(kind="context", old=old, new=new)
                old += 1
                new += 1
                remaining_old -= 1
                remaining_new -= 1
            elif mark == "-" and remaining_old:
                row.update(kind="remove", old=old)
                old += 1
                remaining_old -= 1
                current["minus"] += 1
            elif mark == "+" and remaining_new:
                row.update(kind="add", new=new)
                new += 1
                remaining_new -= 1
                current["plus"] += 1
            else:
                raise ValueError(f'Malformed hunk in {current["path"]!r}')
            rows.append(row)
            continue
        if m := HUNK.fullmatch(line):
            old, remaining_old, new, remaining_new = (int(v) if v is not None else 1 for v in m.groups())
            row["kind"] = "hunk"
            rows.append(row)
        elif line.startswith("@@@") or line.startswith("@@"):
            raise ValueError("Combined or malformed hunk; supply one base-to-target diff")
        elif not line.startswith(("index ", "--- ", "+++ ")):
            current["metadata"].append(line)
    if remaining_old or remaining_new:
        raise ValueError("Input ends inside an incomplete hunk")
    return files


def string(value, limit=4000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Missing, empty, or oversized review text")
    return value


def items(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("Invalid review list")
    return value


def is_finding_id(value):
    return isinstance(value, str) and re.fullmatch(r"F-[0-9]{2,4}", value) is not None


def build(raw, report):
    digest = hashlib.sha256(raw).hexdigest()
    if not isinstance(report, dict) or report.get("patchSha256") != digest:
        raise ValueError("Report patchSha256 does not match the supplied patch bytes")
    files = parse_patch(raw.decode("utf-8"))
    lookup = {f["path"]: f for f in files}
    result = {k: string(report.get(k)) for k in ("title", "revision", "summary")}
    if "recommendation" in report:
        result["recommendation"] = string(report["recommendation"], 500)
    result["beforeApproval"] = [string(v, 600) for v in items(report.get("beforeApproval", []), 8)]
    for field in ("checked", "notChecked"):
        result[field] = [string(v) for v in items(report.get(field, []), 30)]
    result.update(digest=digest, files=files, findings=[])
    for note in items(report.get("commentary", []), 100):
        if not isinstance(note, dict) or not isinstance(note.get("file"), str) or note["file"] not in lookup:
            raise ValueError("Commentary refers to a file outside the patch")
        lookup[note["file"]].setdefault("notes", []).append(string(note.get("text")))
    finding_ids = set()
    for n, item in enumerate(items(report.get("findings"), 100), 1):
        if not isinstance(item, dict):
            raise ValueError(f"Finding {n}: expected an object")
        finding_id = item.get("id", f"note{n}")
        if "id" in item and not is_finding_id(finding_id):
            raise ValueError(f"Finding {n}: id must be F- followed by two to four ASCII digits")
        if finding_id in finding_ids:
            raise ValueError(f"Finding {n}: duplicate id {finding_id}")
        finding_ids.add(finding_id)
        finding = {k: string(item.get(k)) for k in
                   ("priority", "title", "file", "side", "evidence", "failure", "remediation")}
        file = lookup.get(finding["file"])
        side, line = finding["side"], item.get("line")
        if not file or finding["priority"] not in PRIORITY or side not in ("old", "new") or type(line) is not int or line < 1:
            raise ValueError(f"Finding {n}: invalid file, priority, side, or line")
        kind = "add" if side == "new" else "remove"
        matches = [r for r in file["rows"] if r["kind"] == kind and r[side] == line
                   and finding["evidence"] in r["text"][1:]]
        if len(matches) != 1:
            raise ValueError(f"Finding {n}: citation does not match exactly one changed line")
        result["findings"].append(dict(finding, id=finding_id, line=line, anchor=matches[0]["id"], fileId=file["id"]))
    result["findings"].sort(key=lambda f: (PRIORITY.index(f["priority"]), f["file"], f["line"]))
    return result


def document(data, *, live=None):
    template = (Path(__file__).resolve().parents[1] / "assets" / "desk.html").read_text(encoding="utf-8")
    if live is not None:
        css, markup, script = live
        for marker, replacement in (
            ("/* LIVE_CSS */", css), ("<!-- LIVE_FOOTER -->", markup), ("/* LIVE_SCRIPT */", script),
            ("base-uri 'none';", "connect-src 'self'; base-uri 'none';"),
        ):
            if template.count(marker) != 1:
                raise ValueError("Review template has no unique live extension slot")
            template = template.replace(marker, replacement, 1)
    if template.count("@@REVIEW_BUNDLE@@") != 1:
        raise ValueError("Review template has no unique data slot")
    for tag in ("style", "script"):
        sections = re.findall(f"<{tag}>(.*?)</{tag}>", template, re.S)
        marker = f"@@{tag.upper()}_HASH@@"
        if len(sections) != 1 or template.count(marker) != 1:
            raise ValueError(f"Review template needs exactly one bundled {tag}")
        digest = base64.b64encode(hashlib.sha256(sections[0].encode("utf-8")).digest()).decode("ascii")
        template = template.replace(marker, digest)
    return template.replace("@@REVIEW_BUNDLE@@", bundle_text(data), 1)


def bundle_text(data):
    return html.escape(json.dumps(data, ensure_ascii=True), quote=False)


def main():
    parser = argparse.ArgumentParser(description="Build a standalone, revision-pinned Git review.")
    for field in ("patch", "review", "out"):
        parser.add_argument("--" + field, type=Path, required=True)
    args = parser.parse_args()
    try:
        data = build(read(args.patch, 2_097_152), json.loads(read(args.review, 262_144).decode("utf-8-sig")))
        result = document(data)
        with args.out.open("x", encoding="utf-8", newline="\n") as output:
            output.write(result)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Review not rendered: {error}\n")
    print(f"WROTE {args.out.resolve().as_posix()}")


if __name__ == "__main__":
    main()
