// Use only the same-computer Mac helper or an explicitly on-device browser recognizer.
import {createRecorder} from './voice-recorder.js'
import {normalizeSpeech} from './voice-measurements.js'
import {stopSpeech} from './voice-output.js'
export {canSpeak, speak, stopSpeech} from './voice-output.js'

const unavailable = '当前浏览器无法确认本地识别能力。可手动输入，或确认系统听写在本机处理后再使用。'
const errors = {
  'not-allowed':'麦克风权限未开启。请检查浏览器权限，或手动输入。',
  'no-speech':'没听清，请靠近麦克风再试。',
  'audio-capture':'麦克风不可用。请检查输入设备。',
  'language-not-supported':'本地语言包不可用。请切换语言或手动输入。'
}

const loopbackOnly = {mode:'same-origin', redirect:'error', credentials:'omit', cache:'no-store'}

function localEndpoint() {
  if (!globalThis.location || !globalThis.navigator?.mediaDevices?.getUserMedia ||
      typeof globalThis.MediaRecorder !== 'function' ||
      !(globalThis.OfflineAudioContext || globalThis.webkitOfflineAudioContext)) return
  const url = new URL(location.href)
  if (['http:', 'https:'].includes(url.protocol) &&
      ['127.0.0.1', 'localhost'].includes(url.hostname)) return url.origin + '/api/dictation'
}

export function mountVoice(el, onText) {
  el.innerHTML = `<div class="stack">
    <div class="toolbar">
      <label><select aria-label="听写语言">
        <option value="zh-CN">普通话</option><option value="en-US">English (US)</option>
      </select></label>
      <button type="button" class="btn" data-listen>开始听写</button>
      <button type="button" class="btn" data-pack hidden>联网安装本地语言包</button>
    </div>
    <p class="small muted" role="status"></p>
    <label class="field">听写原文
      <textarea rows="3" maxlength="900" spellcheck="false" placeholder="也可输入文字，例如发生器设为两伏峰峰值，示波器显示四伏峰峰值"></textarea>
    </label>
    <label class="check small" hidden><input type="checkbox">
      <span>使用转换后的数值和单位<br><strong class="pre"></strong></span>
    </label>
    <div class="split"><span class="small muted">听写可能漏掉负号或误读单位。请逐项核对。</span>
      <button type="button" class="btn" data-review disabled>核对描述</button>
    </div>
  </div>`
  const get = selector => el.querySelector(selector)
  const language = get('select'), listen = get('[data-listen]'), pack = get('[data-pack]')
  const status = get('[role=status]'), input = get('textarea'), review = get('[data-review]')
  const suggestion = get('.check'), useUnits = get('input'), units = get('.check strong')
  const Recognition = [globalThis.SpeechRecognition, globalThis.webkitSpeechRecognition]
    .find(r => typeof r === 'function' && typeof r.available === 'function')
  const endpoint = localEndpoint()
  const probe = new AbortController()
  let current, disposed = false, chosen = false, macLanguages = []
  const options = () => ({langs: [language.value], processLocally: true})
  const live = task => current === task && !disposed && el.isConnected
  function update() {
    const raw = input.value.trim()
    const normalized = normalizeSpeech(raw)
    suggestion.hidden = !raw || normalized === raw
    units.textContent = suggestion.hidden ? '' : normalized
    const text = !suggestion.hidden && useUnits.checked ? normalized : raw
    review.disabled = !!current || !text || text.length > 900
    if (text.length > 900) status.textContent = '转换后超过 900 字，请取消单位转换或精简原文。'
    return text
  }
  function begin(message) {
    const task = {page:globalThis.location?.href}
    current = task
    pack.hidden = true
    language.disabled = listen.disabled = review.disabled = input.readOnly = true
    status.textContent = message
    return task
  }
  function finish(message, abort = false) {
    const task = current
    current = null
    clearTimeout(task?.timer)
    task?.request?.abort()
    task?.recorder?.cancel()
    if (abort) {
      try { task?.rec?.abort() } catch { /* Already ended */ }
    }
    listen.textContent = macLanguages.includes(language.value) ? '开始本机听写' : '开始听写'
    language.disabled = listen.disabled = input.readOnly = false
    status.textContent = message
    update()
  }
  function append(text) {
    const combined = [input.value.trim(),text].filter(Boolean).join(' ')
    if (combined.length > 900) return finish('原文超过 900 字，未追加本次听写。请先精简原文。', true)
    input.value = combined
    useUnits.checked = true
    finish('听写完成。可修改原文或继续听写。', true)
  }
  function reset() {
    const mac = macLanguages.includes(language.value)
    pack.hidden = true
    listen.hidden = !Recognition && !mac
    listen.textContent = mac ? '开始本机听写' : '开始听写'
    status.textContent = mac ? '录音仅交给这台 Mac 上的 Fixin 转写，结束后不保存。请说 1 到 30 秒。'
      : Recognition ? '点击开始后，仅使用本机识别。每次最多 30 秒，结果追加到原文。'
      : macLanguages.length ? '当前语言无法在本机听写。可切换语言或手动输入。' : unavailable
  }
  reset()
  language.onchange = () => { chosen = true; reset() }
  if (endpoint) {
    if (!Recognition) status.textContent = '正在检查 Mac 本机语言包，期间可输入文字。'
    fetch(endpoint, {...loopbackOnly, signal:probe.signal})
      .then(r => r.ok ? r.json() : null)
      .then(info => {
        if (!Array.isArray(info?.languages)) return
        macLanguages = ['zh-CN', 'en-US'].filter(lang => info.languages.includes(lang))
        if (!chosen && !Recognition && macLanguages.length) language.value = macLanguages[0]
      })
      .catch(() => {})
      .finally(() => { if (!disposed && !current) reset() })
  }
  useUnits.onchange = update
  input.oninput = () => { useUnits.checked = true; update() }
  review.onclick = () => {
    const text = update()
    if (!disposed && !review.disabled) onText(text)
  }

  // A download, if necessary, is a separate user gesture. Never install or record on mount.
  pack.onclick = async () => {
    const task = begin('正在准备语言包，安装后请手动开始听写。')
    try {
      const ready = await Recognition.install(options())
      if (live(task)) finish(ready ? '语言包已就绪，请点击开始听写。' : '安装未完成，请稍后再试。')
    } catch {
      if (live(task)) finish('无法安装该语言包。可手动输入。')
    }
  }
  async function startMac() {
    stopSpeech()
    const task = begin('正在请求麦克风权限…')
    task.recorder = createRecorder()
    try {
      await task.recorder.start()
      if (!live(task)) return task.recorder.cancel()
      listen.disabled = false
      listen.textContent = '停止并转写'
      status.textContent = '正在听写，30 秒后自动停止并在本机转写。取消将丢弃录音。'
      task.timer = setTimeout(() => stopMac(task), 30000)
    } catch {
      if (live(task)) finish('无法录音，请检查麦克风权限或手动输入。')
    }
  }
  async function stopMac(task) {
    clearTimeout(task.timer)
    if (!live(task) || document.hidden) return task.recorder.cancel()
    listen.disabled = true
    status.textContent = '正在本机转写…'
    task.request = new AbortController()
    task.timer = setTimeout(() => { if (live(task)) finish('转写超时，可重试或手动输入。') }, 60000)
    try {
      const pcm = await task.recorder.stop()
      if (!live(task)) return
      if (document.hidden || localEndpoint() !== endpoint || location.href !== task.page)
        return finish('录音已丢弃。')
      if (pcm.byteLength < 32000 || pcm.byteLength > 960000 || pcm.byteLength % 2)
        return finish('请录制 1 到 30 秒的描述。')
      const r = await fetch(endpoint + '?language=' + encodeURIComponent(language.value), {
        ...loopbackOnly, method:'POST', signal:task.request.signal,
        headers:{'Content-Type':'application/octet-stream'}, body:pcm
      })
      const result = await r.json()
      if (!live(task)) return
      if (!r.ok || typeof result?.text !== 'string' || !result.text.trim())
        return finish(typeof result?.detail === 'string' ? result.detail : errors['no-speech'])
      append(result.text.trim())
    } catch {
      if (live(task)) finish('本机听写未完成。请说 1 到 30 秒，或手动输入。')
    }
  }

  listen.onclick = async () => {
    if (disposed || listen.disabled || document.hidden) return
    if (current?.recorder) return stopMac(current)
    if (current) {
      listen.disabled = true
      status.textContent = '正在整理听写内容…'
      try { current.rec.stop() } catch { finish('听写已停止。', true) }
      return
    }
    if (macLanguages.includes(language.value)) return startMac()
    const task = begin('正在检查本地语言包…')
    try {
      const rec = new Recognition()
      if (!('processLocally' in rec)) return finish(unavailable)
      rec.processLocally = true
      if (rec.processLocally !== true) return finish(unavailable)
      rec.lang = language.value
      rec.continuous = false
      rec.interimResults = false
      const state = await Recognition.available(options())
      if (!live(task)) return
      if (state !== 'available') {
        const install = state === 'downloadable' && typeof Recognition.install === 'function'
        pack.hidden = !install
        return finish(install ? '此语言需要本地语言包。安装会连接浏览器服务，不发送录音。'
          : state === 'downloading' ? '语言包正在下载，请稍后重试。' : errors['language-not-supported'])
      }
      task.rec = rec
      rec.onstart = () => { if (live(task)) status.textContent = '正在听写，请说出仪器设置和读数。' }
      rec.onresult = event => {
        if (!live(task)) return
        const text = Array.from(event.results).filter(r => r.isFinal).map(r => r[0].transcript.trim()).join(' ')
        if (text) append(text)
      }
      rec.onerror = event => {
        if (live(task)) finish(errors[event.error] || '本机听写未完成。请重试或手动输入。', true)
      }
      rec.onend = () => { if (live(task)) finish(errors['no-speech']) }
      stopSpeech()
      status.textContent = '正在请求麦克风权限…'
      listen.textContent = '停止听写'
      listen.disabled = false
      task.timer = setTimeout(() => { if (current === task) finish('听写超时，请重试。', true) }, 30000)
      rec.start()
    } catch {
      if (live(task)) finish(unavailable, true)
    }
  }

  const hidden = () => { if (document.hidden && current) finish('已暂停听写。', true) }
  document.addEventListener('visibilitychange', hidden)
  return () => {
    disposed = true
    probe.abort()
    document.removeEventListener('visibilitychange', hidden)
    if (current) finish('听写已关闭。', true)
  }
}
