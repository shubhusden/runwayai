import React, { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { AlertCircle, CheckCircle2, KeyRound, PlaneTakeoff, ShieldCheck } from 'lucide-react'

import { useAuth } from '../hooks/useAuth'
import type { UserRole } from '../types/api'

type AuthTab = 'signin' | 'register' | 'recovery'

export function AuthPage() {
  const { user, loading, configured, signIn, signUp, requestPasswordReset } = useAuth()
  const [tab, setTab] = useState<AuthTab>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [role, setRole] = useState<Exclude<UserRole, 'admin'>>('inspector')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  if (!loading && user) {
    return <Navigate to="/" replace />
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setSubmitting(true)

    try {
      if (tab === 'signin') {
        await signIn(email.trim(), password)
      } else if (tab === 'register') {
        const res = await signUp({
          email: email.trim(),
          password,
          fullName: fullName.trim(),
          role,
        })
        if (res.requiresEmailVerification) {
          setNotice('Account created. Check your email inbox to confirm your address before signing in.')
          setTab('signin')
        }
      } else {
        await requestPasswordReset(email.trim())
        setNotice('Password recovery link sent. Check your email to set a new password.')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#070D19] px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
            <PlaneTakeoff className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">RunwayAI</h1>
          <p className="mt-1 text-sm text-slate-400">
            AI-Powered Runway Inspection & Defect Monitoring
          </p>
        </div>

        {!configured && (
          <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-200">
            <p className="font-semibold text-amber-300">Supabase Configuration Required</p>
            <p className="mt-1 leading-relaxed">
              Set <code className="font-mono">VITE_SUPABASE_URL</code> and{' '}
              <code className="font-mono">VITE_SUPABASE_ANON_KEY</code> in{' '}
              <code className="font-mono">frontend/.env.local</code> (or Vercel Environment Variables)
              to enable Supabase Auth and Storage.
            </p>
          </div>
        )}

        <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-6 shadow-2xl">
          <div className="mb-6 grid grid-cols-3 gap-1 rounded-lg bg-[#070D19] p-1">
            <button
              type="button"
              onClick={() => {
                setTab('signin')
                setError(null)
                setNotice(null)
              }}
              className={`rounded-md py-2 text-xs font-medium transition ${
                tab === 'signin'
                  ? 'bg-sky-500/20 text-sky-300 ring-1 ring-sky-500/30'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('register')
                setError(null)
                setNotice(null)
              }}
              className={`rounded-md py-2 text-xs font-medium transition ${
                tab === 'register'
                  ? 'bg-sky-500/20 text-sky-300 ring-1 ring-sky-500/30'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Register
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('recovery')
                setError(null)
                setNotice(null)
              }}
              className={`rounded-md py-2 text-xs font-medium transition ${
                tab === 'recovery'
                  ? 'bg-sky-500/20 text-sky-300 ring-1 ring-sky-500/30'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Reset
            </button>
          </div>

          {error && (
            <div className="mb-4 flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div className="mb-4 flex items-start gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              <span>{notice}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {tab === 'register' && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Mercer"
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="inspector@airport.org"
                className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            {tab !== 'recovery' && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                />
              </div>
            )}

            {tab === 'register' && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Operational Role
                </label>
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value as Exclude<UserRole, 'admin'>)}
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
                >
                  <option value="inspector">Runway Inspector (Create & Manage Inspections)</option>
                  <option value="researcher">Aviation Researcher (Create & Analyze)</option>
                  <option value="viewer">Operations Viewer (Read-Only)</option>
                </select>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting || !configured}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {tab === 'recovery' ? (
                <>
                  <KeyRound className="h-4 w-4" />
                  {submitting ? 'Sending Recovery Link...' : 'Send Password Recovery Email'}
                </>
              ) : (
                <>
                  <ShieldCheck className="h-4 w-4" />
                  {submitting
                    ? 'Authenticating...'
                    : tab === 'signin'
                      ? 'Sign In via Supabase'
                      : 'Create Account'}
                </>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
