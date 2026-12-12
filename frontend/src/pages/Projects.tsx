import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Box, Copy, Pencil, PlusCircle, Search, Trash2 } from 'lucide-react'
import { api, CATEGORY_LABELS, fileUrl, Project, timeAgo } from '../lib/api'
import { useLive } from '../lib/live'
import { Page, PageHeader } from '../components/ui'

const STATUS_COLORS: Record<string, string> = {
  ready: 'bg-emerald-500/15 text-emerald-300', processing: 'bg-accent-500/15 text-accent-400', failed: 'bg-red-500/15 text-red-300',
  geometry: 'bg-sky-500/15 text-sky-300', images: 'bg-ink-600 text-ink-200', new: 'bg-ink-700 text-ink-300',
}

export default function Projects() {
  const { version } = useLive()
  const [items, setItems] = useState<Project[]>([])
  const [q, setQ] = useState('')
  const [editing, setEditing] = useState<string | null>(null)
  const [name, setName] = useState('')
  const nav = useNavigate()
  const load = () => api.projects().then(setItems)
  useEffect(() => { load() }, [version])

  const rename = async (id: string) => { await api.patchProject(id, { name }); setEditing(null); load() }
  const del = async (p: Project) => {
    if (!confirm(`Delete "${p.name}" and all its files? This cannot be undone.`)) return
    try { await api.deleteProject(p.id); load() } catch (e: any) { alert(e.message) }
  }
  const shown = items.filter(p => p.name.toLowerCase().includes(q.toLowerCase()) || (p.category ?? '').includes(q.toLowerCase()))

  return (
    <Page>
      <PageHeader title="My projects" subtitle={`${items.length} projects stored locally`}
        actions={<Link to="/new" className="btn-primary"><PlusCircle size={16} /> New project</Link>} />
      <div className="relative mb-4 max-w-sm">
        <Search size={15} className="absolute left-3 top-2.5 text-ink-400" />
        <input className="input w-full pl-9" placeholder="Search projects…" value={q} onChange={e => setQ(e.target.value)} />
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {shown.map(p => (
          <div key={p.id} className="card overflow-hidden flex flex-col">
            <Link to={`/p/${p.id}/${p.status === 'ready' ? 'viewer' : 'upload'}`} className="aspect-[4/3] bg-white grid place-items-center">
              {p.has_thumbnail ? <img src={fileUrl(p.id, 'thumbnail.png', p.updated)} className="w-full h-full object-contain" /> : <Box size={40} className="text-neutral-300" />}
            </Link>
            <div className="p-3 flex-1 flex flex-col gap-2">
              {editing === p.id ? (
                <div className="flex gap-1.5">
                  <input className="input flex-1 !py-1" value={name} autoFocus onChange={e => setName(e.target.value)} onKeyDown={e => e.key === 'Enter' && rename(p.id)} />
                  <button className="btn-primary !py-1" onClick={() => rename(p.id)}>Save</button>
                </div>
              ) : <div className="font-medium truncate">{p.name}</div>}
              <div className="flex flex-wrap gap-1.5 items-center text-[11px]">
                <span className={`chip ${STATUS_COLORS[p.status] ?? STATUS_COLORS.new}`}>{p.status}</span>
                <span className="text-ink-400">{CATEGORY_LABELS[p.category ?? ''] ?? '—'} · {p.image_count} photos · {timeAgo(p.updated)}</span>
              </div>
              <div className="flex gap-1.5 mt-auto pt-1">
                <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => { setEditing(p.id); setName(p.name) }}><Pencil size={13} /> Rename</button>
                <button className="btn-ghost !px-2 !py-1 text-xs" onClick={async () => { const n = await api.duplicateProject(p.id); nav(`/p/${n.id}/upload`) }}><Copy size={13} /></button>
                <div className="flex-1" />
                <button className="btn-danger !px-2 !py-1 text-xs" onClick={() => del(p)}><Trash2 size={13} /></button>
              </div>
            </div>
          </div>
        ))}
      </div>
      {shown.length === 0 && <div className="text-center text-ink-300 py-16">No projects found.</div>}
    </Page>
  )
}
