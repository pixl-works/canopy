import { expect, test } from 'vitest'
import { lightPlaces } from './scene'

test('places from a model light up without lines between them', () => {
  const lit = lightPlaces([4, 7, 4, -1])
  expect([...(lit?.files.keys() ?? [])]).toEqual([4, 7])
  expect(lit?.links).toEqual([])
})

test('nothing lights up when no place is on the map', () => {
  expect(lightPlaces([-1])).toBeNull()
})
