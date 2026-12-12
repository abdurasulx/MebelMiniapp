export type View = 'front' | 'back' | 'left' | 'right' | 'top' | 'bottom' | 'detail'
export const VIEWS: View[] = ['front', 'left', 'back', 'right', 'top', 'bottom', 'detail']
export const MV_VIEWS: View[] = ['front', 'left', 'back', 'right']

export interface Quality {
  width: number; height: number; sharpness: number; brightness: number; score: number; issues: string[]
}
export interface ImageAnalysis {
  quality?: Quality
  background?: { type: string; uniformity: number }
  object?: { coverage: number; touches_border: number }
  duplicate_of?: string
  view_probs?: Record<string, number>
  auto_view?: string
  side_ambiguous?: boolean
  same_object_similarity?: number
  different_object_suspect?: boolean
  video?: { t: number; person_area: number | null; source: string; picked?: boolean; azimuth?: number; angle_error?: number }
  view_reason?: string
  view_confidence?: number
}
export interface ProjectImage {
  id: string; project_id: string; filename: string; ext: string; created: number
  view: View | null; view_source: 'auto' | 'manual' | 'video' | null; excluded: boolean; analysis: ImageAnalysis
}
export interface Job {
  id: string; project_id: string; kind: string; status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  progress: number; stage: string | null; message: string | null; error: string | null
  params: Record<string, any>; created: number; started: number | null; finished: number | null
  log: { t: number; stage: string; msg: string }[]
}
export interface Zone { id: number; color: string; share: number; material: string; material_source?: string }
export interface Measurements {
  calibrated: boolean; scale_m_per_unit: number | null; units: string
  width: number; height: number; depth: number; surface_area: number; volume: number | null
  volume_method: string | null; volume_reliable: boolean
  bbox_min: number[]; bbox_max: number[]
  proportions: { w_h: number; d_h: number }
  validation: Record<string, any>; low_validation?: Record<string, any>
  display?: Record<'mm' | 'cm' | 'm', { width: number; height: number; depth: number; surface_area: number; volume: number | null }>
}
export interface ProjectData {
  analysis?: { category_probs: Record<string, number>; materials: Record<string, number>; auto_category: string; views_uncertain?: boolean }
  videos?: Record<string, { sampled: number; with_people: number; frames_added: number; views_found?: string[]; views_missing?: string[] }>
  generation?: { shape?: Record<string, any>; texture?: Record<string, any>; views_used?: Record<string, string>
    views_estimated?: string[]; high_faces?: number; low_faces?: number }
  materials?: { zones: Zone[]; provenance?: Record<string, string> }
  measurements?: Measurements
  calibration?: { axis: string; value: number; unit: string; scale_m_per_unit: number }
  exports?: Record<string, { path: string; size: number }>
  export_scale?: number; export_scale_kind?: 'calibrated' | 'estimated'
  category_manual?: string; notes?: string
}
export interface Project {
  id: string; name: string; created: number; updated: number; status: string; category: string | null
  data: ProjectData; has_thumbnail: boolean; image_count: number
}
export interface FullProject extends Project {
  images: ProjectImage[]; jobs: Job[]
  files: Record<string, boolean>; texture_maps: string[]; generated_views: string[]
}
export interface SystemInfo {
  gpu: Record<string, any>; telemetry: Record<string, number>
  models: { name: string; path: string; present: boolean; optional: boolean; size_gb: number }[]
  blender: string | null; turbo_available: boolean; busy_job: string | null; queue: number
  presets: Record<string, Record<string, number>>; settings: Settings; offline: boolean
}
export interface Settings {
  quality: string; texture_size: number; web_target_faces: number; web_texture_size: number
  remove_background: string; seed: number; use_turbo: boolean; vram_safety_margin_gb: number; units: string; offload: string
}

async function req<T>(method: string, url: string, body?: any): Promise<T> {
  const init: RequestInit = { method, headers: {} }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) {
    init.body = JSON.stringify(body)
    ;(init.headers as any)['Content-Type'] = 'application/json'
  }
  const r = await fetch(url, init)
  if (!r.ok) {
    let msg = r.statusText
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch {}
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  system: () => req<SystemInfo>('GET', '/api/system'),
  settings: () => req<Settings>('GET', '/api/settings'),
  saveSettings: (s: Partial<Settings>) => req<Settings>('PUT', '/api/settings', s),
  projects: () => req<Project[]>('GET', '/api/projects'),
  project: (id: string) => req<FullProject>('GET', `/api/projects/${id}`),
  createProject: (name: string) => req<Project>('POST', '/api/projects', { name }),
  patchProject: (id: string, b: { name?: string; category?: string; notes?: string }) => req<FullProject>('PATCH', `/api/projects/${id}`, b),
  deleteProject: (id: string) => req('DELETE', `/api/projects/${id}`),
  duplicateProject: (id: string) => req<FullProject>('POST', `/api/projects/${id}/duplicate`),
  upload: (id: string, files: File[]) => {
    const fd = new FormData(); files.forEach(f => fd.append('files', f))
    return req<{ added: ProjectImage[]; errors: string[] }>('POST', `/api/projects/${id}/images`, fd)
  },
  uploadVideo: (id: string, file: File, maxFrames = 8) => {
    const fd = new FormData(); fd.append('file', file)
    return req<Job>('POST', `/api/projects/${id}/video?max_frames=${maxFrames}`, fd)
  },
  videos: (id: string) => req<{ name: string; original_name: string; duration: number | null; url: string }[]>('GET', `/api/projects/${id}/videos`),
  pickFrame: (id: string, video: string, t: number, view: View) => req<ProjectImage>('POST', `/api/projects/${id}/video/frame`, { video, t, view }),
  replaceImage: (iid: string, file: File) => { const fd = new FormData(); fd.append('file', file); return req<ProjectImage>('PUT', `/api/images/${iid}/file`, fd) },
  patchImage: (iid: string, b: { view?: View; excluded?: boolean }) => req<ProjectImage>('PATCH', `/api/images/${iid}`, b),
  deleteImage: (iid: string) => req('DELETE', `/api/images/${iid}`),
  analyze: (id: string) => req<Job>('POST', `/api/projects/${id}/analyze`),
  generate: (id: string, p: Record<string, any>) => req<Job>('POST', `/api/projects/${id}/generate`, p),
  regenerate: (id: string, what: 'geometry' | 'texture', p: Record<string, any>) => req<Job>('POST', `/api/projects/${id}/regenerate/${what}`, p),
  setMaterials: (id: string, zones: Zone[]) => req<Job>('PUT', `/api/projects/${id}/materials`, { zones }),
  materials: () => req<Record<string, { roughness: number; metallic: number; label: string }>>('GET', '/api/materials'),
  export: (id: string, formats: string[]) => req<Job>('POST', `/api/projects/${id}/export`, { formats }),
  calibrate: (id: string, axis: string, value: number, unit: string) => req<{ measurements: Measurements; job: Job | null }>('POST', `/api/projects/${id}/calibrate`, { axis, value, unit }),
  clearCalibration: (id: string) => req<{ measurements: Measurements; job: Job | null }>('DELETE', `/api/projects/${id}/calibrate`),
  jobs: (project?: string) => req<Job[]>('GET', `/api/jobs${project ? `?project=${project}` : ''}`),
  cancelJob: (jid: string) => req('POST', `/api/jobs/${jid}/cancel`),
  retryJob: (jid: string) => req<Job>('POST', `/api/jobs/${jid}/retry`),
  examples: () => req<string[]>('GET', '/api/examples'),
  loadExample: (name: string) => req<FullProject>('POST', `/api/examples/${name}`),
}

export const fileUrl = (pid: string, path: string, bust?: number) => `/api/projects/${pid}/file/${path}${bust ? `?v=${bust}` : ''}`
export const imgUrl = (iid: string, kind: 'original' | 'processed' | 'thumb', bust?: number) => `/api/images/${iid}/${kind}${bust ? `?v=${bust}` : ''}`
export const downloadUrl = (pid: string, fmt: string) => `/api/projects/${pid}/download/${fmt}`

export const CATEGORY_LABELS: Record<string, string> = {
  sofa: 'Sofa', armchair: 'Armchair', chair: 'Chair', table: 'Table', bed: 'Bed', wardrobe: 'Wardrobe',
  cabinet: 'Cabinet', kitchen: 'Kitchen furniture', dresser: 'Dresser', shelf: 'Shelf', tv_stand: 'TV stand',
  office: 'Office furniture',
}

export function fmtBytes(n: number) {
  if (n > 1e6) return `${(n / 1e6).toFixed(1)} MB`
  if (n > 1e3) return `${(n / 1e3).toFixed(0)} KB`
  return `${n} B`
}
export function timeAgo(t: number) {
  const s = Date.now() / 1000 - t
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return new Date(t * 1000).toLocaleDateString()
}
