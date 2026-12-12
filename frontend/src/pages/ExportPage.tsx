import { useState } from 'react'
import { Download, FileBox, Package } from 'lucide-react'
import { api, downloadUrl, fileUrl, fmtBytes } from '../lib/api'
import { useProject } from '../lib/hooks'
import { useProjectJob } from '../lib/live'
import { JobProgress, Loading, Notice, Page, PageHeader, ProjectSteps } from '../components/ui'
import Viewer3D from '../components/Viewer3D'

const FORMATS = [
  { key: 'glb', label: 'GLB (master)', desc: 'Full quality · PBR · embedded PNG textures', always: true },
  { key: 'web_glb', label: 'GLB (web-optimised)', desc: 'Draco-compressed · JPEG textures · reduced polygons – for online stores & mobile', always: true },
  { key: 'gltf', label: 'glTF', desc: '.gltf + .bin + texture files (zip)' },
  { key: 'obj', label: 'OBJ', desc: 'OBJ + MTL (PBR extensions) + textures (zip)' },
  { key: 'fbx', label: 'FBX', desc: 'Embedded textures – for 3ds Max / Maya / Unity / Unreal' },
  { key: 'usdz', label: 'USDZ (iPhone AR)', desc: 'Apple AR Quick Look – place the item in a room on iPhone / iPad' },
  { key: 'stl', label: 'STL', desc: 'Geometry only, millimetres – 3D printing / CAD' },
]

export default function ExportPage() {
  const { pid, project, reload } = useProject()
  const job = useProjectJob(pid, project?.jobs)
  const [sel, setSel] = useState<string[]>(['usdz', 'gltf', 'obj', 'fbx', 'stl'])
  const [preview, setPreview] = useState<'web_glb' | 'glb'>('web_glb')
  const [err, setErr] = useState<string | null>(null)
  if (!project) return <Loading />
  const ex = project.data.exports ?? {}
  const running = !!job && (job.status === 'running' || job.status === 'queued')
  const run = async () => { setErr(null); try { await api.export(pid, sel); reload() } catch (e: any) { setErr(e.message) } }

  return (
    <Page>
      <ProjectSteps project={project} current="export" />
      <PageHeader title="Export" subtitle="Marketplace-ready files: correct orientation (Y-up, front +Z), metres, PBR materials" />
      {!project.files.albedo && <Notice kind="info">Generate the textured model first.</Notice>}
      {err && <div className="mb-4"><Notice kind="error">{err}</Notice></div>}
      {project.data.export_scale_kind === 'estimated' && <div className="mb-4"><Notice kind="warn">Scale is <b>estimated</b> from typical {project.category ?? 'furniture'} size – calibrate on the Dimensions page for true real-world size. The file metadata records this.</Notice></div>}
      {running && job && <div className="mb-4"><JobProgress job={job} onChanged={reload} /></div>}

      {project.files.albedo && (
        <div className="grid xl:grid-cols-[1fr_440px] gap-5">
          <div className="space-y-3">
            <div className="flex gap-2">
              {(['web_glb', 'glb'] as const).map(p => <button key={p} disabled={!ex[p]} onClick={() => setPreview(p)} className={`btn ${preview === p ? 'bg-accent-500 text-ink-950' : 'btn-ghost'}`}>Preview {p === 'glb' ? 'master GLB' : 'web GLB'}{ex[p] && ` · ${fmtBytes(ex[p].size)}`}</button>)}
            </div>
            {ex[preview] && <Viewer3D key={preview} url={fileUrl(pid, ex[preview].path, project.updated)} className="h-[520px]" dims={{ calibrated: project.data.export_scale_kind === "calibrated" }} />}
          </div>
          <div className="space-y-4">
            <div className="card p-4 space-y-2">
              <h3 className="font-semibold text-sm mb-1">Formats</h3>
              {FORMATS.map(f => (
                <div key={f.key} className="flex items-start gap-3 rounded-lg border border-ink-700 p-2.5">
                  <input type="checkbox" className="mt-1" disabled={f.always} checked={f.always || sel.includes(f.key)}
                    onChange={e => setSel(e.target.checked ? [...sel, f.key] : sel.filter(x => x !== f.key))} />
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium">{f.label}</div>
                    <div className="text-[11px] text-ink-400">{f.desc}</div>
                  </div>
                  {ex[f.key] ? (
                    <a className="btn-ghost !px-2 !py-1 text-xs" href={downloadUrl(pid, f.key)}><Download size={13} />{fmtBytes(ex[f.key].size)}</a>
                  ) : <span className="text-[11px] text-ink-500 mt-1">not built</span>}
                </div>
              ))}
              <button className="btn-primary w-full" onClick={run} disabled={running}><FileBox size={16} /> Build selected formats</button>
            </div>
            <div className="card p-4 space-y-2">
              <h3 className="font-semibold text-sm">Other downloads</h3>
              <a className="btn-ghost w-full" href={downloadUrl(pid, 'textures')}><Package size={15} /> PBR texture maps (zip)</a>
              <a className="btn-ghost w-full" href={downloadUrl(pid, 'project')}><Package size={15} /> Whole project folder (zip)</a>
            </div>
          </div>
        </div>
      )}
    </Page>
  )
}
