class DurableCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Int16Array(sampleRate);
    this.offset = 0;
    this.stopped = false;
    this.port.onmessage = ({data}) => {
      if (data === 'flush') {
        this.stopped = true;
        this.emit();
        this.port.postMessage({type: 'flushed'});
      }
    };
  }
  emit() {
    if (!this.offset) return;
    const data = this.buffer.slice(0, this.offset);
    this.port.postMessage({type: 'chunk', data: data.buffer}, [data.buffer]);
    this.offset = 0;
  }
  process(inputs) {
    if (this.stopped) return true;
    const channels = inputs[0];
    if (!channels?.length) return true;
    for (let i = 0; i < channels[0].length; i++) {
      let value = 0;
      for (const channel of channels) value += channel[i] / channels.length;
      value = Math.max(-1, Math.min(1, value));
      this.buffer[this.offset++] = Math.round(value * (value < 0 ? 32768 : 32767));
      if (this.offset === this.buffer.length) this.emit();
    }
    return true;
  }
}
registerProcessor('durable-capture', DurableCapture);
