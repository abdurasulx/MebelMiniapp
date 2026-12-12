import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Box, Hammer, Palette, Sparkles } from 'lucide-react'
import { api, fileUrl, imgUrl, MV_VIEWS } from '../lib/api'
import { useProject, useSystem } from '../lib/hooks'
import { useProjectJob } from '../lib/live'
import { JobProgress, Loading, Notice, Page, PageHeader, ProjectSteps } from '../components/ui'
import Viewer3D from '../components/Viewer3D'

export default function Generate() {
  const { pid, project, reload } = useProject()
  const { sys } = useSystem()
  const job = useProjectJob(pid, project?.jobs)
  const [quality, setQuality] = useState<string>('standard')
  const [tex, setTex] = useState(2048)
  const [refs, setRefs] = useState<'front' | 'multi'>('front')
  const [turbo, setTurbo] = useState(false)
  const [seed, setSeed] = useState<number | ''>('')
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { if (sys) { setQuality(sys.settings.quality); setTex(sys.settings.texture_size); setTurbo(sys.settings.use_turbo); setSeed(sys.settings.seed) } }, [sys])

  if (!project) return <Loading />
  const running = !!job && (job.status === 'running' || job.status === 'queued')
  const views = project.images.filter(i => !i.excluded && !i.analysis.duplicate_of)
  const hasView = (v: string) => views.some(i => i.view === v)
  const missingViews = MV_VIEWS.filter(v => !hasView(v))
  const analyzed = project.images.length > 0 && project.images.every(i => i.analysis.quality)
  const missingModels = sys?.models.filter(m => !m.present && !m.optional) ?? []
  const params = { quality, texture_size: tex, paint_refs: refs, use_turbo: turbo, seed: seed === '' ? undefined : seed }
  const run = async (fn: () => Promise<any>) => { setErr(null); try { await fn(); reload() } catch (e: any) { setErr(e.message) } }
  const preset = sys?.presets[quality]
  const gen = project.data.generation
  const bust = project.updated

  return (
    <Page>
      <ProjectSteps project={project} current="generate" />
      <PageHeader title="AI generation" subtitle={`${project.name} · photos → geometry → texture → PBR → GLB`} />
      {missingModels.length > 0 && <div className="mb-4"><Notice kind="error">Models missing: {missingModels.map(m => m.name).join(', ')}. Run scripts/download_models.sh.</Notice></div>}
      {!analyzed && <div className="mb-4"><Notice kind="warn">Photos are not analysed yet. <Link className="underline" to={`/p/${pid}/upload`}>Go to upload</Link> and run the analysis first.</Notice></div>}
      {!hasView('front') && analyzed && <div className="mb-4"><Notice kind="error">No photo is labelled “front”. Set it in the gallery.</Notice></div>}
      {missingViews.length > 0 && hasView('front') && <div className="mb-4"><Notice kind="warn">Missing views: {missingViews.join(', ')}. The AI will estimate these sides – they are marked as estimates in the exported file.</Notice></div>}
      {err && <div className="mb-4"><Notice kind="error">{err}</Notice></div>}

      <div className="grid xl:grid-cols-[380px_1fr] gap-5">
        <div className="space-y-4">
          <div className="card p-4 space-y-4">
            <div>
              <div className="label mb-2">Quality</div>
              <div className="grid grid-cols-3 gap-2">
                {Object.keys(sys?.presets ?? {}).map(k => (
                  <button key={k} onClick={() => setQuality(k)} className={`rounded-lg border px-2 py-2 text-sm capitalize ${quality === k ? 'border-accent-500 bg-accent-500/10' : 'border-ink-600'}`}>{k}</button>
                ))}
              </div>
              {preset && <div className="text-[11px] text-ink-400 mt-1.5">{preset.steps} diffusion steps · octree {preset.octree_resolution} · ≈{(preset.target_faces / 1000).toFixed(0)}k faces final mesh</div>}
            </div>
            <div>
              <div className="label mb-2">Texture resolution</div>
              <div className="grid grid-cols-3 gap-2">
                {[1024, 2048, 4096].map(t => <button key={t} onClick={() => setTex(t)} className={`rounded-lg border px-2 py-2 text-sm ${tex === t ? 'border-accent-500 bg-accent-500/10' : 'border-ink-600'}`}>{t === 4096 ? '4K' : t === 2048 ? '2K' : '1K'}</button>)}
              </div>
            </div>
            <div>
              <div className="label mb-2">Texture reference photos</div>
              <div className="grid grid-cols-2 gap-2">
                <button onClick={() => setRefs('front')} className={`rounded-lg border px-2 py-2 text-xs ${refs === 'front' ? 'border-accent-500 bg-accent-500/10' : 'border-ink-600'}`}>Front only<br /><span className="text-ink-400">most consistent</span></button>
                <button onClick={() => setRefs('multi')} className={`rounded-lg border px-2 py-2 text-xs ${refs === 'multi' ? 'border-accent-500 bg-accent-500/10' : 'border-ink-600'}`}>All 4 views<br /><span className="text-ink-400">sides differ a lot</span></button>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-2 text-sm flex-1"><input type="checkbox" checked={turbo} disabled={!sys?.turbo_available} onChange={e => setTurbo(e.target.checked)} /> Turbo shape</label>
              <div className="flex items-center gap-2 text-sm"><span className="text-ink-400 text-xs">seed</span><input type="number" className="input !py-1 w-24" value={seed} onChange={e => setSeed(e.target.value === '' ? '' : +e.target.value)} /></div>
            </div>
            <button className="btn-primary w-full !py-2.5" disabled={running || !analyzed || !hasView('front') || missingModels.length > 0}
              onClick={() => run(() => api.generate(pid, { ...params, from_stage: 'shape' }))}>
              <Sparkles size={16} /> {project.files.model ? 'Generate again (full)' : 'Generate 3D model'}
            </button>
            <div className="grid grid-cols-2 gap-2">
              <button className="btn-ghost text-xs" disabled={running || !project.files.low} onClick={() => run(() => api.regenerate(pid, 'geometry', params))}><Hammer size={14} /> Regenerate geometry</button>
              <button className="btn-ghost text-xs" disabled={running || !project.files.low} onClick={() => run(() => api.regenerate(pid, 'texture', params))}><Palette size={14} /> Regenerate texture</button>
            </div>
            <p className="text-[11px] text-ink-400">Typical time on RTX 4070 Ti: draft ≈ 2–3 min, standard ≈ 4–6 min, high ≈ 6–9 min (+ longer for 4K textures).</p>
          </div>

          <div className="card p-4">
            <div className="label mb-2">Input views</div>
            <div className="grid grid-cols-4 gap-1.5">
              {MV_VIEWS.map(v => {
                const id = gen?.views_used?.[v] ?? views.find(i => i.view === v)?.id
                return (
                  <div key={v}>
                    <div className="aspect-square bg-white rounded overflow-hidden" style={{ backgroundImage: 'repeating-conic-gradient(#eee 0% 25%, #fff 0% 50%)', backgroundSize: '10px 10px' }}>
                      {id ? <img src={imgUrl(id, 'processed')} className="w-full h-full object-contain" /> : <div className="w-full h-full grid place-items-center text-[10px] text-neutral-400">AI est.</div>}
                    </div>
                    <div className="text-[10px] text-center capitalize mt-0.5">{v}</div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>

        <div className="space-y-4">
          {job && job.kind !== 'analyze' && <JobProgress job={job} onChanged={reload} />}
          {(project.files.web || project.files.low) ? (
            <>
              <Viewer3D url={project.files.web ? fileUrl(pid, 'export/model_web.glb', bust) : fileUrl(pid, 'geometry/low.glb', bust)}
                className="h-[480px] sm:h-[560px]" initialMode={project.files.web ? 'pbr' : 'clay'} />
              <div className="flex flex-wrap gap-2 items-center">
                {gen?.high_faces && <span className="chip bg-ink-700 text-ink-200">raw {gen.high_faces.toLocaleString()} faces → {gen.low_faces?.toLocaleString()} faces</span>}
                {gen?.views_estimated && <span className="chip bg-amber-500/15 text-amber-300">AI-estimated: {gen.views_estimated.join(', ')}</span>}
                <div className="flex-1" />
                {project.files.model && <Link to={`/p/${pid}/viewer`} className="btn-primary">Open 3D viewer <ArrowRight size={16} /></Link>}
              </div>
              {project.generated_views.some(v => v.startsWith('gen_')) && (
                <div className="card p-4">
                  <div className="label mb-2">Hunyuan3D-Paint generated views (front · left · back · right · top · bottom)</div>
                  <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
                    {project.generated_views.filter(v => v.startsWith('gen_')).map(v => <img key={v} src={fileUrl(pid, `texture/views/${v}`, bust)} className="rounded bg-white" />)}
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="card h-[420px] grid place-items-center text-ink-400 text-center">
              <div><Box size={42} className="mx-auto mb-2 opacity-50" />The 3D model appears here after generation.</div>
            </div>
          )}
        </div>
      </div>
    </Page>
  )
}
