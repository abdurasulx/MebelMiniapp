import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Film, Pause, Play } from 'lucide-react'
import { api, ProjectImage, View } from '../lib/api'

export interface VideoInfo { name: string; original_name: string; duration: number | null; url: string }

const BUTTONS: { view: View; label: string; hint: string }[] = [
  { view: 'front', label: 'Front', hint: 'furniture faces the camera' },
  { view: 'left', label: 'Left', hint: "camera at the furniture's own left – its front is on the LEFT of the picture" },
  { view: 'back', label: 'Back', hint: 'back side faces the camera' },
  { view: 'right', label: 'Right', hint: "camera at the furniture's own right – its front is on the RIGHT of the picture" },
  { view: 'top', label: 'Top', hint: 'looking down from above' },
  { view: 'detail', label: 'Detail', hint: 'any extra reference (handles, fabric…)' },
]

/** Scrub through an uploaded video and save chosen moments as labelled photos. */
export default function VideoPicker({ pid, videos, images, onPicked }: {
  pid: string; videos: VideoInfo[]; images: ProjectImage[]; onPicked: () => void
}) {
  const [sel, setSel] = useState(videos[videos.length - 1]?.name ?? '')
  const vid = useRef<HTMLVideoElement>(null)
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  useEffect(() => { if (!videos.find(v => v.name === sel) && videos.length) setSel(videos[videos.length - 1].name) }, [videos])
  const v = videos.find(x => x.name === sel)
  if (!v) return null

  const seek = (d: number) => { const e = vid.current; if (!e) return; e.pause(); e.currentTime = Math.max(0, Math.min(e.duration || 1e9, e.currentTime + d)) }
  const toggle = () => { const e = vid.current; if (!e) return; e.paused ? e.play() : e.pause() }
  const pick = async (view: View) => {
    const e = vid.current
    if (!e) return
    e.pause()
    setBusy(view); setMsg(null)
    try {
      await api.pickFrame(pid, v.name, e.currentTime, view)
      setMsg(`Saved ${e.currentTime.toFixed(2)}s as “${view}”. Press “Analyse photos” when you are done.`)
      onPicked()
    } catch (err: any) { setMsg(err.message) } finally { setBusy(null) }
  }
  const picked = images.filter(i => i.analysis.video?.source === v.name && i.view)
  const pct = (x: number) => `${(100 * x / (v.duration || vid.current?.duration || 1))}%`

  return (
    <div className="card p-4 mb-5">
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <h3 className="font-semibold text-sm flex items-center gap-2 mr-auto"><Film size={15} /> Pick frames from video</h3>
        {videos.length > 1 && (
          <select className="input !py-1.5" value={sel} onChange={e => setSel(e.target.value)}>
            {videos.map(x => <option key={x.name} value={x.name}>{x.original_name}</option>)}
          </select>
        )}
      </div>
      <div className="grid lg:grid-cols-[minmax(0,1fr)_260px] gap-4">
        <div>
          <div className="bg-black rounded-lg overflow-hidden flex justify-center">
            <video ref={vid} src={v.url} className="max-h-[480px] w-auto" playsInline preload="auto"
              onTimeUpdate={e => setT(e.currentTarget.currentTime)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} />
          </div>
          {/* timeline with markers of already picked frames */}
          <div className="relative h-6 mt-2">
            <input type="range" min={0} max={v.duration ?? vid.current?.duration ?? 100} step={0.01} value={t}
              onChange={e => { const x = +e.target.value; if (vid.current) { vid.current.pause(); vid.current.currentTime = x } }}
              className="w-full absolute inset-0 accent-amber-500" />
            {picked.map(i => (
              <div key={i.id} title={`${i.view} @ ${i.analysis.video!.t}s`} className="absolute -top-1 w-1.5 h-2 rounded-sm bg-emerald-400 pointer-events-none"
                style={{ left: pct(i.analysis.video!.t) }} />
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-1.5 mt-1">
            <button className="btn-ghost !px-2 !py-1" title="-1 s" onClick={() => seek(-1)}><ChevronsLeft size={15} /></button>
            <button className="btn-ghost !px-2 !py-1" title="previous frame" onClick={() => seek(-1 / 30)}><ChevronLeft size={15} /></button>
            <button className="btn-ghost !px-2 !py-1" onClick={toggle}>{playing ? <Pause size={15} /> : <Play size={15} />}</button>
            <button className="btn-ghost !px-2 !py-1" title="next frame" onClick={() => seek(1 / 30)}><ChevronRight size={15} /></button>
            <button className="btn-ghost !px-2 !py-1" title="+1 s" onClick={() => seek(1)}><ChevronsRight size={15} /></button>
            <span className="text-xs text-ink-300 tabular-nums ml-2">{t.toFixed(2)} s</span>
          </div>
        </div>
        <div className="space-y-2">
          <div className="text-[11px] text-ink-400">Pause where the furniture is shown straight on, then press the matching button. No people in the frame, please.</div>
          {BUTTONS.map(b => {
            const has = picked.find(i => i.view === b.view)
            return (
              <button key={b.view} disabled={!!busy} onClick={() => pick(b.view)}
                className={`w-full text-left rounded-lg border px-3 py-2 transition-colors ${has ? 'border-emerald-500/50 bg-emerald-500/5' : 'border-ink-600 hover:border-accent-500'}`}>
                <div className="text-sm font-medium flex justify-between">
                  <span>{busy === b.view ? 'Saving…' : `Use frame as ${b.label}`}</span>
                  {has && <span className="text-[11px] text-emerald-300">✓ {has.analysis.video!.t}s</span>}
                </div>
                <div className="text-[10px] text-ink-400">{b.hint}</div>
              </button>
            )
          })}
          {msg && <div className="text-[11px] text-sky-300">{msg}</div>}
        </div>
      </div>
    </div>
  )
}
