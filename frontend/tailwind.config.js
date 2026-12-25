import colors from 'tailwindcss/colors'

const SHADES = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]

/** Shades that every design can set, see src/themes */
const scale = (name) =>
  Object.fromEntries(SHADES.map((shade) => [shade, `rgb(var(--${name}-${shade}) / <alpha-value>)`]))

/** The shades of a Tailwind color as variables, for designs that do not set their own */
const defaults = (name, color) =>
  Object.fromEntries(
    SHADES.map((shade) => [`--${name}-${shade}`, color[shade].match(/\w\w/g).map((hex) => parseInt(hex, 16)).join(' ')])
  )

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        slate: scale('slate'),
        accent: scale('accent'),
        'on-accent': 'var(--on-accent)',
        page: 'var(--page)',
        surface: 'var(--surface)',
        sidebar: 'var(--sidebar)',
        'off-hours': 'var(--off-hours)',
        now: 'var(--now)',
      },
      borderRadius: {
        md: 'var(--radius-md)',
        lg: 'var(--radius-lg)',
        xl: 'var(--radius-xl)',
        '2xl': 'var(--radius-2xl)',
        day: 'var(--radius-day)',
      },
      fontFamily: {
        numeric: 'var(--font-numeric)',
      },
    },
  },
  plugins: [
    ({ addBase }) => addBase({ ':root': { ...defaults('slate', colors.slate), ...defaults('accent', colors.teal) } }),
  ],
}
