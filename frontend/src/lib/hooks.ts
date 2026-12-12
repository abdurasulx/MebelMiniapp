import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, FullProject, SystemInfo } from './api'
import { useLive } from './live'

export function useProject() {
  const { pid } = useParams()
  const { version } = useLive()
  const [project, setProject] = useState<FullProject | null>(null)
  const [error, setError] = useState<string | null>(null)
  const reload = useCallback(async () => {
    if (!pid) return
    try {
      const p = await api.project(pid)
      setProject(p)
      setError(null)
      try { localStorage.setItem('fas.currentProject', pid) } catch {}
    } catch (e: any) { setError(e.message) }
  }, [pid])
  useEffect(() => { reload() }, [reload, version])
  return { pid: pid!, project, reload, error, setProject }
}

export function useSystem(pollMs = 0) {
  const [sys, setSys] = useState<SystemInfo | null>(null)
  const load = useCallback(() => api.system().then(setSys).catch(() => {}), [])
  useEffect(() => {
    load()
    if (!pollMs) return
    const t = setInterval(load, pollMs)
    return () => clearInterval(t)
  }, [load, pollMs])
  return { sys, reload: load }
}

export function currentProjectId(): string | null {
  try { return localStorage.getItem('fas.currentProject') } catch { return null }
}
