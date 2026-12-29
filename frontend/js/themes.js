// PureStream Téma & Modern Web Guidance segédmodul
const STORAGE_THEME_KEY = 'purestream-theme-settings';
const STORAGE_SCHEME_KEY = 'color-scheme';

export const THEME_MIGRATION = {
  'roon-dark': 'retro-tube',
  'oled-vu': 'mcintosh-vu',
  'studio-light': 'scandi-editorial',
  ambient: 'vinyl-lounge',
};

export const THEME_DEFAULTS_MAP = {
  'retro-tube': { accent: '#d9a441', color_scheme: 'dark', show_vu: true },
  'mcintosh-vu': { accent: '#22c55e', color_scheme: 'dark', show_vu: true },
  'scandi-editorial': { accent: '#d9a441', color_scheme: 'dark', show_vu: true },
  'vinyl-lounge': { accent: '#e09152', color_scheme: 'dark', show_vu: true },
};

export function normalizeThemeId(id) {
  if (!id) return 'retro-tube';
  if (THEME_DEFAULTS_MAP[id]) return id;
  if (THEME_MIGRATION[id]) return THEME_MIGRATION[id];
  return 'retro-tube';
}

export const DEFAULT_THEME = {
  theme: 'retro-tube',
  color_scheme: 'dark', // 'system' | 'light' | 'dark'
  accent: '#d9a441',
  blur_strength: 48,
  show_vu: true,
  show_tech_badges: true,
  radius: 14,
  density: 'comfortable',
  bg_opacity: 42,
  bg_blur: 0,
  backgrounds: {},
};

export function loadStoredTheme() {
  try {
    const raw = localStorage.getItem(STORAGE_THEME_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return { ...DEFAULT_THEME, ...parsed, theme: normalizeThemeId(parsed.theme) };
    }
  } catch {
    // ignore storage errors
  }
  return { ...DEFAULT_THEME };
}

export function applyColorScheme(scheme) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (!meta) return;
  try {
    if (scheme === 'light' || scheme === 'dark') {
      meta.content = scheme;
      localStorage.setItem(STORAGE_SCHEME_KEY, scheme);
    } else {
      meta.content = 'light dark';
      localStorage.removeItem(STORAGE_SCHEME_KEY);
    }
  } catch {
    meta.content = scheme === 'light' || scheme === 'dark' ? scheme : 'light dark';
  }
}

export function applyTheme(settings, persist = true) {
  const merged = { ...DEFAULT_THEME, ...settings };
  merged.theme = normalizeThemeId(merged.theme);
  const root = document.documentElement;
  root.dataset.theme = merged.theme;
  root.dataset.density = merged.density;
  root.dataset.techBadges = String(Boolean(merged.show_tech_badges));
  root.dataset.showVu = String(Boolean(merged.show_vu));
  root.style.setProperty('--accent', merged.accent);
  root.style.setProperty('--blur-strength', `${Number(merged.blur_strength) || 48}px`);
  root.style.setProperty('--radius', `${Number(merged.radius) || 14}px`);

  const bgOpacity = Math.max(5, Math.min(100, Number(merged.bg_opacity ?? 42)));
  const bgBlur = Math.max(0, Math.min(48, Number(merged.bg_blur ?? 0)));
  const activeBg = (merged.backgrounds && merged.backgrounds[merged.theme]) || '';
  root.dataset.hasCustomBg = activeBg ? 'true' : 'false';
  root.style.setProperty('--custom-bg-opacity', String(bgOpacity / 100));
  root.style.setProperty('--custom-bg-blur', `${bgBlur}px`);
  const customBgEl = document.getElementById('custom-bg');
  if (customBgEl) {
    customBgEl.style.backgroundImage = activeBg ? `url("${activeBg}")` : 'none';
  }

  applyColorScheme(merged.color_scheme);

  const themeMeta = document.querySelector('meta[name="theme-color"]');
  if (themeMeta) {
    if (merged.color_scheme === 'light') {
      themeMeta.content = '#f4f5f7';
    } else if (merged.theme === 'mcintosh-vu') {
      themeMeta.content = '#050608';
    } else if (merged.theme === 'scandi-editorial') {
      themeMeta.content = '#161616';
    } else if (merged.theme === 'vinyl-lounge') {
      themeMeta.content = '#110c09';
    } else {
      themeMeta.content = '#cbc4b5';
    }
  }

  if (persist) {
    try {
      localStorage.setItem(STORAGE_THEME_KEY, JSON.stringify(merged));
    } catch {
      // ignore storage errors
    }
  }
  return merged;
}

export function syncSliderVars(slider) {
  if (!slider) return;
  slider.style.setProperty('--attr-min', slider.min || 0);
  slider.style.setProperty('--attr-max', slider.max || 100);
  slider.style.setProperty('--control-value', slider.value);
}

export function bindCrossTabThemeListener(onExternalChange) {
  window.addEventListener('storage', (ev) => {
    if (ev.key === STORAGE_SCHEME_KEY) {
      const meta = document.querySelector('meta[name="color-scheme"]');
      if (meta) meta.content = ev.newValue ?? 'light dark';
    }
    if (ev.key === STORAGE_THEME_KEY && ev.newValue) {
      try {
        const parsed = JSON.parse(ev.newValue);
        applyTheme(parsed, false);
        onExternalChange?.(parsed);
      } catch {
        // ignore
      }
    }
  });
}

// Safari fallback for <dialog closedby="any">
export function installDialogClosedByFallback() {
  if ('closedBy' in HTMLDialogElement.prototype) return;
  const outside = (e, dialog) => {
    const r = dialog.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    dialog.addEventListener('pointerdown', (e) => {
      pressedOutside = outside(e, dialog);
    });
    dialog.addEventListener('pointerup', (e) => {
      if (pressedOutside && outside(e, dialog)) dialog.close();
    });
  }
}

// Fast 24x24 dominant cover accent extraction
export function extractCoverColor(imgEl) {
  try {
    const canvas = document.createElement('canvas');
    canvas.width = 24;
    canvas.height = 24;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) return null;
    ctx.drawImage(imgEl, 0, 0, 24, 24);
    const data = ctx.getImageData(0, 0, 24, 24).data;
    let rSum = 0, gSum = 0, bSum = 0, count = 0;
    for (let i = 0; i < data.length; i += 4) {
      const r = data[i], g = data[i + 1], b = data[i + 2];
      const max = Math.max(r, g, b);
      const min = Math.min(r, g, b);
      const sat = max === 0 ? 0 : (max - min) / max;
      const lum = (r + g + b) / 3;
      if (lum > 35 && lum < 225 && sat > 0.18) {
        const w = 1 + sat * 2;
        rSum += r * w;
        gSum += g * w;
        bSum += b * w;
        count += w;
      }
    }
    if (count < 2) return null;
    const r = Math.min(255, Math.round(rSum / count));
    const g = Math.min(255, Math.round(gSum / count));
    const b = Math.min(255, Math.round(bSum / count));
    return `rgb(${r}, ${g}, ${b})`;
  } catch {
    return null;
  }
}
