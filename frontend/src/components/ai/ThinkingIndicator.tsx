import { useEffect, useState } from 'react'

import { useAIStore } from '../../store/useAIStore'

const SLOW_AFTER_SECONDS = 20

/** Moving dots and a clock, so that a slow local model does not look stuck. */
const ThinkingIndicator = () => {
  const { pendingSince, isStartingModel } = useAIStore()
  const [now, setNow] = useState(Date.now())

  useEffect(() => {
    const interval = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(interval)
  }, [])

  const seconds = Math.max(0, Math.floor((now - pendingSince) / 1000))

  return (
    <div className="text-sm text-slate-600 dark:text-slate-400">
      <div className="flex items-center gap-3">
        <span className="flex gap-1" aria-hidden="true">
          {[0, 150, 300].map((delay) => (
            <span
              key={delay}
              style={{ animationDelay: `${delay}ms` }}
              className="h-2 w-2 animate-bounce rounded-full bg-accent-600 motion-reduce:animate-none dark:bg-accent-400"
            />
          ))}
        </span>
        <span role="status">{isStartingModel ? 'Starting the model' : 'Thinking'}</span>
        <span className="ml-auto tabular-nums">{seconds} s</span>
      </div>
      {seconds >= SLOW_AFTER_SECONDS && (
        <p className="mt-2">You can close this panel. It opens again when the answer is ready.</p>
      )}
    </div>
  )
}

export default ThinkingIndicator
