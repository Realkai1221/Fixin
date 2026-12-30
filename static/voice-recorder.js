// In-memory capture only. The caller owns permission UI and decides what to do with the PCM.
const rate = 16000
const limit = 30
const aborted = () => new DOMException('已取消录音。', 'AbortError')

async function pcm(blob) {
  // decodeAudioData resamples to the context rate, preserving the input channel count.
  const Context = globalThis.OfflineAudioContext || globalThis.webkitOfflineAudioContext
  const context = new Context(1, 1, rate)
  const buffer = await context.decodeAudioData(await blob.arrayBuffer())
  if (buffer.sampleRate !== rate || !buffer.numberOfChannels) throw Error('无法转换录音格式。')
  if (buffer.length < rate) throw Error('录音不足一秒，请重试。')
  const frames = Math.min(buffer.length, rate * limit)
  const channels = Array.from({length:buffer.numberOfChannels}, (_, i) => buffer.getChannelData(i))
  const view = new DataView(new ArrayBuffer(frames * 2))
  for (let i = 0; i < frames; i++) {
    let sum = 0
    for (const channel of channels) sum += channel[i]
    const v = Math.max(-1, Math.min(1, sum / channels.length))
    view.setInt16(i * 2, Math.round(v * (v < 0 ? 32768 : 32767)), true)
  }
  return view.buffer
}

function release(task) {
  clearTimeout(task.timer)
  for (const track of task.stream?.getTracks() || []) track.stop()
  task.stream = null
}

function halt(task) {
  try {
    if (task.recorder?.state === 'recording') task.recorder.stop()
  } catch { task.done(false) }
  release(task)
}

export function createRecorder() {
  let current
  function cancel() {
    const task = current
    if (!task) return
    current = null
    halt(task)
    task.chunks.length = 0
    task.done(false)
  }

  async function start() {
    if (current) throw Error('录音正在处理。')
    if (!globalThis.navigator?.mediaDevices?.getUserMedia || !globalThis.MediaRecorder ||
        !(globalThis.OfflineAudioContext || globalThis.webkitOfflineAudioContext)) {
      throw Error('浏览器不支持本机录音。')
    }
    const task = current = {chunks:[]}
    task.finished = new Promise(resolve => { task.done = resolve })
    try {
      task.stream = await navigator.mediaDevices.getUserMedia({audio:true, video:false})
      // The permission prompt can outlive a cancelled form, or even a new recording.
      if (current !== task) {
        release(task)
        throw aborted()
      }
      const recorder = task.recorder = new MediaRecorder(task.stream)
      recorder.ondataavailable = e => {
        if (current === task && e.data.size) task.chunks.push(e.data)
      }
      recorder.onerror = () => { release(task); task.done(false) }
      recorder.onstop = () => { release(task); task.done(true) }
      recorder.start()
      task.timer = setTimeout(() => halt(task), limit * 1000)
    } catch (error) {
      if (current !== task) throw aborted()
      cancel()
      throw error
    }
  }

  async function stop() {
    const task = current
    if (!task || task.stopping) throw Error('没有正在进行的录音。')
    task.stopping = true
    try {
      if (!task.recorder) throw Error('麦克风尚未就绪。')
      halt(task)
      const ok = await task.finished
      if (current !== task) throw aborted()
      if (!ok || !task.chunks.length) throw Error('录音失败，请重试。')
      const bytes = await pcm(new Blob(task.chunks, {type: task.recorder.mimeType}))
      if (current !== task) throw aborted()
      return bytes
    } finally {
      if (current === task) cancel()
    }
  }

  return {start, stop, cancel}
}
