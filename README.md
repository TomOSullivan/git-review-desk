# Cold Read: Git Review Desk

Walk through a Git diff with an agent without handing over the scroll wheel. Cold Read keeps the pinned patch, ranked findings, suggested fixes, and reviewer cues in one local desk. Click a cue to jump to the changed line, or turn on Follow when you want the desk to move with the reviewer.

- **Review:** recommendation, decision checks, and ranked findings with stable IDs such as `F-01`.
- **Files:** exact old and new line citations, file commentary, and a toggle for files with active recommendations.
- **Activity:** live notes and clickable cues. A completed finding keeps its original citation and the draft that closed it.
- **Export:** one standalone HTML file for offline viewing.

## A guided review

This synthetic inventory patch has two blockers and one follow-up. **Review** puts the recommendation, ranked findings, and checks still needed in one view.

![Cold Read Review tab showing three ranked inventory findings, suggested fixes, and before-approval checks](docs/images/review.png)

Click the cue in **Activity** to open **Files** on the line cited by `F-01`. The highlighted comparison rejects an order for exactly the stock on hand. The suggested fix is beside the diff.

![Cold Read Files tab with the cited stock comparison highlighted and the F-01 remediation beside it](docs/images/files.png)

## Get started

1. Download `git-review-desk.skill` from [the v0.1.0 release](https://github.com/TomOSullivan/git-review-desk/releases/tag/v0.1.0). Import it in a compatible skill host, or copy the [`git-review-desk/`](git-review-desk/) folder into that host's skills directory.
2. Ask your agent: “Walk me through this Git diff in the Cold Read desk.” Supply the patch or an authorized source that identifies the exact comparison.
3. Open the local URL printed by the agent. The guide starts in [`SKILL.md`](git-review-desk/SKILL.md); the [live operation reference](git-review-desk/references/live.md) covers publishing, serving, and cueing a review.

The renderer and local service use Python 3.11+ and its standard library. Use Git if you need to capture a patch locally. A live review needs a loopback service on a machine where you can open the browser; if the agent runs elsewhere, use a local handoff or a standalone export.

To render an existing patch and report from the repository root:

```text
python -B git-review-desk/scripts/render.py --patch PATCH.diff --review REPORT.json --out REVIEW.html
```

See the [report contract](git-review-desk/references/report.md) for the JSON shape. The renderer checks the exact patch digest and changed-line citations. That validates the references, not the diagnosis or whether a test passed.

## Review data stays separate

This repository and the release archive contain the tool, not any review data. The browser is read-only, and the service binds to loopback with a finite lifetime. Loopback is not user authentication: other processes on the host can read a running desk. Do not expose it through a tunnel. The standalone HTML embeds the patch, so share it only with people allowed to see that code.

Cold Read does not fetch PRs, run tests, send code to a model, or approve changes. The reviewing agent and its host handle evidence access, model use, and any execution under their own permissions.

## License

[MIT](LICENSE). The same license applies to the skill distributed with this release.
