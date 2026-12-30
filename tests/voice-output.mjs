// node --test tests/voice-output.mjs
import test, {afterEach} from 'node:test'
import assert from 'node:assert/strict'
import {canSpeak, speak, stopSpeech} from '../static/voice-output.js'

const zh = {lang:'zh-CN', localService:true}
const en = {lang:'en-GB', localService:true}

function browser(voices) {
  const engine = {
    queue: [], cancellations: 0,
    getVoices: () => voices,
    speak(u) { this.queue.push(u) },
    cancel() { this.cancellations++ }
  }
  globalThis.speechSynthesis = engine
  globalThis.SpeechSynthesisUtterance = class {
    constructor(text) { this.text = text }
  }
  return engine
}

afterEach(() => {
  stopSpeech()
  delete globalThis.speechSynthesis
  delete globalThis.SpeechSynthesisUtterance
})

test('absence, unknown locality and remote defaults never trigger playback', () => {
  assert.equal(canSpeak(), false)
  assert.equal(speak('AC voltage'), false)
  const voices = [{lang:'en'}, {lang:'zh-CN', localService:false, default:true}]
  const engine = browser(voices)
  assert.equal(canSpeak(), false)
  assert.equal(speak('测量'), false)
  assert.equal(speak('AC voltage'), false)
  voices.push(en)
  assert.equal(canSpeak(), true)
  assert.equal(canSpeak('测量'), false)
  assert.equal(speak('测量'), false)
  assert.equal(engine.queue.length, 0)
})

test('picks matching explicit local voice, preserves readings and neutralizes SSML', () => {
  const engine = browser([{lang:'zh-CN', localService:false}, en, zh])
  assert.equal(canSpeak('示波器'), true)
  assert.equal(engine.queue.length, 0)
  assert.equal(speak('  '), false)
  assert.equal(speak(null), false)
  assert.equal(speak('示波器 2.5 mV <audio src="https://example.invalid"/> &amp;'), true)
  const [first] = engine.queue
  assert.equal(first.voice, zh)
  assert.equal(first.lang, zh.lang)
  assert.match(first.text, /2.5 mV/)
  assert.doesNotMatch(first.text, /[<>&]/)
  assert.equal(speak('Probes'), true)
  assert.equal(engine.queue[1].voice, en)
  assert.equal(engine.cancellations, 1)
  first.onend() // a delayed completion must not clear the newer utterance
  stopSpeech()
  stopSpeech()
  assert.equal(engine.cancellations, 2)
})

test('voice assignment failure, empty list and engine errors fail closed', () => {
  const engine = browser([zh])
  const Utterance = globalThis.SpeechSynthesisUtterance
  globalThis.SpeechSynthesisUtterance = class { set voice(value) {} }
  assert.equal(speak('测试'), false)
  assert.equal(engine.queue.length, 0)
  globalThis.SpeechSynthesisUtterance = Utterance
  engine.speak = () => { throw Error('denied') }
  assert.equal(speak('测试'), false)
  engine.getVoices = () => []
  assert.equal(canSpeak(), false)
  engine.getVoices = () => { throw Error('unavailable') }
  assert.equal(speak('测试'), false)
})
