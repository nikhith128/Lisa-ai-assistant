import { useEffect, useMemo, useRef } from 'react'
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm'
import type { VRM } from '@pixiv/three-vrm'
import { useFrame, useLoader } from '@react-three/fiber'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import {
  LISA_EXPRESSIONS,
  LISA_VISEMES,
  VRM_BLINK_ALIASES,
  resolveVrmExpressionName,
  resolveVrmVisemeName,
  type LisaExpression,
  type LisaViseme,
} from './expressionMap'

export const VRM_URL = '/avatar/lisa_halfbody.vrm'

export type AvatarGesture = { kind: 'nod' | 'shake'; id: number } | null

export type AvatarMotion = {
  expression: LisaExpression
  speaking: boolean
  /** 0..1, drives viseme mouth opening */
  speechEnergy: number
  listening?: boolean
  gesture?: AvatarGesture
}

export type AvatarGaze = { x: number; y: number } | null

const VISEME_CYCLE: LisaViseme[] = ['aa', 'ih', 'ou', 'ee', 'oh']

const EXPRESSION_INTENSITY: Record<LisaExpression, number> = {
  neutral: 0.35,
  happy: 0.85,
  sad: 0.8,
  relaxed: 0.5,
  surprised: 0.9,
  thinking: 0.7,
  speaking: 0.6,
}

function damp(current: number, target: number, lambda: number, dt: number) {
  return current + (target - current) * (1 - Math.exp(-lambda * dt))
}

export function VrmModel({
  motion,
  reducedMotion = false,
  gaze,
}: {
  motion: AvatarMotion
  reducedMotion?: boolean
  gaze?: AvatarGaze
}) {
  const gltf = useLoader(GLTFLoader, VRM_URL, (loader) => {
    loader.register((parser) => new VRMLoaderPlugin(parser))
  })

  const vrm = gltf.userData.vrm as VRM | undefined
  const expressionWeights = useRef<Record<string, number>>({})
  const visemeWeights = useRef<Record<string, number>>({})
  const blink = useRef({ value: 0, timer: 0, next: 1.8, closing: false })
  const look = useRef({ x: 0, y: 0, tx: 0, ty: 0, timer: 0 })
  const head = useRef({ yaw: 0, pitch: 0, roll: 0 })
  const visemePhase = useRef(0)
  const nod = useRef({ timer: 0, next: 3.5, value: 0, active: false })
  const gesture = useRef({ kind: null as 'nod' | 'shake' | null, t: 0, id: -1 })
  const lastMotion = useRef<AvatarMotion>(motion)
  const reduceRef = useRef(reducedMotion)

  useEffect(() => {
    lastMotion.current = motion
  }, [motion])

  useEffect(() => {
    reduceRef.current = reducedMotion
  }, [reducedMotion])

  const resolved = useMemo(() => {
    const available = vrm?.expressionManager?.expressions.map((e) => e.expressionName) ?? []
    const expressions = Object.fromEntries(
      LISA_EXPRESSIONS.map((name) => [name, resolveVrmExpressionName(name, available)]),
    ) as Record<LisaExpression, string | null>
    const visemes = Object.fromEntries(
      LISA_VISEMES.map((name) => [name, resolveVrmVisemeName(name, available)]),
    ) as Record<LisaViseme, string>
    return { available, expressions, visemes }
  }, [vrm])

  const blinkKeys = useMemo(() => {
    const normalized = new Map(
      resolved.available.map((name) => [name.toLowerCase(), name] as const),
    )
    const find = (aliases: readonly string[]) => {
      for (const alias of aliases) {
        const match = normalized.get(alias.toLowerCase())
        if (match) return match
      }
      return null
    }
    const primary = find(VRM_BLINK_ALIASES.blink)
    if (primary) return [primary]
    return [
      find(VRM_BLINK_ALIASES.blinkLeft),
      find(VRM_BLINK_ALIASES.blinkRight),
    ].filter((key): key is string => Boolean(key))
  }, [resolved.available])

  useEffect(() => {
    if (!vrm) return

    VRMUtils.removeUnnecessaryVertices(gltf.scene)
    VRMUtils.combineSkeletons(gltf.scene)
    VRMUtils.rotateVRM0(vrm)

    gltf.scene.traverse((object) => {
      object.frustumCulled = false
    })

    // reset known weights to avoid stale state on remount
    for (const name of LISA_EXPRESSIONS) {
      const key = resolved.expressions[name]
      if (key) vrm.expressionManager?.setValue(key, 0)
    }
    for (const name of LISA_VISEMES) {
      vrm.expressionManager?.setValue(resolved.visemes[name], 0)
    }
    const neutral = resolved.expressions.neutral
    if (neutral) vrm.expressionManager?.setValue(neutral, 1)

  }, [gltf.scene, resolved, vrm])

  useFrame((state, delta) => {
    if (!vrm) return
    const dt = Math.min(delta, 0.05)
    const m = lastMotion.current
    const em = vrm.expressionManager

    const reduce = reduceRef.current

    // ---- blink scheduler ----
    const b = blink.current
    b.timer += dt
    const blinkInterval = reduce ? 4.5 : 1.6 + Math.random() * 0.2
    if (!b.closing && b.timer >= b.next) {
      b.closing = true
      b.timer = 0
    }
    if (b.closing) {
      // quick close/open
      const t = b.timer
      const closeT = reduce ? 0.09 : 0.07
      const openT = reduce ? 0.18 : 0.14
      const endT = reduce ? 0.2 : 0.16
      const blinkShape = t < closeT ? t / closeT : t < openT ? 1 - (t - closeT) / (openT - closeT) : 0
      b.value = blinkShape
      if (t >= endT) {
        b.closing = false
        b.timer = 0
        b.next = reduce ? 3.5 + Math.random() * 3.5 : 1.8 + Math.random() * 2.8
        b.value = 0
      }
    } else {
      b.value = damp(b.value, 0, 18, dt)
      if (b.next < 1) b.next = blinkInterval
    }
    for (const key of blinkKeys) {
      em?.setValue(key, b.value)
    }

    // ---- expression targets ----
    const targets: Partial<Record<LisaExpression, number>> = { neutral: 0.35 }
    const active = m.expression ?? 'neutral'
    const hasNativeActive = Boolean(resolved.expressions[active])

    if (active === 'thinking' && !hasNativeActive) {
      // Fallback: subtle relaxed + gaze drift + head motion (no VRM mutation).
      targets.relaxed = 0.28
      targets.neutral = 0.35
    } else if (active === 'speaking' && !hasNativeActive) {
      // Fallback: keep face calm; mouth is driven by visemes below.
      targets.neutral = 0.55
      targets.relaxed = 0.12
    } else {
      targets[active] = EXPRESSION_INTENSITY[active]
      if (active !== 'neutral') targets.neutral = 0.1
    }

    for (const name of LISA_EXPRESSIONS) {
      const key = resolved.expressions[name]
      if (!key) continue
      const target = targets[name] ?? 0
      const cur = expressionWeights.current[key] ?? 0
      // Ease in quickly, decay out gently so expressions do not snap off.
      const lambda = target > cur ? 9 : 3.6
      const next = damp(cur, target, lambda, dt)
      expressionWeights.current[key] = next
      em?.setValue(key, next)
    }

    // ---- speaking visemes (real-time lipsync fallback) ----
    const speakingActive = m.speaking || active === 'speaking'
    const energy = speakingActive ? Math.max(0, Math.min(1, m.speechEnergy)) : 0
    if (speakingActive) visemePhase.current += dt * (reduce ? 5 : 6 + energy * 10)
    const activeViseme = VISEME_CYCLE[Math.floor(visemePhase.current) % VISEME_CYCLE.length]

    for (const name of LISA_VISEMES) {
      const key = resolved.visemes[name]
      const target = speakingActive && name === activeViseme ? 0.15 + energy * 0.85 : 0
      const cur = visemeWeights.current[key] ?? 0
      const next = damp(cur, target, speakingActive ? 18 : 14, dt)
      visemeWeights.current[key] = next
      em?.setValue(key, next)
    }

    // ---- gaze / head fallback for thinking ----
    const l = look.current
    l.timer += dt
    const gazeTarget = gaze
    if (gazeTarget) {
      // Pointer/touch gaze from UI (normalized -1..1).
      l.tx = Math.max(-0.6, Math.min(0.6, gazeTarget.x * 0.45))
      l.ty = Math.max(-0.35, Math.min(0.35, -gazeTarget.y * 0.25))
    } else {
      const lookInterval = reduce ? 2.8 : active === 'thinking' ? 0.7 : 1.4
      if (l.timer > lookInterval) {
        l.timer = 0
        const thinking = active === 'thinking' && !hasNativeActive
        const amp = reduce ? 0.08 : 1
        l.tx = (Math.random() - 0.5) * (thinking ? 0.45 : 0.18) * amp
        l.ty =
          ((Math.random() - 0.5) * (thinking ? 0.22 : 0.1) + (thinking ? 0.08 : 0)) * amp
      }
    }
    l.x = damp(l.x, l.tx, reduce ? 1.8 : 2.5, dt)
    l.y = damp(l.y, l.ty, reduce ? 1.8 : 2.5, dt)

    // Apply lookAt if available.
    const lookAt = vrm.lookAt as unknown as {
      target?: { position: { set: (x: number, y: number, z: number) => void } }
    } | null
    if (lookAt?.target) {
      lookAt.target.position.set(l.x, 1.35 + l.y, 1.2)
      // vrm.update(dt) will apply lookAt when autoUpdate is enabled.
    }

    // ---- explicit gesture / idle nod ----
    const g = gesture.current
    const reqGesture = m.gesture ?? null
    if (reqGesture && reqGesture.id !== g.id) {
      g.kind = reqGesture.kind
      g.t = 0
      g.id = reqGesture.id
    }
    let gesturePitch = 0
    let gestureYaw = 0
    if (g.kind && !reduce) {
      g.t += dt
      if (g.kind === 'nod') {
        const p = Math.min(g.t / 0.9, 1)
        gesturePitch = Math.sin(p * Math.PI * 2) * 0.11
        if (g.t > 0.9) g.kind = null
      } else if (g.kind === 'shake') {
        const p = Math.min(g.t / 0.9, 1)
        gestureYaw = Math.sin(p * Math.PI * 3) * 0.12
        if (g.t > 0.9) g.kind = null
      }
    } else if (g.kind && reduce) {
      g.kind = null
    }

    const n = nod.current
    n.timer += dt
    if (!reduce && !speakingActive && active !== 'thinking' && !g.kind) {
      if (!n.active && n.timer >= n.next) {
        n.active = true
        n.timer = 0
      }
      if (n.active) {
        // one gentle nod
        const tN = n.timer
        const nodShape = Math.sin(Math.min(tN / 0.8, 1) * Math.PI)
        n.value = nodShape * 0.06
        if (tN > 0.8) {
          n.active = false
          n.timer = 0
          n.next = 3 + Math.random() * 4
          n.value = 0
        }
      }
    } else {
      n.active = false
      n.value = damp(n.value, 0, 8, dt)
    }

    // Subtle head motion (especially for thinking fallback / listening)
    const t = state.clock.elapsedTime
    const thinkingBoost = active === 'thinking' && !hasNativeActive ? 1 : 0
    const listening = Boolean(m.listening) && !speakingActive
    const sway = reduce ? 0.25 : 1
    const targetYaw =
      Math.sin(t * 0.45) * (0.03 + thinkingBoost * 0.04) * sway + l.x * 0.15 + gestureYaw
    const targetPitch =
      Math.sin(t * 0.32 + 0.4) * (0.012 + thinkingBoost * 0.025) * sway -
      l.y * 0.1 +
      n.value +
      gesturePitch +
      (listening ? 0.035 : 0)
    const targetRoll =
      Math.sin(t * 0.25) * (0.008 + thinkingBoost * 0.012) * sway + (listening ? -0.012 : 0)
    head.current.yaw = damp(head.current.yaw, targetYaw, reduce ? 2 : 3, dt)
    head.current.pitch = damp(head.current.pitch, targetPitch, reduce ? 2 : 3, dt)
    head.current.roll = damp(head.current.roll, targetRoll, reduce ? 2 : 3, dt)

    const headNode = vrm.humanoid?.getNormalizedBoneNode('head')
    if (headNode) {
      headNode.rotation.y = head.current.yaw
      headNode.rotation.x = head.current.pitch
      headNode.rotation.z = head.current.roll
    }

    vrm.update(dt)
  })

  if (!vrm) return null
  return <primitive object={vrm.scene} />
}
