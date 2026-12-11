import { useEffect, useState } from 'react'

import { api } from '../services/api'
import type { Airport, Runway } from '../types/api'

/**
 * Shared cascading Airport + Runway selector hook used across dashboard and
 * history filter bars so runway fetching is not duplicated per page.
 */
export function useAirportRunways(airportId: string) {
  const [airports, setAirports] = useState<Airport[]>([])
  const [runways, setRunways] = useState<Runway[]>([])

  useEffect(() => {
    let active = true
    api
      .listAirports()
      .then((rows) => {
        if (active) setAirports(rows)
      })
      .catch(() => {
        if (active) setAirports([])
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    let active = true
    if (!airportId) {
      setRunways([])
      return
    }
    api
      .listRunways(airportId)
      .then((rows) => {
        if (active) setRunways(rows)
      })
      .catch(() => {
        if (active) setRunways([])
      })
    return () => {
      active = false
    }
  }, [airportId])

  return { airports, runways }
}

export function AirportRunwaySelects({
  airports,
  runways,
  airportId,
  runwayId,
  onAirportChange,
  onRunwayChange,
}: {
  airports: Airport[]
  runways: Runway[]
  airportId: string
  runwayId: string
  onAirportChange: (airportId: string) => void
  onRunwayChange: (runwayId: string) => void
}) {
  return (
    <>
      <select
        value={airportId}
        onChange={(e) => {
          onAirportChange(e.target.value)
          onRunwayChange('')
        }}
        aria-label="Filter by airport"
        className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
      >
        <option value="">All Airports</option>
        {airports.map((a) => (
          <option key={a.id} value={a.id}>
            {a.airport_code ? `${a.airport_code} · ` : ''}
            {a.airport_name}
          </option>
        ))}
      </select>

      <select
        value={runwayId}
        onChange={(e) => onRunwayChange(e.target.value)}
        disabled={!airportId}
        aria-label="Filter by runway"
        className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none disabled:opacity-45"
      >
        <option value="">All Runways</option>
        {runways.map((r) => (
          <option key={r.id} value={r.id}>
            RWY {r.runway_identifier}
          </option>
        ))}
      </select>
    </>
  )
}
