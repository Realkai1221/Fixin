// node --test tests/voice-recorder.mjs
import test, {afterEach} from 'node:test'
import assert from 'node:assert/strict'
import {mountVoice} from '../static/voice.js'
import {createRecorder} from '../static/voice-recorder.js'

const nativeFetch = globalThis.fetch
const nativeNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator')
afterEach(() => {
  if (nativeNavigator) Object.defineProperty(globalThis, 'navigator', nativeNavigator)
  else delete globalThis.navigator
  globalThis.fetch = nativeFetch
  delete globalThis.location
  delete globalThis.document
  delete globalThis.MediaRecorder
  delete globalThis.OfflineAudioContext
})

function mic() {
  const track = {stops:0, stop() { this.stops++ }}
  return {track, getTracks:() => [track]}
}

function browser({frames=16000, input, decode} = {}) {
  const stream = mic()
  const device = {requests:[], starts:0, stream}
  const getUserMedia = options => {
    device.requests.push(options)
    return input ? input() : Promise.resolve(stream)
  }
  Object.defineProperty(globalThis, 'navigator', {configurable:true, value:{mediaDevices:{getUserMedia}}})
  globalThis.MediaRecorder = class {
    constructor() { device.recorder = this }
    start() { device.starts++; this.state = 'recording' }
    stop() {
      this.state = 'inactive'
      queueMicrotask(() => {
        this.ondataavailable({data:new Blob(['encoded'])})
        this.onstop()
      })
    }
  }
  globalThis.OfflineAudioContext = class {
    constructor(channels, size, rate) { assert.equal(rate, 16000) }
    async decodeAudioData(data) {
      assert.equal(new TextDecoder().decode(data), 'encoded')
      if (decode) return decode()
      const channels = [new Float32Array(frames), new Float32Array(frames)]
      channels[0].set([1, -2, .5, .25])
      channels[1].set([0, -1, -.5, 2])
      return {sampleRate:16000, length:frames, numberOfChannels:2, getChannelData:i => channels[i]}
    }
  }
  return device
}

test('requests audio only on start, releases immediately, returns bounded little-endian mono', async () => {
  const device = browser({frames: 31 * 16000})
  const rec = createRecorder()
  assert.deepEqual(device.requests, [])
  const ready = rec.start()
  assert.deepEqual(device.requests, [{audio:true, video:false}])
  await ready
  const result = rec.stop()
  assert.equal(device.stream.track.stops, 1)
  const data = await result
  assert.ok(data instanceof ArrayBuffer)
  assert.equal(data.byteLength, 30 * 16000 * 2)
  assert.deepEqual([...new Uint8Array(data, 0, 8)], [0,64, 0,128, 0,0, 255,127])
})

test('a late permission grant stops the stale mic without touching the new mic', async () => {
  let resolve
  const pending = new Promise(r => { resolve = r })
  const fresh = mic(), stale = mic()
  let old = true
  const device = browser({input: () => old ? pending : fresh})
  const rec = createRecorder()
  const first = rec.start()
  rec.cancel()
  old = false
  await rec.start()
  resolve(stale)
  await assert.rejects(first, {name:'AbortError'})
  assert.equal(device.starts, 1)
  assert.equal(stale.track.stops, 1)
  assert.equal(fresh.track.stops, 0)
  rec.cancel()
  rec.cancel()
  assert.equal(fresh.track.stops, 1)
  await assert.rejects(rec.stop())
})

test('rejects too-short audio and releases on recorder failures', async () => {
  const device = browser({frames:15999})
  const rec = createRecorder()
  await rec.start()
  await assert.rejects(rec.stop(), /不足一秒/)
  assert.equal(device.stream.track.stops, 1)
  const next = browser()
  await rec.start()
  next.recorder.onerror()
  assert.equal(next.stream.track.stops, 1)
  await assert.rejects(rec.stop(), /录音失败/)
  const failed = browser()
  globalThis.MediaRecorder = class { constructor() { throw Error('unsupported') } }
  await assert.rejects(rec.start(), /unsupported/)
  assert.equal(failed.stream.track.stops, 1)
})

test('cancel discards captured audio even after stop while decoding', async () => {
  const rec = createRecorder()
  browser({decode:() => {
    rec.cancel()
    return {sampleRate:16000, length:16000, numberOfChannels:1, getChannelData:() => new Float32Array(16000)}
  }})
  await rec.start()
  await assert.rejects(rec.stop(), {name:'AbortError'})
})

async function macPanel(href, options) {
  const device = browser(options)
  const requests = [], nodes = {}, reviewed = []
  globalThis.location = new URL(href)
  globalThis.document = new EventTarget()
  globalThis.fetch = async (url, init) => {
    requests.push({url,...init})
    return {ok:true, json:async () => init.method === 'POST' ? {text:'two volts'} : {languages:['en-US']}}
  }
  const panel = {isConnected:true, querySelector:key => nodes[key] ??= {value:''}}
  const close = mountVoice(panel, text => reviewed.push(text))
  await new Promise(resolve => setImmediate(resolve))
  return {close, device, requests, nodes, reviewed, listen:nodes['[data-listen]']}
}

test('Mac sends PCM to same loopback origin only after capture, then needs review', async () => {
  const host = 'http://127.0.0.1:8877'
  const ui = await macPanel(host)
  assert.equal(ui.requests.length, 1)
  assert.equal(ui.requests[0].url, host+'/api/dictation')
  assert.deepEqual(ui.device.requests, [])
  assert.equal(ui.nodes.select.value, 'en-US')
  await ui.listen.onclick()
  assert.equal(ui.device.starts, 1)
  assert.equal(ui.requests.length, 1)
  await ui.listen.onclick()
  const post = ui.requests[1]
  assert.equal(post.url, host+'/api/dictation?language=en-US')
  assert.equal(post.mode, 'same-origin')
  assert.equal(post.redirect, 'error')
  assert.equal(post.credentials, 'omit')
  assert.equal(post.method, 'POST')
  assert.equal(post.headers['Content-Type'], 'application/octet-stream')
  assert.equal(post.body.byteLength, 32000)
  assert.deepEqual(ui.reviewed, [])
  ui.nodes['[data-review]'].onclick()
  assert.deepEqual(ui.reviewed, ['2 V'])
  ui.close()
})

test('Mac helper stays disabled off loopback and discards audio on navigation', async () => {
  const remote = await macPanel('https://localhost.example.org/')
  assert.equal(remote.listen.hidden, true)
  assert.deepEqual(remote.requests, [])
  remote.close()
  for (const event of ['close','hidden','decode']) {
    const ui = await macPanel('http://localhost/')
    await ui.listen.onclick()
    if (event === 'hidden') {
      document.hidden = true
      document.dispatchEvent(new Event('visibilitychange'))
    } else if (event === 'decode') {
      const pending = ui.listen.onclick()
      ui.close()
      await pending
    } else {
      ui.close()
    }
    assert.equal(ui.device.stream.track.stops, 1)
    assert.equal(ui.requests.length, 1)
    ui.close()
  }
})
