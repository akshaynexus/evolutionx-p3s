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

// The HTML contains every guide. Without JS the links remain ordinary anchors.
const navigation = document.querySelector(".sections");
if (navigation) {
  const views = [...document.querySelectorAll("[data-view]")];
  const tabs = [...navigation.querySelectorAll("a")];
  const getTarget = hash => document.getElementById(hash.slice(1));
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
