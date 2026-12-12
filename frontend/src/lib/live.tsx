import { createContext, useContext, useEffect, useRef, useState, ReactNode } from 'react'
import type { Job } from './api'

interface LiveState {
  connected: boolean
  jobs: Record<string, Job>
  telemetry: Record<string, number>
  vram: Record<string, any> | null
  busy: string | null
  version: number            // bumps whenever a project changed server-side
}

const Ctx = createContext<LiveState>({ connected: false, jobs: {}, telemetry: {}, vram: null, busy: null, version: 0 })

export function LiveProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<LiveState>({ connected: false, jobs: {}, telemetry: {}, vram: null, busy: null, version: 0 })
  const retry = useRef(0)

  useEffect(() => {
    let ws: WebSocket | null = null
    let closed = false
    let timer: number | undefined
    const connect = () => {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${location.host}/ws`)
      ws.onopen = () => { retry.current = 0; setState(s => ({ ...s, connected: true })) }
      ws.onclose = () => {
        setState(s => ({ ...s, connected: false }))
        if (!closed) timer = window.setTimeout(connect, Math.min(5000, 500 * 2 ** retry.current++))
      }
      ws.onmessage = ev => {
        const m = JSON.parse(ev.data)
        setState(s => {
          if (m.type === 'job') {
            const finished = ['done', 'failed', 'cancelled'].includes(m.job.status)
            return { ...s, jobs: { ...s.jobs, [m.job.id]: m.job }, vram: m.vram ?? s.vram, version: finished ? s.version + 1 : s.version }
          }
          if (m.type === 'telemetry') return { ...s, telemetry: m.gpu, busy: m.busy }
          if (m.type === 'project') return { ...s, version: s.version + 1 }
          if (m.type === 'hello') return { ...s, busy: m.busy }
          return s
        })
      }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); ws?.close() }
  }, [])

  return <Ctx.Provider value={state}>{children}</Ctx.Provider>
}

export const useLive = () => useContext(Ctx)

/** Latest state of the most recent job for a project (live via websocket, seeded from REST). */
export function useProjectJob(projectId: string | undefined, seed: Job[] | undefined): Job | null {
  const { jobs } = useLive()
  const byId: Record<string, Job> = {}
  for (const j of seed ?? []) byId[j.id] = j
  // websocket updates are always newer than the REST snapshot
  for (const j of Object.values(jobs)) if (j.project_id === projectId) byId[j.id] = j
  const sorted = Object.values(byId).sort((a, b) => b.created - a.created)
  return sorted[0] ?? null
}
