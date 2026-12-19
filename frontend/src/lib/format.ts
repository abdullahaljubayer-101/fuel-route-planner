const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const usdPrice = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
})
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const oneDecimal = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

export const money = (value: number): string => usd.format(value)
export const pricePerGallon = (value: number): string => usdPrice.format(value)
export const miles = (value: number): string => `${whole.format(value)} mi`
export const gallons = (value: number): string => `${oneDecimal.format(value)} gal`

/** 49.8 -> "49 h 48 min"; 0.5 -> "30 min". */
export function duration(hours: number): string {
  const totalMinutes = Math.round(hours * 60)
  const h = Math.floor(totalMinutes / 60)
  const m = totalMinutes % 60
  if (h === 0) return `${m} min`
  return m === 0 ? `${h} h` : `${h} h ${m} min`
}
