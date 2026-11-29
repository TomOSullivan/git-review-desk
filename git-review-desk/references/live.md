# Run a guided review

Use the local host where the reader will open the desk. Python 3.11+ is sufficient; the scripts need no packages, account, or network access beyond loopback. Run from the skill directory, substituting real artifact paths. Keep the patch, report, state, and startup receipt outside the skill directory in the session's artifact folder.

## Start and guide

1. Publish a validated report into a **new** session state. Then start the managed service with a bounded lifetime. Share the URL only after the `READY` receipt; include the pinned revision and expiry. The default port is assigned by the OS.
2. Walk through the consequential finding first. Use one short note or cue per useful change of attention. Keep Follow off unless the reader enables it; say what to notice rather than repeating the path.
3. Update commentary and findings by publishing an edited report. For a changed draft, use a fresh patch and matching report. Keep original PR and local draft identifiers distinct.

```text
python -B scripts/live_desk.py --state SESSION/state.json publish --patch PATCH.diff --review REPORT.json
python -B scripts/live_desk.py --state SESSION/state.json serve --seconds 1800 --ready SESSION/ready.json
python -B scripts/live_desk.py --state SESSION/state.json message --text "The fallback is the next decision point."
python -B scripts/live_desk.py --state SESSION/state.json cue --view files --file src/import.py --side new --line 42 --note "Notice what the fallback does to an absent quantity."
python -B scripts/live_desk.py --state SESSION/state.json cue --view review --section checks --note "These are the conditions that would change my recommendation."
python -B scripts/live_desk.py --state SESSION/state.json clear
```

Use the host's managed process facility for `serve`. Run local writes sequentially. Use `--view files --file PATH` for a whole-file cue, or add `--side old|new --line N` to point to exactly one visible line, including context. For Review, `--section` accepts `summary`, `findings`, or `checks`. Clearing the current cue stops it from driving Follow but does not delete the history. A cue for a different patch digest remains readable and cannot jump into the current diff.

In Files, the marked-list button beside Changed files limits the list to files with active recommendations. After the added and removed line totals, the card shows counts by severity, highest first (for example, `1 Critical · 2 Must · 3 Should · 4 Nits`). Severities with no findings are omitted. Files without recommendations show only the added and removed line totals. It combines with path search and leaves the open diff in place. A cue can still open a file outside the filtered list.

## Complete a finding

When a different draft addresses a finding, omit it from the new active report and retain its disposition:

```text
python -B scripts/live_desk.py --state SESSION/state.json publish --patch DRAFT.diff --review DRAFT.json --complete F-01 --from-report-version N --completion-note "Restored the missing guard. Application tests were not run."
```

Use the finding's visible ID in conversation and cue notes, for example “F-01: watch what happens at the exact-stock boundary.” A cue still targets evidence by path, side, and line. For completion, confirm the ID in the previous state's `report.findings`; use `reportVersion`, not the activity `version`, for `N`. The publication validates the new evidence before replacing state. It rejects same-patch completion, stale report versions, and a finding still active under the same explicit ID or the same path and title. The completion retains the original citation and both digests. It is a review disposition, not proof that a test passed.

## Boundaries and handoff

- The browser can read the review and navigate; it cannot publish, run commands, access the repository, or send agent input. Do not expose the service remotely or through a tunnel. Loopback is not user authentication: other processes on the host can read it. Serve private material only when authorized for that environment.
- Do not start a listener implicitly for a standalone export. If the review runs on a different machine or in a sandbox with no reader-visible loopback, hand the authorized patch and report to the reader's host for publication, or deliver the standalone export. Do not present the sandbox's localhost URL as reachable.
- Set a finite lifetime (`--seconds` accepts 1 to 3600); follow the host's process rules for shutdown. At expiry, the page retains the last snapshot and shows Disconnected. State and artifacts stay on disk. Export the final report when useful; the standalone file does not include the activity log or completed-history ledger.
- If publish rejects a report, keep the last valid state. Read the diagnostic, correct the pinned evidence or review, and validate before publishing again. If a cue is rejected, confirm the exact current path/side/line or use a broader cue.
