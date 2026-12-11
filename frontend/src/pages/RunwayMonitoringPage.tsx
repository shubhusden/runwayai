import React, { useEffect, useState } from 'react'
import { Plane, Plus, Trash2 } from 'lucide-react'

import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Airport, Runway } from '../types/api'

export function RunwayMonitoringPage() {
  const { profile } = useAuth()
  const [airports, setAirports] = useState<Airport[]>([])
  const [runwaysByAirport, setRunwaysByAirport] = useState<Record<string, Runway[]>>({})
  const [airportName, setAirportName] = useState('')
  const [airportCode, setAirportCode] = useState('')
  const [location, setLocation] = useState('')
  const [newRunways, setNewRunways] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)

  const canWrite = Boolean(profile && profile.role !== 'viewer')
  const isAdmin = profile?.role === 'admin'

  const loadAll = async () => {
    try {
      const apts = await api.listAirports()
      setAirports(apts)
      const pairs = await Promise.all(
        apts.map(async (apt) => [apt.id, await api.listRunways(apt.id)] as const),
      )
      setRunwaysByAirport(Object.fromEntries(pairs))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load airfield inventory')
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const handleAddAirport = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await api.createAirport({
        airport_name: airportName,
        airport_code: airportCode || undefined,
        location: location || undefined,
      })
      setAirportName('')
      setAirportCode('')
      setLocation('')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create airport')
    }
  }

  const handleAddRunway = async (e: React.FormEvent, airportId: string) => {
    e.preventDefault()
    const identifier = (newRunways[airportId] ?? '').trim()
    if (!identifier) return
    setError(null)
    try {
      await api.createRunway(airportId, { runway_identifier: identifier })
      setNewRunways((prev) => ({ ...prev, [airportId]: '' }))
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add runway')
    }
  }

  const handleDeleteAirport = async (airportId: string) => {
    if (!window.confirm('Delete this airport and its runways?')) return
    setError(null)
    try {
      await api.deleteAirport(airportId)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete airport')
    }
  }

  const handleDeleteRunway = async (airportId: string, runwayId: string) => {
    if (!window.confirm('Delete this runway?')) return
    setError(null)
    try {
      await api.deleteRunway(airportId, runwayId)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete runway')
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Runway Monitoring</h1>
        <p className="text-sm text-slate-400">
          Registered airports and runways persisted in Supabase PostgreSQL.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      {canWrite && (
        <form
          onSubmit={handleAddAirport}
          className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-[#0F172A] p-4 sm:grid-cols-4"
        >
          <input
            type="text"
            required
            value={airportName}
            onChange={(e) => setAirportName(e.target.value)}
            placeholder="Airport Name"
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
          />
          <input
            type="text"
            value={airportCode}
            onChange={(e) => setAirportCode(e.target.value.toUpperCase())}
            placeholder="ICAO/IATA Code (opt)"
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 font-mono text-xs text-slate-100"
          />
          <input
            type="text"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="City / Region (opt)"
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            <Plus className="h-3.5 w-3.5" />
            Register Airport
          </button>
        </form>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {airports.length === 0 ? (
          <div className="col-span-full rounded-xl border border-dashed border-slate-800 py-10 text-center text-xs text-slate-500">
            No airports registered yet.
          </div>
        ) : (
          airports.map((apt) => (
            <div key={apt.id} className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">{apt.airport_name}</h2>
                  <p className="text-xs text-slate-400">{apt.location || 'Location not specified'}</p>
                </div>
                <div className="flex items-center gap-2">
                  {apt.airport_code && (
                    <span className="rounded bg-sky-500/10 px-2 py-0.5 font-mono text-xs text-sky-300 ring-1 ring-sky-500/30">
                      {apt.airport_code}
                    </span>
                  )}
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() => handleDeleteAirport(apt.id)}
                      title="Delete airport"
                      className="rounded p-1 text-slate-500 hover:bg-red-500/10 hover:text-red-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                {(runwaysByAirport[apt.id] ?? []).length === 0 ? (
                  <span className="text-xs text-slate-500">No runways recorded yet</span>
                ) : (
                  (runwaysByAirport[apt.id] ?? []).map((rw) => (
                    <span
                      key={rw.id}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-1 font-mono text-xs text-slate-200"
                    >
                      <Plane className="h-3 w-3 text-sky-400" />
                      RWY {rw.runway_identifier}
                      {isAdmin && (
                        <button
                          type="button"
                          onClick={() => handleDeleteRunway(apt.id, rw.id)}
                          title="Delete runway"
                          className="ml-1 text-slate-500 hover:text-red-300"
                        >
                          ×
                        </button>
                      )}
                    </span>
                  ))
                )}
              </div>
              {canWrite && (
                <form onSubmit={(e) => handleAddRunway(e, apt.id)} className="mt-4 flex gap-2">
                  <input
                    type="text"
                    value={newRunways[apt.id] ?? ''}
                    onChange={(e) =>
                      setNewRunways((prev) => ({ ...prev, [apt.id]: e.target.value.toUpperCase() }))
                    }
                    placeholder="Add runway (e.g. 09L/27R)"
                    className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500"
                  />
                  <button
                    type="submit"
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                  >
                    <Plus className="h-3 w-3" />
                    Add
                  </button>
                </form>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
