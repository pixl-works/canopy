import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { busy, healthQuery, meQuery, useReadRepo } from '@/api/queries'
import { type Project } from '@/api/types'
import { AddRepo } from '@/features/start/add-repo'
import { SourceRow } from '@/features/start/source-row'
import { type Theme, keptTheme, setTheme } from '@/lib/theme'
import { Segments } from '@/ui/segments'
import { Account } from './account'
import { AgentKeys } from './agent-keys'
import { GitHosts } from './git-hosts'
import { ModelSettings } from './model-settings'
import { Hotspots } from './hotspots'
import { People } from './people'
import { Projects } from './projects'
import { Section } from './section'

const THEMES = [
  ['system', 'Like the system'],
  ['light', 'Light'],
  ['dark', 'Dark'],
] as const

export function SettingsPage({ project }: { project: Project }) {
  const read = useReadRepo(project.key)
  const [theme, choose] = useState<Theme>(keptTheme)
  const { data: health } = useQuery(healthQuery)
  const { data: me } = useQuery(meQuery)
  const admin = project.role === 'admin'
  const manage = admin || project.role === 'manage'
  return (
    <main className="relative overflow-auto">
      <div className="page max-w-[820px]">
        <h2 className="text-2xl">Settings</h2>
        <section className="mt-7">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-xl">Repos in {project.name}</h3>
            {manage && project.sources.length > 0 && (
              <button type="button" className="btn" disabled={busy(project.sources)} onClick={() => read.mutate(null)}>
                {busy(project.sources) ? 'Reading' : 'Read all again'}
              </button>
            )}
          </div>
          <ul className="mb-6">
            {project.sources.map((source) => (
              <SourceRow key={source.key} project={project.key} source={source} manage={manage} />
            ))}
          </ul>
          {manage && <AddRepo project={() => Promise.resolve(project.key)} />}
        </section>
        {admin && me && (
          <Section id="git-hosts" title="Git hosts">
            <GitHosts key={project.key} project={project.key} shared={me.shared} />
          </Section>
        )}
        {admin && me?.shared && (
          <Section id="people" title={`People in ${project.name}`}>
            <People key={project.key} project={project.key} />
          </Section>
        )}
        {manage && (
          <Section title="Places where order matters">
            <Hotspots key={project.key} project={project} />
          </Section>
        )}
        {admin && me && (
          <Section id="model" title="Model for free questions">
            <ModelSettings project={project} shared={me.shared} />
          </Section>
        )}
        {me?.shared && (
          <Section id="agent-keys" title="Your coding agents">
            <AgentKeys />
          </Section>
        )}
        <Section id="projects-section" title="Projects">
          <Projects current={project.key} admin={me?.admin ?? false} />
        </Section>
        <Section title="Look">
          <Segments
            label="Theme"
            value={theme}
            options={THEMES}
            onChange={(next) => {
              choose(next)
              setTheme(next)
            }}
          />
        </Section>
        {me?.shared && (
          <Section title="Signed in">
            <Account me={me} />
          </Section>
        )}
        <Section title="About this Canopy">
          {health && (
            <p className="text-muted wrap-anywhere">
              Version {health.version}.{' '}
              {health.folder && (
                <>
                  Its data is in <span className="code">{health.folder}</span>.{' '}
                </>
              )}
              {!health.parser && 'The code parser is fetched the first time a repo is read.'}
            </p>
          )}
        </Section>
      </div>
    </main>
  )
}
