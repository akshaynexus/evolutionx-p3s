// Decorative SVGs inherit the surrounding foreground, including in dark mode.
const paths = {
  chart: '<path d="M3 3v16a2 2 0 0 0 2 2h16M8 15v-5m5 5V4m5 11V8"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
  moon: '<path d="M20.6 14.3A9 9 0 0 1 9.7 3.4a9 9 0 1 0 10.9 10.9Z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4M17.6 17.6 19 19m0-14-1.4 1.4M6.4 17.6 5 19"/>',
  github: '<path fill="currentColor" stroke="none" d="M12 1.3a11 11 0 0 0-3.48 21.44c.55.1.75-.24.75-.53v-2.06c-3.06.66-3.7-1.29-3.7-1.29-.5-1.27-1.23-1.61-1.23-1.61-1-.68.07-.67.07-.67 1.11.08 1.69 1.14 1.69 1.14.98 1.69 2.57 1.2 3.2.92.1-.72.38-1.2.7-1.48-2.44-.28-5.01-1.23-5.01-5.46 0-1.2.42-2.19 1.13-2.96-.11-.28-.49-1.4.11-2.92 0 0 .92-.3 3.02 1.13A10.6 10.6 0 0 1 12 6.58c.94.01 1.88.13 2.75.37 2.1-1.43 3.02-1.13 3.02-1.13.6 1.52.22 2.64.11 2.92.71.77 1.13 1.76 1.13 2.96 0 4.24-2.57 5.18-5.02 5.45.4.34.75 1.01.75 2.04v3.02c0 .29.2.64.76.53A11 11 0 0 0 12 1.3Z"/>',
  external: '<path d="M6 18 18 6M7.5 6H18v10.5"/>',
  guide: '<path d="M12 6c-2.4-1.8-6-2-10-1v14c4-1 7.6-.8 10 1 2.4-1.8 6-2 10-1V5c-4-1-7.6-.8-10 1Zm0 0v14"/>',
  help: '<circle cx="12" cy="12" r="9.5"/><path d="M9.4 9a2.65 2.65 0 1 1 4 2.3c-.9.55-1.4 1-1.4 2.1m0 3.2v.04"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  arrow: '<path d="M4.5 12h15m-6-6 6 6-6 6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  check: '<path d="m5 12 4.5 4.5L19 7"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="16" rx="3"/><path d="M8 3v4m8-4v4M4 10h16"/>',
  copy: '<rect x="8" y="8" width="12" height="14" rx="2"/><path d="M15.5 4.5V4A2 2 0 0 0 13.5 2H5.8a2 2 0 0 0-2 2v10a2 2 0 0 0 1 1.7"/>',
  android: '<path fill="currentColor" stroke="none" fill-rule="evenodd" d="M1 17.7a11 11 0 0 1 5.6-9.2L4.65 5.13a.68.68 0 0 1 1.18-.68l2 3.49a11.1 11.1 0 0 1 8.34 0l2-3.49a.68.68 0 0 1 1.18.68L17.4 8.5a11 11 0 0 1 5.6 9.2c.02.37-.22.62-.6.62H1.6c-.38 0-.62-.25-.6-.62Zm6.1-3a1.13 1.13 0 1 0 0-2.26 1.13 1.13 0 1 0 0 2.26Zm9.8 0a1.13 1.13 0 1 0 0-2.26 1.13 1.13 0 1 0 0 2.26Z"/>',
  shield: '<path d="m12 2 8 3v5c0 5-3.2 9.4-8 12-4.8-2.6-8-7-8-12V5l8-3Z"/><path d="m8.7 11.4 2.1 2.1 4.5-4.4"/>',
  notes: '<rect x="5" y="3" width="14" height="18" rx="2.5"/><path d="M9 8h6m-6 4h6m-6 4h3"/>',
  folder: '<path d="M3 7V6a2 2 0 0 1 2-2h5l2.5 2.5H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Zm0 2.5h18"/>',
  update: '<path d="M20 9a8.2 8.2 0 0 0-13.9-3L3.5 8.5m0-5v5h5M4 15a8.2 8.2 0 0 0 13.9 3l2.6-2.5m0 5v-5h-5"/>',
  phone: '<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/>',
  info: '<circle cx="12" cy="12" r="9.5"/><path d="M12 11v5m0-9v.2"/>',
  time: '<circle cx="12" cy="12" r="9.5"/><path d="M12 6v6l4 2"/>',
};

export function icon(name, size = 20) {
  return `<svg class="icon ${name}" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
}
