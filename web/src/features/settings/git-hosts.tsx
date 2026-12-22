import { useQuery } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { hostsQuery, type NewLogin, useLogin, useLogout } from '@/api/queries'
import { IconButton } from '@/ui/icon-button'

const EMPTY: NewLogin = { address: '', token: '', user: '', ca: '' }
const KINDS: Record<string, string> = { bitbucket: 'Bitbucket', github: 'GitHub' }

/** Tokens go in here and never come back out: the server only tells which hosts have one. */
export function GitHosts({ project, shared }: { project: string; shared: boolean }) {
  const { data = [] } = useQuery(hostsQuery(project))
  const [form, setForm] = useState(EMPTY)
  const login = useLogin(project)
  const logout = useLogout(project)
  const set = (part: Partial<NewLogin>) => setForm((old) => ({ ...old, ...part }))
  const send = (event: FormEvent) => {
    event.preventDefault()
    if (form.address.trim() && form.token.trim()) login.mutate(form, { onSuccess: () => setForm(EMPTY) })
  }
  const problem = login.error ?? logout.error
  return (
    <>
      <p className="text-muted mb-3 max-w-[65ch]">
        For private repos over HTTPS. Create an access token on your git host that may only read, and save it here.{' '}
        {shared
          ? 'It is used for this project only. Everybody with a role here can then see the map of what the token can read.'
          : 'SSH addresses use the key of this machine.'}
      </p>
      <ul className="mb-4">
        {data.map((host) => (
          <li key={host.address} className="border-line flex items-center gap-3 py-2 not-first:border-t">
            <div className="min-w-0 flex-1">
              <b className="block wrap-anywhere">{host.address}</b>
              <span className="text-muted text-sm">{KINDS[host.kind] ?? 'Git host'}, token saved</span>
            </div>
            <IconButton
              icon={Trash2}
              label={`Delete the token for ${host.address}`}
              onClick={() => {
                if (confirm(`Delete the token for ${host.address}? Its private repos cannot be read again without one.`))
                  logout.mutate(host.address)
              }}
            />
          </li>
        ))}
      </ul>
      <form onSubmit={send} className="grid max-w-[65ch] gap-3">
        <label className="block">
          <b className="mb-1.5 block">Host</b>
          <input
            className="field"
            placeholder="https://bitbucket.example.com"
            autoCapitalize="off"
            spellCheck={false}
            value={form.address}
            onChange={(event) => set({ address: event.target.value })}
          />
        </label>
        <label className="block">
          <b className="mb-1.5 block">Access token</b>
          <input
            className="field"
            type="password"
            autoComplete="off"
            value={form.token}
            onChange={(event) => set({ token: event.target.value })}
          />
        </label>
        <details>
          <summary className="cursor-pointer py-1">{shared ? 'User name' : 'Company certificate or user name'}</summary>
          <div className="mt-2 grid gap-3">
            {!shared && (
              <label className="block">
                <span className="mb-1.5 block">Certificate file on this machine</span>
                <input
                  className="field"
                  placeholder="/etc/ssl/company-ca.pem"
                  autoCapitalize="off"
                  spellCheck={false}
                  value={form.ca}
                  onChange={(event) => set({ ca: event.target.value })}
                />
              </label>
            )}
            <label className="block">
              <span className="mb-1.5 block">User name, only if the host asks for one next to the token</span>
              <input
                className="field"
                autoComplete="off"
                autoCapitalize="off"
                spellCheck={false}
                value={form.user}
                onChange={(event) => set({ user: event.target.value })}
              />
            </label>
          </div>
        </details>
        <div>
          <button type="submit" className="btn" disabled={login.isPending}>
            {login.isPending ? 'Testing' : 'Test and save'}
          </button>
        </div>
      </form>
      {login.data && !login.isPending && !problem && (
        <p role="status" className="mt-3 max-w-[65ch] wrap-anywhere">
          {login.data.said}
        </p>
      )}
      {problem && (
        <p role="alert" className="text-root mt-3 max-w-[65ch] wrap-anywhere whitespace-pre-wrap">
          {problem.message}
        </p>
      )}
    </>
  )
}
