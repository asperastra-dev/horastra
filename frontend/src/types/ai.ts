export type AIResponseType = 'plan' | 'clarify' | 'analyze'

export interface AIPlanRequest {
  prompt: string
  history: { prompt: string; plan: AIPlan; applied: boolean }[]
  include_explanation?: boolean
}

// Who picked the start time: the user named it, the assistant chose it, or it stays as it was
export type AITimeChoice = 'user' | 'assistant' | 'same'

// Minutes before the start, -1 for never, or back to the setting
export type AIReminder = number | 'usual'

export interface AITaskCreatePayload {
  title: string
  description?: string | null
  duration_minutes: number
  is_fixed: boolean
  status: 'backlog' | 'scheduled'
  not_before?: string | null
  deadline?: string | null
  reminder_minutes?: AIReminder | null
  start_time?: string | null
}

export interface AICreateTaskAction {
  type: 'create_task'
  time_choice?: AITimeChoice | null
  reason?: string | null
  task: AITaskCreatePayload
}

export interface AITaskUpdateSet {
  title?: string
  description?: string | null
  duration_minutes?: number
  is_fixed?: boolean
  status?: 'backlog' | 'scheduled' | 'done'
  not_before?: string | null
  deadline?: string | null
  reminder_minutes?: AIReminder | null
  start_time?: string | null
}

export interface AIUpdateTaskAction {
  type: 'update_task'
  time_choice?: AITimeChoice | null
  reason?: string | null
  task_id: number
  set: AITaskUpdateSet
}

export interface AIDeleteTaskAction {
  type: 'delete_task'
  task_id: number
}

export interface AIRecurringTemplatePayload {
  title: string
  time: string
  duration_minutes: number
  days: string[]
  reminder_minutes?: AIReminder | null
}

export interface AICreateRecurringAction {
  type: 'create_recurring'
  template: AIRecurringTemplatePayload
}

export interface AIUpdateRecurringAction {
  type: 'update_recurring'
  template_id: number
  set: { reminder_minutes: AIReminder }
}

export interface AIDeleteRecurringAction {
  type: 'delete_recurring'
  template_id: number
}

export interface AIRememberAction {
  type: 'remember'
  note: string
}

export interface AIForgetAction {
  type: 'forget'
  note_id: number
  note?: string | null
}

export interface AINote {
  id: number
  text: string
}

export type AIPlanAction =
  | AICreateTaskAction
  | AIUpdateTaskAction
  | AIDeleteTaskAction
  | AICreateRecurringAction
  | AIUpdateRecurringAction
  | AIDeleteRecurringAction
  | AIRememberAction
  | AIForgetAction

export interface AIPlan {
  intent?: string | null
  response_type: AIResponseType
  summary?: string | null
  warnings: string[]
  questions: string[]
  actions: AIPlanAction[]
}

export interface AIPlanResponse {
  plan: AIPlan
  conversation: string[]
  success: boolean
  error?: string | null
}

export interface AIApplySummary {
  created_tasks: number[]
  updated_tasks: number[]
  deleted_tasks: number[]
  created_recurring: number[]
  updated_recurring: number[]
  deleted_recurring: number[]
  created_notes: number[]
  deleted_notes: number[]
}

export interface AIApplyResponse {
  success: boolean
  summary: AIApplySummary
  error?: string | null
  undo_id?: string | null // Takes the plan back
}

export interface LLMProvider {
  id: string
  label: string
  model: string
  is_configured: boolean
  key_env: string | null // null for local servers, they need no key
  key_source: 'app' | 'env' | null // null if there is no key
  key_end: string // The last characters, the whole key never comes here
}

export interface LLMSettings {
  provider: string
  env_file: string // Another place for the keys
  key_storage: string | null // What keeps the keys typed in the app, null if it cannot
  server_path: string // llama-server, which runs a GGUF file
  providers: LLMProvider[]
}
