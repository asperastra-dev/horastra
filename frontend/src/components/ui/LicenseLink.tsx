import { ReactNode } from 'react'

/** The desktop window opens it in the browser. */
const LicenseLink = ({ url, children }: { url: string; children: ReactNode }) => (
  <a
    href={url}
    target="_blank"
    rel="noreferrer"
    className="text-sm font-medium text-accent-700 underline dark:text-accent-400"
  >
    {children}
  </a>
)

export default LicenseLink
