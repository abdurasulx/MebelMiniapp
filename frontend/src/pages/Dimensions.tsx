import { useEffect, useState } from 'react'
import { CheckCircle2, Ruler, XCircle } from 'lucide-react'
import { api, fileUrl } from '../lib/api'
import { useProject, useSystem } from '../lib/hooks'
import { useProjectJob } from '../lib/live'
import { JobProgress, Loading, Notice, Page, PageHeader, ProjectSteps } from '../components/ui'
import Viewer3D from '../components/Viewer3D'

type Unit = 'mm' | 'cm' | 'm'
const F: Record<Unit, number> = { mm: 0.001, cm: 0.01, m: 1 }

export default function Dimensions() {
  const { pid, project, reload } = useProject()
  const { sys } = useSystem()
  const job = useProjectJob(pid, project?.jobs)
  const [unit, setUnit] = useState<Unit>('cm')
  const [axis, setAxis] = useState('width')
  const [value, setValue] = useState('')
  const [calUnit, setCalUnit] = useState<Unit>('cm')
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { if (sys?.settings.units) setUnit(sys.settings.units as Unit) }, [sys])

  if (!project) return <Loading />
  const m = project.data.measurements
  const cal = project.data.calibration
  const running = !!job && (job.status === 'running' || job.status === 'queued')
  const d = (v: number) => (cal ? v / F[unit] : v)
  const dec = cal ? (unit === 'm' ? 3 : unit === 'cm' ? 1 : 0) : 3
  const u = cal ? unit : 'units'

  const calibrate = async () => {
    setErr(null)
    const v = parseFloat(value.replace(',', '.'))
    if (!(v > 0)) { setErr('Enter a positive number'); return }
    try { await api.calibrate(pid, axis, v, calUnit); reload() } catch (e: any) { setErr(e.message) }
  }
  const clear = async () => { await api.clearCalibration(pid); reload() }

  return (
    <Page>
      <ProjectSteps project={project} current="dimensions" />
      <PageHeader title="Dimensions" subtitle="Bounding box, surface area and volume – calibrated with one real measurement"
        actions={<div className="flex rounded-lg border border-ink-600 overflow-hidden">
          {(['mm', 'cm', 'm'] as Unit[]).map(x => <button key={x} disabled={!cal} onClick={() => setUnit(x)} className={`px-3 py-1.5 text-sm ${unit === x && cal ? 'bg-accent-500 text-ink-950' : 'text-ink-200 disabled:opacity-40'}`}>{x}</button>)}
        </div>} />
      {!m && <Notice kind="info">Measurements appear after geometry has been generated and exported.</Notice>}
      {running && job && <div className="mb-4"><JobProgress job={job} onChanged={reload} /></div>}
      {m && (
        <div className="grid xl:grid-cols-[1fr_400px] gap-5">
          <div className="space-y-4">
            {!cal && <Notice kind="warn"><b>Uncalibrated.</b> Photos contain no absolute scale, so these numbers are relative model units – only the proportions are meaningful. Enter one real measurement on the right to get true dimensions.</Notice>}
            {(project.files.web || project.files.model) && (
              <Viewer3D url={fileUrl(pid, project.files.web ? 'export/model_web.glb' : 'export/model.glb', project.updated)} className="h-[460px]" compact
                dims={cal ? { calibrated: true, unit, values: { width: d(m.width), height: d(m.height), depth: d(m.depth) }, defaultOn: true } : { calibrated: false, unit: 'cm', defaultOn: true }} />
            )}
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
              {[['Width (X)', m.width], ['Height (Y)', m.height], ['Depth (Z)', m.depth]].map(([l, v]) => (
                <div key={l as string} className="card p-4">
                  <div className="label">{l}</div>
                  <div className="text-2xl font-semibold tabular-nums mt-1">{d(v as number).toFixed(dec)} <span className="text-sm text-ink-300">{u}</span></div>
                </div>
              ))}
              <div className="card p-4">
                <div className="label">Surface area</div>
                <div className="text-xl font-semibold tabular-nums mt-1">{(cal ? m.surface_area / F[unit] ** 2 : m.surface_area).toFixed(cal ? (unit === 'm' ? 3 : 0) : 3)} <span className="text-sm text-ink-300">{cal ? `${unit}²` : 'units²'}</span></div>
              </div>
              <div className="card p-4">
                <div className="label">Enclosed volume</div>
                <div className="text-xl font-semibold tabular-nums mt-1">{m.volume != null ? (cal ? m.volume / F[unit] ** 3 : m.volume).toFixed(cal ? (unit === 'm' ? 4 : 0) : 4) : '—'} <span className="text-sm text-ink-300">{cal ? `${unit}³` : 'units³'}</span></div>
                {cal && m.volume != null && <div className="text-[11px] text-ink-400">= {(m.volume * 1000).toFixed(1)} litres</div>}
                <div className={`text-[11px] mt-1 ${m.volume_reliable ? 'text-emerald-300' : 'text-amber-300'}`}>{m.volume_method}</div>
              </div>
              <div className="card p-4">
                <div className="label">Proportions</div>
                <div className="text-sm mt-1 tabular-nums">W : H : D = {m.proportions.w_h.toFixed(2)} : 1 : {m.proportions.d_h.toFixed(2)}</div>
              </div>
            </div>
            <div className="card p-4">
              <div className="label mb-1">Bounding box ({u})</div>
              <div className="text-sm font-mono text-ink-200">min [{m.bbox_min.map(v => d(v).toFixed(dec)).join(', ')}] · max [{m.bbox_max.map(v => d(v).toFixed(dec)).join(', ')}]</div>
            </div>
          </div>

          <div className="space-y-4">
            <div className="card p-4 space-y-3">
              <h3 className="font-semibold text-sm flex items-center gap-2"><Ruler size={15} /> Scale calibration</h3>
              <p className="text-[12px] text-ink-300">Measure one dimension of the real furniture (e.g. total width 120 cm). The whole model – dimensions, area, volume and every exported file – is scaled from it.</p>
              <div className="grid grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_minmax(0,0.8fr)] gap-2">
                <select className="input min-w-0" value={axis} onChange={e => setAxis(e.target.value)}>
                  <option value="width">Width</option><option value="height">Height</option><option value="depth">Depth</option>
                </select>
                <input className="input min-w-0" inputMode="decimal" placeholder="120" value={value} onChange={e => setValue(e.target.value)} onKeyDown={e => e.key === 'Enter' && calibrate()} />
                <select className="input min-w-0" value={calUnit} onChange={e => setCalUnit(e.target.value as Unit)}><option>mm</option><option>cm</option><option>m</option></select>
              </div>
              {err && <Notice kind="error">{err}</Notice>}
              <button className="btn-primary w-full" disabled={running} onClick={calibrate}>Calibrate model</button>
              {cal && (
                <div className="text-[12px] rounded-lg bg-emerald-500/10 border border-emerald-500/30 p-2.5 text-emerald-200">
                  Calibrated: {cal.axis} = {cal.value} {cal.unit}. Other dimensions are derived from the AI geometry's proportions.
                  <button className="block underline text-emerald-300 mt-1" onClick={clear}>Remove calibration</button>
                </div>
              )}
            </div>
            <div className="card p-4">
              <h3 className="font-semibold text-sm mb-2">Mesh validation</h3>
              <div className="space-y-1.5 text-[12px]">
                {[['Watertight (closed surface)', m.validation.watertight], ['Consistent winding', m.validation.winding_consistent], ['Valid volume', m.validation.is_volume]].map(([l, ok]) => (
                  <div key={l as string} className="flex items-center gap-2">{ok ? <CheckCircle2 size={14} className="text-emerald-400" /> : <XCircle size={14} className="text-amber-400" />}{l}</div>
                ))}
                <div className="text-ink-300 pt-1">Measured mesh: {m.validation.vertices?.toLocaleString()} vertices · {m.validation.faces?.toLocaleString()} faces · {m.validation.bodies ?? '?'} part(s)</div>
                {m.low_validation && <div className="text-ink-300">Exported mesh: {m.low_validation.faces?.toLocaleString()} faces · watertight {m.low_validation.watertight ? 'yes' : 'no'}</div>}
              </div>
            </div>
          </div>
        </div>
      )}
    </Page>
  )
}
