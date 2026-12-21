// Runs before the first paint, so a dark page never flashes white. src/lib/theme.ts does the rest.
;(function () {
  var kept = null
  try {
    kept = localStorage.getItem('canopy-theme')
  } catch (e) {
    kept = null
  }
  var dark = kept === 'dark' || (kept !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
})()
