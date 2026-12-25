import { KeyboardEvent, PointerEvent, ReactNode } from 'react'

import { SIDEBAR_WIDTH } from '../../store/useUIStore'

type SidebarProps = {
  label: string
  width: number
  defaultWidth: number
  onResize: (width: number) => void
  children: ReactNode
}

/** A panel right of the calendar. Its left edge can be dragged; a double click resets it. */
const Sidebar = ({ label, width, defaultWidth, onResize, children }: SidebarProps) => {
  const handlePointerDown = (e: PointerEvent<HTMLDivElement>) => {
    e.preventDefault()
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  const handlePointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) onResize(window.innerWidth - e.clientX)
  }

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'ArrowLeft') onResize(width + 16)
    if (e.key === 'ArrowRight') onResize(width - 16)
  }

  return (
    <aside
      aria-label={label}
      style={{ width }}
      className="app-panel relative max-w-[50vw] shrink-0 border-l border-slate-200 bg-sidebar dark:border-slate-800"
    >
      <div
        role="separator"
        aria-label={`Resize ${label}`}
        aria-orientation="vertical"
        aria-valuenow={width}
        aria-valuemin={SIDEBAR_WIDTH.min}
        aria-valuemax={SIDEBAR_WIDTH.max}
        tabIndex={0}
        title="Drag to resize, double-click to reset"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onDoubleClick={() => onResize(defaultWidth)}
        onKeyDown={handleKeyDown}
        className="absolute inset-y-0 -left-1 z-40 w-2 cursor-col-resize touch-none hover:bg-accent-500/50 active:bg-accent-500"
      />
      {children}
    </aside>
  )
}

export default Sidebar
