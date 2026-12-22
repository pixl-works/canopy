import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { modelQuery, type NewModel, useAllowModel, useConnectModel, useDropModel } from '@/api/queries'
import { type Project } from '@/api/types'

const EMPTY: NewModel = { address: '', name: '', key: '', ca: '' }

/** One connection for the whole Canopy. On a shared one it comes from the setup, and each project has its own switch. */
export function ModelSettings({ project, shared }: { project: Project; shared: boolean }) {
  const { data: model } = useQuery(modelQuery)
  const allow = useAllowModel(project.key)
  const drop = useDropModel()
  if (!model) return null
  const problem = allow.error ?? drop.error
  return (
    <>
      <p className="text-muted mb-3 max-w-[65ch]">
        A model can answer questions that Canopy does not understand by itself. It gets your question, names, paths, links and the titles of
        open changes. It never gets source code.
      </p>
      {model.name && (
        <p className="mb-4 wrap-anywhere">
          <b className="block">{model.name}</b>
          <span className="text-muted text-sm">{model.address}</span>
        </p>
      )}
      {model.name && shared && (
        <label className="flex items-center gap-2.5 py-1">
          <input
            type="checkbox"
            className="accent-act size-5"
            checked={project.model !== ''}
            disabled={allow.isPending}
            onChange={(event) => allow.mutate(event.target.checked)}
          />
          Let people in {project.name} ask this model
        </label>
      )}
      {model.name && !model.fixed && (
        <button
          type="button"
          className="btn"
          disabled={drop.isPending}
          onClick={() => {
            if (confirm(`Disconnect ${model.name} and delete its key here?`)) drop.mutate(undefined)
          }}
        >
          Disconnect
        </button>
      )}
      {!model.name && !model.fixed && <Connect />}
      {!model.name && model.fixed && <p>No model is connected. Whoever runs this Canopy can set one with CANOPY_MODEL_URL.</p>}
      {problem && (
        <p role="alert" className="text-root mt-3 max-w-[65ch] wrap-anywhere">
          {problem.message}
        </p>
      )}
    </>
  )
}

function Connect() {
  const [form, setForm] = useState(EMPTY)
  const connect = useConnectModel()
  const set = (part: Partial<NewModel>) => setForm((old) => ({ ...old, ...part }))
  const send = (event: FormEvent) => {
    event.preventDefault()
    if (form.address.trim()) connect.mutate(form)
  }
  return (
    <form onSubmit={send} className="grid max-w-[65ch] gap-3">
      <label className="block">
        <b className="mb-1.5 block">Address</b>
        <input
          className="field"
          placeholder="https://api.openai.com/v1"
          autoCapitalize="off"
          spellCheck={false}
          value={form.address}
          onChange={(event) => set({ address: event.target.value })}
        />
        <span className="text-muted mt-1.5 block text-sm">
          OpenAI, a Databricks workspace, a company gateway, or any other service with the same interface as OpenAI.
        </span>
      </label>
      <label className="block">
        <b className="mb-1.5 block">Model name</b>
        <input
          className="field"
          placeholder="As your provider calls it"
          autoCapitalize="off"
          spellCheck={false}
          value={form.name}
          onChange={(event) => set({ name: event.target.value })}
        />
      </label>
      <label className="block">
        <b className="mb-1.5 block">Key</b>
        <input
          className="field"
          type="password"
          autoComplete="off"
          value={form.key}
          onChange={(event) => set({ key: event.target.value })}
        />
      </label>
      <details>
        <summary className="cursor-pointer py-1">Company certificate</summary>
        <label className="mt-2 block">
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
      </details>
      <div>
        <button type="submit" className="btn" disabled={connect.isPending}>
          {connect.isPending ? 'Testing' : 'Test and save'}
        </button>
      </div>
      {connect.error && (
        <p role="alert" className="text-root wrap-anywhere whitespace-pre-wrap">
          {connect.error.message}
        </p>
      )}
    </form>
  )
}
