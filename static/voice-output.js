// Never use the system default implicitly. The voice list can change after page load.
let active

function localVoice(text) {
  try {
    const synth = globalThis.speechSynthesis
    if (typeof globalThis.SpeechSynthesisUtterance !== 'function' ||
        typeof synth?.speak !== 'function' || typeof synth.cancel !== 'function') return
    const voices = synth.getVoices().filter(v => v.localService === true)
    const zh = voices.find(v => /^zh[-_]CN$/i.test(v.lang)) ||
               voices.find(v => /^zh(?:[-_]|$)/i.test(v.lang))
    const en = voices.find(v => /^en(?:[-_]|$)/i.test(v.lang))
    if (text === undefined) return zh || en
    if (typeof text !== 'string' || !text.trim()) return
    return /\p{Script=Han}/u.test(text) ? zh : en
  } catch { return }
}

export function canSpeak(text) {
  return !!localVoice(text)
}

export function stopSpeech() {
  if (!active) return
  active = null
  try { globalThis.speechSynthesis.cancel() } catch {}
}

// Call only from a user gesture. true means accepted by the browser, not played to completion.
export function speak(text) {
  if (typeof text !== 'string') return false
  const voice = localVoice(text)
  if (!voice) return false
  try {
    // Some synthesizers accept SSML. Treat user-controlled text as plain text.
    const plain = text.replaceAll('<', '＜').replaceAll('>', '＞').replaceAll('&', '＆')
      .replace(/[\u0000-\u001f\u007f]/g, ' ').trim()
    if (!plain) return false
    const utterance = new SpeechSynthesisUtterance(plain)
    utterance.lang = voice.lang
    utterance.voice = voice
    if (utterance.voice !== voice || voice.localService !== true) return false
    stopSpeech()
    active = utterance
    utterance.onend = utterance.onerror = () => {
      if (active === utterance) active = null
    }
    globalThis.speechSynthesis.speak(utterance)
    return true
  } catch {
    stopSpeech()
    return false
  }
}
