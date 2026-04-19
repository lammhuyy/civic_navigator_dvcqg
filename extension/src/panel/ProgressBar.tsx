export function ProgressBar(props: {
  currentStep: number
  totalSteps: number
  label: string
  actionTier: "inform" | "confirm" | "handoff"
}) {
  const { currentStep, totalSteps, label, actionTier } = props
  const pct = totalSteps > 0 ? Math.min(100, Math.max(0, (currentStep / totalSteps) * 100)) : 0
  const color =
    actionTier === "inform" ? "bg-emerald-400" : actionTier === "confirm" ? "bg-amber-400" : "bg-rose-400"

  return (
    <div className="border-b border-slate-200 px-3 py-2">
      <div className="text-xs font-medium text-slate-700">Bước {currentStep} / {totalSteps}</div>
      <div className="mt-1 h-2 w-full rounded bg-slate-100">
        <div className={`h-2 rounded ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <div className="mt-1 text-xs text-slate-600">{label}</div>
    </div>
  )
}
