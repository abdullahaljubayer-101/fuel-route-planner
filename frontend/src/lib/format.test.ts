import { describe, expect, it } from 'vitest'
import { duration, gallons, miles, money, pricePerGallon } from './format'

describe('formatting', () => {
  it('writes money, prices, miles and gallons', () => {
    expect(money(714.48)).toBe('$714.48')
    expect(pricePerGallon(3.2823)).toBe('$3.282')
    expect(miles(2810.7)).toBe('2,811 mi')
    expect(gallons(38.22)).toBe('38.2 gal')
  })

  it('writes durations in hours and minutes', () => {
    expect(duration(49.8)).toBe('49 h 48 min')
    expect(duration(0.5)).toBe('30 min')
    expect(duration(13)).toBe('13 h')
  })
})
