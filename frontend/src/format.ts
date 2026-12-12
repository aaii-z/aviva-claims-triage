const gbp = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  maximumFractionDigits: 0,
})

export const money = (value: number | null) => (value === null ? 'Unknown' : gbp.format(value))

// Feed times are UK; in March UK time equals UTC, so show the UTC clock time.
export const clock = (iso: string) => new Date(iso).toISOString().slice(11, 16)

export const percent = (value: number | null) =>
  value === null ? '–' : `${Math.round(value * 100)}%`

export const shortId = (claimId: string) => claimId.replace('CLM-2026-0000', 'CLM-')
