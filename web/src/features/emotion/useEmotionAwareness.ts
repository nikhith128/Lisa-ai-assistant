import { useCallback, useEffect, useRef, useState } from 'react'
import type { EmotionCue } from './emotionWorker'

export type VisualCuePayload = {
  label: string
  confidence: number
}

export function useEmotionAwareness() {
  const [enabled, setEnabled] = useState(false)
  const [cue, setCue] = useState<EmotionCue | null>(null)
  const [error, setError] = useState<string | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const workerRef = useRef<Worker | null>(null)
  const timerRef = useRef<number | null>(null)

  const stop = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    if (workerRef.current) {
      workerRef.current.terminate()
      workerRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
      videoRef.current = null
    }
    setEnabled(false)
    setCue(null)
  }, [])

  const start = useCallback(async () => {
    setError(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 160, height: 120, facingMode: 'user' },
        audio: false,
      })
      const video = document.createElement('video')
      video.srcObject = stream
      video.muted = true
      video.playsInline = true
      await video.play()

      const canvas = document.createElement('canvas')
      canvas.width = 64
      canvas.height = 48
      const ctx = canvas.getContext('2d', { willReadFrequently: true })
      if (!ctx) {
        stream.getTracks().forEach((t) => t.stop())
        throw new Error('Could not initialize local canvas context.')
      }

      const worker = new Worker(new URL('./emotionWorker.ts', import.meta.url), {
        type: 'module',
      })
      worker.onmessage = (event: MessageEvent<EmotionCue>) => {
        setCue(event.data)
      }

      streamRef.current = stream
      videoRef.current = video
      workerRef.current = worker
      setEnabled(true)

      // Analyze coarse local frames every 1.2s; NO frames ever leave the device.
      timerRef.current = window.setInterval(() => {
        if (!videoRef.current || !workerRef.current) return
        if (videoRef.current.readyState < 2) return
        ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height)
        const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height)
        workerRef.current.postMessage(
          {
            pixels: imageData.data,
            width: canvas.width,
            height: canvas.height,
          },
          [imageData.data.buffer],
        )
      }, 1200)
    } catch (err) {
      stop()
      setError(String(err))
    }
  }, [stop])

  useEffect(() => stop, [stop])

  const payload: VisualCuePayload | null =
    enabled && cue ? { label: cue.label, confidence: cue.confidence } : null

  return { enabled, cue, payload, error, start, stop }
}
