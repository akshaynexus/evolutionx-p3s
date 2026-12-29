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

function openResource() {
  const target = document.getElementById(location.hash.slice(1));
  if (target instanceof HTMLDetailsElement && !target.open) target.open = true;
}
openResource();
window.addEventListener("hashchange", openResource);
for (const link of document.querySelectorAll("[data-open]")) {
  link.addEventListener("click", () => {
    document.getElementById(link.dataset.open).open = true;
  });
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
