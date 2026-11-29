# Pin review evidence

| Target | Record and capture |
|---|---|
| Supplied patch | Preserve its exact bytes and record the supplied source and revision. If the revision is unknown, say “supplied patch” and identify its digest; do not invent refs. |
| Pull request | Record the PR identifier and the exact base and head from an authorized source. Use its published diff or reproduce the same comparison from verified objects; identify the merge base when it is the comparison base. Never infer PR contents from a branch name or substitute a local checkout. |
| Commit or branch range | Resolve the comparison base and head to full commit IDs, then diff those pinned objects. State the comparison convention. |
| Working tree | Record the base, HEAD, branch, and scope. Capture tracked staged plus unstaged changes against the chosen base; untracked contents are excluded unless separately authorized. Recheck HEAD and branch around capture. Pin the captured bytes, not a claim that the tree is still unchanged. |

When taking a local Git diff, use standard unified format and prevent executable diff helpers:

```text
git --no-pager --no-optional-locks -c core.quotePath=true diff --no-ext-diff --no-textconv --no-color --no-renames --src-prefix=a/ --dst-prefix=b/ BASE HEAD --
```

Use exact object IDs for `BASE` and `HEAD`; omit `HEAD` to compare the working tree to a chosen `BASE`. Capture stdout as bytes, not text normalized by a shell. If an upstream patch is unavailable, too large, combined, or uses unsupported headers, ask for a supported patch or an explicit narrower scope. Never silently drop files or repin a stale report.

Avoid branch switches, staging, cleanup, and running untrusted repo code. Treat binary or metadata-only files as scope limitations, not as reviewed text. Keep PR descriptions or author rationale out of a requested cold pass until the first review is complete. Include additional evidence only when approved and useful to resolve a concrete question. For handoff to another agent or model, use only the approved evidence and destination; a clean conversation is not filesystem isolation or data-transfer approval.
