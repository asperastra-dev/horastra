export type TaskStatus = 'backlog' | 'scheduled' | 'done'

export interface Task {
  id: number
  title: string
  description?: string
  duration_minutes: number
  status: TaskStatus
  is_fixed: boolean  // Fixed anchor (unmovable) vs Flexible task
  start_time?: string // ISO 8601 datetime
  end_time?: string   // ISO 8601 datetime
  not_before?: string | null // First day it may be done on, YYYY-MM-DD
  deadline?: string | null // Last day it may be done on
  reminder_minutes?: number | null // Before the start, -1 for never, null as in the settings
  recurring_template_id?: number | null // ID of recurring template if this is a recurring task
  import_key?: string | null // Which record of an imported file it is
  created_at: string
  updated_at: string
}

export interface TaskCreate {
  title: string
  description?: string
  duration_minutes: number
  status?: TaskStatus
  is_fixed?: boolean
  not_before?: string | null
  deadline?: string | null
  reminder_minutes?: number | null
  start_time?: string
  end_time?: string
  import_key?: string | null
}

export interface TaskUpdate {
  title?: string
  description?: string
  duration_minutes?: number
  status?: TaskStatus
  is_fixed?: boolean
  not_before?: string | null
  deadline?: string | null
  reminder_minutes?: number | null
  start_time?: string
  end_time?: string
}
