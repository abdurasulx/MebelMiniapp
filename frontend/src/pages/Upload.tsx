import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertTriangle, ArrowRight, CheckCircle2, Copy, Eye, EyeOff, Film, ImagePlus, RefreshCw, ScanSearch, Trash2, Upload as UploadIcon, Wand2 } from 'lucide-react'
import { api, CATEGORY_LABELS, imgUrl, MV_VIEWS, ProjectImage, View, VIEWS } from '../lib/api'
import { useProject } from '../lib/hooks'
import { useProjectJob } from '../lib/live'
import VideoPicker, { VideoInfo } from '../components/VideoPicker'
import { JobProgress, Loading, Notice, Page, PageHeader, ProjectSteps } from '../components/ui'

const BG_LABEL: Record<string, string> = { studio_white: 'White studio', plain: 'Plain background', complex: 'Busy background', transparent: 'Cut-out' }

function bestPerView(images: ProjectImage[]) {
  const out: Partial<Record<View, ProjectImage>> = {}
  for (const v of MV_VIEWS) {
    const c = images.filter(i => !i.excluded && i.view === v && !i.analysis.duplicate_of)
    if (c.length) out[v] = c.sort((a, b) => (b.analysis.quality?.score ?? 0) - (a.analysis.quality?.score ?? 0))[0]
  }
  return out
}

export default function Upload() {
  const { pid, project, reload } = useProject()
  const job = useProjectJob(pid, project?.jobs)
  const [drag, setDrag] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [uploading, setUploading] = useState(false)
  const [showCutout, setShowCutout] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const videoInput = useRef<HTMLInputElement>(null)
  const [videoFrames, setVideoFrames] = useState(8)
  const [videos, setVideos] = useState<VideoInfo[]>([])
  const [manualVideo, setManualVideo] = useState(false)
  const loadVideos = () => api.videos(pid).then(setVideos).catch(() => {})
  const analyseTimer = useRef<number>()
  const scheduleAnalyse = () => {
    window.clearTimeout(analyseTimer.current)
    analyseTimer.current = window.setTimeout(() => { api.analyze(pid).then(reload).catch(() => {}) }, 2500)
  }
  const nav = useNavigate()
  useEffect(() => { loadVideos() }, [pid, project?.updated])
  const replaceInput = useRef<HTMLInputElement>(null)
  const replaceTarget = useRef<string | null>(null)
  const [bust, setBust] = useState(0)

  if (!project) return <Loading />
  const images = project.images
  const active = images.filter(i => !i.excluded)
  const analyzed = images.length > 0 && images.every(i => i.analysis.quality)
  const chosen = bestPerView(images)
  const running = job && (job.status === 'running' || job.status === 'queued')

  const VIDEO_RE = /\.(mp4|mov|m4v|webm|mkv|avi)$/i
  const uploadVideo = async (f: File) => {
    setUploading(true)
    try { await api.uploadVideo(pid, f, manualVideo ? 0 : videoFrames); setErrors([]); await reload(); await loadVideos() }
    catch (e: any) { setErrors([`${f.name}: ${e.message}`]) } finally { setUploading(false) }
  }
  const upload = async (files: FileList | File[]) => {
    const all = Array.from(files)
    const video = all.find(f => VIDEO_RE.test(f.name))
    if (video) { await uploadVideo(video); return }
    const list = all.filter(f => /\.(jpe?g|png|webp)$/i.test(f.name))
    const rejected = all.filter(f => !list.includes(f)).map(f => `${f.name}: unsupported format`)
    if (!list.length) { setErrors(rejected); return }
    setUploading(true)
    try {
      const r = await api.upload(pid, list)
      setErrors([...rejected, ...r.errors])
      // analyse straight away (background removal, quality, views, category)
      if (r.added.length) await api.analyze(pid).catch(() => {})
      await reload()
    } catch (e: any) { setErrors([e.message]) } finally { setUploading(false) }
  }
  const analyze = async () => { try { await api.analyze(pid); reload() } catch (e: any) { alert(e.message) } }
  const setView = async (i: ProjectImage, v: View) => { await api.patchImage(i.id, { view: v }); reload() }
  const toggle = async (i: ProjectImage) => { await api.patchImage(i.id, { excluded: !i.excluded }); reload() }
  const del = async (i: ProjectImage) => { await api.deleteImage(i.id); reload() }
  const replace = async (f: File) => {
    if (!replaceTarget.current) return
    await api.replaceImage(replaceTarget.current, f)
    setBust(Date.now()); reload()
  }

  return (
    <Page>
      <ProjectSteps project={project} current="upload" />
      <PageHeader title="Upload furniture images" subtitle={<>{project.name} · {images.length}/20 photos · recommended 4–20 photos of the <b>same</b> item</>}
        actions={<>
          <button className="btn-ghost" onClick={() => setShowCutout(s => !s)} disabled={!analyzed}>{showCutout ? 'Show originals' : 'Show cut-outs'}</button>
          <button className="btn-ghost" onClick={analyze} disabled={!images.length || !!running}><ScanSearch size={16} /> {analyzed ? 'Re-analyse' : 'Analyse photos'}</button>
          <button className="btn-primary" disabled={!images.length || !!running} onClick={async () => {
            if (!analyzed) {           // analyse new photos first, then continue
              try { await api.analyze(pid) } catch {}
              await reload()
              return
            }
            nav(`/p/${pid}/generate`)
          }}>{running ? 'Analysing…' : analyzed ? 'Continue to AI generation' : `Analyse ${images.filter(i => !i.analysis.quality).length} new photo(s) first`} <ArrowRight size={16} /></button>
        </>} />

      {job && (job.kind === 'analyze' || job.kind === 'video') && (running || job.status === 'failed') && <div className="mb-5"><JobProgress job={job} onChanged={reload} /></div>}
      {project.data.analysis?.views_uncertain && !running && <div className="mb-5"><Notice kind="warn">
        No clean front / side / back views were found (the item is at an angle in every photo). Only the best front was labelled; the others are kept as references.
        If one photo shows a side or the back straight on, set its view manually – wrong labels distort the 3D shape more than missing ones.</Notice></div>}

      <div className="grid xl:grid-cols-[1fr_320px] gap-5">
        <div>
          <div onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
            onDrop={e => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files) }}
            onClick={() => fileInput.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-colors mb-5 ${drag ? 'border-accent-500 bg-accent-500/5' : 'border-ink-600 hover:border-ink-400 bg-ink-900'}`}>
            <UploadIcon className="mx-auto mb-2 text-ink-300" />
            <div className="font-medium">{uploading ? 'Uploading…' : 'Drop photos or a video here, or click to browse'}</div>
            <div className="text-xs text-ink-400 mt-1">JPG, JPEG, PNG, WEBP · up to 20 photos per item · or one MP4/MOV video – the best frames are picked automatically</div>
            <input ref={fileInput} type="file" multiple accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.m4v,.webm" className="hidden" onChange={e => e.target.files && upload(e.target.files)} />
            <input ref={videoInput} type="file" accept=".mp4,.mov,.m4v,.webm,.mkv,.avi,video/*" className="hidden" onChange={e => e.target.files?.[0] && uploadVideo(e.target.files[0])} />
            <input ref={replaceInput} type="file" accept=".jpg,.jpeg,.png,.webp" className="hidden" onChange={e => e.target.files?.[0] && replace(e.target.files[0])} />
          </div>
          {videos.length > 0 && <VideoPicker pid={pid} videos={videos} images={images} onPicked={() => { reload(); scheduleAnalyse() }} />}
          {errors.length > 0 && <div className="mb-4"><Notice kind="error">{errors.map((e, i) => <div key={i}>{e}</div>)}</Notice></div>}
          {images.length > 0 && images.length < 4 && <div className="mb-4"><Notice kind="warn">Only {images.length} photo(s). Upload at least 4 (front, left, back, right) for a reliable 3D shape.</Notice></div>}

          <div className="grid grid-cols-2 sm:grid-cols-3 2xl:grid-cols-4 gap-3">
            {images.map(i => {
              const a = i.analysis
              const q = a.quality
              const isChosen = Object.values(chosen).some(c => c?.id === i.id)
              return (
                <div key={i.id} className={`card overflow-hidden ${i.excluded ? 'opacity-40' : ''} ${isChosen ? 'ring-2 ring-accent-500/70' : ''}`}>
                  <div className="relative aspect-square bg-white" style={showCutout ? { backgroundImage: 'repeating-conic-gradient(#eee 0% 25%, #fff 0% 50%)', backgroundSize: '16px 16px' } : {}}>
                    <img src={imgUrl(i.id, showCutout ? 'processed' : 'thumb', bust)} className="w-full h-full object-contain" loading="lazy" />
                    <div className="absolute top-1.5 left-1.5 flex flex-wrap gap-1">
                      {isChosen && <span className="chip bg-accent-500 text-ink-950"><CheckCircle2 size={10} /> used for 3D</span>}
                      {a.duplicate_of && <span className="chip bg-neutral-800 text-white"><Copy size={10} /> duplicate</span>}
                      {a.video && <span className="chip bg-sky-700 text-white"><Film size={10} /> {a.video.t.toFixed(1)}s{a.video.picked ? ' · picked' : ''}{a.video.azimuth != null ? ` · ${a.video.azimuth.toFixed(0)}°` : ''}</span>}
                      {a.different_object_suspect && <span className="chip bg-red-600 text-white"><AlertTriangle size={10} /> other object?</span>}
                    </div>
                    {q && <span className={`absolute top-1.5 right-1.5 chip ${q.score >= 65 ? 'bg-emerald-600' : q.score >= 40 ? 'bg-amber-600' : 'bg-red-600'} text-white`}>Q {q.score.toFixed(0)}</span>}
                  </div>
                  <div className="p-2 space-y-1.5">
                    <div className="flex gap-1.5 items-center">
                      <select className="input !py-1 !px-2 text-xs flex-1" value={i.view ?? ''} onChange={e => setView(i, e.target.value as View)}>
                        <option value="" disabled>view…</option>
                        {VIEWS.map(v => <option key={v} value={v}>{v}</option>)}
                      </select>
                      {i.view_source && <span
                        className={`chip ${i.view_source === 'auto' ? 'bg-sky-500/15 text-sky-300' : i.view_source === 'video' ? 'bg-emerald-500/15 text-emerald-300' : 'bg-ink-600 text-ink-200'}`}
                        title={i.view_source === 'video' ? `Found automatically in the video by matching a 3D silhouette (${a.video?.angle_error ?? '?'}° off the ideal angle)` : i.view_source === 'auto' ? 'Detected automatically – please verify' : 'Set by you'}>
                        {i.view_source !== 'manual' ? <Wand2 size={10} /> : null}{i.view_source === 'video' ? '3D-matched' : i.view_source}</span>}
                    </div>
                    {a.side_ambiguous && i.view_source === 'auto' && <div className="text-[10px] text-sky-300">Side photo: check left vs right (front appears on image left = “left”).</div>}
                    {a.background && <div className="text-[10px] text-ink-400">{BG_LABEL[a.background.type] ?? a.background.type} · {q?.width}×{q?.height}</div>}
                    {q?.issues.map(s => <div key={s} className="text-[10px] text-amber-300 flex gap-1"><AlertTriangle size={10} className="mt-0.5 shrink-0" />{s}</div>)}
                    <div className="flex gap-1 pt-0.5">
                      <button className="btn-ghost !p-1.5 flex-1" title={i.excluded ? 'Include' : 'Exclude from generation'} onClick={() => toggle(i)}>{i.excluded ? <Eye size={13} /> : <EyeOff size={13} />}</button>
                      <button className="btn-ghost !p-1.5 flex-1" title="Replace photo" onClick={() => { replaceTarget.current = i.id; replaceInput.current?.click() }}><RefreshCw size={13} /></button>
                      <button className="btn-danger !p-1.5 flex-1" title="Delete" onClick={() => del(i)}><Trash2 size={13} /></button>
                    </div>
                  </div>
                </div>
              )
            })}
            {images.length < 20 && (
              <button onClick={() => fileInput.current?.click()} className="aspect-square rounded-xl border border-dashed border-ink-600 grid place-items-center text-ink-400 hover:text-ink-200 hover:border-ink-400">
                <div className="text-center"><ImagePlus className="mx-auto mb-1" />Add photo</div>
              </button>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="card p-4 space-y-2">
            <h3 className="font-semibold text-sm flex items-center gap-2"><Film size={15} /> Import from video</h3>
            <p className="text-[11px] text-ink-400">Walk around the item or turn it. The studio finds the front / left / back / right moments itself (a quick draft 3D shape is matched to every frame). Frames with people, blur or duplicates are skipped; hands touching the item are cut out.</p>
            <div className="flex items-center gap-2">
              <select className="input !py-1.5 flex-1 min-w-0" value={videoFrames} onChange={e => setVideoFrames(+e.target.value)}>
                {[4, 6, 8, 12, 16].map(n => <option key={n} value={n}>up to {n} frames</option>)}
              </select>
              <button className="btn-ghost" disabled={uploading || !!running} onClick={() => { setManualVideo(false); videoInput.current?.click() }}><Film size={14} /> Auto-pick</button>
            </div>
            <button className="btn-ghost w-full" disabled={uploading || !!running} onClick={() => { setManualVideo(true); videoInput.current?.click() }}>
              <Film size={14} /> Upload video & pick frames myself</button>
            {Object.entries(project.data.videos ?? {}).map(([k, v]) => (
              <div key={k} className="text-[11px] text-ink-300 space-y-0.5">
                <div>Video: {v.frames_added} frames added · {v.with_people}/{v.sampled} sampled frames had people</div>
                {v.views_found && <div className="text-emerald-300">Found automatically: {v.views_found.join(', ') || 'none'}</div>}
                {v.views_missing && v.views_missing.length > 0 && <div className="text-amber-300">Not in the video: {v.views_missing.join(', ')} – film these sides or pick a frame manually</div>}
              </div>
            ))}
          </div>
          <div className="card p-4">
            <h3 className="font-semibold text-sm mb-3">Views used by the 3D engine</h3>
            <div className="grid grid-cols-2 gap-2">
              {MV_VIEWS.map(v => (
                <div key={v} className={`rounded-lg border p-1.5 ${chosen[v] ? 'border-emerald-500/40' : 'border-dashed border-ink-600'}`}>
                  <div className="aspect-square bg-white rounded overflow-hidden grid place-items-center">
                    {chosen[v] ? <img src={imgUrl(chosen[v]!.id, 'thumb', bust)} className="w-full h-full object-contain" /> : <span className="text-[11px] text-neutral-400">missing</span>}
                  </div>
                  <div className="text-[11px] text-center mt-1 capitalize">{v}{v === 'front' && ' *'}</div>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-ink-400 mt-2">* front is required. Missing views are AI-estimated and flagged in the model metadata.</p>
          </div>
          {project.data.analysis && (
            <div className="card p-4">
              <h3 className="font-semibold text-sm mb-2">Recognition</h3>
              <div className="label mb-1">Category</div>
              <select className="input w-full mb-2" value={project.category ?? ''} onChange={async e => { await api.patchProject(pid, { category: e.target.value }); reload() }}>
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}{k === project.data.analysis?.auto_category ? ' (detected)' : ''}</option>)}
              </select>
              <div className="space-y-1 mb-3">
                {Object.entries(project.data.analysis.category_probs).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, p]) => (
                  <div key={k} className="flex items-center gap-2 text-[11px]"><span className="w-24 truncate">{CATEGORY_LABELS[k]}</span>
                    <div className="flex-1 h-1.5 bg-ink-700 rounded"><div className="h-full bg-sky-500 rounded" style={{ width: `${p * 100}%` }} /></div><span className="w-9 text-right tabular-nums">{(p * 100).toFixed(0)}%</span></div>
                ))}
              </div>
              <div className="label mb-1">Likely materials</div>
              <div className="flex flex-wrap gap-1">
                {Object.entries(project.data.analysis.materials).slice(0, 4).map(([k, p]) => <span key={k} className="chip bg-ink-700 text-ink-200">{k} {(p * 100).toFixed(0)}%</span>)}
              </div>
            </div>
          )}
          <div className="card p-4 text-[12px] text-ink-300 space-y-1">
            <div><b className="text-ink-100">{active.length}</b> photos active · {images.filter(i => i.analysis.duplicate_of).length} duplicates · {images.filter(i => i.analysis.different_object_suspect).length} possibly different object</div>
            <div>Duplicates and excluded photos are ignored automatically.</div>
          </div>
        </div>
      </div>
    </Page>
  )
}
