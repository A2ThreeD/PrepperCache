/*
 * PrepperCache
 * Copyright (c) 2026 Aaron Morris / A2ThreeD.
 * Shared progress panel for the offline portal.
 */
(() => {
  const bytes = (value) => {
    const units = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
    return `${value.toFixed(i ? 1 : 0)} ${units[i]}`;
  };

  function zimDownloadMetrics({ downloaded_bytes: done = 0, total_bytes: size, bytes_per_second: rate }) {
    const parts = [];
    if (size) parts.push(`${bytes(done)} of ${bytes(size)} (${(100 * done / size).toFixed(1)}%)`);
    else if (done) parts.push(`${bytes(done)} received`);
    if (rate > 0) {
      parts.push(`${bytes(rate)}/s`);
      if (size > done) {
        const seconds = Math.ceil((size - done) / rate);
        const eta = seconds >= 3600 ? `${Math.floor(seconds / 3600)}h ${Math.floor(seconds / 60) % 60}m`
          : seconds >= 60 ? `${Math.ceil(seconds / 60)}m` : `${seconds}s`;
        parts.push(`about ${eta} left`);
      }
    } else parts.push(done ? "Waiting for data…" : "Connecting…");
    return parts;
  }

  window.describeZimDownload = file => [file.filename, ...zimDownloadMetrics(file)].join(" · ");

  // Keep operations identifiable without exposing internal workflow terminology.
  window.describePrepperCacheStep = (step, fallback = "Preparing…") => ({
    "Starting apply workflow": "Starting installation of selected content…",
    "Resuming interrupted apply workflow": "Resuming installation…",
    "Installing optional components": "Preparing optional learning tools",
    "Applying wireless AP settings": "Configuring network access",
    "Restarting core services": "Starting library services",
    "Restarting Kiwix service": "Starting the offline library",
    "Reloading Nginx": "Refreshing the web portal",
    "Downloading selected Kiwix content": "Downloading selected content",
    "Downloading selected extra Kiwix content": "Downloading selected content",
    "Downloading available ZIM updates": "Downloading content updates",
    "Rebuilding Kiwix library": "Indexing the offline library",
  })[step] || step || fallback;

  window.createZimDownloadDescription = file => {
    const description = document.createElement("span");
    description.className = "zim-download-description";
    const name = document.createElement("span");
    name.className = "zim-download-name";
    name.textContent = file.filename;
    const metrics = document.createElement("span");
    metrics.className = "zim-download-metrics";
    metrics.textContent = zimDownloadMetrics(file).join(" · ");
    description.append(name, metrics);
    return description;
  };


  // Present only facts observed in the recent log or the job-state API. Keep the
  // technical output untouched; a rolling tail is not a complete job history.
  const activityIndicators = {
    complete: ["✓", "Completed"], running: ["↻", "In progress"],
    warning: ["⚠︎", "Needs attention"], failed: ["×", "Failed"],
    waiting: ["○", "Waiting"], info: ["i", "Information"],
  };
  const event = (tone, title, detail = "") => ({ tone, title, detail });
  const asFilename = value => String(value || "").split("/").pop();

  function contentActivity(state, lines) {
    const groups = [];
    let group;
    function addGroup(title, step = "", tone = "info") {
      group = { title, step, tone, events: [], files: new Map() };
      groups.push(group);
      return group;
    }
    function current() { return group || addGroup("Recent activity"); }
    function fileEvent(name, tone, detail) {
      if (!name) return;
      current().files.set(name, { ...event(tone, name, detail), downloading: tone === "running" });
    }
    function addEvent(tone, title, detail = "") {
      const value = event(tone, title, detail);
      const events = current().events;
      if (!events.some(item => item.tone === tone && item.title === title && item.detail === detail)) events.push(value);
    }
    let technical = 0;
    for (const line of lines) {
      const text = line.trim();
      if (!text) continue;
      let match;
      if ((match = /^== (.+) ==$/.exec(text))) {
        if (group?.step && group.tone === "running") group.tone = group.events.some(item => item.tone === "failed" || item.tone === "warning")
          || [...group.files.values()].some(item => item.tone === "failed" || item.tone === "warning") ? "warning" : "complete";
        if (/resuming interrupted/i.test(match[1])) {
          if (group) group.tone = "warning";
          addGroup("Resuming after an interruption");
        } else addGroup(window.describePrepperCacheStep(match[1]), match[1], "running");
      } else if ((match = /^Ready: (.+)$/.exec(text))) {
        fileEvent(match[1], "complete", "Download complete.");
      } else if ((match = /^Downloading (.+\.zim)$/i.exec(text))) {
        fileEvent(match[1], "running", "Download started.");
      } else if ((match = /^Skipped: (.+?)(?: \(partial download retained\))?$/.exec(text))) {
        fileEvent(match[1], "warning", "Skipped; any partial download is retained.");
      } else if ((match = /^Failed: (.+?)(?: \((.+)\))?$/.exec(text))) {
        fileEvent(match[1], "failed", match[2] || "Download failed. Retry from Content when ready.");
      } else if ((match = /^Retrying (.+) from the last saved byte$/.exec(text))) {
        fileEvent(match[1], "running", "Retrying from the last saved byte.");
      } else if ((match = /^Trying alternate mirror (.+) for (.+)$/.exec(text))) {
        fileEvent(match[2], "running", "Trying another download source.");
      } else if ((match = /^Adding to library: (.+)$/.exec(text))) {
        fileEvent(asFilename(match[1]), "info", "Submitted for indexing.");
      } else if (/^Kiwix library rebuilt at /.test(text)) {
        addEvent("complete", "Library index rebuilt");
      } else if (/^Kiwix could not index/.test(text)) {
        addEvent("warning", "Library indexing needs attention", text);
      } else if (/^No newer editions found/.test(text)) {
        addEvent("complete", "Installed content is up to date");
      } else if (/^Resolved dated pack entries/.test(text)) {
        addEvent("complete", "Available content editions checked");
      } else if (/^Current ZIM editions could not be checked/.test(text)) {
        addEvent("warning", "Online edition check unavailable", "Using the saved curated content list.");
      } else if (/^ZIM sync complete/.test(text)) {
        addEvent("info", "Download batch finished", "Check any missing or skipped files below.");
      } else if (/^(?:WARNING:|Transfer interrupted:|Stalled for five minutes:)/i.test(text)) {
        addEvent("warning", text);
      } else if (/^(?:ERROR:|FATAL:|Failed to )/i.test(text)) {
        addEvent("failed", text);
      } else if (!/^PROGRESS_DOWNLOAD_/.test(text)) technical++;
    }

    const activeFiles = Array.isArray(state.active_downloads) ? state.active_downloads : [];
    const currentStep = state.step || "";
    const running = state.status === "running";
    // If the beginning of a step has rolled out of the tail, use the API's
    // current step rather than claiming we observed missing historical stages.
    if ((running || state.status === "failed") && group?.title === "Recent activity" && currentStep) {
      group.title = window.describePrepperCacheStep(currentStep);
      group.step = currentStep;
    }
    if ((running || state.status === "failed") && (!group || (currentStep && group.step !== currentStep))) {
      if (group?.step && group.tone === "running") {
        group.tone = group.events.some(item => ["failed", "warning"].includes(item.tone))
          || [...group.files.values()].some(item => ["failed", "warning"].includes(item.tone)) ? "warning" : "complete";
      }
      addGroup(window.describePrepperCacheStep(currentStep, "Preparing content"), currentStep, "running");
    }
    if (running && group) group.tone = "running";
    if (running && state.downloads_active) {
      const downloadGroup = current();
      downloadGroup.downloading = true;
      if (state.download_total) downloadGroup.detail = `${state.download_current || 0} of ${state.download_total} files processed`;
      for (const file of activeFiles) {
        fileEvent(file.filename, "running", zimDownloadMetrics(file).join(" · "));
      }
    }
    const missing = new Map();
    for (const name of state.failed_download_names || []) missing.set(name, "failed");
    for (const name of state.skipped_download_names || []) if (!missing.has(name)) missing.set(name, "warning");
    for (const name of state.rejected_zim_names || []) missing.set(name, "failed");
    if (state.status === "succeeded" && group?.tone === "running") {
      group.tone = group.events.some(item => ["warning", "failed"].includes(item.tone))
        || [...group.files.values()].some(item => ["warning", "failed"].includes(item.tone)) ? "warning" : "complete";
    }
    if (state.status === "failed") {
      const failed = current();
      failed.tone = "failed";
      addEvent("failed", "Operation stopped", state.error || "Review the technical log and retry.");
    }
    if (missing.size) {
      const issues = addGroup("Files that need attention", "", "warning");
      for (const [name, tone] of missing) {
        // Avoid repeating a failed/skipped row already visible elsewhere.
        if (groups.slice(0, -1).some(item => ["failed", "warning"].includes(item.files.get(name)?.tone))) continue;
        issues.files.set(name, event(tone, name,
          (state.rejected_zim_names || []).includes(name) ? "Could not index this file."
            : tone === "failed" ? "Download did not complete." : "Download was skipped."));
      }
      if (!issues.files.size) groups.pop();
    }
    if (state.result_message) addGroup(state.result_message, "", "info");
    return { groups: groups.map(({ files, events, ...rest }) => ({
      ...rest, events: [...events, ...[...files.values()].map(item =>
        item.tone === "running" && rest.tone !== "running"
          ? event("info", item.title, "Download started; final outcome is not in the recent log.")
          : item)]
    })), technical };
  }

  function mapActivity(state, lines) {
    const events = new Map();
    const notes = [];
    let technical = 0;
    for (const line of lines) {
      const text = line.trim();
      if (!text) continue;
      const extract = /^Extracting (.+?\.pmtiles) at zoom (.+?) within /.exec(text);
      if (extract) events.set(extract[1], event("info", extract[1], `Extraction started (zoom ${extract[2]}).`));
      else if (/^(?:WARNING:|ERROR:|FATAL:)/i.test(text)) notes.push(event(/^WARNING:/i.test(text) ? "warning" : "failed", text));
      else technical++;
    }
    for (const name of state.completed_files || []) events.set(name, event("complete", name, "Map ready for offline use."));
    for (const file of state.failed_files || []) events.set(file.file, event("failed", file.name || file.file, file.error || "Map could not be installed."));
    if (state.status === "running" && state.current_file) {
      const percent = Number.isFinite(state.current_percent) ? ` · ${state.current_percent}% of this map` : "";
      events.set(state.current_file, event("running", state.current_label || state.current_file, `Preparing map${percent}.`));
    }
    if (state.status === "failed" && state.error) notes.push(event("failed", "Map operation stopped", state.error));
    if (state.status === "cancelled") notes.push(event("warning", "Map operation cancelled", "Completed maps remain available."));
    const groups = [];
    if (state.status === "running" || events.size || notes.length || state.status === "succeeded") {
      const processed = (state.completed_files || []).length + (state.failed_files || []).length;
      groups.push({ title: "Offline maps", tone: state.status === "running" ? "running" : state.status === "failed" ? "failed"
        : state.status === "succeeded" ? "complete" : state.status === "cancelled" ? "warning" : "info",
        detail: state.total_files ? `${processed} of ${state.total_files} maps processed` : "",
        events: [...events.values(), ...notes] });
    }
    return { groups, technical };
  }

  window.formatPrepperCacheActivity = (state = {}, kind = "content") => {
    const lines = Array.isArray(state.log_tail) ? state.log_tail.map(String) : [];
    const data = kind === "maps" ? mapActivity(state, lines) : contentActivity(state, lines);
    const attention = Boolean(state.download_failed || state.failed_download_names?.length ||
      state.skipped_download_names?.length || state.rejected_zim_names?.length || state.failed_files?.length);
    const tone = state.status === "running" ? "running" : state.status === "failed" ? "failed"
      : state.status === "succeeded" ? (attention ? "warning" : "complete") : state.status === "cancelled" ? "warning" : "waiting";
    const downloading = tone === "running" && kind !== "maps" && Boolean(state.downloads_active);
    const label = state.status === "cancelled" ? "Cancelled" : downloading ? "Downloading" : activityIndicators[tone][1];
    if (!data.groups.length) data.groups.push({ title: state.status === "running" ? "Preparing…" : state.status === "idle" || !state.status
      ? "Waiting to start" : "No recent activity details", tone, events: [] });
    const reported = kind === "maps" && state.current_index && state.total_files && Number.isFinite(state.current_percent)
      ? ((state.current_index - 1) * 100 + state.current_percent) / state.total_files : state.progress_percent;
    const progress = tone === "running" && Number.isFinite(reported) ? Math.round(Math.max(0, Math.min(100, reported))) : null;
    return { ...data, tone, label, progress, downloading };
  };

  const logViews = new WeakMap();
  function logElement(tag, className, text = "") {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.textContent = text;
    return node;
  }
  function activityIcon(tone, downloading = false) {
    const [symbol, label] = tone === "running" && downloading
      ? ["↓", "Downloading"] : activityIndicators[tone] || activityIndicators.info;
    const icon = logElement("span", "pc-log-indicator", symbol);
    icon.dataset.tone = tone;
    icon.title = label;
    icon.setAttribute("aria-label", label);
    icon.setAttribute("role", "img");
    return icon;
  }
  function mountLog(raw) {
    const shell = logElement("div", "pc-log");
    const toolbar = logElement("div", "pc-log-toolbar");
    const views = logElement("div", "pc-log-views");
    const activityButton = logElement("button", "pc-log-button", "Activity");
    const technicalButton = logElement("button", "pc-log-button", "Technical Log");
    const copy = logElement("button", "pc-log-button pc-log-copy", "Copy Log");
    const feedback = logElement("p", "pc-log-feedback");
    feedback.setAttribute("role", "status");
    const body = logElement("div", "pc-log-body");
    const status = logElement("div", "pc-log-status");
    const list = logElement("div", "pc-log-groups");
    const note = logElement("p", "pc-log-note");
    const technicalNote = logElement("p", "pc-log-note", "Recent technical output. Review it before sharing, as logs may contain local filenames or URLs.");
    const technical = logElement("div", "pc-log-technical");
    for (const button of [activityButton, technicalButton, copy]) button.type = "button";
    views.setAttribute("role", "group");
    views.setAttribute("aria-label", "Log view");
    views.append(activityButton, technicalButton);
    toolbar.append(views, copy);
    body.append(status, list, note);
    raw.before(shell);
    technical.append(technicalNote, raw);
    shell.append(toolbar, body, technical, feedback);
    const select = showTechnical => {
      body.hidden = showTechnical;
      technical.hidden = !showTechnical;
      activityButton.setAttribute("aria-pressed", String(!showTechnical));
      technicalButton.setAttribute("aria-pressed", String(showTechnical));
    };
    activityButton.onclick = () => select(false);
    technicalButton.onclick = () => select(true);
    select(false);
    const view = { body, status, list, note, rawText: "", signature: "", feedback, copy };
    copy.onclick = async () => {
      const text = view.rawText;
      if (!text) return;
      try {
        if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(text);
        else {
          const field = document.createElement("textarea");
          field.value = text;
          field.style.position = "fixed";
          field.style.opacity = "0";
          shell.append(field);
          field.select();
          try {
            if (!document.execCommand("copy")) throw new Error("Copy unavailable");
          } finally { field.remove(); copy.focus({ preventScroll: true }); }
        }
        feedback.textContent = "Recent technical log copied.";
      } catch (_) {
        select(true);
        const range = document.createRange();
        range.selectNodeContents(raw);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        feedback.textContent = "Log selected. Press Ctrl+C or Command+C to copy.";
      }
    };
    logViews.set(raw, view);
    return view;
  }

  window.renderPrepperCacheLog = (id, state, kind = "content") => {
    const raw = document.getElementById(id);
    if (!raw) return;
    const view = logViews.get(raw) || mountLog(raw);
    const lines = Array.isArray(state.log_tail) ? state.log_tail.map(String) : [];
    const text = lines.join("\n");
    if (view.rawText !== text) {
      view.rawText = text;
      raw.textContent = text || "No recent technical output.";
      view.feedback.textContent = "";
    }
    view.copy.disabled = !text;
    const activity = window.formatPrepperCacheActivity(state, kind);
    const signature = JSON.stringify(activity);
    if (signature === view.signature) return;
    view.signature = signature;
    const statusLabel = logElement("div", "pc-log-status-label");
    statusLabel.append(activityIcon(activity.tone, activity.downloading), logElement("strong", "", activity.label));
    view.status.replaceChildren(statusLabel);
    if (activity.progress !== null) {
      statusLabel.append(logElement("span", "pc-log-percent", `${activity.progress}%`));
      const meter = document.createElement("progress");
      meter.max = 100;
      meter.value = activity.progress;
      meter.setAttribute("aria-label", "Overall operation progress");
      view.status.append(meter);
    }
    const groups = activity.groups.map(group => {
      const section = logElement("section", "pc-log-group");
      const title = logElement("div", "pc-log-group-title");
      title.append(activityIcon(group.tone, group.downloading), logElement("strong", "", group.title));
      section.append(title);
      if (group.detail) section.append(logElement("p", "pc-log-group-detail", group.detail));
      if (group.events.length) {
        const items = logElement("ul", "pc-log-events");
        for (const item of group.events) {
          const row = logElement("li", "pc-log-event");
          const content = logElement("div", "pc-log-event-content");
          content.append(logElement("div", "pc-log-event-title", item.title));
          if (item.detail) content.append(logElement("p", "pc-log-event-detail", item.detail));
          row.append(activityIcon(item.tone, item.downloading), content);
          items.append(row);
        }
        section.append(items);
      }
      return section;
    });
    view.list.replaceChildren(...groups);
    view.note.textContent = activity.technical
      ? `${activity.technical} additional technical line${activity.technical === 1 ? "" : "s"} available in Technical Log.`
      : "";
  };

  const pending = new Set();
  window.zimSkipButton = (file) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button";
    button.textContent = pending.has(file.token) ? "Skipping…" : "Skip file";
    button.disabled = pending.has(file.token);
    button.setAttribute("aria-label", `Skip ${file.filename}`);
    button.onclick = async () => {
      if (!confirm(`Skip ${file.filename} and continue? Any partial download will be kept for later.`)) return;
      pending.add(file.token);
      button.disabled = true;
      button.textContent = "Skipping…";
      try {
        const response = await fetch("/api/content/skip-download", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token: file.token }),
        });
        if (!response.ok) throw new Error((await response.json()).error || "Unable to skip this file.");
      } catch (error) {
        pending.delete(file.token);
        button.disabled = false;
        button.textContent = "Skip file";
        alert(error.message);
      }
    };
    return button;
  };

  const start = () => {
    if (window.top !== window || document.getElementById("preppercache-job-status")) return;
    const host = document.createElement("div");
    host.id = "preppercache-job-status";
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host {
          position: fixed; inset: auto max(1rem, env(safe-area-inset-right)) max(1rem, env(safe-area-inset-bottom)) auto;
          width: min(31rem, calc(100vw - 2rem)); z-index: 900;
          font: 0.875rem/1.4 system-ui, sans-serif; pointer-events: none;
        }
        aside {
          box-sizing: border-box; max-height: min(48vh, 30rem); max-height: min(48dvh, 30rem);
          display: flex; flex-direction: column; overflow: hidden;
          background: var(--bg-card, #ffffff); color: var(--text-primary, #172b2d); border: 1px solid var(--border-primary, #8da9a5);
          border-radius: .75rem; box-shadow: 0 .4rem 1.4rem rgba(0, 0, 0,.35);
          visibility: hidden; opacity: 0; transform: translateY(110%);
          transition: transform .2s, opacity .2s, visibility .2s;
        }
        aside.open { visibility: visible; opacity: 1; transform: translateY(0); pointer-events: auto; }
        .status-toolbar { flex: none; display: flex; align-items: center; justify-content: space-between; gap: .75rem; padding: .55rem .85rem; }
        .status-heading { min-width: 0; overflow-wrap: anywhere; }
        #status-summary { font-weight: 700; font-size: .95rem; }
        #status-compact { display: block; font-size: .78rem; color: var(--text-secondary, #496163); font-variant-numeric: tabular-nums; }
        #status-compact[hidden] { display: none; }
        #status-toggle {
          display: grid; place-items: center; width: 36px; height: 36px;
          color: var(--text-secondary, #496163); background: transparent;
          border: 1px solid var(--border-subtle, #a9bfbb); border-radius: .4rem; cursor: pointer; flex-shrink: 0;
        }
        #status-toggle::before { content: ""; width: .55rem; height: .55rem; border: solid currentColor; border-width: 0 2px 2px 0; transform: rotate(45deg) translate(-2px,-2px); }
        #status-toggle[aria-expanded="false"]::before { transform: rotate(225deg) translate(-2px,-2px); }
        #status-toggle:focus-visible, a:focus-visible, .dismiss:focus-visible { outline: 2px solid var(--accent-primary, #006e68); outline-offset: 3px; }
        #status-items { min-height: 0; overflow: auto; overscroll-behavior: contain; padding: .75rem .85rem .85rem; border-top: 1px solid var(--border-subtle, #a9bfbb); }
        @media (max-width: 48rem), (pointer: coarse) {
          aside { max-height: 42dvh; }
          #status-toggle { width: 44px; height: 44px; }
          .dismiss, .notice-actions a, .status-details { min-height: 44px; display: inline-flex; align-items: center; }
        }
        section + section { margin-top: .85rem; padding-top: .85rem; border-top: 1px solid var(--border-subtle, #a9bfbb); }
        .job-title { display: block; margin-bottom: .45rem; font-size: .9rem; }
        section[data-problem] .job-title, section[data-problem] .job-stage { color: var(--status-error, #8a2828); }
        .job-header { display: flex; align-items: baseline; justify-content: space-between; gap: .75rem; }
        .job-stage { min-width: 0; font-weight: 600; overflow-wrap: anywhere; }
        .job-percent { flex: none; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--accent-primary, #006e68); }
        .job-count { color: var(--text-secondary, #496163); font-size: .78rem; margin-top: .4rem; }
        .download-files { list-style: none; margin: .65rem 0 0; padding: 0; }
        .download-files li { min-width: 0; padding: .42rem 0; }
        .download-files li + li { border-top: 1px solid var(--border-subtle, #a9bfbb); }
        .zim-download-description, .zim-download-name, .zim-download-metrics { display: block; min-width: 0; overflow-wrap: anywhere; }
        .zim-download-name { font-weight: 500; font-size: .8rem; }
        .zim-download-metrics { color: var(--text-secondary, #496163); font-size: .75rem; font-variant-numeric: tabular-nums; margin-top: .2rem; }
        a { color: var(--accent-primary, #006e68); text-decoration: none; font-weight: 600; }
        a:hover { text-decoration: underline; }
        .status-details { display: inline-flex; align-items: center; gap: .3rem; margin-top: .35rem; font-size: .8rem; }
        .settings-link-icon { display: inline-block; margin-inline-end: .2em; line-height: 1; }
        .notice-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .9rem; margin-top: .35rem; font-size: .8rem; }
        .dismiss { border: 0; background: transparent; color: var(--text-secondary, #496163); font: inherit; text-decoration: underline; cursor: pointer; padding: .15rem 0; }
        p { margin: .2rem 0; overflow-wrap: anywhere; }
        progress { display: block; width: 100%; height: .55rem; accent-color: var(--accent-primary, #006e68); margin-top: .45rem; }
        @media (prefers-reduced-motion: reduce) { aside { transition: none; } }
      </style>
      <aside aria-label="PrepperCache status" inert>
        <div class="status-toolbar">
          <div class="status-heading"><span id="status-summary" role="status"></span><span id="status-compact" hidden></span></div>
          <button type="button" id="status-toggle" aria-label="Collapse status" title="Collapse status" aria-expanded="true" aria-controls="status-items"></button>
        </div>
        <div id="status-items"></div>
      </aside>
    `;
    document.body.append(host);
    const panel = root.querySelector("aside");
    const statusItems = root.getElementById("status-items");
    const statusToggle = root.getElementById("status-toggle");
    const statusSummary = root.getElementById("status-summary");
    const statusCompact = root.getElementById("status-compact");
    let collapsed = false;
    function setCollapsed(value) {
      collapsed = value;
      statusItems.hidden = value;
      const label = value ? "Expand status" : "Collapse status";
      statusToggle.setAttribute("aria-label", label);
      statusToggle.title = label;
      statusCompact.hidden = !value;
      statusToggle.setAttribute("aria-expanded", String(!value));
    }
    statusToggle.addEventListener("click", () => setCollapsed(!collapsed));
    const cacheKey = "preppercache-job-status-v1";
    const endpoints = ["/api/apply", "/api/maps/sync"];
    const jobs = [null, null];
    let checking = false;
    let notice = null;
    let noticeTimer;
    let storageJob = {};

    function updateStorageJob(job) {
      if (JSON.stringify(storageJob) !== JSON.stringify(job)) {
        storageJob = job;
        document.dispatchEvent(new CustomEvent("preppercache:storage-progress", { detail: job }));
      }
      render();
    }

    function storageJobView() {
      const { status, device, step, partition, finished_at: finishedAt } = storageJob;
      if (!status || (status !== "running" && Date.now() - Date.parse(finishedAt) > 20000)) return null;
      const running = status === "running";
      const failed = status === "failed";
      const href = partition ? `/admin/#files?device=${encodeURIComponent(partition)}`
        : `/admin/#storage?device=${encodeURIComponent(device)}`;
      return {
        title: running ? "Preparing USB drive" : failed ? "Drive preparation failed" : "USB drive ready",
        detail: step, href, busy: running, problem: failed, linkLabel: partition ? "Browse drive" : "Storage",
      };
    }
    const usbNotices = new Map();
    let knownUsbDrives = null;
    try {
      const saved = JSON.parse(sessionStorage.getItem("preppercache-usb-drives"));
      if (Array.isArray(saved)) knownUsbDrives = new Set(saved);
    } catch (_) {}

    function updateUsbDrives(volumes) {
      const drives = new Map();
      for (const volume of volumes) {
        if (volume.transport !== "usb" || !volume.path) continue;
        const key = volume.parent_path || volume.path;
        if (!drives.has(key)) drives.set(key, []);
        drives.get(key).push(volume);
      }
      for (const key of usbNotices.keys()) {
        if (!drives.has(key)) usbNotices.delete(key);
      }
      for (const [key, volumes] of drives) {
        if (knownUsbDrives?.has(key) && !usbNotices.has(key)) continue;
        const disk = volumes.find((volume) => !volume.is_partition);
        const partitions = volumes.filter((volume) => volume.is_partition);
        const choices = partitions.length ? partitions : volumes;
        const name = disk?.display_name || choices[0].display_name || key;
        const ready = choices.some((volume) => volume.preppercache_layout?.maps && volume.preppercache_layout?.library);
        const actions = [];
        let detail = `${name} has PrepperCache library and maps folders.`;
        if (!ready) {
          detail = disk?.can_prepare
            ? `${name} can be set up for library and maps use. Preparing erases all partitions on the drive.`
            : `${name} cannot be prepared by PrepperCache.`;
          actions.push({
            href: `/admin/#storage?device=${encodeURIComponent(key)}`,
            label: disk?.can_prepare ? "Set up drive" : "Storage settings",
          });
        }
        for (const volume of choices) {
          if (!volume.mounted && !volume.can_mount) continue;
          const label = choices.length > 1 ? `Browse ${volume.label || volume.path}` : "Browse drive";
          actions.push({ href: `/admin/#files?device=${encodeURIComponent(volume.path)}`, label });
        }
        usbNotices.set(key, { title: "USB drive inserted", detail, actions, usbKey: key });
      }
      knownUsbDrives = new Set(drives.keys());
      document.dispatchEvent(new CustomEvent("preppercache:usb-presence", { detail: drives.size > 0 }));
      try { sessionStorage.setItem("preppercache-usb-drives", JSON.stringify([...knownUsbDrives])); } catch (_) {}
      render();
    }

    try {
      const saved = JSON.parse(sessionStorage.getItem(cacheKey));
      if (saved && Date.now() - saved.at < 20000) jobs.splice(0, jobs.length, ...saved.jobs);
    } catch (_) {}

    function displayJob(state, map) {
      if (!state) return null;
      const indexWarning = !map && state.indexWarning;
      const skipped = state.skipped_download_names || [];
      const problem = state.status === "failed" || (state.status === "succeeded" && (state.download_failed > 0 || skipped.length || indexWarning));
      if (state.status !== "running" && !(problem && Date.now() - Date.parse(state.finished_at) < 45000)) return null;
      const setup = !map && state.action === "full";
      const title = map ? "Offline maps" : setup ? "PrepperCache installation" : "Offline content";
      if (problem) {
        const failed = Number(state.download_failed);
        const summary = indexWarning || state.error || (skipped.length ? `Finished with ${skipped.length} skipped and ${failed || 0} failed.` : "") || `Finished with ${failed} failed download${failed === 1 ? "" : "s"}.`;
        const filenames = [...(state.failed_download_names || []), ...skipped];
        const files = filenames.slice(0, 2).join(", ");
        const more = filenames.length > 2 ? ` and ${filenames.length - 2} more` : "";
        return { title, detail: files ? `${summary} ${files}${more}` : summary, problem: true, href: map ? "/admin/#maps" : "/admin/#content-log" };
      }
      const percent = map && state.total_files && state.current_index && Number.isFinite(state.current_percent)
        ? Math.floor(((state.current_index - 1) * 100 + state.current_percent) / state.total_files)
        : state.progress_percent;
      const files = state.active_downloads || [];
      const count = state.downloads_active && state.download_total
        ? `${state.download_current || 0} of ${state.download_total} files processed` : "";
      const mapName = state.current_label || state.current_file;
      const detail = map ? (mapName || "Preparing maps…")
        : window.describePrepperCacheStep(state.step);
      return { title, detail, percent, running: true,
        count: map && state.total_files ? `Map ${state.current_index || 0} of ${state.total_files}` : count,
        files, currentFile: !map && !files.length && state.downloads_active ? state.current_file : "" };

    }

    function labelSettingsLink(link, label) {
      link.textContent = label;
      const url = new URL(link.href, location.href);
      if (url.origin !== location.origin || !["/admin", "/admin/"].includes(url.pathname)) return;
      const route = url.hash.slice(1).split("?")[0];
      const panel = route === "content-add" || route === "content-log" ? "content" : route === "maps-add" ? "maps" : route || "dashboard";
      const sidebarIcon = Array.from(document.querySelectorAll("#settings-sections [data-panel]"))
        .find(item => item.dataset.panel === panel)?.dataset.icon;
      const icon = sidebarIcon || ({dashboard: "⌂", system: "⚙", wifi: "📶", content: "⌘", maps: "⌖", files: "🗂", storage: "🖴", about: "ⓘ"})[panel];
      if (!icon) return;
      const mark = document.createElement("span");
      mark.className = "settings-link-icon";
      mark.setAttribute("aria-hidden", "true");
      mark.textContent = icon;
      link.prepend(mark);
    }

    const mapCanvas = document.getElementById("map");
    let lastView = "";
    function render() {
      const mapProblem = mapCanvas?.dataset.problem;
      const views = jobs.map((job, index) => displayJob(job, index === 1));
      views.push(mapProblem ? { title: "Offline map problem", detail: mapProblem, problem: true, mapSettings: true } : null);
      views.push(notice, storageJobView(), ...usbNotices.values());
      const shown = views.filter(Boolean);
      const serialized = JSON.stringify(views);
      if (lastView === serialized) return;
      lastView = serialized;
      const sections = views.map((view, index) => {
        if (!view) return null;
        const section = document.createElement("section");
        section.dataset.statusKey = view.usbKey || String(index);
        if (view.problem) {
          section.dataset.problem = "";
          section.setAttribute("role", "alert");
        } else if (view.href || view.actions) {
          section.setAttribute("role", "status");
        }
        if (shown.length > 1) {
          const title = document.createElement("strong");
          title.className = "job-title";
          title.textContent = view.title;
          section.append(title);
        }
        const header = document.createElement("div");
        header.className = "job-header";
        const detail = document.createElement("div");
        detail.className = "job-stage";
        detail.textContent = view.detail || (view.busy ? "Working…" : "");
        header.append(detail);
        const link = document.createElement("a");
        link.className = "status-details";
        const localHref = (href) => location.pathname === "/admin/" && href.startsWith("/admin/#") ? href.slice(7) : href;
        link.href = localHref(view.href || (view.mapSettings || index === 1 ? "/admin/#maps" : "/admin/#content"));
        labelSettingsLink(link, view.linkLabel || (view.mapSettings ? "Map Settings" : "Details"));
        section.append(header);
        if ("percent" in view || view.busy) {
          const meter = document.createElement("progress");
          meter.max = 100;
          meter.setAttribute("aria-label", view.title);
          if (Number.isFinite(view.percent)) {
            meter.value = Math.max(0, Math.min(100, view.percent));
            const percent = document.createElement("span");
            percent.className = "job-percent";
            percent.textContent = `${meter.value}%`;
            header.append(percent);
          }
          section.append(meter);
        }
        if (view.count) {
          const count = document.createElement("div");
          count.className = "job-count";
          count.textContent = view.count;
          section.append(count);
        }
        if (view.files?.length || view.currentFile) {
          const list = document.createElement("ul");
          list.className = "download-files";
          if (view.files?.length) {
            for (const file of view.files) {
              const item = document.createElement("li");
              item.append(window.createZimDownloadDescription(file));
              list.append(item);
            }
          } else {
            const item = document.createElement("li");
            item.textContent = view.currentFile;
            item.className = "zim-download-name";
            list.append(item);
          }
          section.append(list);
        }
        if (!view.actions) section.append(link);
        if (view.actions) {
          const actions = document.createElement("div");
          actions.className = "notice-actions";
          for (const action of view.actions) {
            const anchor = document.createElement("a");
            anchor.href = localHref(action.href);
            labelSettingsLink(anchor, action.label);
            anchor.addEventListener("click", () => {
              usbNotices.delete(view.usbKey);
              render();
            });
            actions.append(anchor);
          }
          const dismiss = document.createElement("button");
          dismiss.type = "button";
          dismiss.className = "dismiss";
          dismiss.textContent = "Dismiss";
          dismiss.onclick = () => {
            usbNotices.delete(view.usbKey);
            render();
          };
          actions.append(dismiss);
          section.append(actions);
        }
        return section;
      }).filter(Boolean);
      const focused = root.activeElement;
      const focusedSection = focused?.closest("section");
      const focusedKey = focusedSection?.dataset.statusKey;
      const focusedHref = focused?.getAttribute("href");
      const focusedDismiss = focused?.classList.contains("dismiss");
      statusItems.replaceChildren(...sections);
      const problems = views.filter(view => view?.problem).length;
      const single = shown.length === 1 ? shown[0] : null;
      const summary = single ? single.title : shown.length ? `Activity · ${shown.length} items` : "";
      if (statusSummary.textContent !== summary) statusSummary.textContent = summary;
      const compact = problems ? (problems === 1 ? "Needs attention" : `${problems} need attention`)
        : single && Number.isFinite(single.percent) ? `${Math.max(0, Math.min(100, single.percent))}% complete`
        : shown.some(view => view.running || view.busy) ? "Work in progress" : "View details";
      if (statusCompact.textContent !== compact) statusCompact.textContent = compact;
      if (!sections.length) setCollapsed(false);
      panel.classList.toggle("open", Boolean(sections.length));
      host.toggleAttribute("data-open", Boolean(sections.length));
      panel.inert = !sections.length;
      if (sections.length && focusedKey !== undefined && !collapsed) {
        const candidates = sections.find(section => section.dataset.statusKey === focusedKey)?.querySelectorAll("a,button") || [];
        const replacement = Array.from(candidates).find(element => focusedHref
          ? element.getAttribute("href") === focusedHref
          : focusedDismiss && element.classList.contains("dismiss"));
        (replacement || statusToggle).focus({ preventScroll: true });
      }
    }

    async function refresh() {
      if (checking || document.hidden) return;
      checking = true;
      try {
        await Promise.allSettled([...endpoints, "/api/system/storage/volumes", "/api/system/storage/prepare"].map(async (url, index) => {
          const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(4500) });
          if (!response.ok) return;
          const { log_tail: log, ...state } = await response.json();
          if (url === "/api/system/storage/prepare") {
            updateStorageJob(state);
            return;
          }
          if (url === "/api/system/storage/volumes") {
            if (Array.isArray(state.volumes)) updateUsbDrives(state.volumes);
            return;
          }
          if (index === 0) {
            state.indexWarning = (log || []).findLast((line) => line.startsWith("Kiwix could not index: "));
          }
          jobs[index] = displayJob(state, index === 1) ? state : null;
          render();
        }));
        try { sessionStorage.setItem(cacheKey, JSON.stringify({ at: Date.now(), jobs })); } catch (_) {}
      } finally {
        checking = false;
        render();
      }
    }

    document.addEventListener("preppercache:storage-started", ({ detail }) => updateStorageJob(detail));

    document.addEventListener("preppercache:notice", ({ detail }) => {
      clearTimeout(noticeTimer);
      notice = detail;
      render();
      if (!notice.busy) {
        noticeTimer = window.setTimeout(() => {
          notice = null;
          render();
        }, notice.problem ? 12000 : 6500);
      }
    });

    if (mapCanvas) {
      new MutationObserver(render).observe(mapCanvas, { attributeFilter: ["data-problem"] });
    }
    render();
    refresh();
    window.setInterval(refresh, 2500);
    window.addEventListener("pageshow", refresh);
    document.addEventListener("visibilitychange", refresh);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();
})();
