import { MouseEvent, ReactNode, useEffect, useRef } from 'react'

type BackdropProps = {
  onClose?: () => void // Leave out while the dialog must stay open
  className?: string
  children: ReactNode
}

// Open dialogs in order, so that Escape closes only the top one
const openDialogs: symbol[] = []

const FOCUSABLE = 'a[href], button, input, select, textarea, summary, [tabindex]:not([tabindex="-1"])'

/** Tab goes round inside the dialog and never to the page behind it. */
const keepFocus = (e: KeyboardEvent, dialog: HTMLElement) => {
  const fields = [...dialog.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (field) => !field.matches(':disabled') && field.getClientRects().length > 0
  )
  const edge = e.shiftKey ? fields[0] : fields[fields.length - 1]
  const active = document.activeElement
  if (active !== edge && active !== dialog && dialog.contains(active)) return
  e.preventDefault()
  const next = e.shiftKey ? fields[fields.length - 1] : fields[0]
  next?.focus()
}

/** Dims the page behind a dialog. A press outside the dialog or Escape closes it. */
const Backdrop = ({ onClose, className = 'z-50', children }: BackdropProps) => {
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose
  const ref = useRef<HTMLDivElement>(null)
  const openerRef = useRef(document.activeElement) // Read before a field of the dialog takes the focus

  useEffect(() => {
    const id = Symbol()
    openDialogs.push(id)
    if (!ref.current?.contains(document.activeElement)) ref.current?.focus()
    const opener = openerRef.current
    const handleKeyDown = (e: KeyboardEvent) => {
      if (openDialogs[openDialogs.length - 1] !== id) return
      if (e.key === 'Tab') keepFocus(e, ref.current!)
      if (e.key !== 'Escape') return
      e.preventDefault()
      onCloseRef.current?.()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      openDialogs.splice(openDialogs.indexOf(id), 1)
      document.removeEventListener('keydown', handleKeyDown)
      const isFocusLost = !document.activeElement || document.activeElement === document.body
      if (isFocusLost && opener instanceof HTMLElement) opener.focus()
    }
  }, [])

  // Not onClick: selecting text and letting go outside the dialog would count as a click here
  const handleMouseDown = (e: MouseEvent) => {
    if (e.button === 0 && e.target === e.currentTarget) onClose?.()
  }

  return (
    <div
      ref={ref}
      tabIndex={-1}
      className={`fixed inset-0 flex items-center justify-center bg-black/50 p-4 outline-none ${className}`}
      onMouseDown={handleMouseDown}
    >
      {children}
    </div>
  )
}

export default Backdrop
