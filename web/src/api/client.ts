/** The one door to the server. Errors carry the server's own words. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function words(response: Response) {
  const body: unknown = await response.json().catch(() => null)
  if (typeof body === 'object' && body !== null && 'error' in body && typeof body.error === 'string') return body.error
  return `The server answered ${response.status} ${response.statusText}`.trim()
}

/** Leaving is not part of the API: the server answers with a redirect, not with data. */
export async function signOut() {
  const response = await fetch('/logout', { method: 'POST', redirect: 'manual' })
  if (response.type !== 'opaqueredirect' && !response.ok) throw new ApiError(response.status, await words(response))
}

export async function api<T>(path: string, method: 'GET' | 'POST' | 'PATCH' | 'DELETE' = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Canopy is not running any more. Start it again with: canopy serve')
  }
  if (!response.ok) throw new ApiError(response.status, await words(response))
  return (await response.json()) as T
}
