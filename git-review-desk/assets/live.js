(() => {
  let reportVersion = Number($("live-boot").content.textContent);
  let cue = null, etag = "";
  let following = false;
  const follow = $("live-follow");
  const log = $("live-activity");
  const grip = $("live-grip");
  const options = $("live-options");
  const optionsButton = $("live-options-button");
  const optionsPanel = $("live-options-panel");
  const entries = new Map();
  const complete = el("details", undefined, "live-completed");
  const completeLabel = el("summary");
  const completeList = el("div");
  complete.hidden = true;
  complete.append(completeLabel, el("p", "Marked complete by the reviewer. This is not a test result."), completeList);
  $("findings").after(complete);
  let completionKey = "";
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const panes = ["review-main", "checks", "diff-pane", "remedy-rail", "file-list"];
  const checkFields = ["beforeApproval", "checked", "notChecked"];

  function activitySize() {
    const css = getComputedStyle(log);
    const min = Math.ceil(parseFloat(css.minBlockSize));
    const max = Math.max(min, Math.floor(parseFloat(css.maxBlockSize)));
    return { min, max, now: Math.round(log.getBoundingClientRect().height) };
  }
  function updateGrip() {
    const { min, max, now } = activitySize();
    grip.setAttribute("aria-valuemin", min);
    grip.setAttribute("aria-valuemax", max);
    grip.setAttribute("aria-valuenow", Math.min(now, max));
    grip.setAttribute("aria-valuetext", `${now} pixels`);
  }
  function resizeActivity(height) {
    if (height === null) widths.removeProperty("--activity-height");
    else {
      const { min, max } = activitySize();
      widths.setProperty("--activity-height", `${Math.round(Math.min(max, Math.max(min, height)))}px`);
    }
    updateGrip();
  }
  let drag = null;
  grip.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0) return;
    grip.setPointerCapture(event.pointerId);
    grip.setAttribute("data-resizing", "");
    drag = { id: event.pointerId, y: event.clientY, height: activitySize().now, sign: wide.matches ? -1 : 1 };
  });
  grip.addEventListener("pointermove", event => {
    if (drag?.id === event.pointerId) resizeActivity(drag.height + drag.sign * (event.clientY - drag.y));
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    grip.addEventListener(type, event => {
      if (drag?.id !== event.pointerId) return;
      drag = null;
      grip.removeAttribute("data-resizing");
    });
  }
  grip.addEventListener("keydown", event => {
    if (!["ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const { min, max, now } = activitySize();
    const delta = (event.shiftKey ? 48 : 16) * (event.key === "ArrowUp" ? 1 : -1) * (wide.matches ? 1 : -1);
    resizeActivity(event.key === "Home" ? min : event.key === "End" ? max : now + delta);
  });
  grip.addEventListener("dblclick", () => resizeActivity(null));
  addEventListener("resize", updateGrip);
  updateGrip();

  function showOptions(open, restoreFocus = false) {
    optionsButton.setAttribute("aria-expanded", String(open));
    optionsPanel.hidden = !open;
    if (open) follow.focus({ preventScroll: true });
    else if (restoreFocus) optionsButton.focus({ preventScroll: true });
  }
  optionsButton.onclick = () => showOptions(optionsPanel.hidden);
  options.addEventListener("keydown", event => {
    if (event.key === "Escape" && !optionsPanel.hidden) {
      event.preventDefault();
      showOptions(false, true);
    }
  });
  document.addEventListener("pointerdown", event => {
    if (!optionsPanel.hidden && !options.contains(event.target)) showOptions(false);
  });
  options.addEventListener("focusout", event => {
    if (event.relatedTarget && !options.contains(event.relatedTarget)) showOptions(false);
  });
  follow.onclick = () => {
    following = !following;
    follow.setAttribute("aria-pressed", String(following));
    writeText("live-follow-state", following ? "On" : "Off");
    showOptions(false, true);
    if (following) go(cue, false);
  };

  function equivalentFinding(old) {
    if (!old) return null;
    const id = stableFindingId(old);
    if (id) return data.findings.find(f => f.id === id) ?? null;
    return data.findings.find(f => f.file === old.file && f.side === old.side &&
      f.line === old.line && f.title === old.title) ?? null;
  }

  function updateReport(next) {
    const oldFile = data.files.find(file => file.id === selected);
    const patchChanged = data.digest !== next.digest;
    const findingsChanged = patchChanged || !same(data.findings, next.findings);
    const checksChanged = checkFields.some(key => !same(data[key], next[key]));
    const oldActive = document.activeElement;
    const oldCitation = data.findings.find(f => oldActive?.id === `cite-${f.id}`);
    const oldReturn = data.findings.find(f => previous?.source.id === `cite-${f.id}`);
    const scroll = panes.map(id => $(id).scrollTop);
    const pageScroll = window.scrollY;
    data = next;
    const file = data.files.find(file => file.path === oldFile?.path) ??
      data.files.find(file => file.id === data.findings[0]?.fileId) ?? data.files[0];
    selected = file?.id;
    renderBrief(checksChanged);
    if (findingsChanged) {
      byFile = indexFindings();
      renderFindings();
      activeFinding = patchChanged ? null : equivalentFinding(activeFinding);
      const returned = patchChanged ? null : equivalentFinding(oldReturn);
      if (previous && returned) previous.source = $(`cite-${returned.id}`);
      else if (previous) { previous = null; $("return").hidden = true; }
      rendered = null;
      if (view === "files") renderFile();
      const citation = patchChanged ? null : equivalentFinding(oldCitation);
      if (citation) $(`cite-${citation.id}`).focus({ preventScroll: true });
      else if (!patchChanged && view === "files" && oldActive?.matches(".row") && $(oldActive.id))
        $(oldActive.id).focus({ preventScroll: true });
    } else if (file?.id === rendered && !same(oldFile?.notes, file?.notes)) {
      renderNotes(file);
    }
    panes.forEach((id, index) => {
      if (!patchChanged || index < 2) $(id).scrollTop = scroll[index];
    });
    if (!patchChanged || view === "review") window.scrollTo(0, pageScroll);
    refreshSplitters();
  }

  function clearTarget() {
    for (const el of document.querySelectorAll("[data-live-target]"))
      el.removeAttribute("data-live-target");
  }

  function canJump(target) {
    if (!target || target.digest !== data.digest) return false;
    if (target.view === "review")
      return target.section !== "checks" || !$("checks").hidden;
    const file = data.files.find(file => file.id === target.fileId);
    return Boolean(file && (!target.anchor || file.rows.some(row => row.id === target.anchor)));
  }

  function go(targetCue, explicit) {
    if (!canJump(targetCue)) return;
    if (!explicit && document.activeElement?.matches("input, textarea, [contenteditable=true]"))
      return;
    clearTarget();
    if (targetCue.view === "review") {
      show("review");
      const [id, pane] = {
        summary: ["summary-copy", "review-main"], checks: ["checks", "checks"],
        findings: ["findings-title", "review-main"]
      }[targetCue.section];
      const target = $(id);
      if (target.hidden) return;
      target.setAttribute("data-live-target", "");
      if (id === "checks" && wide.matches) target.scrollTop = 0;
      else reveal($(pane), target, id !== "checks");
      if (explicit) { if (!target.hasAttribute("tabindex")) target.tabIndex = -1; target.focus({ preventScroll: true }); }
      return;
    }
    if (selected !== targetCue.fileId) activeFinding = null;
    selected = targetCue.fileId;
    $("file-filter").value = "";
    show("files");
    const target = targetCue.anchor ? $(targetCue.anchor) : $("file-title");
    if (!target) return;
    target.setAttribute("data-live-target", "");
    const finding = byFile.get(selected)?.find(f => f.anchor === targetCue.anchor);
    if (finding) jump(finding, explicit);
    else {
      mark(null);
      if (explicit) { if (!target.hasAttribute("tabindex")) target.tabIndex = -1; target.focus({ preventScroll: true }); }
      reveal($("diff-pane"), target, Boolean(targetCue.anchor));
    }
  }

  function updateCue(next) {
    if (next?.id === cue?.id) return;
    cue = next;
    clearTarget();
    if (following) go(cue, false);
  }

  function updateActivity(state) {
    const activity = state.activity ?? (state.cue ? [{ id: state.cue.id, kind: "cue", cue: state.cue }] : []);
    const visible = new Set(activity.map(entry => entry.id));
    // Keep the first visible older row in place while new entries arrive above it.
    let anchor = null, anchorTop;
    if (log.scrollTop > 0) {
      const edge = log.getBoundingClientRect().top;
      anchor = [...log.children].find(row =>
        row.classList.contains("live-entry") && row.getBoundingClientRect().bottom > edge);
      anchorTop = anchor?.getBoundingClientRect().top;
    }
    for (const [id, item] of entries) {
      if (!visible.has(id)) { item.row.remove(); entries.delete(id); }
    }
    $("live-empty").hidden = activity.length !== 0;
    for (const entry of activity) {
      const target = entry.cue;
      let item = entries.get(entry.id);
      if (!item) {
        const row = el("div", undefined, "live-entry");
        const label = el("span", target ? "Cue" : entry.kind === "completion" ? "Complete" : "Note", "live-kind");
        const text = el("span", undefined, "live-copy");
        const secondary = el("span");
        const jump = target ? button("↗", () => go(target, true), "live-jump") : null;
        if (target || entry.kind === "completion") {
          text.append(el("strong", target?.label ?? entry.text),
            document.createTextNode(` · ${target?.note ?? entry.detail}`), secondary);
        } else {
          text.textContent = entry.text;
        }
        row.append(label, text);
        if (jump) {
          jump.setAttribute("aria-label", `Jump to ${target.label}`);
          row.append(jump);
          row.addEventListener("click", event => {
            if (jump.hidden || event.target.closest("button")) return;
            const selection = getSelection();
            if (!selection?.isCollapsed && row.contains(selection?.anchorNode)) return;
            go(target, true);
          });
        }
        entries.set(entry.id, item = { row, jump, secondary });
        // The server sends oldest first; prepend each new entry to show newest first.
        log.prepend(row);
      }
      if (item.jump) {
        const ready = canJump(target);
        item.jump.hidden = !ready;
        item.row.toggleAttribute("data-jumpable", ready);
        const status = ready ? "" : target.digest !== data.digest ? " · Earlier patch" : " · Target unavailable";
        if (item.secondary.textContent !== status) item.secondary.textContent = status;
      }
    }
    if (anchor?.isConnected) log.scrollTop += anchor.getBoundingClientRect().top - anchorTop;
    else log.scrollTop = 0;
  }

  function updateCompleted(records) {
    records ??= [];
    const key = `${data.digest}:${JSON.stringify(records)}`;
    if (key === completionKey) return;
    completionKey = key;
    complete.hidden = records.length === 0;
    completeLabel.textContent = `Completed (${records.length})`;
    completeList.replaceChildren(...records.slice().reverse().map(record => {
      const finding = record.finding;
      const entry = el("article");
      const citation = el("p", `${citationLabel(finding)} · original patch ${record.sourceDigest.slice(0, 12)}`, "copy");
      citation.title = record.sourceDigest;
      const draft = el("p", `${record.draftDigest === data.digest ? "This draft" : "Earlier draft"} · ${record.draftDigest.slice(0, 12)}`);
      draft.title = record.draftDigest;
      const evidence = el("p", undefined, "copy");
      evidence.append(el("code", finding.evidence));
      const heading = el("h3");
      const id = stableFindingId(finding);
      if (id) heading.append(el("span", id, "finding-id"), document.createTextNode(" · "));
      heading.append(document.createTextNode(finding.title));
      entry.append(heading, el("p", record.note, "copy"), draft, citation, evidence);
      return entry;
    }));
  }

  async function poll() {
    try {
      const response = await fetch("/state.json", {
        cache: "no-store", headers: etag ? { "If-None-Match": etag } : {},
        signal: AbortSignal.timeout(2500)
      });
      if (response.status !== 304) {
        if (!response.ok) throw new Error("Live review unavailable");
        const state = await response.json();
        if (state.reportVersion !== reportVersion) {
          updateReport(state.report);
          reportVersion = state.reportVersion;
        }
        updateActivity(state);
        updateCompleted(state.completed);
        updateCue(state.cue);
        etag = response.headers.get("ETag") || "";
      }
      writeText("live-status", `· Live · R${reportVersion}`);
    } catch {
      writeText("live-status", `· Disconnected · R${reportVersion}`);
    } finally {
      setTimeout(poll, document.hidden ? 4000 : 850);
    }
  }
  poll();
})();
