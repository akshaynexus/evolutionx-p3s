// Downloads, model links, disclosure panels and guide choices work without JS.
const root = document.documentElement;
const theme = document.querySelector(".theme");
const prefersDark = matchMedia("(prefers-color-scheme: dark)");
const themeKey = "evox-theme";

function reflectTheme() {
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : prefersDark.matches;
  theme.setAttribute("aria-label", dark ? "Use light theme" : "Use dark theme");
  theme.title = theme.getAttribute("aria-label");
  theme.querySelector(".moon").style.display = dark ? "none" : "";
  theme.querySelector(".sun").style.display = dark ? "" : "none";
}

try {
  const saved = localStorage.getItem(themeKey);
  if (saved === "dark" || saved === "light") root.dataset.theme = saved;
} catch { /* A private tab may disallow storage. */ }
reflectTheme();
theme.hidden = false;
prefersDark.addEventListener("change", reflectTheme);
theme.addEventListener("click", () => {
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : prefersDark.matches;
  root.dataset.theme = dark ? "light" : "dark";
  reflectTheme();
  try { localStorage.setItem(themeKey, root.dataset.theme); } catch { /* Session only. */ }
});

// The public page contains only the gate. The Worker supplies the private
// fragment after verifying its HttpOnly cookie. Never send a password to an
// HTTP preview or a third-party copy of this page.
function statisticsPanel() {
  const panel = document.getElementById("statistics");
  if (!panel) return () => {};
  if (location.origin !== "https://evolutionx.appaiproxy.com") {
    document.getElementById("stats-preview").hidden = false;
    return () => {};
  }
  const gate = panel.querySelector(".stats-gate");
  const report = document.getElementById("stats-report");
  const form = document.getElementById("stats-login");
  const password = document.getElementById("stats-password");
  const message = document.getElementById("stats-message");
  let active = false;
  let days = 7;
  let pending;
  let expiry;
  let signOut;
  const startLock = () => {
    if (!active) return;
    clear();
    signOut = load("DELETE").finally(() => { signOut = null; });
  };
  let channels;
  try { channels = new BroadcastChannel("evox-statistics"); } catch { /* Private browsing. */ }
  if (channels) channels.onmessage = () => { if (active) clear("Statistics locked."); };
  form.hidden = false;

  function clear(text = "") {
    pending?.abort();
    pending = null;
    clearTimeout(expiry);
    report.hidden = true;
    report.replaceChildren();
    form.reset();
    gate.hidden = false;
    password.disabled = !active;
    form.querySelector("button").disabled = !active;
    panel.removeAttribute("aria-busy");
    message.textContent = text;
  }

  async function load(method, target = "", payload) {
    pending?.abort();
    const current = pending = new AbortController();
    const unlock = method === "POST";
    const locking = method === "DELETE";
    const patching = method === "PATCH";
    const body = unlock ? password.value : patching ? JSON.stringify(payload) : undefined;
    const headers = { "X-OTA-Statistics": "1" };
    if (patching) headers["Content-Type"] = "application/json; charset=utf-8";
    password.value = "";
    password.disabled = true;
    form.querySelector("button").disabled = true;
    panel.setAttribute("aria-busy", "true");
    message.textContent = unlock ? "Checking password…" : locking ? "Locking…" : patching ? "Updating report…" : "Loading statistics…";
    try {
      if (signOut && !locking) await signOut;
      if (current !== pending) return;
      const response = await fetch("/api/statistics?days=" + days, {
        method, body, headers, mode: "same-origin", redirect: "error",
        credentials: "same-origin", cache: "no-store", signal: locking ? undefined : current.signal, keepalive: locking,
      });
      if (response.status === 204 && locking) channels?.postMessage("locked");
      if (current !== pending) return;
      if (response.status === 204 && locking) {
        clear("Statistics locked.");
        password.focus({ preventScroll: true });
        return;
      }
      if (response.status === 401) {
        clear(unlock ? "Incorrect password. Try again." : target ? "Access expired. Sign in again." : "");
        if (unlock) password.focus({ preventScroll: true });
        return;
      }
      if (response.status === 429) {
        clear("Too many attempts. Wait a minute before trying again.");
        return;
      }
      const seconds = Number(response.headers.get("X-Session-Seconds"));
      if (response.status !== 200 || !Number.isInteger(seconds) || seconds < 1 || seconds > 900 ||
          !response.headers.get("Content-Type")?.startsWith("text/html")) throw new Error();
      const html = await response.text();
      if (current !== pending) return;
      pending = null;
      panel.removeAttribute("aria-busy");
      message.textContent = "";
      gate.hidden = true;
      report.innerHTML = html;
      report.hidden = false;
      if (target) report.querySelector(target)?.focus({ preventScroll: true });
      clearTimeout(expiry);
      expiry = setTimeout(() => clear("Access expired. Sign in again."), seconds * 1000);
    } catch {
      if (current !== pending) return;
      clear(locking ? "Couldn’t confirm sign-out. " : "Statistics are unavailable. Please try again.");
      if (locking) {
        const retry = document.createElement("button");
        retry.type = "button";
        retry.textContent = "Retry lock";
        retry.addEventListener("click", startLock);
        message.append(retry);
      }
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    if (active && !password.disabled && password.value) load("POST", "#dashboard-title");
  });
  report.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.hasAttribute("data-lock")) {
      startLock();
    } else if (button.hasAttribute("data-refresh")) {
      load("GET", "[data-refresh]");
    } else if (button.dataset.days) {
      days = Number(button.dataset.days);
      load("GET", "[aria-pressed=true]");
    } else if (button.dataset.reportId && button.dataset.reportStatus) {
      load("PATCH", "#stats-reports-heading", {
        id: button.dataset.reportId,
        status: button.dataset.reportStatus,
      });
    }
  });

  function select(selected) {
    if (selected === active) return;
    active = selected;
    clear();
    if (active) load("GET");
  }
  window.addEventListener("pagehide", () => select(false));
  document.addEventListener("visibilitychange", () => select(!panel.hidden && !document.hidden));
  return select;
}

const selectStatistics = statisticsPanel();

// The HTML contains every guide. Without JS the links remain ordinary anchors.
const navigation = document.querySelector(".sections");
if (navigation) {
  const views = [...document.querySelectorAll("[data-view]")];
  const tabs = [...navigation.querySelectorAll("a")];
  const getTarget = hash => document.getElementById(hash === "#stats" ? "statistics" : hash.slice(1));
  navigation.setAttribute("role", "tablist");
  for (const tab of tabs) {
    tab.setAttribute("role", "tab");
    const panel = getTarget(tab.hash);
    tab.setAttribute("aria-controls", panel.id);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", tab.id);
    panel.tabIndex = 0;
  }

  function show(hash, scroll) {
    const target = getTarget(hash);
    const current = target?.closest("[data-view]") || views[0];
    for (const view of views) view.hidden = view !== current;
    selectStatistics(current.id === "statistics" && !document.hidden);
    for (const tab of tabs) {
      const selected = tab.hash === "#" + current.id;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    }
    for (const model of document.querySelectorAll("[data-model]")) {
      model.hash = current === views[0] ? "" : "#" + current.id;
    }
    if (target instanceof HTMLDetailsElement) target.open = true;
    if (!scroll) return;
    if (target && target !== current && current.contains(target)) {
      target.scrollIntoView({ block: "start" });
    } else if (navigation.getBoundingClientRect().top < 0) {
      navigation.scrollIntoView({ block: "start" });
    }
  }

  document.addEventListener("click", event => {
    const link = event.target.closest('a[href^="#"]');
    if (!link || event.defaultPrevented || event.button || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey) return;
    const target = getTarget(link.hash);
    if (!target?.closest("[data-view]")) return;
    event.preventDefault();
    if (link.dataset.method) document.getElementById(link.dataset.method).checked = true;
    if (location.hash !== link.hash) history.pushState(null, "", link.hash);
    show(link.hash, true);
    const focus = link.parentElement === navigation ? link :
      target instanceof HTMLDetailsElement ? target.querySelector("summary") : target;
    focus.focus({ preventScroll: true });
  });

  navigation.addEventListener("keydown", event => {
    const index = tabs.indexOf(event.target);
    if (index < 0) return;
    const actions = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0, End: tabs.length - 1, " ": index,
    };
    if (!Object.hasOwn(actions, event.key)) return;
    event.preventDefault();
    tabs[actions[event.key]].click();
  });
  show(location.hash, false);
  window.addEventListener("hashchange", () => show(location.hash, true));
  window.addEventListener("pageshow", () => show(location.hash, false));
}

const status = document.querySelector('[role="status"]');
let timeout;
for (const button of document.querySelectorAll("[data-copy]")) {
  const code = document.getElementById(button.dataset.copy);
  button.hidden = false;
  button.addEventListener("click", async () => {
    clearTimeout(timeout);
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.classList.add("copied");
      status.textContent = code.id === "digest" ? "SHA-256 copied" : "Command copied";
      setTimeout(() => button.classList.remove("copied"), 1800);
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      status.textContent = "Text selected. Use Copy on your device.";
    }
    timeout = setTimeout(() => { status.textContent = ""; }, 2600);
  });
}
