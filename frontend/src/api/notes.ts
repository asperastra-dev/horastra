import { AINote } from '../types/ai'
import { apiFetch } from './client'

const write = (method: 'POST' | 'PUT', text: string): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ text }),
})

/** What the assistant remembers about the user */
export const notesApi = {
  getNotes: () => apiFetch<AINote[]>('/notes/'),
  createNote: (text: string) => apiFetch<AINote>('/notes/', write('POST', text)),
  updateNote: (id: number, text: string) => apiFetch<AINote>(`/notes/${id}`, write('PUT', text)),
  deleteNote: (id: number) => apiFetch<null>(`/notes/${id}`, { method: 'DELETE' }),
}
