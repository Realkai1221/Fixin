import {guardEdits, deviceList, esc, icon} from './common.js'
import {docKindOptions, docRequest, docSize} from './document-utils.js'

const formats = ['.pdf','.docx','.txt','.md','.markdown','.csv','.xlsx']

function checkFile(file) {
  if (!file.size) return '文件为空，请重新选择。'
  if (file.size > 25 * 1024 * 1024) return '单份文件不能超过 25 MiB。'
  if (new TextEncoder().encode(file.name).length > 255) return '文件名过长，请缩短后重试。'
  if (/[\\/:*?"<>|⁄∕⧵⧸\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]|%[a-f0-9]{2}/iu.test(file.name.normalize('NFKC')))
    return '文件名含路径、特殊符号或不可见字符，请重命名后重试。'
  if (!formats.some(ext=>file.name.toLowerCase().endsWith(ext))) return '不支持此文件格式。'
  return ''
}

function renderRow(row) {
  const {el, file, state, message, id} = row
  el.dataset.docState = state
  const label = 'doc-filename-'+row.number
  const action = id ?
    `<button type="button" class="plain" data-doc-open="${esc(id)}" aria-describedby="${label}">${state==='duplicate'?'查看已有文件':'查看草稿'} ${icon('arrow')}</button>` :
    `<button type="button" class="plain" data-doc-remove aria-describedby="${label}">${icon('close')}移除</button>`
  el.innerHTML = `<div><bdi id="${label}">${esc(file.name)}</bdi>
    <div class="small muted">${esc(docSize(file.size))} · <span>${esc(message)}</span></div></div>${action}`
}

export function renderDocumentUpload(el, {onOpen, onClose}) {
  el.innerHTML = `<div class="doc-upload stack">
    <header class="split"><button type="button" class="plain" data-doc-back>${icon('arrow')} 返回文件列表</button>
      <a class="plain" href="/examples/training-manual.md" download>下载演示手册</a></header>
    <div><h1 tabindex="-1">上传文件</h1>
      <p class="muted">每份文件单独保存为草稿。原件和提取的文字仅工程师与管理员可见。</p></div>
    <form id="doc-upload" method="post" enctype="multipart/form-data" autocomplete="off" class="doc-upload-grid">
      <fieldset class="card stack" aria-label="选择文件">
        <label class="doc-upload-drop">
          ${icon('documents')}
          <strong>选择文件或拖放到这里</strong>
          <span id="doc-upload-formats" class="small muted">可多选，每份最多 25 MiB<br>PDF、DOCX、TXT、MD、Markdown、CSV、XLSX</span>
          <input name="file" type="file" accept="${formats.join(',')}" multiple
            aria-label="选择文件" aria-describedby="doc-upload-formats doc-upload-count">
        </label>
        <div class="split small"><strong id="doc-upload-count" data-doc-count aria-live="polite">尚未选择文件</strong>
          <button type="button" class="plain" data-doc-clear hidden>清空并重置</button></div>
        <ol data-doc-queue aria-label="上传队列"></ol>
      </fieldset>
      <div class="card stack">
        <fieldset class="stack" aria-label="归档信息">
          <h2>归档信息</h2>
          <div class="pair">
            <label class="field">仪器类别<select required name="instrument">
              <option value="">请选择仪器</option>${deviceList()}</select></label>
            <label class="field">文件类型<select required name="kind">${docKindOptions('manual')}</select></label>
          </div>
          <label class="field">适用型号（选填）<input name="model" maxlength="200" placeholder="选「其他仪器」时填写名称和型号"></label>
          <details>
            <summary>补充资料（选填）</summary>
            <div class="stack">
              <label class="field" data-single>资料标题<input name="title" maxlength="200"></label>
              <label class="field">适用条件<textarea name="conditions" rows="2" maxlength="1000"></textarea></label>
              <label class="field" data-single>资料摘要<textarea name="summary" rows="3" maxlength="2000"></textarea></label>
            </div>
          </details>
          <p class="small muted" data-doc-batch hidden>本次待上传文件共用以上信息。归档后可分别填写标题、摘要和重点问答。</p>
          <p class="small muted">含内嵌附件的静态 PDF 可能只保留可提取正文，请自行保管原件。</p>
          <label class="check"><input type="checkbox" name="authorized" required>
            我有权在本实验室归档所选文件，已检查文件名、内容和归档信息并移除敏感信息。</label>
        </fieldset>
        <div class="toolbar">
          <button type="submit" class="btn primary" data-doc-submit disabled>${icon('documents')}上传并保存草稿</button>
          <button type="button" class="plain" data-doc-stop hidden>停止后续上传</button>
        </div>
        <p class="small muted" role="status" tabindex="-1"></p>
        <p class="small" role="alert" tabindex="-1"></p>
      </div>
    </form>
  </div>`
  const root = el.firstElementChild
  const find = selector=>root.querySelector(selector)
  const form = find('form'), controls = form.elements, drop = find('.doc-upload-drop')
  const queue = find('[data-doc-queue]'), submit = find('[data-doc-submit]'), stop = find('[data-doc-stop]')
  const status = find('[role=status]'), alert = find('[role=alert]'), back = find('[data-doc-back]')
  const controller = new AbortController(), {signal} = controller
  const active = ()=>!signal.aborted && root.isConnected
  let rows = [], busy = false, paused = false, sequence = 0

  function pending() {
    return rows.filter(row=>row.state==='ready' || row.state==='error')
  }

  const canLeave = guardEdits(root,()=>{
    if (busy) return '正在上传文件。离开将停止后续上传，当前文件请稍后在列表中核对。确定离开吗？'
    const count = pending().length
    return count ? `还有 ${count} 份文件待上传。离开将清空队列，已归档的文件不受影响。确定离开吗？` : ''
  })

  function update(hasNext=false) {
    const count = pending().length, batch = rows.length>1
    find('[data-doc-count]').textContent = rows.length ? `共 ${rows.length} 份 · 待上传 ${count} 份` : '尚未选择文件'
    find('[data-doc-clear]').hidden = !rows.length
    find('[data-doc-batch]').hidden = !batch
    root.querySelectorAll('[data-single]').forEach(label=>label.hidden=batch)
    form.querySelectorAll('fieldset').forEach(group=>group.disabled=busy)
    back.disabled = busy
    submit.disabled = busy || !count
    stop.hidden = !hasNext
  }

  function changed() {
    controls.authorized.checked = false
    status.textContent = ''
    const invalid = rows.filter(row=>row.state==='invalid').length
    alert.textContent = invalid ? `${invalid} 份文件不符合要求，将跳过。请查看队列中的原因。` : ''
    update()
  }

  function addFiles(files) {
    if (busy || !files.length) return
    for (const file of files) {
      const error = checkFile(file)
      const row = {el:document.createElement('li'), file, number:++sequence,
        state:error?'invalid':'ready', message:error || '待上传'}
      rows.push(row)
      renderRow(row)
      queue.append(row.el)
    }
    changed()
  }

  form.oninput = form.onchange = event=>{
    if (event.target!==controls.authorized) controls.authorized.checked = false
  }
  controls.file.onchange = ()=>{
    addFiles(controls.file.files)
    controls.file.value = ''
  }
  drop.ondragover = event=>{
    event.preventDefault()
    if (!busy) drop.classList.add('dragging')
  }
  drop.ondragleave = ()=>drop.classList.remove('dragging')
  drop.ondrop = event=>{
    event.preventDefault()
    drop.classList.remove('dragging')
    addFiles(event.dataTransfer.files)
  }
  queue.onclick = event=>{
    const button = event.target.closest('button')
    if (!button || busy) return
    const index = rows.findIndex(row=>row.el===button.closest('li'))
    if (index<0) return
    const row = rows[index]
    if (row.id) {
      if (canLeave()) onOpen(row.id)
      return
    }
    rows.splice(index,1)
    row.el.remove()
    if (index===0) controls.title.value = controls.summary.value = ''
    changed()
    const next = rows[index] || rows[index-1]
    const target = next?.el.querySelector('button') || controls.file
    target.focus()
  }
  find('[data-doc-clear]').onclick = ()=>{
    rows = []
    queue.replaceChildren()
    form.reset()
    changed()
    controls.file.focus()
  }
  back.onclick = ()=>{if (!busy && canLeave()) onClose()}
  stop.onclick = ()=>{
    paused = true
    stop.hidden = true
    status.textContent = '当前文件处理完成后，将暂停其余上传。'
  }

  form.onsubmit = async event=>{
    event.preventDefault()
    const batch = pending()
    if (!active() || busy || !batch.length || !controls.authorized.checked || !form.reportValidity()) return
    busy = true
    paused = false
    alert.textContent = ''
    const fields = ['instrument','kind','model','conditions']
    if (rows.length===1) fields.push('title','summary')
    const metadata = fields.map(name=>[name,controls[name].value.trim()])
    for (const [index,row] of batch.entries()) {
      if (!active() || paused) break
      row.state = 'uploading'
      row.message = '上传并提取文字中…'
      renderRow(row)
      update(index+1 < batch.length)
      status.textContent = `正在处理第 ${index+1} 份，共 ${batch.length} 份。请留在本页。`
      const data = new FormData()
      data.set('file',row.file)
      data.set('authorized','true')
      for (const [key,value] of metadata) data.set(key,value)
      try {
        const {document:doc} = await docRequest('/api/documents',{data,signal})
        if (!active()) return
        if (!doc?.id) throw new Error('请在文件列表中核对上传结果。')
        row.id = doc.id
        row.state = 'success'
        row.message = doc.original_available===false ? '已保存草稿，仅保留可提取正文，未保留原件。' : '已保存草稿'
      } catch (error) {
        if (!active()) return
        row.state = error.status===409 ? 'duplicate' : 'error'
        row.id = error.id
        row.message = error.message
        if (![409,413,422].includes(error.status)) paused = true
      }
      renderRow(row)
    }
    if (!active()) return
    busy = false
    controls.authorized.checked = false
    update()
    if (rows.length===1 && rows[0].state==='success') return onOpen(rows[0].id)
    const count = state=>rows.filter(row=>row.state===state).length
    status.textContent = `已保存 ${count('success')} 份，重复 ${count('duplicate')} 份，跳过 ${count('invalid')} 份。`
    if (count('error') || pending().length) {
      alert.textContent = `还有 ${pending().length} 份未完成。请核对队列后重新确认并上传。`
    }
    const result = alert.textContent ? alert : status
    result.focus()
  }
  find('h1').focus()
  return ()=>{
    controller.abort()
    rows = []
    form.reset()
    queue.replaceChildren()
  }
}
