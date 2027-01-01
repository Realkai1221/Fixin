import {guardEdits, deviceList, devices, esc, icon} from './common.js'
import {docStatus, docKinds, docKindOptions, docSize, docDate, docRequest, docFold} from './document-utils.js'

const actions = {upload:'归档文件', edit:'保存草稿', approve:'审核发布', withdraw:'撤回发布'}
const success = {edit:'草稿已保存。', approve:'已发布到登录成员的资料库。', withdraw:'已撤回。修改并保存草稿后可重新审核。'}

function history(doc) {
  return [...doc.history].reverse().map(event => `
    <li><div class="toolbar"><strong>${esc(actions[event.action])}</strong>
      <span class="muted">版本 ${esc(event.revision)}</span></div>
      <div class="muted">${esc(event.actor)} · ${esc(docDate(event.at))}</div>
      ${event.reason ? `<p class="pre">${esc(event.reason)}</p>` : ''}
    </li>`).join('')
}

function source(doc) {
  return `<aside class="card stack" aria-label="文件记录">
    <div><div class="meta">${icon('paper')} 文件记录 · 仅工程师和管理员可见</div>
      <h2>${esc(doc.filename)}</h2></div>
    <div class="muted small">
      ${esc(doc.format.toUpperCase())} · ${esc(docSize(doc.size))}
      ${doc.pages ? ' · '+esc(doc.pages)+' 页' : ''} · 已提取 ${esc(doc.chars.toLocaleString('zh-CN'))} 字
      ${doc.truncated ? '<p>提取内容已截断，请核对完整来源。</p>' : ''}
    </div>
    <p data-doc-notice class="small"></p>
    <div class="toolbar">
      <button class="btn" type="button" data-doc-preview aria-controls="doc-text" aria-expanded="false">预览提取文本</button>
      <span data-doc-download></span>
    </div>
    <p class="muted small" data-doc-caution>下载前请核对来源，打开原件时请保持宏关闭。</p>
    <p data-preview-error role="alert"></p>
    <form data-doc-find hidden autocomplete="off" role="search" aria-label="查找提取文本">
      <input name="term" type="search" maxlength="100" placeholder="查找正文" aria-label="查找正文">
      <button class="btn">下一处</button>
      <span class="small muted" role="status"></span>
    </form>
    <textarea id="doc-text" aria-label="提取文本" hidden readonly spellcheck="false" dir="auto"></textarea>
    <details class="small"><summary>文件校验值</summary><p>SHA-256</p><code>${esc(doc.digest)}</code></details>
    <details class="small"><summary>变更记录</summary><ol data-doc-history></ol></details>
  </aside>`
}

function field(name, label, value, max, rows=0, hint='') {
  const attrs = `name="${name}" maxlength="${max}" placeholder="${hint}"`
  return `<label class="field">${label}${rows || /[\n\r]/.test(value) ?
    `<textarea ${attrs} rows="${rows || 2}">${esc(value)}</textarea>` :
    `<input ${attrs} value="${esc(value)}">`}</label>`
}

function highlight(item={}) {
  return `<div data-highlight role="group" class="stack">
    <div class="split"><strong></strong><button class="plain" type="button" data-doc-remove>${icon('close')} 移除</button></div>
    ${field('question','问题',item.question,400,2)}
    ${field('answer','回答',item.answer,2000,3)}
    ${field('page','页码或章节（选填）',item.page,100)}
  </div>`
}

function edit(doc) {
  return `<form id="doc-edit" data-doc-edit method="post" autocomplete="off" class="stack">
    <h2>整理资料</h2>
    <p class="muted small">发布前，请填写标题、型号和适用条件，并提供摘要或至少一组完整问答。请用自己的话归纳原文。</p>
    <div class="pair">
      <label class="field">仪器类别<select name="instrument" required>${deviceList(doc.instrument)}</select></label>
      <label class="field">文件类型<select name="kind" required>${docKindOptions(doc.kind)}</select></label>
    </div>
    ${field('title','资料标题',doc.title,200)}
    ${field('model','适用型号',doc.model,200,0,'其他仪器请填写完整名称和型号')}
    ${field('conditions','适用条件',doc.conditions,1000,2,'实验设置、环境和使用限制')}
    ${field('summary','资料摘要',doc.summary,2000,4)}
    <section class="stack">
      <h3>重点问答 <span class="small muted" data-doc-count></span></h3>
      <div data-highlights class="stack">${doc.highlights.map(highlight).join('')}</div>
      <button type="button" class="plain" data-doc-add>${icon('plus')} 添加问答</button>
    </section>
    <div class="toolbar"><button class="btn primary" data-doc-save type="submit">保存草稿</button>
      <span class="muted small" data-doc-unsaved></span></div>
  </form>
  ${doc.status === 'withdrawn' ?
    '<p class="scope-note">资料已撤回。保存为草稿后可重新审核发布。</p>' :
    `<form data-doc-publish method="post" class="stack" autocomplete="off">
      <h3>审核发布</h3>
      <p class="muted small">登录成员可检索已发布的标题、适用范围、摘要和问答，作为补充资料。原件、提取文本和变更记录仍仅工程师和管理员可见。</p>
      <label class="check"><input required type="checkbox" name="authorized" data-doc-authorize>
        我已核对原文和适用范围，确认有权分享上述内容，且已去除敏感信息。</label>
      <div><button type="submit" class="btn" data-doc-approve>${icon('shield')} 审核发布</button></div>
    </form>`}`
}

function published(doc) {
  const facts = [['仪器类别', devices[doc.instrument]?.name], ['文件类型', docKinds[doc.kind]], ['适用型号', doc.model],
    ['适用条件', doc.conditions], ['资料摘要', doc.summary]]
  return `<h2>已发布内容</h2>
    <dl>${facts.filter(([,value])=>value).map(([label,value])=>
      `<div class="fact"><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>
    ${doc.highlights.map(item => `
      <section data-highlight><h3 class="pre">${esc(item.question)}</h3>
        <p class="pre">${esc(item.answer)}</p><p class="muted small">${esc(item.page)}</p></section>`).join('')}
    <form class="stack" data-doc-retire method="post" autocomplete="off">
      <h3>撤回发布</h3>
      <p class="muted small">撤回后，成员将无法再检索这些内容。工程师仍可查看文件记录，修订后可重新审核发布。</p>
      <label class="field">撤回原因<textarea required name="reason" maxlength="500" rows="2" data-doc-reason
        placeholder="将记入变更记录，请勿填写个人信息"></textarea></label>
      <div><button class="btn danger" type="submit" data-doc-withdraw>撤回发布</button></div>
    </form>`
}

function fields(form) {
  const read = (node, keys) => Object.fromEntries(keys.map(key => [key, node.querySelector(`[name="${key}"]`).value]))
  return {...read(form,['instrument','kind','title','model','conditions','summary']),
    highlights:[...form.querySelectorAll('[data-highlight]')].map(node=>read(node,['question','answer','page']))}
}

export function renderDocumentReview(el, {document:detail, query='', onChange, onClose}) {
  let doc=detail, original='', busy=false
  const path='/api/documents/'+encodeURIComponent(doc.id)
  const controller=new AbortController()
  const {signal}=controller
  el.innerHTML=`<div class="doc-review stack" spellcheck="false">
    <header class="split"><button class="plain" data-doc-back type="button">${icon('arrow')} 返回文件列表</button>
      <div class="toolbar" data-doc-status></div></header>
    <h1 tabindex="-1"></h1>
    <div class="doc-review-grid">${source(doc)}
      <div class="card stack">
        <fieldset class="stack" data-doc-main></fieldset>
        <p data-doc-alert role="alert" tabindex="-1"></p>
        <button hidden data-doc-reload class="btn" type="button">重新载入最新版本</button>
        <p data-doc-message role="status" tabindex="-1"></p>
      </div>
    </div>
  </div>`
  const root=el.firstElementChild
  const $=selector=>root.querySelector(selector)
  const main=$('[data-doc-main]'), back=$('[data-doc-back]'), reload=$('[data-doc-reload]')
  const error=$('[data-doc-alert]'), message=$('[data-doc-message]')
  const active=()=>!signal.aborted && root.isConnected
  const hasEdits=()=>doc.status==='published' ? !!$('[data-doc-reason]').value.trim() :
    original!==JSON.stringify(fields($('#doc-edit')))
  const discard=guardEdits(root,()=>{
    if(busy)return '正在处理文件，离开后请重新核对保存结果。确定离开吗？'
    return hasEdits()?'存在未保存的修改，确定要放弃吗？':''
  })
  back.onclick=()=>{ if(!busy && discard()) onClose() }

  const preview=$('[data-doc-preview]'), text=$('#doc-text')
  const find=$('[data-doc-find]'), term=find.elements.term, found=find.querySelector('[role=status]')
  let index='', position=0
  term.value=query
  term.oninput=()=>{position=0;found.textContent=''}
  function locate(){
    const q=docFold(term.value.trim())
    if(!q){term.focus();return}
    let start=index.indexOf(q,position)
    const wrapped=start<0 && position>0
    if(wrapped)start=index.indexOf(q)
    if(start<0){found.textContent='提取文本中没有匹配结果。';return}
    position=start+q.length
    found.textContent=wrapped?'已从开头继续查找。':'已在正文中选中匹配文字。'
    text.focus()
    text.setSelectionRange(start,position)
  }
  find.onsubmit=event=>{event.preventDefault();locate()}
  preview.onclick=async()=>{
    const warning=$('[data-preview-error]')
    warning.textContent=''
    if(text.hidden && !text.value) {
      preview.disabled=true
      preview.textContent='正在加载…'
      try {
        const result=await docRequest(path+'/preview',{signal})
        if(!active())return
        text.value=result.text || '没有可预览的提取文本。'
        index=result.text?docFold(text.value):''
      } catch(e) {
        if(active())warning.textContent=e.message
        return
      } finally {
        preview.disabled=false
        preview.textContent='预览提取文本'
      }
    }
    text.hidden=!text.hidden
    find.hidden=text.hidden || !index
    if(!find.hidden && !position && term.value)locate()
    preview.setAttribute('aria-expanded',String(!text.hidden))
    preview.textContent=text.hidden?'预览提取文本':'收起文本'
  }

  function countItems() {
    const entries=main.querySelectorAll('[data-highlight]')
    entries.forEach((node,index)=>{
      const label='问答 '+(index+1)
      node.setAttribute('aria-label',label)
      node.querySelector('strong').textContent=label
      node.querySelector('[data-doc-remove]').setAttribute('aria-label','移除'+label)
    })
    $('[data-doc-count]').textContent=entries.length+' / 12'
    $('[data-doc-add]').hidden=entries.length>=12
  }

  function changed() {
    message.textContent=''
    if(doc.status==='published')return
    const dirty=hasEdits()
    $('[data-doc-unsaved]').textContent=dirty?'修改尚未保存':''
    if(doc.status==='draft'){
      const check=$('[data-doc-authorize]')
      check.checked=false
      check.disabled=dirty
      $('[data-doc-approve]').disabled=dirty
    }
  }

  function draw() {
    const missing=doc.original_available===false
    const notice=$('[data-doc-notice]')
    notice.classList.toggle('doc-review-missing',missing)
    notice.textContent=doc.notice || (missing ? '当前无法下载原件。' : '')
    $('[data-doc-caution]').hidden=missing
    $('[data-doc-download]').innerHTML=missing?'':`<a href="${esc(path)}/download" download class="plain">下载原件</a>`
    $('h1').textContent=doc.title || '未命名资料'
    $('[data-doc-status]').innerHTML=`${docStatus(doc.status)}
      <span class="small muted">版本 ${esc(doc.revision)} · ${esc(docDate(doc.updated_at))}</span>`
    $('[data-doc-history]').innerHTML=history(doc)
    main.parentElement.append(message)
    main.innerHTML=doc.status==='published'?published(doc):edit(doc)
    if(doc.status!=='published'){
      countItems()
      original=JSON.stringify(fields($('#doc-edit')))
    }
  }

  main.oninput=event=>{ if(!event.target.matches('[data-doc-authorize]'))changed() }
  main.onclick=event=>{
    const add=event.target.closest('[data-doc-add]'), remove=event.target.closest('[data-doc-remove]')
    if(busy || (!add && !remove))return
    const items=$('[data-highlights]')
    if(add && items.childElementCount<12)items.insertAdjacentHTML('beforeend',highlight())
    if(remove)remove.closest('[data-highlight]').remove()
    countItems()
    changed()
    if(remove)$('[data-doc-add]').focus()
    else items.lastElementChild.querySelector('textarea').focus()
  }

  async function update(action, payload) {
    if(busy || !active())return
    busy=main.disabled=back.disabled=reload.disabled=true
    error.textContent=''
    message.textContent='正在处理…'
    try {
      const data=action ? {action,revision:doc.revision,...payload} : undefined
      const result=await docRequest(path,{data,signal})
      if(!active())return
      doc=result.document
      draw()
      reload.hidden=true
      if(action==='edit')$('[data-doc-save]').after(message)
      message.textContent=success[action] || '已载入最新版本。'
      onChange(doc)
    }catch(e){
      if(!active())return
      message.textContent=''
      error.textContent=e.message
      if(e.status===409)reload.hidden=false
      error.focus()
      return
    }finally{
      busy=main.disabled=back.disabled=reload.disabled=false
    }
    if(action==='edit')$('[data-doc-save]').focus({preventScroll:true})
    else message.focus()
  }

  main.onsubmit=event=>{
    event.preventDefault()
    const form=event.target
    if(form.matches('[data-doc-edit]'))update('edit',{fields:fields(form)})
    if(form.matches('[data-doc-publish]')){
      // Autofill can change fields without firing an input event.
      if(hasEdits()){
        changed()
        error.textContent='内容已变动，请先保存草稿并重新核对。'
        error.focus()
      } else if($('[data-doc-authorize]').checked)update('approve',{authorized:true})
    }
    if(form.matches('[data-doc-retire]')){
      const reason=$('[data-doc-reason]')
      if(!reason.value.trim()){
        error.textContent='请填写撤回原因。'
        reason.focus()
      } else update('withdraw',{reason:reason.value.trim()})
    }
  }
  reload.onclick=()=>{if(discard())update()}
  draw()
  $('h1').focus({preventScroll:true})
  return ()=>controller.abort()
}
