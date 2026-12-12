import { ReactNode, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, ChevronDown, Circle, Loader2, RotateCw, XCircle } from 'lucide-react'
import { api, FullProject, Job } from '../lib/api'

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end gap-4 justify-between mb-6">
      <div>
        <h1 className="text-xl sm:text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <div className="text-sm text-ink-300 mt-1">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Page({ children }: { children: ReactNode }) {
  return <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-8 py-6">{children}</div>
}

export function Notice({ kind = 'info', children }: { kind?: 'info' | 'warn' | 'error' | 'ok'; children: ReactNode }) {
  const c = {
    info: 'bg-sky-500/10 border-sky-500/30 text-sky-200',
    warn: 'bg-amber-500/10 border-amber-500/30 text-amber-200',
    error: 'bg-red-500/10 border-red-500/30 text-red-200',
    ok: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200',
  }[kind]
  const Icon = kind === 'ok' ? CheckCircle2 : kind === 'info' ? Circle : AlertTriangle
  return <div className={`flex gap-2.5 items-start border rounded-lg px-3 py-2.5 text-sm ${c}`}><Icon size={16} className="mt-0.5 shrink-0" /><div>{children}</div></div>
}

const STAGE_LABELS: Record<string, string> = {
  video: 'Video → best frames',
  analyze: 'Photo analysis', shape: 'Geometry (Hunyuan3D-2mv)', texture: 'Texture (Hunyuan3D-Paint)',
  bake: 'Normal + AO bake (Blender)', pbr: 'PBR materials', export: 'Export & measure',
}
const KIND_STAGES: Record<string, string[]> = {
  analyze: ['analyze'], video: ['video', 'analyze'], generate: ['analyze', 'shape', 'texture', 'bake', 'pbr', 'export'],
  geometry: ['shape', 'texture', 'bake', 'pbr', 'export'], texture: ['texture', 'bake', 'pbr', 'export'],
  materials: ['pbr', 'export'], export: ['export'],
}

export function JobProgress({ job, onChanged }: { job: Job | null; onChanged?: () => void }) {
  const [showLog, setShowLog] = useState(false)
  if (!job) return null
  let stages = KIND_STAGES[job.kind] ?? []
  if (job.params?.from_stage && stages.includes(job.params.from_stage)) stages = stages.slice(stages.indexOf(job.params.from_stage))
  const cur = job.stage ? stages.indexOf(job.stage) : -1
  const active = job.status === 'running' || job.status === 'queued'
  const elapsed = job.started ? ((job.finished ?? Date.now() / 1000) - job.started) : 0
  return (
    <div className="card p-4">
      <div className="flex items-center gap-3 mb-3">
        {active ? <Loader2 className="animate-spin text-accent-500" size={18} /> :
          job.status === 'done' ? <CheckCircle2 className="text-emerald-400" size={18} /> :
            <XCircle className={job.status === 'failed' ? 'text-red-400' : 'text-ink-400'} size={18} />}
        <div className="flex-1 min-w-0">
          <div className="text-sm font-medium capitalize">{job.kind} · {job.status}</div>
          <div className="text-xs text-ink-300 truncate">{job.status === 'failed' ? job.error : job.message}</div>
        </div>
        <div className="text-right">
          <div className="text-lg font-semibold tabular-nums">{Math.round(job.progress * 100)}%</div>
          <div className="text-[11px] text-ink-400 tabular-nums">{Math.floor(elapsed / 60)}m {Math.floor(elapsed % 60)}s</div>
        </div>
      </div>
      <div className="h-2 rounded-full bg-ink-700 overflow-hidden mb-3">
        <div className={`h-full transition-all duration-500 ${job.status === 'failed' ? 'bg-red-500' : 'bg-accent-500'}`} style={{ width: `${job.progress * 100}%` }} />
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2">
        {stages.map((s, i) => {
          const done = job.status === 'done' || i < cur
          const running = i === cur && active
          const failed = i === cur && job.status === 'failed'
          return (
            <div key={s} className={`text-[11px] rounded-md px-2 py-1.5 border flex items-center gap-1.5 ${
              failed ? 'border-red-500/40 bg-red-500/10 text-red-200' : running ? 'border-accent-500/50 bg-accent-500/10 text-accent-400' :
                done ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-300' : 'border-ink-700 text-ink-400'}`}>
              {failed ? <XCircle size={12} /> : running ? <Loader2 size={12} className="animate-spin" /> : done ? <CheckCircle2 size={12} /> : <Circle size={12} />}
              <span className="truncate">{STAGE_LABELS[s]}</span>
            </div>
          )
        })}
      </div>
      <div className="flex flex-wrap gap-2 mt-3">
        {active && <button className="btn-ghost !py-1 text-xs" onClick={() => api.cancelJob(job.id).then(onChanged)}>Cancel</button>}
        {(job.status === 'failed' || job.status === 'cancelled') &&
          <button className="btn-primary !py-1 text-xs" onClick={() => api.retryJob(job.id).then(onChanged).catch(e => alert(e.message))}>
            <RotateCw size={12} /> Retry {job.params?.failed_stage ? `from ${STAGE_LABELS[job.params.failed_stage]}` : ''}
          </button>}
        <button className="btn-ghost !py-1 text-xs" onClick={() => setShowLog(s => !s)}>
          Log <ChevronDown size={12} className={showLog ? 'rotate-180' : ''} />
        </button>
      </div>
      {showLog && (
        <div className="mt-3 max-h-56 overflow-y-auto rounded-md bg-ink-950 border border-ink-700 p-2 font-mono text-[11px] leading-5 text-ink-300">
          {job.log.map((l, i) => (
            <div key={i} className={l.msg.startsWith('ERROR') ? 'text-red-300' : ''}>
              <span className="text-ink-500">{new Date(l.t * 1000).toLocaleTimeString()}</span> <span className="text-accent-600">[{l.stage}]</span> {l.msg}
            </div>
          ))}
          {!job.log.length && <div>No log yet.</div>}
        </div>
      )}
    </div>
  )
}

/** Workflow steps strip shown on project pages. */
export function ProjectSteps({ project, current }: { project: FullProject; current: string }) {
  const steps = [
    { key: 'upload', label: '1 · Photos', done: project.images.length > 0 },
    { key: 'generate', label: '2 · Generate', done: project.files.low },
    { key: 'texture', label: '3 · Textures', done: project.files.albedo },
    { key: 'viewer', label: '4 · 3D View', done: project.files.model },
    { key: 'dimensions', label: '5 · Dimensions', done: !!project.data.calibration },
    { key: 'export', label: '6 · Export', done: !!project.data.exports },
  ]
  return (
    <div className="flex gap-1.5 overflow-x-auto pb-1 mb-5 -mx-1 px-1">
      {steps.map(s => (
        <Link key={s.key} to={`/p/${project.id}/${s.key}`}
          className={`shrink-0 text-xs px-3 py-1.5 rounded-full border transition-colors ${
            s.key === current ? 'bg-accent-500 text-ink-950 border-accent-500 font-semibold' :
              s.done ? 'border-emerald-500/40 text-emerald-300 hover:bg-ink-800' : 'border-ink-600 text-ink-300 hover:bg-ink-800'}`}>
          {s.label}
        </Link>
      ))}
    </div>
  )
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="card p-4">
      <div className="label">{label}</div>
      <div className="text-xl font-semibold mt-1 tabular-nums">{value}</div>
      {sub && <div className="text-xs text-ink-400 mt-0.5">{sub}</div>}
    </div>
  )
}

export function Loading() {
  return <div className="p-10 flex justify-center text-ink-300"><Loader2 className="animate-spin" /></div>
}
