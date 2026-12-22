import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { busy, healthQuery, useReadRepo } from '@/api/queries'
import { type Project } from '@/api/types'
import { AddRepo } from '@/features/start/add-repo'
import { SourceRow } from '@/features/start/source-row'
import { type Theme, keptTheme, setTheme } from '@/lib/theme'
import { Segments } from '@/ui/segments'
import { GitHosts } from './git-hosts'
import { Hotspots } from './hotspots'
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
  return (
    <main className="overflow-auto">
      <div className="page max-w-[820px]">
        <h2 className="text-2xl">Settings</h2>
        <section className="mt-7">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-xl">Repos in {project.name}</h3>
            {project.sources.length > 0 && (
              <button type="button" className="btn" disabled={busy(project.sources)} onClick={() => read.mutate(null)}>
                {busy(project.sources) ? 'Reading' : 'Read all again'}
              </button>
            )}
          </div>
          <ul className="mb-6">
            {project.sources.map((source) => (
              <SourceRow key={source.key} project={project.key} source={source} />
            ))}
          </ul>
          <AddRepo project={() => Promise.resolve(project.key)} />
        </section>
        <Section id="git-hosts" title="Git hosts">
          <GitHosts />
        </Section>
        <Section title="Places where order matters">
          <Hotspots key={project.key} project={project} />
        </Section>
        <Section id="projects-section" title="Projects">
          <Projects current={project.key} />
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
        <Section title="About this Canopy">
          {health && (
            <p className="text-muted wrap-anywhere">
              Version {health.version}. Its data is in <span className="code">{health.folder}</span>.{' '}
              {!health.parser && 'The code parser is fetched the first time a repo is read.'}
            </p>
          )}
        </Section>
      </div>
    </main>
  )
}
