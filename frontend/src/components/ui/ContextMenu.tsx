import { useEffect, useRef } from 'react'

type ContextMenuProps = {
  x: number
  y: number
  theme: 'dark' | 'light'
  items: { label: string; action: () => void }[]
  onClose: () => void
}

const ContextMenu = ({ x, y, theme, items, onClose }: ContextMenuProps) => {
  const bgClass = theme === 'dark' ? 'bg-slate-800 border-slate-700' : 'bg-white border-slate-200'
  const textClass = theme === 'dark' ? 'text-slate-200' : 'text-slate-900'
  const hoverClass = theme === 'dark' ? 'hover:bg-slate-700' : 'hover:bg-slate-100'

  const menuRef = useRef<HTMLDivElement>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  // For the keyboard: the menu key opens it on a task, Tab goes through it, Escape closes it
  useEffect(() => {
    const opener = document.activeElement
    menuRef.current?.querySelector('button')?.focus()
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.preventDefault()
      e.stopPropagation()
      onCloseRef.current()
    }
    document.addEventListener('keydown', handleKeyDown, true)
    return () => {
      document.removeEventListener('keydown', handleKeyDown, true)
      if (document.activeElement === document.body && opener instanceof HTMLElement) opener.focus()
    }
  }, [])

  // Calculate menu dimensions
  const menuWidth = 192 // w-48 = 12rem = 192px
  const menuHeight = items.length * 40 + 16 // Each item ~40px + padding
  
  // Adjust position to prevent overflow
  let adjustedX = x
  let adjustedY = y
  
  // Check right edge
  if (x + menuWidth > window.innerWidth) {
    adjustedX = window.innerWidth - menuWidth - 10
  }
  
  // Check bottom edge
  if (y + menuHeight > window.innerHeight) {
    adjustedY = window.innerHeight - menuHeight - 10
  }
  
  // Check left edge
  if (adjustedX < 10) {
    adjustedX = 10
  }
  
  // Check top edge
  if (adjustedY < 10) {
    adjustedY = 10
  }

  return (
    <div
      ref={menuRef}
      className={`fixed z-50 w-48 rounded-xl border p-2 text-sm shadow-xl ${bgClass} ${textClass}`}
      style={{ top: adjustedY, left: adjustedX }}
    >
      {items.map((item, i) => (
        item.label === '---' ? (
          <div key={i} className={`my-1 border-t ${theme === 'dark' ? 'border-slate-700' : 'border-slate-200'}`} />
        ) : (
          <button
            key={i}
            onClick={item.action}
            className={`w-full rounded-lg px-3 py-2 text-left ${hoverClass}`}
          >
            {item.label}
          </button>
        )
      ))}
    </div>
  )
}

export default ContextMenu