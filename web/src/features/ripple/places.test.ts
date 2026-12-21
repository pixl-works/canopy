import { expect, it } from 'vitest'
import { places } from './places'

const root = (id: number, name: string, path = 'a.py') => ({ id, name, path, kind: 'method', repo: 'shop', line: id, file: 0, test: false })

it('shows a class with its constructors and methods as one place', () => {
  const [one, two, ...rest] = places([root(1, 'Basket'), root(2, 'Basket'), root(3, 'add'), root(4, 'tidy', 'b.py')])
  expect([one?.first.name, one?.ids, one?.more]).toEqual(['Basket', [1, 2, 3], 1])
  expect([two?.first.name, two?.more]).toEqual(['tidy', 0])
  expect(rest).toEqual([])
})
