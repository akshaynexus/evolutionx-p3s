import { MODELS, escape } from "./downloads.mjs";
import { icon } from "./icons.mjs";

const DAY = 86400000;
const variants = Object.keys(MODELS);
const count = n => n.toLocaleString("en-US");
const date = ms => new Date(ms).toLocaleDateString("en-GB",
  { day: "numeric", month: "short", timeZone: "UTC" });
const time = ms => new Date(ms).toISOString().slice(11, 16);

function traffic(bytes) {
  const units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"];
  let i = 0;
  while (bytes >= 1024 && i < units.length - 1) { i++; bytes /= 1024; }
  return bytes.toLocaleString("en-US", { maximumFractionDigits: 1 }) + " " + units[i];
}

function summary(rows) {
  const totals = { page: 0, update: 0, rom: 0, kernel: 0, restore: 0, image: 0, bytes: 0 };
  for (const { kind, starts, bytes } of rows) {
    totals[kind] += starts;
    totals.bytes += bytes;
  }
  return totals;
}

function trend(rows, now, since, days) {
  const start = Math.floor(now / DAY) - days + 1;
  const first = Math.floor(since / DAY);
  const daily = Array.from({ length: days }, (_, i) => ({ day: start + i, p3s: 0, p3sks: 0 }));
  for (const row of rows) if (row.kind === "rom") daily[row.day - start][row.model] += row.starts;
  const peak = Math.max(...daily.map(d => d.p3s + d.p3sks));
  const max = Math.max(2, Math.ceil(peak / 2) * 2);
  const bars = daily.map(({ day, p3s, p3sks }, i) => {
    const width = 600 / days;
    const x = width * (i + .16);
    const label = date(day * DAY);
    const lower = p3s * 128 / max, upper = p3sks * 128 / max;
    const bar = (kind, y, height) =>
      `<rect class="${kind}" x="${x}" y="${y}" width="${width * .68}" height="${height}" rx="${Math.min(5, height / 2)}"/>`;
    return `<g><title>${label} · ${day < first ? "Before collection" : `International ${count(p3s)} · Korean ${count(p3sks)}`}</title>
      ${day < first ? "" : lower + upper ? bar("global-bar", 132 - lower, lower) + bar("korea-bar", 132 - lower - upper, upper)
        : bar("empty-bar", 129, 3)}</g>`;
  }).join("");
  return `<section class="panel stats-trend" aria-labelledby="trend-title">
    <div class="heading"><h3 id="trend-title">Daily ROM starts</h3>
      <div class="stats-key"><span>International</span><span>Korean</span></div>
    </div>
    ${peak ? `<div class="stats-plot" aria-hidden="true">
      <div class="stats-scale"><span>${count(max)}</span><span>${count(max / 2)}</span><span>0</span></div>
      <svg class="stats-chart" viewBox="0 0 600 134" preserveAspectRatio="none">
        <path d="M0 4h600M0 68h600M0 132h600"/>${bars}
      </svg>
      <div class="stats-axis">${[0, Math.floor(days / 2), days - 1]
        .map(i => `<span>${date(daily[i].day * DAY)}</span>`).join("")}</div>
    </div>` : `<div class="stats-empty">${icon("chart", 28)}<p>No ROM starts recorded in this period.</p></div>`}
    ${first > start ? `<p class="stats-since">Tracking began ${date(since)} at ${time(since)} UTC.</p>` : ""}
    <details><summary>${icon("calendar")}Daily counts ${icon("down")}</summary>
      <table><thead><tr><th>UTC date</th><th>International</th><th>Korean</th></tr></thead>
      <tbody>${daily.filter(d => d.day >= first).reverse().map(d =>
        `<tr><th scope="row">${date(d.day * DAY)}</th><td>${count(d.p3s)}</td><td>${count(d.p3sks)}</td></tr>`).join("")}</tbody></table>
    </details>
  </section>`;
}

function breakdown(rows) {
  const models = variants.map(id => summary(rows.filter(r => r.model === id)));
  const items = [["rom", "ROM starts"], ["image", "Device files"], ["kernel", "KernelSU starts"],
    ["restore", "Restore files"], ["page", "Page views"], ["update", "Update checks"], ["bytes", "Traffic"]];
  return `<section class="panel stats-models" aria-labelledby="model-stats">
    <h3 id="model-stats">By model</h3>
    <table><thead><tr><th>Activity</th>${variants.map(id => `<th scope="col">${MODELS[id].model}</th>`).join("")}</tr></thead>
    <tbody>${items.map(([key, label]) => `<tr><th scope="row">${label}</th>${models.map(t =>
      `<td>${key === "bytes" ? traffic(t.bytes) : count(t[key])}</td>`).join("")}</tr>`).join("")}</tbody></table>
  </section>`;
}

function files(rows) {
  const items = new Map();
  for (const { model, file, bytes, starts } of rows) {
    if (!file) continue;
    const total = items.get(file) ?? { model, file, starts: 0, bytes: 0 };
    total.starts += starts;
    total.bytes += bytes;
    items.set(file, total);
  }
  const ordered = [...items.values()].sort((a, b) => b.starts - a.starts || b.bytes - a.bytes);
  return `<section class="panel stats-files" aria-labelledby="stats-files-heading">
    <h3 id="stats-files-heading">File activity</h3>
    ${!ordered.length ? `<p>No file requests in this period.</p>` :
      `<table><thead><tr><th>File and release</th><th>Starts</th><th>Traffic</th></tr></thead>
      <tbody>${ordered.map(({ file, model, starts, bytes }) => {
        const stamp = file.match(/v12\.5-(\d{8})-/)?.[1] || "";
        return `<tr><th scope="row">${escape(file.split("/").at(-1))}
          <small>${MODELS[model].model} · ${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6)}</small></th>
          <td>${count(starts)}</td><td>${traffic(bytes)}</td></tr>`;
      }).join("")}</tbody></table>`}
  </section>`;
}

function issueReports(reports = []) {
  const openCount = reports.filter(r => r.status === "open").length;
  return `<section class="panel stats-reports" aria-labelledby="stats-reports-heading">
    <div class="heading">
      <h3 id="stats-reports-heading">Issue reports</h3>
      <span>${count(openCount)} open · ${count(reports.length)} total</span>
    </div>
    ${!reports.length ? `<p>No issue reports submitted yet. Reports submitted from the ROM appear here.</p>` :
      `<div class="report-list">${reports.map(r => {
        const next = r.status === "open" ? "resolved" : "open";
        const paste = r.paste_id
          ? `<a href="/paste/${escape(r.paste_id)}" target="_blank" rel="noopener">Attached log (${escape(r.paste_id)}) ${icon("external", 14)}</a>`
          : "";
        let meta = {};
        try { if (r.device_meta) meta = JSON.parse(r.device_meta); } catch { /* ignore */ }
        const firmware = [meta.bootloader, meta.baseband].filter(Boolean).join(" / ");
        const romExtra = [meta.android, meta.securityPatch, meta.buildTags, meta.selinux].filter(Boolean).join(" · ");
        return `<details class="report-item" data-status="${escape(r.status)}">
          <summary>
            <span class="report-item-head">
              <span class="report-badge ${r.status === "open" ? "open" : "resolved"}">${r.status === "open" ? "Open" : "Resolved"}</span>
              <strong>${escape(r.title)}</strong>
              <small>${escape(r.id)} · ${escape(r.model)}${r.variant ? ` (${escape(r.variant)})` : ""} · ${escape(r.category)} · ${date(r.created)} ${time(r.created)} UTC · ${r.source === "rom" ? "In-ROM" : "Web"}</small>
            </span>
            ${icon("down")}
          </summary>
          <div class="inside report-body">
            <dl class="report-meta">
              <div><dt>Build</dt><dd>${escape(r.build)}</dd></div>
              <div><dt>Kernel</dt><dd>${escape(r.kernel)}</dd></div>
              <div><dt>Root</dt><dd>${escape(meta.rootDetails || r.root)}</dd></div>
              ${firmware ? `<div><dt>BL / Modem</dt><dd>${escape(firmware)}</dd></div>` : ""}
              ${romExtra ? `<div><dt>OS / Patch / SELinux</dt><dd>${escape(romExtra)}</dd></div>` : ""}
              ${meta.hwRev || meta.csc || meta.display ? `<div><dt>HW / Display</dt><dd>${escape([meta.hwRev ? "rev " + meta.hwRev : "", meta.csc, meta.display].filter(Boolean).join(" · "))}</dd></div>` : ""}
              ${r.severity ? `<div><dt>Severity</dt><dd>${escape(r.severity)}</dd></div>` : ""}
              ${r.reproducibility ? `<div><dt>Frequency</dt><dd>${escape(r.reproducibility)}</dd></div>` : ""}
              ${r.install_type ? `<div><dt>Install</dt><dd>${escape(r.install_type)}</dd></div>` : ""}
              ${r.feature ? `<div><dt>Feature</dt><dd>${escape(r.feature)}</dd></div>` : ""}
            </dl>
            <pre class="report-details">${escape(r.details)}</pre>
            <div class="report-item-actions">
              ${paste}
              <button type="button" class="report-toggle" data-report-id="${escape(r.id)}" data-report-status="${next}">${r.status === "open" ? "Mark resolved" : "Reopen"}</button>
            </div>
          </div>
        </details>`;
      }).join("")}</div>`}
  </section>`;
}

// This fragment is generated only after the server has verified a session.
export function dashboard({ now, since, rows, reports = [] }, days) {
  const totals = summary(rows);
  const metrics = [["ROM starts", count(totals.rom), "download"], ["Update checks", count(totals.update), "update"],
    ["Page views", count(totals.page), "guide"], ["File traffic", traffic(totals.bytes), "chart"]];
  return `<div class="stats-toolbar">
    <div><h2 id="dashboard-title" tabindex="-1">Release statistics</h2>
      <p>Both models · Updated ${time(now)} UTC</p></div>
    <div class="stats-controls">
      <div class="stats-period" role="group" aria-label="Reporting period">
        ${[7, 14, 30].map(n => `<button type="button" data-days="${n}" aria-pressed="${n === days}">${n} days</button>`).join("")}
      </div>
      <button type="button" class="circle" data-refresh aria-label="Refresh statistics" title="Refresh">${icon("update")}</button>
      <button type="button" class="stats-lock" data-lock>${icon("lock", 17)}Lock</button>
    </div>
  </div>
  <dl class="stats-cards">${metrics.map(([label, value, symbol]) =>
    `<div><dt>${icon(symbol, 18)}${label}</dt><dd>${value}</dd></div>`).join("")}</dl>
  <div class="stats-grid">${trend(rows, now, since, days)}${breakdown(rows)}</div>
  ${files(rows)}
  ${issueReports(reports)}
  <p class="stats-note">CDN activity over the last ${days} days including today (UTC).
    Starts count full file requests and first ranges. Retries can count again. Traffic includes resumed ranges and may include interrupted downloads.
    These figures exclude SourceForge and cannot confirm installs or unique devices.</p>`;
}
