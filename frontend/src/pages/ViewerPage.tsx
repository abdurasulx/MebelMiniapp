import { Link } from 'react-router-dom'
import { Download, Info } from 'lucide-react'
import { CATEGORY_LABELS, fileUrl } from '../lib/api'
import { useProject } from '../lib/hooks'
import { Loading, Notice, Page, PageHeader, ProjectSteps } from '../components/ui'
import Viewer3D from '../components/Viewer3D'

export default function ViewerPage() {
  const { pid, project } = useProject()
  if (!project) return <Loading />
  const has = project.files.web || project.files.model
  const gen = project.data.generation
  return (
    <Page>
      <ProjectSteps project={project} current="viewer" />
      <PageHeader title="3D viewer" subtitle={`${project.name} · ${CATEGORY_LABELS[project.category ?? ''] ?? ''} · web-optimised GLB as customers will see it`}
        actions={has ? <Link to={`/p/${pid}/export`} className="btn-primary"><Download size={16} /> Export</Link> : undefined} />
      {!has ? <Notice kind="info">No textured model yet – run the generation first.</Notice> : (
        <>
          <Viewer3D url={fileUrl(pid, project.files.web ? 'export/model_web.glb' : 'export/model.glb', project.updated)} className="h-[70vh] min-h-[420px]"
            dims={{ calibrated: project.data.export_scale_kind === "calibrated", defaultOn: true }} />
          <div className="mt-3 flex flex-wrap gap-2 text-[12px] text-ink-300 items-center">
            <Info size={14} />
            <span>Geometry & texture are AI reconstructions from your photos.</span>
            {gen?.views_estimated?.length ? <span className="chip bg-amber-500/15 text-amber-300">AI-estimated regions: {gen.views_estimated.join(', ')}</span> : null}
            {project.data.export_scale_kind === 'estimated' && <span className="chip bg-amber-500/15 text-amber-300">size not calibrated</span>}
          </div>
        </>
      )}
    </Page>
  )
}
