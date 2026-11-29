# Review report

Supply UTF-8 JSON with `title`, `revision`, `patchSha256`, `summary`, and `findings`. Set `patchSha256` to the lowercase SHA-256 of the exact raw patch bytes. Give the PR/base/head or draft identifier in `revision`. Use `findings: []` when there is no supported finding; it does not mean approval.

Optional fields:

- `recommendation`: one sentence, at most 500 characters. Hold, proceed after named checks, or no blocker found in the reviewed scope.
- `beforeApproval`: up to eight concrete checks, at most 600 characters each. Name what would change the decision.
- `checked`, `notChecked`: arrays of plain strings. Distinguish static inspection from tests that ran; state the relevant gaps.
- `commentary`: array of `{"file": "exact/path", "text": "Useful context specific to this file."}`. Do not repeat findings.

Each finding uses this shape:

```json
{
  "id": "F-01",
  "priority": "must",
  "title": "Exact-stock orders are rejected",
  "file": "orders/reservations.py",
  "side": "new",
  "line": 2,
  "evidence": "if requested >= available:",
  "failure": "An order for exactly the available stock is rejected instead of reserving it and leaving zero.",
  "remediation": "Restore the strict comparison and cover the exact-stock boundary."
}
```

Give each finding an `id` in new reports: uppercase `F-` followed by two to four ASCII digits, such as `F-01`, `F-02`, or `F-100`. Assign it once per review and carry it forward when the same issue is reworded, reprioritized, recited on a moved line, completed, or reopened. Give a different issue a new ID. Within a report, the renderer rejects duplicate or malformed IDs. Older reports without IDs still render with internal positional IDs; do not use those as stable conversation references.

Rank by consequence: `critical` for severe consequences, `must` for a blocker, `should` for a substantive improvement or lower-impact defect, `nit` for a minor issue. Use `new` for an added line and `old` for a removed line. `evidence` is a literal substring of that line, without Git's leading marker. A finding must resolve to exactly one changed line; a live cue may also point to context. If the defect is outside the patch, cite the changed line that causes it. If there is no defensible changed-line anchor, put the concern and the next check in `notChecked`.

The renderer rejects patch/digest mismatches and invalid citations before writing output. It accepts patches up to 2 MiB and 25,000 lines and reports up to 256 KiB with 100 findings. On failure, correct the report against the captured bytes, retry, and open the finished desk to spot-check the decisive citation. The renderer verifies evidence alignment, not diagnosis or test success.
