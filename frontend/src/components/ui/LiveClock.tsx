import { useState, useEffect } from 'react'

const LiveClock = ({ timeFormat }: { timeFormat: '12h' | '24h' }) => {
  const [time, setTime] = useState(new Date())

  useEffect(() => {
    const interval = setInterval(() => setTime(new Date()), 1000)
    return () => clearInterval(interval)
  }, [])

  return (
    <time className="mr-2 font-numeric text-sm tabular-nums text-slate-600 dark:text-slate-400">
      {time.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: timeFormat === '12h' ? 'h12' : 'h23',
      })}
    </time>
  )
}

export default LiveClock
