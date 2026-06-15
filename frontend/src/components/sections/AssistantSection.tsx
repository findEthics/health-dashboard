import { useState, useRef, useEffect } from 'react'
import { useMorningBrief, useNightlyBrief, useChat, type AssistantResponse } from '../../hooks/useAssistant'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  model?: string
}

function AssistantCard({
  title,
  description,
  buttonLabel,
  onTrigger,
  isPending,
  result,
  error,
}: {
  title: string
  description: string
  buttonLabel: string
  onTrigger: () => void
  isPending: boolean
  result: AssistantResponse | undefined
  error: Error | null
}) {
  const [mainText, basedOn] = result
    ? splitBasedOn(result.output)
    : ['', '']

  return (
    <div className="bg-gray-800 rounded-xl p-5 flex flex-col gap-4">
      <div>
        <h3 className="text-white font-semibold text-lg">{title}</h3>
        <p className="text-gray-400 text-sm mt-1">{description}</p>
      </div>
      <button
        onClick={onTrigger}
        disabled={isPending}
        className="self-start px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white text-sm font-medium transition-colors"
      >
        {isPending ? 'Generating...' : buttonLabel}
      </button>
      {error && <p className="text-red-400 text-sm">{error.message}</p>}
      {result && (
        <div className="space-y-3">
          <p className="text-gray-200 text-sm leading-relaxed whitespace-pre-wrap">{mainText}</p>
          {basedOn && (
            <p className="text-gray-500 text-xs border-t border-gray-700 pt-2">{basedOn}</p>
          )}
          <p className="text-gray-600 text-xs">Model: {result.model_name}</p>
        </div>
      )}
    </div>
  )
}

function splitBasedOn(text: string): [string, string] {
  const idx = text.indexOf('Based on:')
  if (idx === -1) return [text, '']
  return [text.slice(0, idx).trim(), text.slice(idx).trim()]
}

export function AssistantSection() {
  const morningBrief = useMorningBrief()
  const nightlyBrief = useNightlyBrief()
  const chat = useChat()

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)
  const hasInteracted = useRef(false)

  useEffect(() => {
    if (!hasInteracted.current) return
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, chat.isPending])

  const handleSend = () => {
    const trimmed = input.trim()
    if (!trimmed || chat.isPending) return
    hasInteracted.current = true
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }])
    setInput('')
    chat.mutate(
      { message: trimmed },
      {
        onSuccess: (data) => {
          setMessages((prev) => [
            ...prev,
            { role: 'assistant', content: data.output, model: data.model_name },
          ])
        },
        onError: (err) => {
          setMessages((prev) => [
            ...prev,
            { role: 'assistant', content: `Error: ${err.message}` },
          ])
        },
      }
    )
  }

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold text-white">AI Health Assistant</h2>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <AssistantCard
          title="Morning Brief"
          description="A personalised readiness summary based on last night's sleep and recent trends."
          buttonLabel="Get Morning Brief"
          onTrigger={() => morningBrief.mutate()}
          isPending={morningBrief.isPending}
          result={morningBrief.data}
          error={morningBrief.error}
        />
        <AssistantCard
          title="Nightly Brief"
          description="Today's activity summary, sleep readiness, and a wind-down recommendation."
          buttonLabel="Get Nightly Brief"
          onTrigger={() => nightlyBrief.mutate()}
          isPending={nightlyBrief.isPending}
          result={nightlyBrief.data}
          error={nightlyBrief.error}
        />
      </div>

      <div className="bg-gray-800 rounded-xl flex flex-col h-[300px] md:h-[480px]">
        <div className="px-5 py-3 border-b border-gray-700">
          <h3 className="text-white font-semibold">Chat</h3>
          <p className="text-gray-400 text-xs mt-0.5">Ask questions about your health data</p>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {messages.length === 0 && (
            <p className="text-gray-600 text-sm text-center mt-8">
              Ask something like "Why were my steps lower last week?"
            </p>
          )}
          {messages.map((msg, i) => {
            const [mainText, basedOn] = msg.role === 'assistant' ? splitBasedOn(msg.content) : [msg.content, '']
            return (
              <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[80%] rounded-xl px-4 py-2.5 text-sm ${
                    msg.role === 'user'
                      ? 'bg-teal-700 text-white'
                      : 'bg-gray-700 text-gray-200'
                  }`}
                >
                  <p className="whitespace-pre-wrap leading-relaxed">{mainText}</p>
                  {basedOn && (
                    <p className="text-gray-400 text-xs border-t border-gray-600 mt-2 pt-1.5">{basedOn}</p>
                  )}
                  {msg.model && msg.model !== 'guardrail' && (
                    <p className="text-gray-500 text-xs mt-1">Model: {msg.model}</p>
                  )}
                </div>
              </div>
            )
          })}
          {chat.isPending && (
            <div className="flex justify-start">
              <div className="bg-gray-700 rounded-xl px-4 py-2.5 text-sm text-gray-400 animate-pulse">
                Thinking...
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="p-3 border-t border-gray-700 flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSend()}
            placeholder="Ask about your health data..."
            className="flex-1 bg-gray-700 text-white rounded-lg px-4 py-2 text-sm placeholder-gray-500 outline-none focus:ring-1 focus:ring-teal-500"
          />
          <button
            onClick={handleSend}
            disabled={chat.isPending || !input.trim()}
            className="p-2 bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white rounded-lg transition-colors flex items-center justify-center shrink-0"
            aria-label="Send"
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="22" y1="2" x2="11" y2="13"/>
              <polygon points="22 2 15 22 11 13 2 9 22 2"/>
            </svg>
          </button>
        </div>
      </div>
    </div>
  )
}
