// node scripts/validate_voice.mjs <directory created by scripts/samples.py>
// Score the text after dictation. No audio, microphone, speech service or network.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {basename, join} from 'node:path'
import {mountVoice} from '../static/voice.js'

const dir = process.argv[2]
assert(dir, 'Pass the generated samples directory')
const manifest = JSON.parse(readFileSync(join(dir,'manifest.json'), 'utf8'))
assert.equal(manifest.synthetic, true)
const samples = manifest.samples.filter(row => row.kind === 'voice')
assert(samples.length > 0, 'No voice samples')
assert.equal(new Set(samples.map(row => row.file)).size, samples.length)

let requests = 0
globalThis.fetch = async () => { requests++; throw Error('offline test') }
globalThis.document = new EventTarget()
globalThis.SpeechRecognition = class {
  static async available(options) {
    return options.processLocally === true ? 'available' : 'unavailable'
  }
  processLocally = false
  start() { this.constructor.active = this }
  abort() { this.constructor.active = null }
}

async function review(text, lang) {
  const nodes = {}, submitted = []
  const container = {isConnected:true, querySelector:key => nodes[key] ??= {value:''}}
  const cleanup = mountVoice(container, value => submitted.push(value))
  try {
    assert(!SpeechRecognition.active)
    nodes.select.value = lang
    await nodes['[data-listen]'].onclick()
    const recognizer = SpeechRecognition.active
    assert.equal(recognizer?.processLocally, true)
    assert.equal(recognizer.lang, lang)
    const result = (transcript,isFinal) => recognizer.onresult({results:[{isFinal,0:{transcript}}]})
    result('discard this hypothesis', false)
    result(text, true)
    assert.equal(nodes.textarea.value, text)
    assert.deepEqual(submitted, [])
    assert.equal(nodes['[data-review]'].disabled, false)
    nodes['[data-review]'].onclick()
    assert.equal(submitted.length, 1)
    return submitted[0]
  } finally {
    cleanup()
  }
}

// Exact ordered quantities, including signs, trailing precision, prefix case and qualifiers.
// Extra or missing quantities make the entire prompt a miss.
const quantity = /(?<![.\d])[-+]?\d+(?:\.\d+)? [µmknMG]?(?:Hz|[AV](?:rms|pp)?|Ω|s)(?:\/div)?(?![A-Za-z0-9/])/gu
const summary = {test:'synthetic text after simulated local dictation', audio_tested:false,
  total:samples.length, exact:0, by_subset:{}, by_language:{}, misses:[]}
for (const row of samples) {
  assert.equal(basename(row.file), row.file)
  assert(['clean','challenge'].includes(row.subset))
  assert(['zh-CN','en-US'].includes(row.language))
  const data = readFileSync(join(dir,row.file))
  assert.equal(createHash('sha256').update(data).digest('hex'), row.sha256)
  const text = await review(data.toString('utf8').trim(), row.language)
  const actual = text.match(quantity) || []
  const expected = row.expected.measurements
  assert(Array.isArray(expected) && expected.length)
  const exact = actual.length === expected.length && actual.every((item,i) => item === expected[i])
  if (exact) summary.exact++
  else summary.misses.push({file:row.file,expected,actual})
  for (const [group,key] of [[summary.by_subset,row.subset],[summary.by_language,row.language]]) {
    const bucket = group[key] ??= {total:0,exact:0}
    bucket.total++
    bucket.exact += Number(exact)
  }
}
assert.equal(requests, 0, 'Text simulation attempted a network request')
console.log(JSON.stringify(summary,null,2))
