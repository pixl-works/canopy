import { describe, expect, it } from 'vitest'
import { type Suggestion } from '@/api/types'
import { complete, lastName } from './suggest'

const row = (label: string, target = label): Suggestion => ({ type: 'symbol', label, target, repo: 'shop', path: 'a.py' })

describe('the ask box', () => {
  it('searches names, not small words', () => {
    expect(lastName('who uses')).toBe('')
    expect(lastName('who uses load_user')).toBe('load_user')
    expect(lastName('what breaks if I change GET /api/us')).toBe('GET /api/us')
  })

  it('turns a bare name into a whole question', () => {
    expect(complete('load', 'load', row('load_user'), [row('load_user')])).toBe('What breaks if I change load_user?')
  })

  it('keeps what was typed before the name', () => {
    expect(complete('who uses load', 'load', row('load_user'), [row('load_user')])).toBe('who uses load_user')
  })

  it('says which one when two things share a name', () => {
    const two = [row('save', 'shop:a.py:3'), row('save', 'shop:b.py:9')]
    expect(complete('who uses save', 'save', two[1] ?? row(''), two)).toBe('who uses shop:b.py:9')
  })
})
