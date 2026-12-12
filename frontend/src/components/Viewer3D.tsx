import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, Environment, Html, Lightformer, Line, OrbitControls, useGLTF, useProgress } from '@react-three/drei'
import * as THREE from 'three'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import { Box, Camera, Expand, Grid3x3, Pause, Play, RotateCcw, Ruler, Sun } from 'lucide-react'

export type RenderMode = 'pbr' | 'albedo' | 'clay' | 'normals'
export type ViewPreset = 'front' | 'back' | 'left' | 'right' | 'top' | 'iso'
export type DimUnit = 'mm' | 'cm' | 'm'
const UNIT_M: Record<DimUnit, number> = { mm: 0.001, cm: 0.01, m: 1 }

useGLTF.setDecoderPath('/draco/')

interface Props {
  url: string
  className?: string
  /** Drafting-style dimensions. Without `values` they are measured from the model (GLB units = metres). */
  dims?: { calibrated: boolean; unit?: DimUnit; values?: { width: number; height: number; depth: number }; defaultOn?: boolean } | null
  initialMode?: RenderMode
  compact?: boolean
  background?: string
}

function Loader() {
  const { progress } = useProgress()
  return <Html center><div className="text-xs text-neutral-600 bg-white/80 px-3 py-1.5 rounded-full shadow">Loading model… {progress.toFixed(0)}%</div></Html>
}

function Model({ url, mode, wireframe, onBounds }: { url: string; mode: RenderMode; wireframe: boolean; onBounds: (b: THREE.Box3) => void }) {
  const gltf = useGLTF(url)
  const scene = useMemo(() => gltf.scene.clone(true), [gltf])
  const originals = useRef(new Map<THREE.Mesh, THREE.Material | THREE.Material[]>())

  useEffect(() => {
    scene.traverse(o => {
      const m = o as THREE.Mesh
      if (m.isMesh) {
        m.castShadow = true
        m.receiveShadow = true
        if (!originals.current.has(m)) originals.current.set(m, m.material)
      }
    })
    const box = new THREE.Box3().setFromObject(scene)
    onBounds(box)
  }, [scene])

  useEffect(() => {
    originals.current.forEach((orig, mesh) => {
      const base = (Array.isArray(orig) ? orig[0] : orig) as THREE.MeshStandardMaterial
      let mat: THREE.Material
      if (mode === 'pbr') {
        mat = base
      } else if (mode === 'albedo') {
        mat = new THREE.MeshBasicMaterial({ map: base.map ?? null, color: base.map ? 0xffffff : 0xcccccc })
      } else if (mode === 'clay') {
        mat = new THREE.MeshStandardMaterial({ color: 0xd9d4cc, roughness: 0.8, metalness: 0, normalMap: base.normalMap ?? null })
      } else {
        mat = new THREE.MeshNormalMaterial()
      }
      ;(mat as any).wireframe = false
      mesh.material = mat
    })
  }, [mode, scene])

  return (
    <group>
      <primitive object={scene} />
      {wireframe && <Wire scene={scene} />}
    </group>
  )
}

function Wire({ scene }: { scene: THREE.Object3D }) {
  const lines = useMemo(() => {
    const g = new THREE.Group()
    scene.updateMatrixWorld(true)
    scene.traverse(o => {
      const m = o as THREE.Mesh
      if (m.isMesh) {
        const w = new THREE.LineSegments(new THREE.WireframeGeometry(m.geometry),
          new THREE.LineBasicMaterial({ color: 0x1f6feb, transparent: true, opacity: 0.35 }))
        w.applyMatrix4(m.matrixWorld)
        g.add(w)
      }
    })
    return g
  }, [scene])
  return <primitive object={lines} />
}

const INK = '#1f2937'

/** One technical-drawing dimension: extension lines, dimension line with arrowheads, value in the middle. */
function DimLine({ a, b, offset, label, size }: { a: THREE.Vector3; b: THREE.Vector3; offset: THREE.Vector3; label: string; size: number }) {
  const a2 = a.clone().add(offset)
  const b2 = b.clone().add(offset)
  const ext = offset.clone().normalize().multiplyScalar(size * 0.04)   // extension lines overshoot the dimension line
  const gap = offset.clone().normalize().multiplyScalar(size * 0.015)  // small gap next to the object
  const dir = b2.clone().sub(a2).normalize()
  const arrowLen = size * 0.035
  const arrowR = size * 0.011
  const q = (d: THREE.Vector3) => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d)
  const mid = a2.clone().add(b2).multiplyScalar(0.5)
  // hide a dimension when the camera looks along it (it would collapse to a point, e.g. depth in the front view)
  const grp = useRef<THREE.Group>(null)
  const [vis, setVis] = useState(true)
  const tmp = useMemo(() => new THREE.Vector3(), [])
  useFrame(({ camera }) => {
    camera.getWorldDirection(tmp)
    const v = Math.abs(tmp.dot(dir)) < 0.93
    if (v !== vis) setVis(v)
  })
  if (!vis) return null
  return (
    <group ref={grp}>
      <Line points={[a.clone().add(gap), a2.clone().add(ext)]} color={INK} lineWidth={1} depthTest={false} transparent renderOrder={10} />
      <Line points={[b.clone().add(gap), b2.clone().add(ext)]} color={INK} lineWidth={1} depthTest={false} transparent renderOrder={10} />
      <Line points={[a2, b2]} color={INK} lineWidth={1.5} depthTest={false} transparent renderOrder={10} />
      {/* arrowheads at both ends, pointing at the extension lines */}
      <mesh position={a2.clone().add(dir.clone().multiplyScalar(arrowLen / 2))} quaternion={q(dir.clone().negate())} renderOrder={11}>
        <coneGeometry args={[arrowR, arrowLen, 12]} />
        <meshBasicMaterial color={INK} depthTest={false} transparent />
      </mesh>
      <mesh position={b2.clone().sub(dir.clone().multiplyScalar(arrowLen / 2))} quaternion={q(dir)} renderOrder={11}>
        <coneGeometry args={[arrowR, arrowLen, 12]} />
        <meshBasicMaterial color={INK} depthTest={false} transparent />
      </mesh>
      <Html position={mid} center zIndexRange={[20, 0]} style={{ pointerEvents: 'none' }}>
        <div style={{
          background: '#fff', border: `1.5px solid ${INK}`, color: INK, font: '600 12px ui-monospace, SFMono-Regular, Menlo, monospace',
          padding: '1px 6px', borderRadius: 3, whiteSpace: 'nowrap', boxShadow: '0 1px 2px rgba(0,0,0,.15)',
        }}>{label}</div>
      </Html>
    </group>
  )
}

function DimensionLines({ box, unit, calibrated, values }: {
  box: THREE.Box3; unit: DimUnit; calibrated: boolean; values?: { width: number; height: number; depth: number }
}) {
  const size = box.getSize(new THREE.Vector3())
  const s = Math.max(size.x, size.y, size.z)
  const k = s * 0.14
  const { min, max } = box
  const v = values ?? { width: size.x / UNIT_M[unit], height: size.y / UNIT_M[unit], depth: size.z / UNIT_M[unit] }
  const dec = unit === 'm' ? 3 : unit === 'cm' ? 1 : 0
  const fmt = (x: number) => `${calibrated ? '' : '≈'}${x.toFixed(dec)} ${unit}`
  const y0 = min.y + s * 0.002
  // put every dimension on the side of the item facing the camera (like a drawing of the visible faces)
  const [side, setSide] = useState<[number, number]>([1, 1])
  const c = box.getCenter(new THREE.Vector3())
  useFrame(({ camera }) => {
    const sx = camera.position.x >= c.x ? 1 : -1
    const sz = camera.position.z >= c.z ? 1 : -1
    if (sx !== side[0] || sz !== side[1]) setSide([sx, sz])
  })
  const [sx, sz] = side
  const X = sx > 0 ? max.x : min.x      // x of the visible side face
  const Z = sz > 0 ? max.z : min.z      // z of the visible front/back face
  const Zfar = sz > 0 ? min.z : max.z
  return (
    <group>
      {/* width (X): on the floor along the visible front/back face */}
      <DimLine a={new THREE.Vector3(min.x, y0, Z)} b={new THREE.Vector3(max.x, y0, Z)}
        offset={new THREE.Vector3(0, 0, sz * k)} label={`W ${fmt(v.width)}`} size={s} />
      {/* depth (Z): on the floor along the visible side */}
      <DimLine a={new THREE.Vector3(X, y0, Z)} b={new THREE.Vector3(X, y0, Zfar)}
        offset={new THREE.Vector3(sx * k, 0, 0)} label={`D ${fmt(v.depth)}`} size={s} />
      {/* height (Y): vertical at the far corner of the visible side */}
      <DimLine a={new THREE.Vector3(X, min.y, Zfar)} b={new THREE.Vector3(X, max.y, Zfar)}
        offset={new THREE.Vector3(sx * k, 0, -sz * k * 0.35)} label={`H ${fmt(v.height)}`} size={s} />
    </group>
  )
}

function Exposure({ value }: { value: number }) {
  const { gl } = useThree()
  useEffect(() => { gl.toneMappingExposure = value }, [value])
  return null
}

function CameraRig({ box, preset, presetNonce, controls }: { box: THREE.Box3 | null; preset: ViewPreset; presetNonce: number; controls: React.RefObject<OrbitControlsImpl> }) {
  const { camera, size } = useThree()
  useEffect(() => {
    if (!box || !controls.current) return
    const center = box.getCenter(new THREE.Vector3())
    const sphere = box.getBoundingSphere(new THREE.Sphere())
    const cam = camera as THREE.PerspectiveCamera
    const fov = (cam.fov * Math.PI) / 180
    const aspect = size.width / Math.max(1, size.height)
    const fit = sphere.radius / Math.sin(Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * aspect)) / 2)
    const d = fit * 1.05
    const dirs: Record<ViewPreset, THREE.Vector3> = {
      front: new THREE.Vector3(0, 0.08, 1), back: new THREE.Vector3(0, 0.08, -1),
      left: new THREE.Vector3(-1, 0.08, 0), right: new THREE.Vector3(1, 0.08, 0),
      top: new THREE.Vector3(0, 1, 0.0001), iso: new THREE.Vector3(0.75, 0.45, 1),
    }
    const dir = dirs[preset].clone().normalize()
    const from = cam.position.clone()
    const to = center.clone().add(dir.multiplyScalar(d))
    const tFrom = controls.current.target.clone()
    cam.near = d / 100
    cam.far = d * 100
    cam.updateProjectionMatrix()
    let t = 0
    let raf = 0
    const step = () => {
      t = Math.min(1, t + 0.06)
      const e = 1 - Math.pow(1 - t, 3)
      cam.position.lerpVectors(from, to, e)
      controls.current!.target.lerpVectors(tFrom, center, e)
      controls.current!.update()
      if (t < 1) raf = requestAnimationFrame(step)
    }
    step()
    return () => cancelAnimationFrame(raf)
  }, [box, presetNonce])
  return null
}

export default function Viewer3D({ url, className = '', dims = null, initialMode = 'pbr', compact = false, background = '#ffffff' }: Props) {
  const [showDims, setShowDims] = useState(!!dims?.defaultOn)
  const [unit, setUnit] = useState<DimUnit>(dims?.unit ?? 'cm')
  useEffect(() => { if (dims?.unit) setUnit(dims.unit) }, [dims?.unit])
  const wrap = useRef<HTMLDivElement>(null)
  const controls = useRef<OrbitControlsImpl>(null)
  const [mode, setMode] = useState<RenderMode>(initialMode)
  const [wire, setWire] = useState(false)
  const [auto, setAuto] = useState(false)
  const [box, setBox] = useState<THREE.Box3 | null>(null)
  const [preset, setPreset] = useState<ViewPreset>('iso')
  const [nonce, setNonce] = useState(0)
  const [exposure, setExposure] = useState(1)
  const go = (p: ViewPreset) => { setPreset(p); setNonce(n => n + 1) }
  // when dimensions are shown, frame the camera on the model plus its dimension lines
  const fitBox = useMemo(() => {
    if (!box || !(dims && showDims)) return box
    const sz = box.getSize(new THREE.Vector3())
    const k = Math.max(sz.x, sz.y, sz.z) * 0.14
    return box.clone().expandByVector(new THREE.Vector3(k * 1.25, 0, k * 1.25))
  }, [box, dims, showDims])
  useEffect(() => { if (box) setNonce(n => n + 1) }, [fitBox])

  useEffect(() => { setBox(null) }, [url])

  const fullscreen = () => {
    const el = wrap.current
    if (!el) return
    if (document.fullscreenElement) document.exitFullscreen()
    else el.requestFullscreen?.()
  }
  const screenshot = () => {
    const c = wrap.current?.querySelector('canvas')
    if (!c) return
    const a = document.createElement('a')
    a.href = c.toDataURL('image/png')
    a.download = 'furniture.png'
    a.click()
  }

  const btn = 'h-8 px-2.5 rounded-md text-xs font-medium flex items-center gap-1.5 transition-colors'
  const on = 'bg-neutral-900 text-white'
  const off = 'bg-white/90 text-neutral-700 hover:bg-white shadow-sm border border-neutral-200'

  return (
    <div ref={wrap} className={`relative overflow-hidden rounded-xl ${className}`} style={{ background }}>
      <Canvas shadows dpr={[1, 2]} camera={{ position: [2, 1.5, 3], fov: 35 }}
        gl={{ preserveDrawingBuffer: true, antialias: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: exposure }}
        onCreated={({ gl }) => { gl.outputColorSpace = THREE.SRGBColorSpace }}>
        <color attach="background" args={[background]} />
        <Exposure value={exposure} />
        <ambientLight intensity={0.25} />
        <directionalLight position={[3, 6, 4]} intensity={1.6} castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004}>
          <orthographicCamera attach="shadow-camera" args={[-3, 3, 3, -3, 0.1, 20]} />
        </directionalLight>
        <directionalLight position={[-4, 3, -2]} intensity={0.5} />
        {/* procedural studio environment: soft boxes -> reflections without any HDR download */}
        <Environment resolution={256} frames={1}>
          <Lightformer form="rect" intensity={2.2} position={[0, 4, 2]} scale={[6, 3, 1]} rotation-x={Math.PI / 2.5} />
          <Lightformer form="rect" intensity={1.2} position={[-4, 1.5, 1]} scale={[3, 4, 1]} rotation-y={Math.PI / 2} />
          <Lightformer form="rect" intensity={1.2} position={[4, 1.5, -1]} scale={[3, 4, 1]} rotation-y={-Math.PI / 2} />
          <Lightformer form="ring" intensity={0.8} position={[0, 2, -5]} scale={3} />
          <Lightformer form="rect" intensity={0.4} position={[0, -2, 0]} scale={[10, 10, 1]} rotation-x={-Math.PI / 2} color="#f2efe9" />
        </Environment>
        <Suspense fallback={<Loader />}>
          <Model url={url} mode={mode} wireframe={wire} onBounds={b => setBox(b)} />
          {dims && showDims && box && <DimensionLines box={box} unit={unit} calibrated={dims.calibrated} values={dims.values} />}
        </Suspense>
        {box && (
          <ContactShadows position={[0, box.min.y + 0.0005, 0]} scale={Math.max(box.getSize(new THREE.Vector3()).length() * 2.2, 1)}
            far={Math.max(box.getSize(new THREE.Vector3()).y * 1.2, 0.5)} blur={2.4} opacity={0.55} resolution={1024} />
        )}
        <OrbitControls ref={controls} makeDefault enableDamping dampingFactor={0.08} autoRotate={auto} autoRotateSpeed={1.2}
          enablePan screenSpacePanning minDistance={0.05} maxDistance={100} />
        <CameraRig box={fitBox} preset={preset} presetNonce={nonce} controls={controls} />
      </Canvas>

      {/* toolbar */}
      <div className="absolute top-3 left-3 right-3 flex flex-wrap gap-1.5 pointer-events-none">
        <div className="flex flex-wrap gap-1.5 pointer-events-auto">
          {(['front', 'left', 'back', 'right', 'top', 'iso'] as ViewPreset[]).map(p => (
            <button key={p} className={`${btn} ${preset === p ? on : off}`} onClick={() => go(p)}>{p === 'iso' ? '3/4' : p[0].toUpperCase() + p.slice(1)}</button>
          ))}
        </div>
        <div className="flex-1" />
        {!compact && (
          <div className="flex flex-wrap gap-1.5 pointer-events-auto">
            {(['pbr', 'albedo', 'clay', 'normals'] as RenderMode[]).map(m => (
              <button key={m} className={`${btn} ${mode === m ? on : off}`} onClick={() => setMode(m)}>
                {{ pbr: 'Textured', albedo: 'Base color', clay: 'Clay', normals: 'Normals' }[m]}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="absolute bottom-3 left-3 flex flex-wrap gap-1.5">
        <button className={`${btn} ${auto ? on : off}`} onClick={() => setAuto(a => !a)} title="Auto-rotate 360°">
          {auto ? <Pause size={14} /> : <Play size={14} />} 360°
        </button>
        <button className={`${btn} ${wire ? on : off}`} onClick={() => setWire(w => !w)} title="Wireframe"><Grid3x3 size={14} /> Wire</button>
        {dims && <button className={`${btn} ${showDims ? on : off}`} onClick={() => setShowDims(d => !d)} title="Dimensions (technical drawing)"><Ruler size={14} /> Size</button>}
        {dims && showDims && !dims.values && (
          <button className={`${btn} ${off}`} title="Units" onClick={() => setUnit(u => (u === 'cm' ? 'mm' : u === 'mm' ? 'm' : 'cm'))}>{unit}</button>
        )}
        <button className={`${btn} ${off}`} onClick={() => go('iso')} title="Reset camera"><RotateCcw size={14} /> Reset</button>
        {!compact && <button className={`${btn} ${off}`} onClick={() => setExposure(e => (e >= 1.4 ? 0.7 : +(e + 0.15).toFixed(2)))} title="Exposure"><Sun size={14} /> {exposure.toFixed(2)}</button>}
        {!compact && <button className={`${btn} ${off}`} onClick={screenshot} title="Save PNG"><Camera size={14} /></button>}
        <button className={`${btn} ${off}`} onClick={fullscreen} title="Fullscreen"><Expand size={14} /></button>
      </div>
      {dims && showDims && !dims.calibrated && (
        <div className="absolute bottom-14 right-3 text-[11px] bg-amber-100 text-amber-900 border border-amber-300 rounded-md px-2 py-1 max-w-[280px]">
          ≈ Estimated size (not measured). Calibrate one real measurement on the Dimensions page for true values.
        </div>
      )}
      <div className="absolute top-12 right-3 text-[10px] text-neutral-500 hidden sm:block select-none">
        <Box size={10} className="inline mr-1" />drag: rotate · right-drag / two fingers: pan · wheel / pinch: zoom
      </div>
    </div>
  )
}
