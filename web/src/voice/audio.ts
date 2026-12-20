export type CaptureRuntime = {
  stream: MediaStream
  context: AudioContext
  node: AudioWorkletNode
  stop: () => Promise<void>
}

export type PlaybackController = {
  enqueue: (pcm: ArrayBuffer) => void
  /** Current playback energy (0..1) from an AnalyserNode. */
  getLevel: () => number
  isPlaying: () => boolean
  flush: () => void
  close: () => Promise<void>
}

export async function startCapture(
  onChunk: (pcm: ArrayBuffer) => void,
): Promise<CaptureRuntime> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  })

  const context = new AudioContext({ sampleRate: 16000 })
  await context.audioWorklet.addModule('/audio/capture-processor.js')

  const source = context.createMediaStreamSource(stream)
  const node = new AudioWorkletNode(context, 'lisa-capture')
  const silent = context.createGain()
  silent.gain.value = 0

  node.port.onmessage = (event: MessageEvent<ArrayBuffer>) => onChunk(event.data)

  source.connect(node)
  node.connect(silent)
  silent.connect(context.destination)

  return {
    stream,
    context,
    node,
    stop: async () => {
      node.port.onmessage = null
      stream.getTracks().forEach((track) => track.stop())
      source.disconnect()
      node.disconnect()
      silent.disconnect()
      await context.close()
    },
  }
}

export function createPlayback(): PlaybackController {
  const context = new AudioContext({ sampleRate: 24000 })
  const analyser = context.createAnalyser()
  analyser.fftSize = 512
  analyser.smoothingTimeConstant = 0.6
  analyser.connect(context.destination)

  const sources = new Set<AudioBufferSourceNode>()
  const data = new Uint8Array(analyser.fftSize)
  let nextStart = context.currentTime

  return {
    enqueue(pcm: ArrayBuffer) {
      const samples = new Int16Array(pcm)
      if (samples.length === 0) return

      const buffer = context.createBuffer(1, samples.length, 24000)
      const channel = buffer.getChannelData(0)
      for (let i = 0; i < samples.length; i += 1) {
        channel[i] = samples[i] / 32768
      }

      const source = context.createBufferSource()
      source.buffer = buffer
      source.connect(analyser)
      source.onended = () => sources.delete(source)

      const when = Math.max(context.currentTime, nextStart)
      source.start(when)
      nextStart = when + buffer.duration
      sources.add(source)
    },

    getLevel() {
      if (sources.size === 0) return 0
      analyser.getByteTimeDomainData(data)
      let sum = 0
      for (let i = 0; i < data.length; i += 1) {
        const v = (data[i] - 128) / 128
        sum += v * v
      }
      const rms = Math.sqrt(sum / data.length)
      return Math.min(1, rms * 6)
    },

    isPlaying() {
      return sources.size > 0
    },

    flush() {
      for (const source of sources) {
        try {
          source.stop()
        } catch {
          // Source may already have ended.
        }
        source.disconnect()
      }
      sources.clear()
      nextStart = context.currentTime
    },

    async close() {
      this.flush()
      await context.close()
    },
  }
}
