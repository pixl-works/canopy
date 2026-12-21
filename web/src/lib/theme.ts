export type Theme = 'system' | 'light' | 'dark'

const KEY = 'canopy-theme'
export const THEME_EVENT = 'canopy-theme'

export function keptTheme(): Theme {
  try {
    const kept = localStorage.getItem(KEY)
    return kept === 'light' || kept === 'dark' ? kept : 'system'
  } catch {
    return 'system' // storage is off, for example in a private window
  }
}

function paint(theme: Theme) {
  const dark = theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  dispatchEvent(new Event(THEME_EVENT))
}

export function setTheme(theme: Theme) {
  try {
    localStorage.setItem(KEY, theme)
  } catch {
    // Not kept, but still applied below.
  }
  paint(theme)
}

export function watchTheme() {
  paint(keptTheme())
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => paint(keptTheme()))
}
