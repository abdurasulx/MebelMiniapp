import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Box, CheckCircle2, Cpu, FlaskConical, HardDrive, PlusCircle, XCircle } from 'lucide-react'
import { api, CATEGORY_LABELS, fileUrl, Project, timeAgo } from '../lib/api'
import { useSystem } from '../lib/hooks'
import { useLive } from '../lib/live'
import { Notice, Page, PageHeader, Stat } from '../components/ui'

export default function Dashboard() {
  const { sys } = useSystem(10000)
  const { version } = useLive()
  const [projects, setProjects] = useState<Project[]>([])
  const [examples, setExamples] = useState<string[]>([])
  const nav = useNavigate()
  useEffect(() => { api.projects().then(setProjects) }, [version])
  useEffect(() => { api.examples().then(setExamples) }, [])

  const missing = sys?.models.filter(m => !m.present && !m.optional) ?? []
  const ready = projects.filter(p => p.status === 'ready').length

  return (
    <Page>
      <PageHeader title="Dashboard" subtitle="Turn furniture photos into textured, measured, web-ready 3D models – fully offline on your GPU."
        actions={<>
          {examples.map(e => <button key={e} className="btn-ghost" onClick={async () => { const p = await api.loadExample(e); nav(`/p/${p.id}/upload`) }}>
            <FlaskConical size={16} /> Load example: {e.replace(/_/g, ' ')}</button>)}
          <Link to="/new" className="btn-primary"><PlusCircle size={16} /> New 3D project</Link>
        </>} />

      {missing.length > 0 && <div className="mb-5"><Notice kind="error">
        Missing AI models: {missing.map(m => m.name).join(', ')}. Run <code className="text-xs">./scripts/download_models.sh</code> once (needs internet), then the studio works offline.
      </Notice></div>}
      {sys && !sys.gpu.available && <div className="mb-5"><Notice kind="error">No CUDA GPU detected – AI generation needs an NVIDIA GPU.</Notice></div>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <Stat label="GPU" value={<span className="text-base">{sys?.gpu.name ?? '…'}</span>} sub={sys?.gpu.available ? `CUDA ${sys.gpu.cuda_version} · torch ${sys.gpu.torch_version}` : ''} />
        <Stat label="VRAM free" value={sys?.gpu.free_gb ? `${sys.gpu.free_gb} GB` : '…'} sub={sys?.gpu.total_gb ? `of ${sys.gpu.total_gb} GB · one model on GPU at a time` : ''} />
        <Stat label="Projects" value={projects.length} sub={`${ready} with exported 3D models`} />
        <Stat label="AI models" value={sys ? `${sys.models.filter(m => m.present).length}/${sys.models.length}` : '…'}
          sub={sys ? `${sys.models.reduce((a, m) => a + m.size_gb, 0).toFixed(1)} GB on disk · offline` : ''} />
      </div>

      <div className="grid lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 card p-5">
          <div className="flex justify-between items-center mb-4">
            <h2 className="font-semibold">Recent projects</h2>
            <Link to="/projects" className="text-xs text-accent-400 flex items-center gap-1">All projects <ArrowRight size={12} /></Link>
          </div>
          {projects.length === 0 && <div className="text-sm text-ink-300 py-8 text-center">No projects yet. Create one or load the example.</div>}
          <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
            {projects.slice(0, 6).map(p => (
              <Link key={p.id} to={`/p/${p.id}/${p.status === 'ready' ? 'viewer' : 'upload'}`} className="group rounded-lg border border-ink-700 bg-ink-850 overflow-hidden hover:border-accent-500/60">
                <div className="aspect-[4/3] bg-white grid place-items-center">
                  {p.has_thumbnail ? <img src={fileUrl(p.id, 'thumbnail.png', p.updated)} className="w-full h-full object-contain" /> : <Box className="text-neutral-300" size={36} />}
                </div>
                <div className="p-2.5">
                  <div className="text-sm truncate group-hover:text-accent-400">{p.name}</div>
                  <div className="text-[11px] text-ink-400">{CATEGORY_LABELS[p.category ?? ''] ?? 'Uncategorised'} · {p.status} · {timeAgo(p.updated)}</div>
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div className="space-y-5">
          <div className="card p-5">
            <h2 className="font-semibold mb-3 flex items-center gap-2"><HardDrive size={16} /> Local AI models</h2>
            <div className="space-y-2">
              {sys?.models.map(m => (
                <div key={m.name} className="flex items-center gap-2 text-xs">
                  {m.present ? <CheckCircle2 size={14} className="text-emerald-400 shrink-0" /> : <XCircle size={14} className={m.optional ? 'text-ink-500' : 'text-red-400'} />}
                  <span className="flex-1 truncate">{m.name}{m.optional && ' (optional)'}</span>
                  <span className="text-ink-400 tabular-nums">{m.present ? `${m.size_gb} GB` : '—'}</span>
                </div>
              ))}
              <div className="flex items-center gap-2 text-xs">
                {sys?.blender ? <CheckCircle2 size={14} className="text-emerald-400" /> : <XCircle size={14} className="text-amber-400" />}
                <span className="flex-1">Blender (bake + FBX/OBJ export)</span>
              </div>
            </div>
          </div>
          <div className="card p-5 text-sm text-ink-200 space-y-2">
            <h2 className="font-semibold mb-1 flex items-center gap-2"><Cpu size={16} /> Pipeline</h2>
            <ol className="list-decimal list-inside space-y-1 text-ink-300 text-[13px]">
              <li>Upload 4–20 photos (front, left, back, right + details)</li>
              <li>Automatic background removal, quality & duplicate checks</li>
              <li>Hunyuan3D-2mv fuses the views into one mesh</li>
              <li>Hunyuan3D-Paint textures it; Blender bakes normal + AO</li>
              <li>Calibrate one real measurement → true dimensions</li>
              <li>Export GLB (web-optimised), GLTF, OBJ, FBX, STL</li>
            </ol>
          </div>
        </div>
      </div>
    </Page>
  )
}
