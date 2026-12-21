class LisaCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    this.targetRate = 16000
    this.chunkSize = 1600 // 100 ms at 16 kHz, mono PCM16
    this.samples = new Int16Array(this.chunkSize)
    this.offset = 0
    this.phase = 0
    this.lastSample = 0
  }

  pushSample(value) {
    const clamped = Math.max(-1, Math.min(1, value))
    this.samples[this.offset] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff
    this.offset += 1

    if (this.offset === this.chunkSize) {
      const buffer = this.samples.buffer
      this.port.postMessage(buffer, [buffer])
      // Note: transferring `buffer` detaches `this.samples`, setting `.length` to 0.
      this.samples = new Int16Array(this.chunkSize)
      this.offset = 0
    }
  }

  process(inputs) {
    const input = inputs[0]
    const channel = input && input[0]
    if (!channel) return true

    // Fast path when AudioContext actually runs at 16 kHz.
    if (sampleRate === this.targetRate) {
      for (let i = 0; i < channel.length; i += 1) {
        this.pushSample(channel[i])
      }
      return true
    }

    // Resample cleanly to 16 kHz if the browser/driver forced 44.1/48 kHz.
    const ratio = sampleRate / this.targetRate
    let pos = this.phase
    while (pos < channel.length) {
      const idx = Math.floor(pos)
      const frac = pos - idx
      const a = idx === 0 ? this.lastSample : channel[idx - 1]
      const b = channel[idx]
      this.pushSample(a + (b - a) * frac)
      pos += ratio
    }
    this.phase = pos - channel.length
    this.lastSample = channel[channel.length - 1]

    return true
  }
}

registerProcessor('lisa-capture', LisaCaptureProcessor)
