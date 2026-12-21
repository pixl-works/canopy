import { type Suggestion } from '@/api/types'
import { whatBreaks } from '@/lib/examples'

const FILLER =
  /^(what|who|whom|which|where|when|how|does|breaks?|changes?|changing|uses?|used|calls?|called|connect|reach|the|and|not|nobody|routes?|everything|lean|find|already)$/i

/** The last thing typed that could be a name. Names are searched, small words are not. */
export function lastName(text: string) {
  const last = /((?:GET|POST|PUT|PATCH|DELETE) )?[\w$/{}.:-]+$/i.exec(text)?.[0] ?? ''
  return last.length < 3 || FILLER.test(last) ? '' : last
}

/** The words before the name stay as typed. A bare name becomes a whole question. */
export function complete(text: string, last: string, pick: Suggestion, all: Suggestion[]) {
  const alone = all.filter((s) => s.label === pick.label).length === 1
  const target = alone ? pick.label : pick.target
  const before = text.slice(0, text.length - last.length)
  return before.trim() ? `${before}${target}` : whatBreaks(target)
}
