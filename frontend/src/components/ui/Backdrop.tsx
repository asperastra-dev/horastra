import { MouseEvent, ReactNode, useEffect, useRef } from 'react'

type BackdropProps = {
  onClose?: () => void // Leave out while the dialog must stay open
  className?: string
  children: ReactNode
}

// Open dialogs in order, so that Escape closes only the top one
const openDialogs: symbol[] = []

/** Dims the page behind a dialog. A press outside the dialog or Escape closes it. */
const Backdrop = ({ onClose, className = 'z-50', children }: BackdropProps) => {
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  useEffect(() => {
    const id = Symbol()
    openDialogs.push(id)
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || openDialogs[openDialogs.length - 1] !== id) return
      e.preventDefault()
      onCloseRef.current?.()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      openDialogs.splice(openDialogs.indexOf(id), 1)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [])

  // Not onClick: selecting text and letting go outside the dialog would count as a click here
  const handleMouseDown = (e: MouseEvent) => {
    if (e.button === 0 && e.target === e.currentTarget) onClose?.()
  }

  return (
    <div
      className={`fixed inset-0 flex items-center justify-center bg-black/50 p-4 ${className}`}
      onMouseDown={handleMouseDown}
    >
      {children}
    </div>
  )
}

export default Backdrop
