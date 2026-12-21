import { describe, expect, it } from 'vitest'
import { plansFrom, readWanted } from './plan'

describe('plansFrom', () => {
  it('drops empty rows and names a nameless one after what it touches', () => {
    const works = [
      { name: 'Pause', touches: 'GET /api/pause, src/app.py' },
      { name: 'Idea', touches: ' ' },
      { name: '', touches: 'load_user' },
    ]
    expect(plansFrom({ works })).toEqual({ plans: { Pause: ['GET /api/pause', 'src/app.py'], load_user: ['load_user'] }, changes: [] })
  })

  it('keeps two pieces of work with one name apart', () => {
    const works = [
      { name: 'Fix', touches: 'a.py' },
      { name: 'Fix', touches: 'b.py' },
    ]
    expect(Object.values(plansFrom({ works }).plans)).toEqual([['a.py'], ['b.py']])
  })
})

it('ignores nonsense in the address bar', () => {
  expect(readWanted({ works: [{ name: 1 }, 'x', null], changes: 'no' })).toEqual({ works: undefined, changes: undefined })
})
