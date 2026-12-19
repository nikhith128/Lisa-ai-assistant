class LisaCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    this.samples = new Int16Array(1600) // 100 ms at 16 kHz, mono PCM16
    this.offset = 0
  }

  process(inputs) {
    const input = inputs[0]
    const channel = input && input[0]
    if (!channel) return true

    for (let i = 0; i < channel.length; i += 1) {
      const value = Math.max(-1, Math.min(1, channel[i]))
      this.samples[this.offset] =
        value < 0 ? value * 0x8000 : value * 0x7fff
      this.offset += 1

      if (this.offset === this.samples.length) {
        const buffer = this.samples.buffer
        this.port.postMessage(buffer, [buffer])
        this.samples = new Int16Array(this.samples.length)
        this.offset = 0
      }
    }

    return true
  }
}

registerProcessor('lisa-capture', LisaCaptureProcessor)
