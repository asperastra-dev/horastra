import { FormEvent, KeyboardEvent, useEffect, useRef } from 'react'
import { Send, Sparkles, Square, X } from 'lucide-react'

import PlanReview from './PlanReview'
import ThinkingIndicator from './ThinkingIndicator'
import { useAIStore } from '../../store/useAIStore'
import { useToastStore } from '../../store/useToastStore'
import { AIPlan } from '../../types/ai'

const EXAMPLES = [
  'Schedule my backlog for this week',
  'Find 2 hours for deep work tomorrow',
  'Move all Friday tasks to Monday',
  'Is my week too busy?',
]

const getMessage = (error: unknown, fallback: string) =>
  error instanceof Error && error.message ? error.message : fallback

const UserMessage = ({ text }: { text: string }) => (
  <p className="ml-auto w-fit max-w-[85%] whitespace-pre-line break-words rounded-xl bg-accent-100 px-4 py-2 text-sm dark:bg-accent-900/60">
    {text}
  </p>
)

/** Everything the assistant says besides the changes themselves. */
const ReplyText = ({ plan }: { plan: AIPlan }) => {
  const lines = [plan.summary, ...plan.questions, ...plan.warnings].filter(Boolean)
  if (!lines.length && !plan.actions.length) lines.push('No changes proposed.')
  return (
    <>
      {lines.map((line, index) => (
        <p key={index} className="whitespace-pre-line break-words text-sm">
          {line}
        </p>
      ))}
    </>
  )
}

type AIAssistantProps = {
  onScheduleChanged: () => Promise<void>
}

/** The conversation with the assistant, next to the calendar that previews its plan. */
const AIAssistant = ({ onScheduleChanged }: AIAssistantProps) => {
  const addToast = useToastStore((state) => state.addToast)
  const {
    prompt,
    turns,
    pendingPrompt,
    isApplying,
    error,
    includeExplanation,
    closeAssistant,
    setPrompt,
    toggleAction,
    setIncludeExplanation,
    submitPrompt,
    regenerate,
    stop,
    startOver,
    applyPlan,
    undoPlan,
  } = useAIStore()
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const isThinking = pendingPrompt !== null
  const isEmpty = !turns.length && !isThinking

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
    // The user may be busy elsewhere on the page when the answer comes
    if (!isThinking && document.activeElement === document.body) inputRef.current?.focus()
  }, [isThinking, turns.length, error])

  useEffect(() => inputRef.current?.focus(), [])

  const handleEscape = (e: KeyboardEvent) => {
    if (e.key !== 'Escape') return
    e.preventDefault() // Do not leave full screen too
    closeAssistant()
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    submitPrompt()
  }

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return
    e.preventDefault()
    submitPrompt()
  }

  const handleUndo = async (undoId: string) => {
    try {
      await undoPlan(undoId)
      await onScheduleChanged()
    } catch (err) {
      addToast(getMessage(err, 'Failed to undo the plan.'), 'error')
    }
  }

  const handleApply = async (turnId: number) => {
    try {
      await applyPlan(turnId)
      await onScheduleChanged()
    } catch (err) {
      addToast(getMessage(err, 'Failed to apply the plan.'), 'error')
    }
  }

  return (
    <div onKeyDown={handleEscape} className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-2 dark:border-slate-800">
        <Sparkles className="h-5 w-5 text-accent-600 dark:text-accent-400" />
        <h2 className="text-lg font-semibold">AI Assistant</h2>
        {!isEmpty && (
          <button
            onClick={startOver}
            disabled={isApplying}
            className="ml-auto rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            New chat
          </button>
        )}
        <button
          onClick={closeAssistant}
          aria-label="Close"
          className={`rounded-lg p-1.5 text-slate-600 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800 ${isEmpty ? 'ml-auto' : ''}`}
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="custom-scrollbar min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
        {isEmpty && (
          <>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Say what you need in your own words. You review every change before it is applied.
            </p>
            <div className="flex flex-wrap gap-2">
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  onClick={() => {
                    setPrompt(example)
                    inputRef.current?.focus()
                  }}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  {example}
                </button>
              ))}
            </div>
          </>
        )}

        {turns.map((turn, index) => (
          <div key={turn.id} className="space-y-3">
            <UserMessage text={turn.prompt} />
            <ReplyText plan={turn.plan} />
            {turn.plan.actions.length > 0 && (
              <PlanReview
                turn={turn}
                isLatest={index === turns.length - 1 && !isThinking}
                isBusy={isApplying}
                onToggle={(index) => toggleAction(turn.id, index)}
                onApply={() => handleApply(turn.id)}
                onRegenerate={regenerate}
                onUndo={handleUndo}
              />
            )}
          </div>
        ))}

        {isThinking && (
          <div className="space-y-3">
            <UserMessage text={pendingPrompt} />
            <ThinkingIndicator />
          </div>
        )}

        {error && (
          <p role="alert" className="break-words text-sm text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSubmit} className="border-t border-slate-200 p-4 dark:border-slate-800">
        <textarea
          ref={inputRef}
          rows={4}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={isEmpty ? 'What should I plan?' : 'Reply, or ask to change the plan'}
          // Grows with the text
          className="custom-scrollbar block max-h-[40vh] min-h-24 w-full resize-none rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm placeholder-slate-500 [field-sizing:content] dark:border-slate-700 dark:bg-slate-950 dark:placeholder-slate-400"
        />
        <div className="mt-3 flex items-center justify-between gap-2">
          <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
            <input
              type="checkbox"
              checked={includeExplanation}
              onChange={(e) => setIncludeExplanation(e.target.checked)}
            />
            Include explanation
          </label>
          {isThinking ? (
            <button
              key="stop" // Without a key Stop turns into Send mid-click and submits the form
              type="button"
              onClick={stop}
              className="flex h-9 items-center gap-2 rounded-lg border border-slate-300 px-4 text-sm font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              Stop
            </button>
          ) : (
            <button
              key="send"
              type="submit"
              disabled={!prompt.trim() || isApplying}
              className="flex h-9 items-center gap-2 rounded-lg bg-accent-700 px-4 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              Send
            </button>
          )}
        </div>
      </form>
    </div>
  )
}

export default AIAssistant
