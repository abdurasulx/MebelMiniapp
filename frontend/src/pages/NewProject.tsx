import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PlusCircle } from 'lucide-react'
import { api, CATEGORY_LABELS } from '../lib/api'
import { Notice, Page, PageHeader } from '../components/ui'

export default function NewProject() {
  const [name, setName] = useState('')
  const [category, setCategory] = useState('')
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const create = async () => {
    setBusy(true)
    try {
      const p = await api.createProject(name || 'Untitled furniture')
      if (category) await api.patchProject(p.id, { category })
      nav(`/p/${p.id}/upload`)
    } finally { setBusy(false) }
  }
  return (
    <Page>
      <PageHeader title="New 3D project" subtitle="One project = one furniture item photographed from several sides." />
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-5 space-y-4">
          <div>
            <div className="label mb-1.5">Product name</div>
            <input className="input w-full" placeholder="e.g. Oslo 3-seat sofa, grey" value={name} onChange={e => setName(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && create()} autoFocus />
          </div>
          <div>
            <div className="label mb-1.5">Category (optional – detected automatically)</div>
            <select className="input w-full" value={category} onChange={e => setCategory(e.target.value)}>
              <option value="">Detect automatically</option>
              {Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <button className="btn-primary w-full" onClick={create} disabled={busy}><PlusCircle size={16} /> Create project & upload photos</button>
        </div>
        <div className="card p-5 text-sm text-ink-200 space-y-3">
          <h2 className="font-semibold">How to photograph furniture for the best 3D result</h2>
          <ul className="list-disc list-inside space-y-1.5 text-ink-300 text-[13px]">
            <li><b className="text-ink-100">Front, left, back, right</b> at roughly the same height (about mid-height of the item), camera level.</li>
            <li><b className="text-ink-100">Left</b> = photo taken from the furniture's own left side; its front appears on the <i>left</i> of the picture.</li>
            <li>Show the <b className="text-ink-100">whole object</b> with a little margin; avoid cutting off legs.</li>
            <li>Shoot from 2–4 m with a normal lens (≈ 50 mm equivalent) to reduce perspective distortion.</li>
            <li>Even, diffuse lighting. White studio background is ideal; ordinary room photos also work (background is removed automatically).</li>
            <li>Add close-ups of handles, seams and fabric for reference (stored with the project).</li>
          </ul>
          <Notice kind="info">The 3D engine (Hunyuan3D-2mv) fuses up to four orthogonal views. Top/bottom and areas not visible in any photo are AI-estimated and marked as such.</Notice>
        </div>
      </div>
    </Page>
  )
}
