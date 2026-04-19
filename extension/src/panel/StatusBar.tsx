export function StatusBar({ text }: { text: string }) {
  return (
    <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
      <div className="text-sm font-semibold text-slate-900">Civic Navigator</div>
      <div className="text-xs text-slate-600">{text}</div>
    </div>
  )
}
