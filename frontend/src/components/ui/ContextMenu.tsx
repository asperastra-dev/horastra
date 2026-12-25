type ContextMenuProps = {
  x: number
  y: number
  theme: 'dark' | 'light'
  items: { label: string; action: () => void }[]
}

const ContextMenu = ({ x, y, theme, items }: ContextMenuProps) => {
  const bgClass = theme === 'dark' ? 'bg-slate-800 border-slate-700' : 'bg-white border-slate-200'
  const textClass = theme === 'dark' ? 'text-slate-200' : 'text-slate-900'
  const hoverClass = theme === 'dark' ? 'hover:bg-slate-700' : 'hover:bg-slate-100'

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