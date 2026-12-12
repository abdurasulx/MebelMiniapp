import { useEffect, useState } from 'react'
import { Save } from 'lucide-react'
import { api, Settings } from '../lib/api'
import { useSystem } from '../lib/hooks'
import { Notice, Page, PageHeader } from '../components/ui'

export default function SettingsPage() {
  const { sys } = useSystem()
  const [s, setS] = useState<Settings | null>(null)
  const [saved, setSaved] = useState(false)
  useEffect(() => { api.settings().then(setS) }, [])
  if (!s) return null
  const set = (k: keyof Settings, v: any) => { setS({ ...s, [k]: v }); setSaved(false) }
  const save = async () => { setS(await api.saveSettings(s)); setSaved(true) }

  return (
    <Page>
      <PageHeader title="Settings" subtitle="Defaults for new generations. Every value can also be overridden per run."
        actions={<button className="btn-primary" onClick={save}><Save size={16} /> Save settings</button>} />
      {saved && <div className="mb-4"><Notice kind="ok">Settings saved.</Notice></div>}
      <div className="grid lg:grid-cols-2 gap-5">
        <div className="card p-5 space-y-5">
          <h2 className="font-semibold">Generation quality</h2>
          <div>
            <div className="label mb-2">Quality preset</div>
            <div className="grid grid-cols-3 gap-2">
              {Object.entries(sys?.presets ?? {}).map(([k, p]) => (
                <button key={k} onClick={() => set('quality', k)}
                  className={`rounded-lg border p-3 text-left ${s.quality === k ? 'border-accent-500 bg-accent-500/10' : 'border-ink-600 hover:border-ink-400'}`}>
                  <div className="font-medium capitalize text-sm">{k}</div>
                  <div className="text-[11px] text-ink-300 mt-1">{p.steps} steps · octree {p.octree_resolution}<br />{(p.target_faces / 1000).toFixed(0)}k faces</div>
                </button>
              ))}
            </div>
          </div>
          <div>
            <div className="label mb-2">Texture resolution</div>
            <div className="grid grid-cols-3 gap-2">
              {[1024, 2048, 4096].map(t => (
                <button key={t} onClick={() => set('texture_size', t)}
                  className={`rounded-lg border p-2.5 text-sm ${s.texture_size === t ? 'border-accent-500 bg-accent-500/10' : 'border-ink-600 hover:border-ink-400'}`}>
                  {t === 4096 ? '4K' : t === 2048 ? '2K (default)' : '1K'}
                </button>
              ))}
            </div>
            {s.texture_size === 4096 && <p className="text-xs text-amber-300 mt-2">4K textures: ~2× longer baking and ~60 MB master GLB. The web-optimised GLB is still downscaled.</p>}
          </div>
          <label className="flex items-center gap-3 text-sm">
            <input type="checkbox" checked={s.use_turbo} disabled={!sys?.turbo_available} onChange={e => set('use_turbo', e.target.checked)} />
            Fast "turbo" shape model (≈5× faster, slightly less detail) {!sys?.turbo_available && <span className="text-ink-400 text-xs">– not downloaded (download_models.sh --turbo)</span>}
          </label>
          <div className="grid grid-cols-2 gap-3">
            <div><div className="label mb-1.5">Random seed</div><input type="number" className="input w-full" value={s.seed} onChange={e => set('seed', +e.target.value)} /></div>
            <div><div className="label mb-1.5">Background removal</div>
              <select className="input w-full" value={s.remove_background} onChange={e => set('remove_background', e.target.value)}>
                <option value="auto">Automatic</option><option value="always">Always</option><option value="never">Never (photos already cut out)</option>
              </select></div>
          </div>
        </div>

        <div className="card p-5 space-y-5">
          <h2 className="font-semibold">Web / marketplace export</h2>
          <div className="grid grid-cols-2 gap-3">
            <div><div className="label mb-1.5">Web GLB polygon budget</div>
              <input type="number" step={5000} className="input w-full" value={s.web_target_faces} onChange={e => set('web_target_faces', +e.target.value)} /></div>
            <div><div className="label mb-1.5">Web texture size</div>
              <select className="input w-full" value={s.web_texture_size} onChange={e => set('web_texture_size', +e.target.value)}>
                <option value={512}>512</option><option value={1024}>1024</option><option value={2048}>2048</option></select></div>
          </div>
          <div><div className="label mb-1.5">Display units</div>
            <select className="input w-full" value={s.units} onChange={e => set('units', e.target.value)}>
              <option value="mm">Millimetres</option><option value="cm">Centimetres</option><option value="m">Metres</option></select></div>

          <h2 className="font-semibold pt-2">Hardware</h2>
          <div className="text-sm text-ink-300 space-y-1">
            <div>GPU: <span className="text-ink-100">{sys?.gpu.name}</span> (sm {sys?.gpu.capability})</div>
            <div>VRAM: {sys?.gpu.free_gb} GB free of {sys?.gpu.total_gb} GB</div>
            <div>PyTorch {sys?.gpu.torch_version} · CUDA {sys?.gpu.cuda_version}</div>
            <div>Blender: {sys?.blender ?? 'not found'}</div>
          </div>
          <div>
            <div className="label mb-1.5">Model CPU offload</div>
            <select className="input w-full" value={s.offload ?? 'auto'} onChange={e => set('offload', e.target.value)}>
              <option value="auto">Automatic – only when free VRAM is low (recommended)</option>
              <option value="always">Always – lowest VRAM (≈3 GB shape / 5 GB paint), a bit slower</option>
              <option value="never">Never – fastest, needs ≈7.5 GB free VRAM</option>
            </select>
          </div>
          <Notice kind="info">Memory strategy: models are loaded one at a time (shape → delight → paint) and freed between stages; the unused paint text encoder never touches the GPU. If free VRAM is low (e.g. a browser holds memory) weights stay in system RAM and are streamed to the GPU. On out-of-memory the shape stage retries at lower resolution, then with offload.</Notice>
        </div>
      </div>
    </Page>
  )
}
