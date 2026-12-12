import { ReactNode, useEffect, useState } from 'react'
import { NavLink, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  Box, Cpu, Download, FolderOpen, Gauge, ImagePlus, LayoutDashboard, Menu, Palette, PlusCircle, Ruler, Settings, Sparkles, Wifi, WifiOff, X,
} from 'lucide-react'
import { useLive } from '../lib/live'
import { currentProjectId } from '../lib/hooks'
import { api, Project } from '../lib/api'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/new', label: 'New 3D Project', icon: PlusCircle },
  { to: 'upload', label: 'Upload Furniture Images', icon: ImagePlus, project: true },
  { to: 'generate', label: 'AI Generation', icon: Sparkles, project: true },
  { to: 'texture', label: 'Texture Studio', icon: Palette, project: true },
  { to: 'viewer', label: '3D Viewer', icon: Box, project: true },
  { to: 'dimensions', label: 'Dimensions', icon: Ruler, project: true },
  { to: '/projects', label: 'My Projects', icon: FolderOpen },
  { to: 'export', label: 'Export', icon: Download, project: true },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Layout({ children }: { children: ReactNode }) {
  const { connected, telemetry, busy } = useLive()
  const params = useParams()
  const loc = useLocation()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const pidFromUrl = loc.pathname.match(/^\/p\/([^/]+)/)?.[1]
  const pid = pidFromUrl ?? currentProjectId()
  const [proj, setProj] = useState<Project | null>(null)

  useEffect(() => {
    if (!pid) { setProj(null); return }
    api.project(pid).then(setProj).catch(() => { setProj(null); try { localStorage.removeItem('fas.currentProject') } catch {} })
  }, [pid])
  useEffect(() => setOpen(false), [loc.pathname])

  const memPct = telemetry.mem_total_gb ? (telemetry.mem_used_gb / telemetry.mem_total_gb) * 100 : 0

  const sidebar = (
    <aside className="flex flex-col h-full w-64 bg-ink-900 border-r border-ink-700">
      <div className="px-5 pt-5 pb-4 flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-accent-500/15 border border-accent-500/40 grid place-items-center">
          <Box className="text-accent-500" size={19} />
        </div>
        <div className="leading-tight">
          <div className="text-[13px] font-bold tracking-wide">FURNITURE AI</div>
          <div className="text-[11px] text-ink-300 tracking-[0.18em]">3D STUDIO</div>
        </div>
      </div>
      {proj && (
        <button onClick={() => nav(`/p/${proj.id}/viewer`)} className="mx-3 mb-3 text-left rounded-lg bg-ink-850 border border-ink-700 px-3 py-2 hover:border-ink-500">
          <div className="text-[10px] uppercase tracking-wide text-ink-400">Current project</div>
          <div className="text-sm truncate">{proj.name}</div>
        </button>
      )}
      <nav className="flex-1 overflow-y-auto px-3 space-y-0.5">
        {NAV.map(item => {
          const disabled = item.project && !proj
          const to = item.project ? (proj ? `/p/${proj.id}/${item.to}` : '#') : item.to
          const Icon = item.icon
          return (
            <NavLink key={item.label} to={to} end={item.to === '/'}
              onClick={e => disabled && e.preventDefault()}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-[13px] transition-colors ${
                  disabled ? 'text-ink-500 cursor-not-allowed' :
                  isActive && to !== '#' ? 'bg-accent-500/12 text-accent-400 bg-ink-800' : 'text-ink-200 hover:bg-ink-800'}`}>
              <Icon size={16} />{item.label}
            </NavLink>
          )
        })}
      </nav>
      <div className="p-3 border-t border-ink-700 space-y-2 text-[11px] text-ink-300">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5"><Cpu size={12} /> GPU {telemetry.util ?? 0}% · {telemetry.temp_c ?? '–'}°C</span>
          <span className={`flex items-center gap-1 ${connected ? 'text-emerald-400' : 'text-red-400'}`}>
            {connected ? <Wifi size={12} /> : <WifiOff size={12} />}{connected ? 'live' : 'offline'}
          </span>
        </div>
        <div>
          <div className="flex justify-between mb-1"><span className="flex items-center gap-1.5"><Gauge size={12} /> VRAM</span>
            <span>{telemetry.mem_used_gb?.toFixed(1) ?? '–'} / {telemetry.mem_total_gb?.toFixed(1) ?? '–'} GB</span></div>
          <div className="h-1.5 rounded bg-ink-700 overflow-hidden">
            <div className={`h-full ${memPct > 90 ? 'bg-red-500' : memPct > 70 ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${memPct}%` }} />
          </div>
        </div>
        <div className="text-ink-400">{busy ? 'AI job running…' : 'GPU idle'} · runs 100% locally</div>
      </div>
    </aside>
  )

  return (
    <div className="h-full flex">
      <div className="hidden lg:block h-full">{sidebar}</div>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <div className="relative h-full">{sidebar}</div>
        </div>
      )}
      <div className="flex-1 min-w-0 flex flex-col h-full">
        <header className="lg:hidden flex items-center gap-3 px-4 h-12 border-b border-ink-700 bg-ink-900">
          <button onClick={() => setOpen(o => !o)} className="p-1.5 -ml-1.5">{open ? <X size={20} /> : <Menu size={20} />}</button>
          <span className="text-sm font-semibold">Furniture AI 3D Studio</span>
        </header>
        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  )
}
