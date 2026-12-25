import { FormEvent, useEffect, useState } from 'react'
import { Trash2 } from 'lucide-react'

import { notesApi } from '../../api/notes'
import { useToastStore } from '../../store/useToastStore'
import { AINote } from '../../types/ai'

const MAX_LENGTH = 500
const fieldClass =
  'min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm placeholder-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:placeholder-slate-400'

const AIMemorySettings = () => {
  const addToast = useToastStore((state) => state.addToast)
  const [notes, setNotes] = useState<AINote[] | null>(null)
  const [newText, setNewText] = useState('')

  /** Waits for a change and shows what is stored now. */
  const change = async (request: Promise<unknown>) => {
    try {
      await request
      setNotes(await notesApi.getNotes())
      return true
    } catch (error) {
      addToast(error instanceof Error ? error.message : 'Failed to save the note', 'error')
      return false
    }
  }

  useEffect(() => {
    notesApi.getNotes().then(setNotes, (error: Error) => addToast(error.message, 'error'))
  }, [addToast])

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault()
    if (newText.trim() && (await change(notesApi.createNote(newText)))) setNewText('')
  }

  const handleEdit = (note: AINote, input: HTMLInputElement) => {
    const text = input.value.trim()
    if (!text) input.value = note.text
    else if (text !== note.text) change(notesApi.updateNote(note.id, text))
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600 dark:text-slate-400">
        The assistant takes these notes into account in every chat. It can suggest new ones, and saves
        them only when you apply them. With a cloud model, the notes are sent to its provider.
      </p>
      {notes && (
        <ul className="space-y-2">
          {notes.map((note) => (
            <li key={note.id} className="flex items-center gap-2">
              <input
                aria-label="Note"
                defaultValue={note.text}
                maxLength={MAX_LENGTH}
                onBlur={(e) => handleEdit(note, e.target)}
                onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
                className={fieldClass}
              />
              <button
                onClick={() => change(notesApi.deleteNote(note.id))}
                aria-label="Delete note"
                title="Delete note"
                className="rounded-lg p-2 text-slate-600 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={handleAdd} className="flex gap-2">
        <input
          aria-label="New note"
          value={newText}
          maxLength={MAX_LENGTH}
          onChange={(e) => setNewText(e.target.value)}
          placeholder="For example: I study best in the morning"
          className={fieldClass}
        />
        <button
          type="submit"
          disabled={!newText.trim()}
          className="rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:opacity-50"
        >
          Add
        </button>
      </form>
    </div>
  )
}

export default AIMemorySettings
