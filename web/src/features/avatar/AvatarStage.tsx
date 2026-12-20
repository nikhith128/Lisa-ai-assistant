import { Suspense, useEffect, useRef, useState } from 'react'
import { OrbitControls, Preload } from '@react-three/drei'
import { Canvas, useFrame } from '@react-three/fiber'
import { VrmModel, VRM_URL, type AvatarGaze, type AvatarMotion } from './VrmModel'
import './avatar.css'

export type VrmStatus = 'checking' | 'available' | 'missing'

type AvatarStageProps = {
  onStatus?: (status: VrmStatus) => void
  motion: AvatarMotion
  reducedMotion?: boolean
  gaze?: AvatarGaze
}

function FpsProbe({ onFps }: { onFps: (fps: number) => void }) {
  const acc = useRef(0)
  const frames = useRef(0)
  useFrame((_, delta) => {
    acc.current += delta
    frames.current += 1
    if (acc.current >= 1) {
      onFps(Math.round(frames.current / acc.current))
      acc.current = 0
      frames.current = 0
    }
  })
  return null
}

function useVrmAvailability() {
  const [status, setStatus] = useState<VrmStatus>('checking')

  useEffect(() => {
    let active = true

    fetch(VRM_URL, { method: 'HEAD' })
      .then((response) => {
        const contentType = response.headers.get('content-type') ?? ''
        const isModel = response.ok && !contentType.includes('text/html')
        if (active) setStatus(isModel ? 'available' : 'missing')
      })
      .catch(() => {
        if (active) setStatus('missing')
      })

    return () => {
      active = false
    }
  }, [])

  return status
}

export function AvatarStage({
  onStatus,
  motion,
  reducedMotion = false,
  gaze = null,
}: AvatarStageProps) {
  const status = useVrmAvailability()
  const [fps, setFps] = useState<number | null>(null)

  useEffect(() => {
    onStatus?.(status)
  }, [onStatus, status])

  return (
    <>
      <div className="avatar-halo" aria-hidden="true" />

      <div className="avatar-canvas">
        {status === 'available' ? (
          <Canvas
            camera={{ position: [0, 1.32, 1.35], fov: 34, near: 0.01, far: 20 }}
            dpr={[1, 1.5]}
            gl={{ alpha: true, antialias: true, powerPreference: 'high-performance' }}
            onCreated={({ camera }) => camera.lookAt(0, 1.25, 0)}
          >
            <ambientLight intensity={0.85} />
            <directionalLight position={[2, 3, 2]} intensity={1.1} />
            <pointLight position={[-2, 1.4, 1.4]} intensity={0.5} color="#6fe6d8" />

            <Suspense fallback={null}>
              <VrmModel motion={motion} reducedMotion={reducedMotion} gaze={gaze} />
              <Preload all />
            </Suspense>
            <FpsProbe onFps={setFps} />

            <OrbitControls
              makeDefault
              target={[0, 1.25, 0]}
              enablePan={false}
              enableZoom={false}
              minPolarAngle={Math.PI / 2 - 0.35}
              maxPolarAngle={Math.PI / 2 + 0.25}
              minAzimuthAngle={-0.6}
              maxAzimuthAngle={0.6}
            />
          </Canvas>
        ) : (
          <div className="avatar-placeholder" role="img" aria-label="Lisa avatar placeholder">
            <span className="avatar-mark">LISA</span>
            <span className="avatar-note">
              {status === 'checking' ? 'Loading avatar…' : 'VRM not found'}
            </span>
          </div>
        )}
      </div>

      <div className="avatar-projection" aria-hidden="true" />
      {fps !== null && status === 'available' ? (
        <div className="avatar-fps" aria-label="Avatar frame rate">{fps} fps</div>
      ) : null}
    </>
  )
}
