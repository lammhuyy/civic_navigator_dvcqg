import { useEffect, useRef } from "react"

export type ChatMessage = {
  id: string
  role: "user" | "agent" | "system"
  text: string
}

export function ChatFeed({ messages }: { messages: ChatMessage[] }) {
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" })
  }, [messages])

  return (
    <div className="flex-1 overflow-auto px-3 py-3">
      <div className="space-y-2">
        {messages.map((m) => (
          <div
            key={m.id}
            className={
              m.role === "user"
                ? "flex justify-start"
                : m.role === "agent"
                  ? "flex justify-end"
                  : "flex justify-center"
            }
          >
            <div
              className={
                m.role === "system"
                  ? "max-w-[90%] whitespace-pre-wrap rounded-md bg-slate-100 px-3 py-2 text-xs text-slate-700"
                  : m.role === "user"
                    ? "max-w-[90%] whitespace-pre-wrap rounded-lg bg-slate-200 px-3 py-2 text-sm text-slate-900"
                    : "max-w-[90%] whitespace-pre-wrap rounded-lg bg-emerald-100 px-3 py-2 text-sm text-slate-900"
              }
            >
              {m.text}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>
    </div>
  )
}
