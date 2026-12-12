import { useEffect, useState } from 'react'
import { Palette, RefreshCw, X } from 'lucide-react'
import { api, fileUrl, Zone } from '../lib/api'
import { useProject } from '../lib/hooks'
import { useProjectJob } from '../lib/live'
import { JobProgress, Loading, Notice, Page, PageHeader, ProjectSteps } from '../components/ui'
import Viewer3D from '../components/Viewer3D'

const MAP_INFO: Record<string, string> = {
  albedo: 'Base colour / albedo', normal: 'Normal (tangent space)', roughness: 'Roughness', metallic: 'Metallic',
  ao: 'Ambient occlusion', orm: 'glTF ORM pack (R=AO G=rough B=metal)', zones: 'Material zones',
}

export default function TextureStudio() {
  const { pid, project, reload } = useProject()
  const job = useProjectJob(pid, project?.jobs)
  const [zones, setZones] = useState<Zone[]>([])
  const [mats, setMats] = useState<Record<string, { label: string; roughness: number; metallic: number }>>({})
  const [zoom, setZoom] = useState<string | null>(null)
  const [tex, setTex] = useState(2048)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { api.materials().then(setMats) }, [])
  useEffect(() => { if (project?.data.materials?.zones) setZones(project.data.materials.zones) }, [project?.data.materials?.zones])
  useEffect(() => { if (project?.data.generation?.texture?.texture_size) setTex(project.data.generation.texture.texture_size) }, [project?.data.generation?.texture?.texture_size])

  if (!project) return <Loading />
  const running = !!job && (job.status === 'running' || job.status === 'queued')
  const bust = project.updated
  const prov = project.data.materials?.provenance
  const dirty = JSON.stringify(zones.map(z => z.material)) !== JSON.stringify((project.data.materials?.zones ?? []).map(z => z.material))

  const apply = async () => { setErr(null); try { await api.setMaterials(pid, zones); reload() } catch (e: any) { setErr(e.message) } }
  const regen = async () => { setErr(null); try { await api.regenerate(pid, 'texture', { texture_size: tex }); reload() } catch (e: any) { setErr(e.message) } }

  return (
    <Page>
      <ProjectSteps project={project} current="texture" />
      <PageHeader title="Texture studio" subtitle="PBR maps, material zones and texture regeneration"
        actions={<>
          <select className="input" value={tex} onChange={e => setTex(+e.target.value)}>
            <option value={1024}>1K texture</option><option value={2048}>2K texture</option><option value={4096}>4K texture</option>
          </select>
          <button className="btn-ghost" disabled={running || !project.files.low} onClick={regen}><RefreshCw size={16} /> Regenerate texture</button>
        </>} />
      {err && <div className="mb-4"><Notice kind="error">{err}</Notice></div>}
      {job && job.kind !== 'analyze' && running && <div className="mb-4"><JobProgress job={job} onChanged={reload} /></div>}
      {!project.files.albedo && <Notice kind="info">No textures yet – generate the model on the AI Generation page first.</Notice>}

      {project.files.albedo && (
        <div className="grid xl:grid-cols-[1fr_420px] gap-5">
          <div className="space-y-4">
            {project.files.web && <Viewer3D url={fileUrl(pid, 'export/model_web.glb', bust)} className="h-[460px]" dims={{ calibrated: project.data.export_scale_kind === "calibrated" }} />}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {project.texture_maps.map(m => (
                <button key={m} onClick={() => setZoom(m)} className="card overflow-hidden text-left hover:border-accent-500/60">
                  <img src={fileUrl(pid, `texture/${m}.png`, bust)} className="aspect-square w-full object-cover bg-ink-800" loading="lazy" />
                  <div className="p-2 text-[11px]">{MAP_INFO[m] ?? m}</div>
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-4">
            <div className="card p-4">
              <h3 className="font-semibold text-sm mb-1 flex items-center gap-2"><Palette size={15} /> Material zones</h3>
              <p className="text-[11px] text-ink-400 mb-3">The texture is split into colour zones. Assign the real material of each part – roughness, metallic and surface relief follow it.</p>
              <div className="space-y-2">
                {zones.map((z, idx) => (
                  <div key={z.id} className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded border border-ink-600" style={{ background: z.color }} />
                    <div className="w-12 text-[11px] text-ink-300 tabular-nums">{(z.share * 100).toFixed(0)}%</div>
                    <select className="input flex-1 !py-1.5" value={z.material}
                      onChange={e => setZones(zones.map((x, i) => i === idx ? { ...x, material: e.target.value } : x))}>
                      {Object.entries(mats).map(([k, m]) => <option key={k} value={k}>{m.label}</option>)}
                    </select>
                    <span className={`chip ${z.material_source === 'manual' ? 'bg-ink-600 text-ink-200' : 'bg-sky-500/15 text-sky-300'}`}>{z.material_source ?? 'auto'}</span>
                  </div>
                ))}
              </div>
              <button className="btn-primary w-full mt-3" disabled={!dirty || running} onClick={apply}>Apply materials & rebuild maps</button>
            </div>
            {prov && (
              <div className="card p-4">
                <h3 className="font-semibold text-sm mb-2">Map provenance</h3>
                <div className="space-y-1.5 text-[12px]">
                  {Object.entries(prov).map(([k, v]) => (
                    <div key={k} className="flex gap-2"><span className="w-20 capitalize text-ink-300 shrink-0">{k}</span>
                      <span className={v.includes('estimated') ? 'text-amber-300' : 'text-ink-100'}>{v}</span></div>
                  ))}
                </div>
              </div>
            )}
            {project.generated_views.length > 0 && (
              <div className="card p-4">
                <div className="label mb-2">De-lit reference + generated views</div>
                <div className="grid grid-cols-4 gap-1.5">
                  {project.generated_views.map(v => <img key={v} src={fileUrl(pid, `texture/views/${v}`, bust)} className="rounded bg-white" title={v} />)}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {zoom && (
        <div className="fixed inset-0 z-50 bg-black/85 grid place-items-center p-4" onClick={() => setZoom(null)}>
          <button className="absolute top-4 right-4 text-white"><X /></button>
          <img src={fileUrl(pid, `texture/${zoom}.png`, bust)} className="max-h-[90vh] max-w-full rounded" />
          <div className="absolute bottom-4 text-sm text-white/80">{MAP_INFO[zoom]}</div>
        </div>
      )}
    </Page>
  )
}
