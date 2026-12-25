export const REMINDERS_OFF = -1

/** Such as "2 h before". Works for every value, also one that no list offers. */
export const formatReminder = (minutes: number): string => {
  if (minutes < 0) return 'Off'
  if (minutes === 0) return 'When it starts'
  if (minutes % 1440 === 0) return minutes === 1440 ? '1 day before' : `${minutes / 1440} days before`
  if (minutes % 60 === 0) return `${minutes / 60} h before`
  return `${minutes} min before`
}
