import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Activity,
  FileText,
  Gauge,
  GitCompare,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PlaneTakeoff,
  PlusCircle,
  ScanSearch,
  Settings,
  ShieldAlert,
  X,
} from 'lucide-react'

import { RoleBadge } from '../components/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { HealthStatus } from '../types/api'

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/inspections/new', label: 'New Inspection', icon: PlusCircle },
  { to: '/inspections', label: 'Inspection History', icon: History },
  { to: '/analysis', label: 'Defect Analysis', icon: ScanSearch },
  { to: '/severity', label: 'Severity', icon: Gauge },
  { to: '/monitoring', label: 'Runway Monitoring', icon: Activity },
  { to: '/comparisons', label: 'Historical Comparison', icon: GitCompare },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export function AppShell() {
  const { profile, signOut } = useAuth()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [health, setHealth] = useState<HealthStatus | null>(null)

  useEffect(() => {
    let active = true
    api
      .getHealth()
      .then((h) => {
        if (active) setHealth(h)
      })
      .catch(() => {
        if (active) setHealth(null)
      })
    return () => {
      active = false
    }
  }, [])

  const isYoloLive =
    health?.ai_inference_mode?.toLowerCase() === 'yolo' && Boolean(health.ai_inference_configured)

  const handleLogout = async () => {
    await signOut()
    navigate('/auth')
  }

  const navContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
            <PlaneTakeoff className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-wide text-slate-100">RunwayAI</p>
            <p className="font-mono text-[10px] uppercase tracking-widest text-slate-400">
              Ops Telemetry v2.0
            </p>
          </div>
        </div>

        <nav className="space-y-1 px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                    isActive
                      ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30'
                      : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-100'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            )
          })}
        </nav>
      </div>

      <div className="border-t border-slate-800/80 p-4">
        <div className="mb-3 rounded-lg border border-slate-800 bg-[#0B1324] p-3">
          <p className="truncate text-xs font-medium text-slate-100">
            {profile?.full_name || profile?.email || 'Authenticated User'}
          </p>
          <p className="truncate font-mono text-[11px] text-slate-400">{profile?.email}</p>
          <div className="mt-2">
            <RoleBadge role={profile?.role ?? 'inspector'} />
          </div>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800/60 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-red-500/40 hover:bg-red-500/10 hover:text-red-300"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen bg-[#070D19] text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-800/90 bg-[#0B1222] lg:block">
        {navContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 border-r border-slate-800 bg-[#0B1222]">
            <button
              type="button"
              aria-label="Close navigation menu"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded p-1 text-slate-400 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
            {navContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/90 bg-[#0B1222]/90 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              <span>
                Academic Prototype — Decision support only; all findings require human verification.
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {health ? (
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] uppercase tracking-wider ${
                  isYoloLive
                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                    : 'border-amber-500/40 bg-amber-500/10 text-amber-300'
                }`}
              >
                {isYoloLive ? 'AI Mode: YOLO Live' : 'AI Mode: Demo'}
              </span>
            ) : (
              <span className="rounded-full border border-slate-700 bg-slate-800/70 px-2.5 py-0.5 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                API: Checking
              </span>
            )}
            <span className="hidden rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 font-mono text-[11px] text-sky-300 sm:inline-flex">
              Vercel + Supabase
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
