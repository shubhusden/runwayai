import { Compass } from 'lucide-react'

interface MilestonePlaceholderPageProps {
  title: string
  phase: string
  description: string
  deliverables: string[]
}

export function MilestonePlaceholderPage({
  title,
  phase,
  description,
  deliverables,
}: MilestonePlaceholderPageProps) {
  return (
    <div className="mx-auto max-w-3xl rounded-2xl border border-slate-800 bg-[#0F172A] p-8">
      <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 font-mono text-xs text-sky-300">
        <Compass className="h-3.5 w-3.5" />
        Scheduled for {phase}
      </div>
      <h1 className="text-xl font-semibold text-slate-100">{title}</h1>
      <p className="mt-2 text-sm leading-relaxed text-slate-400">{description}</p>
      <ul className="mt-5 list-disc space-y-1.5 pl-5 text-xs text-slate-300">
        {deliverables.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  )
}
