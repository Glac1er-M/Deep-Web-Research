(() => {
  const storageKey = 'deep-web-research.theme';
  const config = window.deepWebResearchThemeConfig;
  const root = document.documentElement;
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'theme-toggle';
  toggle.setAttribute('aria-label', '浅色主题');
  toggle.setAttribute('aria-pressed', 'false');
  toggle.title = '切换深色或浅色主题';
  toggle.innerHTML = `
    <span class="theme-moon" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
        <path d="M20.9 13.35A9 9 0 0 1 10.65 3.1 9 9 0 1 0 20.9 13.35Z"/>
      </svg>
    </span>
    <span class="theme-sun" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round">
        <circle cx="12" cy="12" r="4"/>
        <path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42m0-14.14-1.42 1.42m-11.3 11.3-1.42 1.42"/>
      </svg>
    </span>`;
  document.querySelector('.masthead-inner').append(toggle);

  function apply(theme) {
    if (theme !== 'light' && theme !== 'dark') return;
    root.dataset.theme = theme;
    toggle.setAttribute('aria-pressed', String(theme === 'light'));
  }

  function cache(theme) {
    if (storage) {
      try { storage.setItem(storageKey, theme); } catch {}
    }
  }

  let storage;
  try {
    storage = window.localStorage;
    apply(storage.getItem(storageKey));
  } catch {
    storage = null;
  }
  window.addEventListener('storage', event => {
    if (event.key === storageKey) apply(event.newValue ?? 'dark');
  });

  let revision = 0;
  let pending = Promise.resolve();
  let unsaved = false;
  let refreshing = false;

  async function request(theme) {
    const response = await fetch(config.url, {
      method: theme ? 'PUT' : 'GET',
      cache: 'no-store',
      headers: {'X-DWR-Theme-Key': config.key, ...(theme && {'Content-Type': 'application/json'})},
      body: theme ? JSON.stringify({theme}) : undefined,
      signal: AbortSignal.timeout(2200)
    });
    if (!response.ok) throw new Error('Theme service unavailable');
    return (await response.json()).theme;
  }

  async function refresh() {
    if (refreshing || unsaved) return;
    refreshing = true;
    const before = revision;
    try {
      const theme = await request();
      if (before === revision) {
        apply(theme);
        cache(theme);
      }
    } catch {
      // Keep the current browser preference while the local service is offline.
    } finally {
      refreshing = false;
    }
  }

  toggle.addEventListener('click', () => {
    const theme = root.dataset.theme === 'light' ? 'dark' : 'light';
    apply(theme);
    cache(theme);
    if (!config) return;
    const before = ++revision;
    unsaved = true;
    pending = pending.then(() => request(theme)).catch(() => {}).finally(() => {
      if (before === revision) unsaved = false;
    });
  });

  if (config) {
    refresh();
    window.setInterval(() => { if (!document.hidden) refresh(); }, 900);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  }
})();
