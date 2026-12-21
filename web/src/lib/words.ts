export const count = (n: number, one: string, more = `${one}s`) => `${n.toLocaleString('en')} ${n === 1 ? one : more}`

export const fileName = (path: string) => path.split('/').pop() ?? path

/** The last folder and the file, enough to tell two files with one name apart. */
export const shortPath = (path: string) => path.split('/').slice(-2).join('/')

const pad = (n: number) => String(n).padStart(2, '0')

export function moment(when: string | number) {
  const d = new Date(typeof when === 'number' ? when * 1000 : when)
  if (Number.isNaN(d.getTime())) return ''
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const LANGUAGES: Record<string, string> = {
  typescript: 'TypeScript',
  javascript: 'JavaScript',
  tsx: 'TypeScript React',
  jsx: 'JavaScript React',
  csharp: 'C#',
  cpp: 'C++',
  php: 'PHP',
  yaml: 'YAML',
  xml: 'XML',
}

export const languageName = (name: string) => LANGUAGES[name] ?? name.charAt(0).toUpperCase() + name.slice(1)
