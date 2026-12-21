import { useSuspenseQuery } from '@tanstack/react-query'
import { projectQuery } from '@/api/queries'

/** The frame around every view has already loaded it, so this never waits. */
export const useProject = (key: string) => useSuspenseQuery(projectQuery(key)).data
