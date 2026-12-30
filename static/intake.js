import {esc, icon} from './common.js'
import {mountReview} from './review.js'
import {mountVoice} from './voice.js'

const kinds = {image:'仪器图片', series:'实验数据', log:'仪器日志', voice:'语音记录'}
const images = /\.(png|jpe?g|webp)$/i
const tables = /\.(csv|txt|json|xlsx|log)$/i
const demoPath = '/examples/waveform.csv'
const mic = '<svg class="ico" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8"/></svg>'

async function inspect(file, axes, signal) {
  const data = new FormData()
  data.append('file', file, 'reading'+file.name.slice(file.name.lastIndexOf('.')))
  if (axes) {
    data.append('x', axes.x)
    data.append('y', axes.y)
  }
  const response = await fetch('/api/inspect', {method:'POST', body:data, signal, redirect:'error'})
  const result = await response.json().catch(() => null)
  if (!response.ok || !result || !['image', 'series', 'log'].includes(result.kind)) {
    throw new Error(typeof result?.detail === 'string' ? result.detail : '无法分析这份文件，请检查格式。')
  }
  return result
}

// Only confirmed summaries leave the intake. Pending files and raw text are discarded on close.
export function mountIntake(el, form, onChange, initial = []) {
  const confirmed = [...initial]
  const local = ['localhost','127.0.0.1'].includes(location.hostname)
  const lifetime = new AbortController()
  const options = {signal:lifetime.signal}
  let pending = false, cancelWork, trigger
  el.classList.add('intake')
  el.innerHTML = `
    <div class="in-results"></div>
    <div class="in-tools">
      <div class="in-actions" role="group" aria-label="添加排障资料">
        <button type="button" class="btn" data-add="image" title="PNG、JPEG 或 WebP">${icon('image')}图片</button>
        <button type="button" class="btn" data-add="data" title="CSV、TXT、XLSX、JSON 或 LOG">${icon('paper')}数据 / 日志</button>
        <button type="button" class="btn" data-add="voice">${mic}语音</button>
        <button type="button" class="plain in-demo" data-add="demo">试用示例数据 ${icon('arrow')}</button>
      </div>
      <p class="small muted in-note">${local ? '本机解析 · 支持拖放 · 每个文件最多 5 MiB' : '要使用图片和数据分析，请在本机通过 localhost 或 127.0.0.1 打开 Fixin。'}</p>
      <input hidden type="file" id="in-image" aria-label="选择仪器图片" accept="image/png,image/jpeg,image/webp">
      <input hidden type="file" id="in-data" aria-label="选择实验数据或日志" accept=".csv,.xlsx,.txt,.json,.log">
    </div>
    <div class="in-panel" tabindex="-1" hidden></div>
    <p class="small in-message" role="status"></p>`
  const $ = selector => el.querySelector(selector)
  const tools = $('.in-tools'), panel = $('.in-panel'), message = $('.in-message'), results = $('.in-results')
  const submitters = form.querySelectorAll('[type=submit], #manual-ticket')
  if (!local) {
    for (const button of tools.querySelectorAll('[data-add]:not([data-add=voice]), input')) button.disabled = true
  }
  function showList() {
    tools.hidden = confirmed.length >= 6
    results.hidden = !confirmed.length
    results.innerHTML = `
      <div class="split small"><strong>已确认的观测 · ${confirmed.length} / 6</strong><span class="muted">仅使用摘要</span></div>
      ${confirmed.map(({source,summary}, i) => `
        <div class="in-item">
          <details><summary><span class="in-kind">${esc(kinds[source])}</span>
            <span class="in-line">${esc(summary.replace(/\s+/g, ' '))}</span></summary>
            <p class="pre">${esc(summary)}</p></details>
          <button type="button" data-edit="${i}" aria-label="修改第 ${i+1} 条观测" title="修改">${icon('edit')}</button>
          <button type="button" data-remove="${i}" aria-label="移除第 ${i+1} 条观测" title="移除">${icon('close')}</button>
        </div>`).join('')}`
  }
  function clearPanel() {
    cancelWork?.()
    cancelWork = null
    panel.replaceChildren()
    message.textContent = ''
  }
  function begin() {
    clearPanel()
    pending = true
    el.classList.add('in-open')
    tools.hidden = results.hidden = true
    panel.hidden = false
    for (const button of submitters) button.disabled = true
  }
  function finish(notice = '') {
    clearPanel()
    pending = false
    el.classList.remove('in-open')
    panel.hidden = true
    for (const button of submitters) button.disabled = false
    showList()
    message.textContent = notice
    const next = trigger && $(trigger)
    const focusTarget = next && !next.closest('[hidden]') ? next : $('[data-edit]') || $('[data-add]:enabled')
    focusTarget.focus()
  }
  function review(result, {file, demo = false, index} = {}) {
    begin()
    const editing = index !== undefined
    panel.innerHTML = '<div class="in-review"></div>'
    // Show only formats accepted by the server. The document policy permits data images.
    let reader
    if (file && result.kind === 'image') {
      panel.insertAdjacentHTML('afterbegin', '<details class="in-preview"><summary>核对原图</summary><img alt="所选仪器图片"></details>')
      const preview = $('.in-preview img')
      reader = new FileReader()
      reader.onload = () => { preview.src = reader.result }
      reader.readAsDataURL(file)
    }
    const dispose = mountReview($('.in-review'), result, {
      form, editing, demo, onCancel:() => finish(),
      onAxes:(x, y) => analyze(file, demo, {x,y}, result),
      onConfirm:summary => {
        const row = {source:result.kind, summary:summary.trim()}
        if (!row.summary || row.summary.length > 900) {
          message.textContent = '请填写 1 到 900 字的观测摘要。'
          return
        }
        if (editing) confirmed[index] = row
        else confirmed.push(row)
        onChange([...confirmed])
        finish(editing ? '已更新观测摘要。' : '已添加观测摘要，可继续补充或开始排查。')
      }
    })
    cancelWork = () => { reader?.abort(); dispose?.() }
    panel.focus()
  }
  async function analyze(file, demo = false, axes, previous) {
    begin()
    const controller = new AbortController()
    const {signal} = controller
    cancelWork = () => controller.abort()
    const image = !demo && images.test(file.name)
    const back = () => previous ? review(previous, {file, demo}) : finish()
    panel.innerHTML = `<div class="split"><span class="small" role="status">${image ? '正在识别图片，首次启动可能需要几分钟…' : '正在本机分析数据…'}</span>
      <button type="button" class="plain">取消</button></div>`
    panel.querySelector('button').onclick = back
    panel.focus()
    let result
    try {
      if (demo && !file) {
        const r = await fetch(demoPath, {signal})
        if (!r.ok) throw new Error('示例数据暂不可用。')
        file = new File([await r.blob()], 'waveform.csv', {type:'text/csv'})
      }
      result = await inspect(file, axes, signal)
    } catch (error) {
      if (signal.aborted) return
      panel.innerHTML = `<p class="small" role="alert"></p><div class="toolbar">
        <button type="button" class="btn" data-retry>重试</button>
        ${image ? '<button type="button" class="btn" data-manual>手动记录读数</button>' : ''}
        <button type="button" class="plain" data-back>${previous ? '返回原分析' : '取消'}</button></div>`
      panel.querySelector('[role=alert]').textContent = error instanceof TypeError ? '无法连接本机分析服务。' : error.message
      $('[data-retry]').onclick = () => analyze(file, demo, axes, previous)
      $('[data-back]').onclick = back
      if (image) $('[data-manual]').onclick = () => review({kind:'image', text:'', fields:[],
        warnings:['自动识别未完成。请对照原图，手动填写参数和单位。']})
      panel.focus()
      return
    }
    if (!signal.aborted) review(result, {file, demo})
  }
  function select(files) {
    if (!local || pending || confirmed.length >= 6 || !files.length) return
    const file = files[0]
    if (files.length > 1) message.textContent = '请一次选择一个文件。'
    else if (!images.test(file.name) && !tables.test(file.name)) message.textContent = '请选择 PNG、JPEG、WebP、CSV、TXT、JSON、XLSX 或 LOG。'
    else if (!file.size || file.size > 5 * 1024 * 1024) message.textContent = '文件为空或超过 5 MiB，请重新选择。'
    else analyze(file)
  }
  for (const format of ['image','data']) {
    const input = $('#in-'+format)
    input.onchange = () => { select(input.files); input.value = '' }
  }
  tools.onclick = event => {
    const key = event.target.closest('[data-add]')?.dataset.add
    if (!key || pending || confirmed.length >= 6) return
    trigger = '[data-add="'+key+'"]'
    if (key === 'demo') analyze(null, true)
    else if (key === 'voice') {
      begin()
      panel.innerHTML = '<div class="in-voice"></div><button class="plain" type="button" data-close>取消语音输入</button>'
      $('[data-close]').onclick = () => finish()
      cancelWork = mountVoice($('.in-voice'), text => review({kind:'voice', text}))
      panel.focus()
    } else $('#in-'+key).click()
  }
  results.onclick = event => {
    const btn = event.target.closest('button')
    if (!btn || pending) return
    const {edit, remove} = btn.dataset
    if (edit !== undefined) {
      trigger = '[data-edit="'+edit+'"]'
      const {source, summary} = confirmed[edit]
      review({kind:source, summary}, {index:Number(edit)})
    } else if (remove !== undefined) {
      confirmed.splice(Number(remove), 1)
      onChange([...confirmed])
      showList()
      message.textContent = '已移除观测。'
      const next = $('[data-remove="'+remove+'"]') || $('[data-add]:enabled')
      next.focus()
    }
  }
  for (const type of ['dragover','dragleave','drop']) {
    form.addEventListener(type, event => {
      if (!event.dataTransfer.types.includes('Files')) return
      event.preventDefault()
      form.classList.toggle('in-drag', type === 'dragover' && local && !pending && !tools.hidden)
      if (type === 'drop') select(event.dataTransfer.files)
    }, options)
  }
  form.addEventListener('submit', event => {
    if (!pending) return
    event.preventDefault()
    event.stopImmediatePropagation()
    panel.focus()
  }, {...options, capture:true})
  panel.onkeydown = event => {
    if (event.isComposing) return
    if (event.key === 'Escape') { event.preventDefault(); finish() }
    if (event.key === 'Enter' && event.target.tagName === 'INPUT') event.preventDefault()
  }
  showList()
  return () => {
    lifetime.abort()
    clearPanel()
  }
}
