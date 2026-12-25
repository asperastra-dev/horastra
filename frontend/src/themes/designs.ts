/** To add a design: list it here and set its variables in a CSS file like panel.css.
 * Each one has a light and a dark side. */
export const DESIGNS = [
  { value: 'classic', label: 'Classic' },
  { value: 'panel', label: 'Panel' },
] as const

export type Design = (typeof DESIGNS)[number]['value']

export const DEFAULT_DESIGN: Design = 'classic'

/** A design from another version of the app falls back to the default. */
export const knownDesign = (design: string): Design =>
  DESIGNS.find(({ value }) => value === design)?.value ?? DEFAULT_DESIGN
