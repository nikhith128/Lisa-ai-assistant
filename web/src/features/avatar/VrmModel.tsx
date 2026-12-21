import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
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

export type AvatarGestureKind = 'nod' | 'shake' | 'wave' | 'shrug'
export type AvatarGesture = { kind: AvatarGestureKind; id: number } | null

export type AvatarMotion = {
  expression: LisaExpression
  speaking: boolean
  /** 0..1, drives viseme mouth opening */
  speechEnergy: number
  listening?: boolean
  gesture?: AvatarGesture
}

export type AvatarGaze = { x: number; y: number } | null

export type AvatarDebugInfo = {
  expressionCount: number
  blinkKeys: string[]
  headFound: boolean
  lookAtFound: boolean
  viseme: string
  weights: Record<string, number>
}

const VISEME_CYCLE: LisaViseme[] = ['aa', 'ih', 'ou', 'ee', 'oh']

const EXPRESSION_INTENSITY: Record<LisaExpression, number> = {
  neutral: 0.15,
  happy: 0.95,
  sad: 0.85,
  angry: 0.8,
  relaxed: 0.65,
  surprised: 0.95,
  thinking: 0.7,
  speaking: 0.6,
}

/** Smooth bell curve (0 -> 1 -> 0) for human-like ease-in/out. */
function bell(x: number): number {
  const c = Math.max(0, Math.min(1, x))
  return Math.sin(c * Math.PI) ** 2
}

/** Natural double nod: dips forward/downward only, never snaps backward. */
function humanNodPitch(elapsed: number): number {
  // Primary nod (0.00s - 0.58s): confident downward dip
  const first = elapsed < 0.58 ? bell(elapsed / 0.58) * 0.22 : 0
  // Soft follow-up nod (0.48s - 1.08s): smaller, gentler dip
  const second = elapsed > 0.48 && elapsed < 1.08 ? bell((elapsed - 0.48) / 0.6) * 0.12 : 0
  return first + second
}

/** Natural head shake: smooth envelope around a gentle side-to-side turn. */
function humanShakeYaw(elapsed: number, duration: number): number {
  const p = Math.max(0, Math.min(1, elapsed / duration))
  const env = Math.sin(p * Math.PI)
  return env * Math.sin(p * Math.PI * 3.0) * 0.22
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
  const eyeWorldY = useRef(1.46)
  const lookTargetVec = useRef(new THREE.Vector3(0, 1.46, 1.4))
  const visemePhase = useRef(0)
  const nod = useRef({ timer: 0, next: 4.5, value: 0, active: false })
  const gesture = useRef({
    kind: null as AvatarGestureKind | null,
    t: 0,
    id: -1,
    blinked: false,
  })
  const armPose = useRef({
    luX: -0.06,
    luZ: -1.24,
    llY: -0.24,
    llZ: -0.06,
    lhX: 0,
    lhZ: 0,
    ruX: -0.06,
    ruZ: 1.24,
    rlY: 0.24,
    rlZ: 0.06,
    rhX: 0,
    rhZ: 0,
    shLift: 0,
  })
  const emotionPose = useRef({
    headPitch: 0,
    headRoll: 0,
    chestPitch: 0,
    shoulderLift: 0,
    armOut: 0,
  })
  const lastMotion = useRef<AvatarMotion>(motion)
  const reduceRef = useRef(reducedMotion)
  const gazeRef = useRef<AvatarGaze>(gaze ?? null)

  useEffect(() => {
    lastMotion.current = motion
  }, [motion])

  useEffect(() => {
    reduceRef.current = reducedMotion
  }, [reducedMotion])

  useEffect(() => {
    gazeRef.current = gaze ?? null
  }, [gaze])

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

    VRMUtils.rotateVRM0(vrm)

    gltf.scene.traverse((object) => {
      object.frustumCulled = false
    })

    // Measure actual eye height once so lookAt tracks relative to Lisa's face.
    vrm.scene.updateMatrixWorld(true)
    const eyeNode =
      vrm.humanoid?.getNormalizedBoneNode('leftEye') ??
      vrm.humanoid?.getNormalizedBoneNode('head')
    if (eyeNode) {
      const worldPos = new THREE.Vector3()
      eyeNode.getWorldPosition(worldPos)
      eyeWorldY.current = worldPos.y
      lookTargetVec.current.set(0, worldPos.y, 1.4)
    }

    // Apply natural relaxed standing pose immediately (prevents T-pose flash).
    const setBone = (
      name:
        | 'leftUpperArm'
        | 'rightUpperArm'
        | 'leftLowerArm'
        | 'rightLowerArm'
        | 'leftShoulder'
        | 'rightShoulder',
      x: number,
      y: number,
      z: number,
    ) => {
      const node = vrm.humanoid?.getNormalizedBoneNode(name)
      if (node) node.rotation.set(x, y, z)
    }
    setBone('leftUpperArm', -0.06, 0, -1.24)
    setBone('rightUpperArm', -0.06, 0, 1.24)
    setBone('leftLowerArm', 0, -0.24, -0.06)
    setBone('rightLowerArm', 0, 0.24, 0.06)
    setBone('leftShoulder', 0, 0, -0.06)
    setBone('rightShoulder', 0, 0, 0.06)

    // Relax finger bones so hands curl gently instead of staying flat.
    const fingerBones = [
      ['leftIndexProximal', -0.2],
      ['leftIndexIntermediate', -0.22],
      ['leftMiddleProximal', -0.24],
      ['leftMiddleIntermediate', -0.26],
      ['leftRingProximal', -0.28],
      ['leftRingIntermediate', -0.28],
      ['leftLittleProximal', -0.3],
      ['leftLittleIntermediate', -0.3],
      ['rightIndexProximal', 0.2],
      ['rightIndexIntermediate', 0.22],
      ['rightMiddleProximal', 0.24],
      ['rightMiddleIntermediate', 0.26],
      ['rightRingProximal', 0.28],
      ['rightRingIntermediate', 0.28],
      ['rightLittleProximal', 0.3],
      ['rightLittleIntermediate', 0.3],
    ] as const
    for (const [boneName, curlZ] of fingerBones) {
      const node = vrm.humanoid?.getNormalizedBoneNode(boneName)
      if (node) node.rotation.set(0, 0, curlZ)
    }

    // reset known weights to avoid stale state on remount
    for (const name of LISA_EXPRESSIONS) {
      const key = resolved.expressions[name]
      if (key && vrm.expressionManager?.getExpression(key)) {
        vrm.expressionManager.setValue(key, 0)
      }
    }
    for (const name of LISA_VISEMES) {
      const key = resolved.visemes[name]
      if (vrm.expressionManager?.getExpression(key)) {
        vrm.expressionManager.setValue(key, 0)
      }
    }
  }, [gltf.scene, resolved, vrm])

  useFrame((state, delta) => {
    if (!vrm) return
    const dt = Math.min(delta, 0.05)
    const m = lastMotion.current
    const em = vrm.expressionManager

    const reduce = reduceRef.current

    // ---- expression targets (determine early so blink/pose can respond) ----
    const active = m.expression ?? 'neutral'
    const hasNativeActive = Boolean(resolved.expressions[active])
    const speakingActive = m.speaking || active === 'speaking'
    const happyWeight = expressionWeights.current[resolved.expressions.happy ?? 'happy'] ?? 0

    // ---- blink scheduler (suppress auto-blink during big happy smiles or surprise) ----
    const b = blink.current
    const suppressBlink = happyWeight > 0.45 || active === 'surprised'
    b.timer += dt
    if (!b.closing && !suppressBlink && b.timer >= b.next) {
      b.closing = true
      b.timer = 0
    }
    if (b.closing) {
      // quick close, slightly softer open (feels more human than symmetric triangle)
      const t = b.timer
      const closeT = reduce ? 0.09 : 0.065
      const openT = reduce ? 0.2 : 0.18
      const endT = reduce ? 0.22 : 0.2
      const blinkShape =
        t < closeT ? t / closeT : t < openT ? 1 - (t - closeT) / (openT - closeT) : 0
      b.value = suppressBlink ? damp(b.value, 0, 20, dt) : blinkShape
      if (t >= endT) {
        b.closing = false
        b.timer = 0
        b.next = reduce ? 4.4 + Math.random() * 3.0 : 2.4 + Math.random() * 3.0
        b.value = 0
      }
    } else {
      b.value = damp(b.value, 0, 18, dt)
    }
    for (const key of blinkKeys) {
      if (em?.getExpression(key)) em.setValue(key, b.value)
    }

    // ---- expression weights ----
    const targets: Partial<Record<LisaExpression, number>> = { neutral: 0.15 }

    if (active === 'thinking' && !hasNativeActive) {
      targets.relaxed = 0.25
      targets.neutral = 0
    } else if (active === 'speaking' && !hasNativeActive) {
      targets.relaxed = 0.28
      targets.neutral = 0
    } else {
      // Keep happy smiles slightly open while speaking so lips visibly articulate.
      const base = EXPRESSION_INTENSITY[active]
      targets[active] = active === 'happy' && speakingActive ? 0.72 : base
      targets.neutral = active === 'neutral' ? EXPRESSION_INTENSITY.neutral : 0
    }

    for (const name of LISA_EXPRESSIONS) {
      const key = resolved.expressions[name]
      if (!key || !em?.getExpression(key)) continue
      const target = targets[name] ?? 0
      const cur = expressionWeights.current[key] ?? 0
      // Ease in briskly, fade out gently so emotions linger naturally.
      const lambda = target > cur ? 8.5 : 2.4
      const next = damp(cur, target, lambda, dt)
      expressionWeights.current[key] = next
      em.setValue(key, next)
    }

    // ---- speaking visemes (real-time lipsync) ----
    const energy = speakingActive ? Math.max(0.22, Math.min(1, m.speechEnergy)) : 0
    const elapsed = state.clock.elapsedTime
    if (speakingActive) {
      visemePhase.current += dt * (reduce ? 3.5 : 4.2 + energy * 4.5)
    }
    const activeViseme = VISEME_CYCLE[Math.floor(visemePhase.current) % VISEME_CYCLE.length]
    const syllable = speakingActive ? 0.55 + 0.45 * Math.abs(Math.sin(elapsed * 9.5)) : 0

    for (const name of LISA_VISEMES) {
      const key = resolved.visemes[name]
      if (!em?.getExpression(key)) continue
      const target =
        speakingActive && name === activeViseme ? (0.3 + energy * 0.7) * syllable : 0
      const cur = visemeWeights.current[key] ?? 0
      const next = damp(cur, target, speakingActive ? 16 : 14, dt)
      visemeWeights.current[key] = next
      em.setValue(key, next)
    }

    // ---- gaze / head fallback for thinking ----
    const l = look.current
    l.timer += dt
    const gazeTarget = gazeRef.current
    if (gazeTarget) {
      l.tx = Math.max(-0.8, Math.min(0.8, gazeTarget.x * 0.75))
      l.ty = Math.max(-0.45, Math.min(0.45, -gazeTarget.y * 0.4))
    } else {
      const lookInterval = reduce ? 3.2 : active === 'thinking' ? 1.1 : 2.2
      if (l.timer > lookInterval) {
        l.timer = 0
        const thinking = active === 'thinking' && !hasNativeActive
        const sad = active === 'sad'
        const amp = reduce ? 0.12 : 1
        l.tx = (Math.random() - 0.5) * (thinking ? 0.55 : 0.25) * amp
        l.ty =
          ((Math.random() - 0.5) * (thinking ? 0.22 : 0.14) +
            (thinking ? 0.14 : sad ? -0.14 : 0)) *
          amp
      }
    }
    l.x = damp(l.x, l.tx, reduce ? 2 : 3.5, dt)
    l.y = damp(l.y, l.ty, reduce ? 2 : 3.5, dt)

    if (vrm.lookAt) {
      lookTargetVec.current.set(l.x, eyeWorldY.current + l.y, 1.4)
      vrm.lookAt.lookAt(lookTargetVec.current)
    }

    // ---- human-like explicit gesture / gentle idle nod ----
    const g = gesture.current
    const reqGesture = m.gesture ?? null
    if (reqGesture && reqGesture.id !== g.id) {
      g.kind = reqGesture.kind
      g.t = 0
      g.id = reqGesture.id
      g.blinked = false
    }
    let gesturePitch = 0
    let gestureYaw = 0
    let gestureRoll = 0
    let gestureChestPitch = 0
    let waveAmount = 0
    let waveOsc = 0
    let shrugAmount = 0
    if (g.kind && !reduce) {
      g.t += dt
      if (g.kind === 'nod') {
        const nodDuration = 1.18
        gesturePitch = humanNodPitch(g.t)
        gestureRoll = bell(g.t / nodDuration) * 0.03
        gestureChestPitch = gesturePitch * 0.14
        // Trigger a subtle natural blink near the first dip if eyes are open.
        if (!g.blinked && !suppressBlink && g.t > 0.14) {
          g.blinked = true
          if (!b.closing) {
            b.closing = true
            b.timer = 0
          }
        }
        if (g.t >= nodDuration) g.kind = null
      } else if (g.kind === 'shake') {
        const shakeDuration = 1.25
        gestureYaw = humanShakeYaw(g.t, shakeDuration)
        gesturePitch = bell(g.t / shakeDuration) * 0.035
        gestureRoll = -gestureYaw * 0.08
        if (g.t >= shakeDuration) g.kind = null
      } else if (g.kind === 'wave') {
        const waveDuration = 2.4
        // Smooth ramp up (0..0.4s), hold (0.4..1.95s), ramp down (1.95..2.4s)
        waveAmount =
          g.t < 0.4
            ? bell((g.t / 0.4) * 0.5)
            : g.t < 1.95
              ? 1
              : bell(0.5 + ((g.t - 1.95) / 0.45) * 0.5)
        waveOsc = Math.sin(g.t * 9.5) * waveAmount
        gestureRoll = waveAmount * -0.06
        if (g.t >= waveDuration) g.kind = null
      } else if (g.kind === 'shrug') {
        const shrugDuration = 1.5
        shrugAmount = bell(g.t / shrugDuration)
        gestureRoll = shrugAmount * 0.055
        gesturePitch = shrugAmount * -0.03
        if (g.t >= shrugDuration) g.kind = null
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
        const nodShape = bell(n.timer / 0.9)
        n.value = nodShape * 0.065
        if (n.timer > 0.9) {
          n.active = false
          n.timer = 0
          n.next = 4.5 + Math.random() * 4.5
          n.value = 0
        }
      }
    } else {
      n.active = false
      n.value = damp(n.value, 0, 8, dt)
    }

    // ---- emotion-driven body posture targets ----
    const ep = emotionPose.current
    let tHeadPitch = 0
    let tHeadRoll = 0
    let tChestPitch = 0
    let tShoulderLift = 0
    let tArmOut = 0
    if (active === 'happy') {
      tHeadPitch = -0.035
      tHeadRoll = 0.045
      tChestPitch = -0.025
      tShoulderLift = -0.025
      tArmOut = 0.06
    } else if (active === 'sad') {
      tHeadPitch = 0.1
      tHeadRoll = -0.03
      tChestPitch = 0.055
      tShoulderLift = 0.04
      tArmOut = -0.03
    } else if (active === 'surprised') {
      tHeadPitch = -0.075
      tHeadRoll = 0.01
      tChestPitch = -0.05
      tShoulderLift = -0.045
      tArmOut = 0.09
    } else if (active === 'angry') {
      tHeadPitch = 0.05
      tHeadRoll = 0
      tChestPitch = 0.04
      tShoulderLift = -0.02
      tArmOut = 0.04
    } else if (active === 'thinking') {
      tHeadPitch = -0.045
      tHeadRoll = 0.075
      tChestPitch = 0
      tShoulderLift = 0
      tArmOut = 0.02
    } else if (active === 'relaxed') {
      tHeadPitch = -0.015
      tHeadRoll = 0.02
      tChestPitch = -0.01
      tShoulderLift = 0.01
      tArmOut = 0.02
    }
    const pLambda = reduce ? 2.5 : 4.2
    ep.headPitch = damp(ep.headPitch, tHeadPitch, pLambda, dt)
    ep.headRoll = damp(ep.headRoll, tHeadRoll, pLambda, dt)
    ep.chestPitch = damp(ep.chestPitch, tChestPitch, pLambda, dt)
    ep.shoulderLift = damp(ep.shoulderLift, tShoulderLift, pLambda, dt)
    ep.armOut = damp(ep.armOut, tArmOut, pLambda, dt)

    // ---- idle breathing + relaxed expressive body pose ----
    const t = elapsed
    const motionScale = reduce ? 0.2 : 1
    const breathSpeed = active === 'happy' ? 1.85 : active === 'sad' ? 1.05 : 1.4
    const breath = Math.sin(t * breathSpeed) * motionScale
    const bodySway = Math.sin(t * 0.55) * motionScale
    const happyBounce =
      active === 'happy' && !reduce ? Math.sin(t * 3.6) * 0.012 : 0
    const speakBob = speakingActive
      ? Math.sin(t * 5.8) * 0.022 * (0.45 + energy * 0.55) * motionScale
      : 0

    const spineNode = vrm.humanoid?.getNormalizedBoneNode('spine')
    if (spineNode) {
      spineNode.rotation.x = breath * 0.014 + ep.chestPitch * 0.4 + gestureChestPitch * 0.4
      spineNode.rotation.z = bodySway * 0.012
    }
    const chestNode = vrm.humanoid?.getNormalizedBoneNode('chest')
    if (chestNode) {
      chestNode.rotation.x = breath * 0.022 + ep.chestPitch * 0.6 + gestureChestPitch * 0.6 - happyBounce
      chestNode.rotation.y = Math.sin(t * 0.4) * 0.02 * motionScale
    }
    const upperChestNode = vrm.humanoid?.getNormalizedBoneNode('upperChest')
    if (upperChestNode) {
      upperChestNode.rotation.x = breath * 0.012 + gestureChestPitch * 0.3
    }

    // ---- expressive arms, elbows & hands (smoothly damped) ----
    const ap = armPose.current
    const armBreath = breath * 0.024
    const talkAmp = speakingActive && !reduce ? 0.5 + energy * 0.5 : 0
    const talkL = talkAmp * (0.5 + 0.5 * Math.sin(t * 2.4))
    const talkR = talkAmp * (0.5 + 0.5 * Math.sin(t * 2.4 + Math.PI * 0.85))
    const idleFloatL = Math.sin(t * 0.9) * 0.025 * motionScale
    const idleFloatR = Math.sin(t * 0.9 + 1.2) * 0.025 * motionScale

    // Base relaxed pose
    let tLuX = -0.06 - talkL * 0.22 - idleFloatL
    let tLuZ = -1.24 - armBreath + ep.armOut + talkL * 0.08
    let tLlY = -0.24 - talkL * 0.62 - idleFloatL * 1.6
    let tLlZ = -0.06
    let tLhX = talkL * 0.18 + Math.sin(t * 1.8) * 0.04 * motionScale
    let tLhZ = talkL * 0.08

    let tRuX = -0.06 - talkR * 0.24 - idleFloatR
    let tRuZ = 1.24 + armBreath - ep.armOut - talkR * 0.08
    let tRlY = 0.24 + talkR * 0.66 + idleFloatR * 1.6
    let tRlZ = 0.06
    let tRhX = -talkR * 0.18 - Math.sin(t * 1.8 + 0.8) * 0.04 * motionScale
    let tRhZ = -talkR * 0.08

    // Emotion-driven hand/arm variations
    if (active === 'thinking' && waveAmount < 0.05) {
      // Right hand thoughtfully raised near chest/chin
      tRuX = -0.45
      tRuZ = 0.92
      tRlY = 1.25
      tRlZ = -0.42
      tRhX = -0.25
      tRhZ = 0.12
    } else if (active === 'surprised' && waveAmount < 0.05) {
      tLuX = -0.32
      tLlY = -0.78
      tRuX = -0.32
      tRlY = 0.78
      tLhX = 0.2
      tRhX = -0.2
    } else if (active === 'happy' && !speakingActive && waveAmount < 0.05) {
      const cheer = Math.sin(t * 3.1) * 0.05 * motionScale
      tLuX = -0.14 - cheer
      tLlY = -0.46 - cheer * 1.5
      tRuX = -0.14 + cheer
      tRlY = 0.46 + cheer * 1.5
    } else if (active === 'sad' && waveAmount < 0.05) {
      tLuX = 0.02
      tLlY = -0.14
      tRuX = 0.02
      tRlY = 0.14
    }

    // Explicit wave gesture (right hand raised high, waving side to side)
    if (waveAmount > 0.001) {
      tRuX = tRuX * (1 - waveAmount) + -0.12 * waveAmount
      tRuZ = tRuZ * (1 - waveAmount) + -0.52 * waveAmount
      tRlY = tRlY * (1 - waveAmount) + 0.18 * waveAmount
      tRlZ = tRlZ * (1 - waveAmount) + (-1.1 + waveOsc * 0.28) * waveAmount
      tRhX = tRhX * (1 - waveAmount) + -0.1 * waveAmount
      tRhZ = tRhZ * (1 - waveAmount) + waveOsc * 0.22
    }

    // Explicit shrug gesture (shoulders up, forearms wide, palms slightly up)
    let tShLift = ep.shoulderLift
    if (shrugAmount > 0.001) {
      tShLift -= shrugAmount * 0.14
      tLuZ += shrugAmount * 0.18
      tRuZ -= shrugAmount * 0.18
      tLlY -= shrugAmount * 0.52
      tRlY += shrugAmount * 0.52
      tLhX += shrugAmount * 0.35
      tRhX -= shrugAmount * 0.35
    }

    const aLambda = waveAmount > 0.05 || shrugAmount > 0.05 ? 10 : reduce ? 2.8 : 5.5
    ap.luX = damp(ap.luX, tLuX, aLambda, dt)
    ap.luZ = damp(ap.luZ, tLuZ, aLambda, dt)
    ap.llY = damp(ap.llY, tLlY, aLambda, dt)
    ap.llZ = damp(ap.llZ, tLlZ, aLambda, dt)
    ap.lhX = damp(ap.lhX, tLhX, aLambda, dt)
    ap.lhZ = damp(ap.lhZ, tLhZ, aLambda, dt)

    ap.ruX = damp(ap.ruX, tRuX, aLambda, dt)
    ap.ruZ = damp(ap.ruZ, tRuZ, aLambda, dt)
    ap.rlY = damp(ap.rlY, tRlY, aLambda, dt)
    ap.rlZ = damp(ap.rlZ, tRlZ, aLambda, dt)
    ap.rhX = damp(ap.rhX, tRhX, aLambda, dt)
    ap.rhZ = damp(ap.rhZ, tRhZ, aLambda, dt)
    ap.shLift = damp(ap.shLift, tShLift, aLambda, dt)

    const leftShoulder = vrm.humanoid?.getNormalizedBoneNode('leftShoulder')
    const rightShoulder = vrm.humanoid?.getNormalizedBoneNode('rightShoulder')
    if (leftShoulder) leftShoulder.rotation.z = -0.06 - breath * 0.015 + ap.shLift
    if (rightShoulder) rightShoulder.rotation.z = 0.06 + breath * 0.015 - ap.shLift

    const leftUpperArm = vrm.humanoid?.getNormalizedBoneNode('leftUpperArm')
    const rightUpperArm = vrm.humanoid?.getNormalizedBoneNode('rightUpperArm')
    if (leftUpperArm) leftUpperArm.rotation.set(ap.luX, 0, ap.luZ)
    if (rightUpperArm) rightUpperArm.rotation.set(ap.ruX, 0, ap.ruZ)

    const leftLowerArm = vrm.humanoid?.getNormalizedBoneNode('leftLowerArm')
    const rightLowerArm = vrm.humanoid?.getNormalizedBoneNode('rightLowerArm')
    if (leftLowerArm) leftLowerArm.rotation.set(0, ap.llY, ap.llZ)
    if (rightLowerArm) rightLowerArm.rotation.set(0, ap.rlY, ap.rlZ)

    const leftHand = vrm.humanoid?.getNormalizedBoneNode('leftHand')
    const rightHand = vrm.humanoid?.getNormalizedBoneNode('rightHand')
    if (leftHand) leftHand.rotation.set(ap.lhX, 0, ap.lhZ)
    if (rightHand) rightHand.rotation.set(ap.rhX, 0, ap.rhZ)

    // ---- head & neck motion (smooth human follow-through) ----
    const listening = Boolean(m.listening) && !speakingActive
    const sway = reduce ? 0.25 : 1
    const targetYaw =
      Math.sin(t * 0.48) * 0.05 * sway + l.x * 0.26 + gestureYaw
    const targetPitch =
      Math.sin(t * 0.35 + 0.4) * 0.022 * sway -
      l.y * 0.14 +
      n.value +
      gesturePitch +
      speakBob +
      ep.headPitch +
      (listening ? 0.035 : 0)
    const targetRoll =
      Math.sin(t * 0.28) * 0.02 * sway +
      gestureRoll +
      ep.headRoll +
      (listening ? -0.028 : 0)

    const headLambda = g.kind ? 10 : reduce ? 2.4 : 4.5
    head.current.yaw = damp(head.current.yaw, targetYaw, headLambda, dt)
    head.current.pitch = damp(head.current.pitch, targetPitch, headLambda, dt)
    head.current.roll = damp(head.current.roll, targetRoll, headLambda, dt)

    const neckNode = vrm.humanoid?.getNormalizedBoneNode('neck')
    if (neckNode) {
      neckNode.rotation.y = head.current.yaw * 0.34
      neckNode.rotation.x = head.current.pitch * 0.32
      neckNode.rotation.z = head.current.roll * 0.34
    }

    const headNode = vrm.humanoid?.getNormalizedBoneNode('head')
    if (headNode) {
      headNode.rotation.y = head.current.yaw * 0.66
      headNode.rotation.x = head.current.pitch * 0.68
      headNode.rotation.z = head.current.roll * 0.66
    }

    vrm.update(dt)
  })

  if (!vrm) return null
  return <primitive object={vrm.scene} />
}
