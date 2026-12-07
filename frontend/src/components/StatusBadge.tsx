import type { InspectionStatus, UserRole } from '../types/api'

const STATUS_STYLES: Record<InspectionStatus, string> = {
  draft: 'border-slate-700 bg-slate-800/80 text-slate-300',
  uploaded: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  analyzing: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  analyzed: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  failed: 'border-red-500/40 bg-red-500/10 text-red-300',
}

const ROLE_STYLES: Record<UserRole, string> = {
  admin: 'border-purple-500/40 bg-purple-500/10 text-purple-300',
  inspector: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  researcher: 'border-teal-500/40 bg-teal-500/10 text-teal-300',
  viewer: 'border-slate-600 bg-slate-800 text-slate-300',
}

export function StatusBadge({ status }: { status: InspectionStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-xs uppercase tracking-wider ${STATUS_STYLES[status]}`}
    >
      {status}
    </span>
  )
}

export function RoleBadge({ role }: { role: UserRole }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider ${ROLE_STYLES[role]}`}
    >
      {role}
    </span>
  )
}
