// sized to their label; the plain names below stretch to fill their container
export const primaryButtonInline =
  'h-11 rounded-lg bg-accent px-5 font-medium text-accent-fg shadow-sm transition hover:brightness-110 active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50'

export const secondaryButtonInline =
  'h-11 rounded-lg border border-line bg-card px-5 font-medium transition-colors hover:border-muted/50 hover:bg-surface disabled:cursor-not-allowed disabled:opacity-50'

export const dangerButtonInline =
  'h-11 rounded-lg bg-danger px-5 font-medium text-accent-fg transition hover:brightness-110 active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50'

// for compact rows (inline edits, the course header)
export const smallPrimaryButton =
  'h-9 rounded-lg bg-accent px-3 text-sm font-medium text-accent-fg shadow-sm transition hover:brightness-110 active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50'

export const smallSecondaryButton =
  'h-9 rounded-lg border border-line bg-card px-3 text-sm font-medium transition-colors hover:border-muted/50 hover:bg-surface disabled:cursor-not-allowed disabled:opacity-50'

export const primaryButton = `${primaryButtonInline} w-full`

export const secondaryButton = `${secondaryButtonInline} w-full`
