import { useState, type FormEvent } from 'react'

interface AnswerFormProps {
  waiting: boolean
  onSend: (text: string) => Promise<boolean>
}

export function AnswerForm({ waiting, onSend }: AnswerFormProps) {
  const [draft, setDraft] = useState('')

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const text = draft
    if (waiting || !text.trim()) return
    setDraft('')
    // If the answer did not arrive, put it back, unless something new was typed.
    if (!(await onSend(text))) setDraft((now) => now || text)
  }

  return (
    <form className="answer-form" onSubmit={(event) => void submit(event)}>
      {/* The field is never disabled, because that would take the cursor away. */}
      <input
        aria-label="Your answer"
        autoComplete="off"
        autoFocus
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        placeholder="Type your answer"
      />
      <button type="submit" aria-disabled={waiting || !draft.trim()}>
        Send
      </button>
    </form>
  )
}
