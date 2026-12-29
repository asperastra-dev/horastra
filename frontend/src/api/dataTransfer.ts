import { apiFetch } from './client'

export const EXPORT_SECTIONS = ['recurring', 'backlog', 'scheduled', 'settings'] as const

export type ExportSection = (typeof EXPORT_SECTIONS)[number]

export const SECTION_LABELS: Record<ExportSection, string> = {
  recurring: 'Recurring Tasks',
  backlog: 'Backlog Tasks',
  scheduled: 'Scheduled and Done Tasks',
  settings: 'Working Hours and AI Memory',
}

export interface ExportFile {
  version: number
  exported_at: string
  recurring?: unknown[]
  backlog?: unknown[]
  scheduled?: unknown[]
  settings?: unknown
  notes?: unknown[]
}

export interface ImportResult {
  messages: string[] // What did not come over as it is in the file. Lines after the first are details
  backup: string // The file with the data from before
}

export const dataTransferApi = {
  async exportData(sections: Record<ExportSection, boolean>): Promise<ExportFile> {
    const query = EXPORT_SECTIONS.map((name) => `${name}=${sections[name]}`).join('&')
    return apiFetch<ExportFile>(`/data/export?${query}`)
  },

  async importData(data: ExportFile, timeFormat: '12h' | '24h'): Promise<ImportResult> {
    return apiFetch<ImportResult>(`/data/import?time_format=${timeFormat}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
  },
}
