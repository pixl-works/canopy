import { useSyncExternalStore } from 'react'

const query = () => matchMedia('(min-width: 820px)')

/** Room for a panel beside the map. The same width as in the styles. */
export const useWide = () =>
  useSyncExternalStore(
    (changed) => {
      const media = query()
      media.addEventListener('change', changed)
      return () => media.removeEventListener('change', changed)
    },
    () => query().matches,
  )
