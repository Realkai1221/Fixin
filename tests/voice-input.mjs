// SpeechRecognition and DOM doubles. Tests never request microphone permissions.
import test, {afterEach} from 'node:test'
import assert from 'node:assert/strict'
import {mountVoice} from '../static/voice.js'

function panel(recognition) {
  globalThis.SpeechRecognition = recognition
  globalThis.document = new EventTarget()
  const nodes = {}
  const el = {isConnected:true, querySelector:key => nodes[key] ??= {value:''}}
  const values = []
  const cleanup = mountVoice(el, text => values.push(text))
  nodes.select.value = 'zh-CN'
  return {values, cleanup, language:nodes.select, listen:nodes['[data-listen]'],
    status:nodes['[role=status]'], pack:nodes['[data-pack]'], raw:nodes.textarea,
    use:nodes.input, review:nodes['[data-review]']}
}

afterEach(() => {
  delete globalThis.SpeechRecognition
  delete globalThis.document
})

class Recognizer {
  static async available() { return 'available' }
  processLocally = false
  start() { Recognizer.started = this }
  abort() { this.cancelled = true }
  stop() { this.stopped = true }
  result(transcript) { this.onresult({results:[{isFinal:true, 0:{transcript}}]}) }
}

test('manual transcription is editable and reviewed in unsupported browsers', () => {
  const {raw, listen, review, use, values, cleanup} = panel()
  assert.equal(listen.hidden, true)
  raw.value = '负两伏'
  raw.oninput()
  assert.deepEqual(values, [])
  use.checked = false
  review.onclick()
  assert.deepEqual(values, ['负两伏'])
  cleanup()
})

test('never starts remote-only, missing property or silently ignored local setting', async () => {
  let starts = 0
  class RemoteOnly {
    static async available() { return 'available' }
    start() { starts++ }
  }
  class Ignored extends RemoteOnly {
    get processLocally() { return false }
    set processLocally(flag) {}
  }
  for (const recognition of [RemoteOnly, Ignored]) {
    const ui = panel(recognition)
    await ui.listen.onclick()
    assert.match(ui.status.textContent, /本地识别/)
    ui.cleanup()
  }
  assert.equal(starts, 0)
})

test('download requires a separate gesture and cannot start the microphone', async () => {
  let installed = 0, starts = 0
  const ui = panel(class extends Recognizer {
    static async available() { return 'downloadable' }
    static async install(opts) {
      assert.deepEqual(opts, {langs:['zh-CN'], processLocally:true})
      installed++
      return true
    }
    start() { starts++ }
  })
  await ui.listen.onclick()
  assert.equal(installed, 0)
  assert.equal(ui.pack.hidden, false)
  await ui.pack.onclick()
  assert.equal(installed, 1)
  assert.equal(starts, 0)
  ui.cleanup()
})

test('local dictation requires review, preserves raw text and handles repeat speech', async () => {
  let opts
  const ui = panel(class extends Recognizer {
    static async available(options) { opts = options; return 'available' }
  })
  assert.equal(opts, undefined)
  ui.language.value = 'en-US'
  await ui.listen.onclick()
  assert.deepEqual(opts, {langs:['en-US'], processLocally:true})
  const rec = Recognizer.started
  assert.equal(rec.processLocally, true)
  assert.equal(rec.lang, 'en-US')
  await ui.listen.onclick()
  assert.equal(rec.stopped, true)
  rec.result('two volts peak-to-peak')
  assert.equal(ui.raw.value, 'two volts peak-to-peak')
  await ui.listen.onclick()
  Recognizer.started.result('reads four volts')
  assert.deepEqual(ui.values, [])
  ui.review.onclick()
  assert.deepEqual(ui.values, ['2 Vpp reads 4 V'])
  ui.cleanup()
})

test('closing the panel prevents delayed microphone start and cancels existing speech', async () => {
  let resolve, started = false
  const pending = panel(class extends Recognizer {
    static available() { return new Promise(r => { resolve = r }) }
    start() { started = true }
  })
  const request = pending.listen.onclick()
  pending.cleanup()
  resolve('available')
  await request
  assert.equal(started, false)
  const ui = panel(Recognizer)
  await ui.listen.onclick()
  const rec = Recognizer.started
  ui.cleanup()
  assert.equal(rec.cancelled, true)
  rec.result('late')
  assert.equal(ui.raw.value, '')
})

test('denied permission and hidden tabs fail closed and retain existing input', async () => {
  const ui = panel(Recognizer)
  ui.raw.value = '原始读数'
  await ui.listen.onclick()
  Recognizer.started.onerror({error:'not-allowed'})
  assert.match(ui.status.textContent, /权限/)
  assert.equal(ui.raw.readOnly, false)
  await ui.listen.onclick()
  document.hidden = true
  document.dispatchEvent(new Event('visibilitychange'))
  assert.equal(Recognizer.started.cancelled, true)
  assert.equal(ui.raw.value, '原始读数')
  ui.cleanup()
})
