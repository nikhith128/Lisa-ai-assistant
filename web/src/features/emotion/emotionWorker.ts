/// <reference lib="webworker" />

export type EmotionCue = {
  label: string
  confidence: number
  brightness: number
  motion: number
}

type FrameMessage = {
  pixels: Uint8ClampedArray
  width: number
  height: number
}

let prevLuma: Float32Array | null = null
let smoothedMotion = 0
let smoothedBrightness = 0.5

self.onmessage = (event: MessageEvent<FrameMessage>) => {
  const { pixels, width, height } = event.data
  const total = width * height
  if (total <= 0 || pixels.length < total * 4) return

  const luma = new Float32Array(total)
  let sum = 0
  let diffSum = 0
  let activeDiffs = 0

  for (let i = 0; i < total; i += 1) {
    const p = i * 4
    const y = (0.299 * pixels[p] + 0.587 * pixels[p + 1] + 0.114 * pixels[p + 2]) / 255
    luma[i] = y
    sum += y
    if (prevLuma && prevLuma.length === total) {
      const d = Math.abs(y - prevLuma[i])
      diffSum += d
      if (d > 0.08) activeDiffs += 1
    }
  }
  prevLuma = luma

  const brightness = sum / total
  const rawMotion = total > 0 ? Math.min(1, (diffSum / total) * 8 + activeDiffs / total) : 0
  smoothedBrightness = smoothedBrightness * 0.8 + brightness * 0.2
  smoothedMotion = smoothedMotion * 0.75 + rawMotion * 0.25

  let label = 'calm presence'
  let rawConfidence = 0.35
  if (smoothedBrightness < 0.16) {
    label = 'dim lighting or low visibility'
    rawConfidence = 0.55
  } else if (smoothedMotion > 0.42) {
    label = 'active movement'
    rawConfidence = 0.48
  } else if (smoothedMotion > 0.14) {
    label = 'attentive movement'
    rawConfidence = 0.42
  } else {
    label = 'quiet and still'
    rawConfidence = 0.38
  }

  // Strictly cap confidence to reinforce ask-not-assume behavior.
  const cue: EmotionCue = {
    label,
    confidence: Math.min(0.65, Number(rawConfidence.toFixed(2))),
    brightness: Number(smoothedBrightness.toFixed(2)),
    motion: Number(smoothedMotion.toFixed(2)),
  }
  self.postMessage(cue)
}
