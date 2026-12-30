import {devices, esc, icon} from './common.js'
import {mountChart} from './chart.js'

const synthetic = '合成示例\n'

// Never copy unstructured OCR or log excerpts into the diagnosis by default.
function draft(result) {
  if (result.kind === 'voice') return result.text
  const lines = []
  if (devices[result.instrument]) lines.push('仪器 = ' + devices[result.instrument].name)
  if (result.model) lines.push('型号 = ' + result.model)
  for (const item of [...(result.fields || []), ...(result.metrics || [])]) {
    lines.push(item.label + ' = ' + item.value)
  }
  return lines.join('\n')
}

function axisControls(columns, chart) {
  if (!chart || !columns?.includes(chart.x) || !columns.includes(chart.y)) return ''
  const select = (label, value) => `<label>${label}<select>
    ${columns.map((col, i) => `<option value="${i}" ${col === value ? 'selected' : ''}>${esc(col)}</option>`).join('')}
    </select></label>`
  return `<div class="fx-axes">${select('横轴', chart.x)}${select('纵轴', chart.y)}
    <button type="button" class="btn" data-axes disabled>重新分析</button></div>`
}

function highlights(metrics = []) {
  const selected = ['峰峰值', '主峰频率', '有效值 (RMS)', '均值']
    .map(label => metrics.find(item => item.label === label)).filter(Boolean).slice(0,3)
  if (!selected.length) return ''
  return `<dl class="fx-highlights" aria-label="原始数据计算结果">${selected.map(item =>
    `<div><dt>${esc(item.label)}</dt><dd>${esc(item.value)}</dd></div>`).join('')}</dl>`
}

export function mountReview(el, result, {form, onConfirm, onCancel, onAxes, editing, demo}) {
  const {kind, chart, columns, text, methods = [], warnings = [], instrument, model} = result
  const initial = editing ? result.summary : draft(result)
  const prefix = demo || (editing && initial.startsWith(synthetic)) ? synthetic : ''
  const summary = editing ? initial.slice(prefix.length) : initial
  const limit = 900 - prefix.length
  const copyDemo = demo && !editing && form.instrument.value === 'awg' && !form.question.value.trim()
  const copyVoice = kind === 'voice' && !editing
  const fillBlank = copyVoice && !form.question.value.trim()
  const copyDevice = !editing && devices[instrument] && (instrument !== form.instrument.value ||
    (model && model !== form.model.value))
  const copyLabel = copyDemo ? '将示例问题填入空白的问题描述'
    : fillBlank ? '将核对后的文字填入空白问题描述（移除摘要后仍保留）'
    : copyVoice ? '将核对后的文字追加到问题描述（移除摘要后仍保留）'
    : copyDevice ? `将仪器改为${devices[instrument].name}，${model ? '型号改为 ' + model : '清空原型号'}` : ''
  const raw = !editing && text && kind !== 'voice'
  const titles = {image:'图片识别', series:'数据分析', log:'日志分析', voice:'语音描述'}
  el.innerHTML = `<section class="fx-review" aria-label="核对摘要">
    <div class="split"><strong>${editing ? '修改摘要' : titles[kind]}</strong>
      ${prefix ? '<span class="badge simulation">合成示例</span>' : ''}</div>
    ${chart ? '<div data-plot></div>' + highlights(result.metrics) + axisControls(columns, chart) : ''}
    ${warnings.length ? `<div class="fx-cautions">${warnings.map(item => `<p>${esc(item)}</p>`).join('')}</div>` : ''}
    ${raw ? `<details><summary>${kind === 'log' ? '日志摘录' : '识别原文'} · 仅供核对</summary>
      <p class="pre">${esc(text)}</p></details>` : ''}
    ${methods.length ? `<details><summary>分析方法</summary>
      ${methods.map(item => `<p>${esc(item)}</p>`).join('')}</details>` : ''}
    <label class="field"><span class="split">核对并修改摘要 <span class="small muted" data-count></span></span>
      <textarea rows="${kind === 'series' ? 6 : 3}" maxlength="${limit}" spellcheck="false"
        placeholder="请手动填写型号、读数或错误代码，并核对单位"></textarea></label>
    ${kind === 'series' && summary.split('\n').length > 6 ? '<p class="small muted">在摘要中向下滚动，核对全部读数和单位。</p>' : ''}
    ${copyLabel ? `<label class="check"><input type="checkbox" ${copyDemo || fillBlank ? 'checked' : ''}>${esc(copyLabel)}</label>` : ''}
    <p role="alert"></p>
    <div class="split">
      <button type="button" class="plain" data-cancel>取消</button>
      <button type="button" class="btn primary" data-confirm>${icon('check')}${editing ? '保存修改' : '确认添加'}</button>
    </div>
  </section>`
  const find = selector => el.querySelector(selector)
  const input = find('textarea'), count = find('[data-count]'), error = find('[role=alert]')
  const copy = find('input[type=checkbox]'), apply = find('[data-axes]'), confirm = find('[data-confirm]')
  const [x, y] = el.querySelectorAll('.fx-axes select')
  input.value = summary
  if (chart) mountChart(find('[data-plot]'), result)

  function update() {
    error.textContent = ''
    count.textContent = (prefix.length + input.value.length) + ' / 900'
    if (input.value.length > limit) error.textContent = '摘要过长，请精简后再确认。'
    if (apply) {
      const changed = columns[x.value] !== chart.x || columns[y.value] !== chart.y
      apply.disabled = !changed || x.value === y.value
      if (changed) error.textContent = x.value === y.value
        ? '请选择不同的横轴和纵轴。' : '新坐标轴还未生效。重新分析会重置摘要。'
    }
    confirm.disabled = !!error.textContent || !input.value.trim()
  }
  if (apply) {
    x.onchange = y.onchange = update
    apply.onclick = () => onAxes(columns[x.value], columns[y.value])
  }
  input.oninput = update
  update()
  find('[data-cancel]').onclick = onCancel
  confirm.onclick = () => {
    update()
    if (confirm.disabled) return
    const value = input.value.trim()
    if (copy?.checked) {
      if (copyVoice) {
        const existing = form.question.value.trim()
        const question = existing && (fillBlank || existing.includes(value))
          ? existing : [existing, value].filter(Boolean).join('\n')
        if (question.length > form.question.maxLength) {
          error.textContent = '问题描述太长，请先精简或取消追加。'
          return
        }
        form.question.value = question
      } else if (copyDemo) {
        if (!form.question.value.trim() && form.instrument.value === 'awg') form.question.value = devices.awg.example
      } else if (copyDevice) {
        form.instrument.value = instrument
        form.instrument.dispatchEvent(new Event('change', {bubbles:true}))
        form.model.value = model || ''
      }
    }
    onConfirm(prefix + value)
  }
}
