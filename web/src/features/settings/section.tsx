import { type ReactNode } from 'react'

export function Section({ id, title, children }: { id?: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="border-line mt-10 border-t pt-7">
      <h3 className="mb-3 text-xl">{title}</h3>
      {children}
    </section>
  )
}
