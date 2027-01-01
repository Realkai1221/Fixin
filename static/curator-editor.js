import {api, devices, deviceList, esc, guardEdits, icon, notify} from './common.js'

const origins = {paper:'学术文献', web:'网页资料', manual:'仪器手册'}
const states = {active:'使用中', retired:'已停用', draft:'草稿', published:'已发布', withdrawn:'已撤回'}
const actions = {create:'新建草稿', edit:'保存草稿', approve:'审核发布', withdraw:'撤回', retire:'停用', restore:'恢复'}
const transition = {draft:'approve', published:'withdraw', active:'retire', retired:'restore'}
const saved = {draft:'草稿已保存。', published:'已发布为补充资料。', withdrawn:'资料已撤回。', retired:'条目已停用。', active:'条目已恢复。'}
const warnings = {
  approve:'发布后，仅登录用户可检索这条补充资料。审核仅确认出处和适用范围，不能代替操作规程或现场复测。',
  withdraw:'撤回后，用户将无法检索此资料。工程师可以修订草稿，重新审核发布。',
  retire:'停用后，资料库和排查问答都将排除此条目。工程师仍可查看并恢复。',
  restore:'恢复后，资料库和排查问答将重新使用此条目。请先核实此前的停用原因已消除。'
}

const hidden = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/
const privateParam = /[?&#;](?:[\w-]*(?:token|secret|signature|password)|(?:api[-_]?)?key|pwd|sig|auth|session(?:id)?|code)\s*=/i
const displayOnly = provider=>/brave/i.test(String(provider || '').normalize('NFKC'))

function sourceLink(value) {
  const text = String(value || '').trim()
  if (!/^https:\/\/[^/]/i.test(text) || /[\s\\]/.test(text)) return ''
  let url, decoded
  try {
    url = new URL(text)
    decoded = decodeURIComponent(text).normalize('NFKC')
  } catch { return '' }
  const host = url.hostname
  if (url.username || url.password || url.port || text.split('/')[2].includes('@') ||
      hidden.test(decoded) || /[\r\n\t]/.test(decoded) || privateParam.test(decoded) ||
      !/\.[a-z]{2,}$/i.test(host) || host.length>253 || /\.(localhost|local|internal|lan|home|onion|arpa)$/i.test(host) ||
      host.split('.').some(label=>!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(label))) return ''
  return `<a class="ce-source" href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">
    <span>核对原文 · ${esc(url.host)}</span> ${icon('up')}</a>`
}

function details(r) {
  const key = r.document || r.instrument
  const local = r.local_pdf && /^[\w-]+$/.test(key) && Number.isInteger(r.pdf_page) && r.pdf_page>0
    ? `<a class="ce-source" href="/manuals/${key}.pdf#page=${r.pdf_page}" target="_blank" rel="noopener noreferrer">
        本地手册 · 第 ${r.pdf_page} 页 ${icon('up')}</a>` : ''
  const facts = [
    ['仪器', [devices[r.instrument]?.name,r.model].filter(Boolean).join(' · ')],
    ['问题',r.question], ['适用条件',r.conditions], ['资料摘要',r.answer], ['证据与局限',r.evidence],
    ['出处',[origins[r.origin],r.source_title,r.page].filter(Boolean).join(' · ')],
    ['来源说明',r.role_basis], ['关键词',r.keywords],
    ['证据分级',[r.trust?.label,r.trust?.reason].filter(Boolean).join(' · ')]
  ]
  return `<div class="stack">
    <h2>${esc(r.title)}</h2>
    <dl>${facts.filter(([,v])=>v).map(([name,value])=>
      `<div class="fact"><dt>${name}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>
    <div class="toolbar">${sourceLink(r.source_url || r.url)}${local}</div>
  </div>`
}

function history(row) {
  const items = [...(row.history || [])].reverse().map(event=>{
    const date = new Date(event.at)
    const time = Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN') : event.at
    return `<li>
      <div class="toolbar"><strong>${esc(actions[event.action])}</strong>
        <span>${esc(event.actor)}</span><span class="muted small">版本 ${esc(event.revision)}</span>
        <time class="muted small" datetime="${esc(event.at)}">${esc(time)}</time>
      </div>
      ${event.reason ? `<p class="pre">${esc(event.reason)}</p>` : ''}
    </li>`
  })
  return `<section class="ce-history"><h3>变更记录</h3>${items.length ?
    `<ol>${items.join('')}</ol>` : '<p class="small muted">此条目尚无变更。</p>'}</section>`
}

function draftForm(data) {
  const required = '<span class="ce-required">必填</span>'
  const field = (key,label,limit,hint='',rows=0,attrs='')=>{
    const mandatory = key==='title' || key==='url'
    const props = `name="${key}" maxlength="${limit}" placeholder="${hint}" ${mandatory?'required':''} ${attrs}`
    return `<label class="field ${mandatory?'ce-wide':''}">${label}${mandatory?required:''}
      ${rows ? `<textarea rows="${rows}" ${props}>${esc(data[key])}</textarea>`
        : `<input ${props} value="${esc(data[key])}">`}
    </label>`
  }
  return `<form class="ce-draft stack" method="post" autocomplete="off">
    <div class="ce-grid ce-metadata">
      <label class="field">仪器类别${required}<select name="instrument" required>
        <option value="">请选择仪器</option>${deviceList(data.instrument)}</select></label>
      <label class="field">来源类型${required}<select name="origin" required>
        <option value="">请选择来源</option>${Object.entries(origins).map(([key,label])=>
          `<option value="${key}" ${data.origin===key?'selected':''}>${label}</option>`).join('')}</select></label>
      ${field('title','资料标题',400,'填写原文标题')}
      <div class="ce-wide">${field('url','原文链接',2048,'公开的 HTTPS 链接',0,'type="url"')}
        <div class="small" data-source></div></div>
      ${field('provider','来源平台或机构',120)}
      ${field('year','出版年份',4,'四位数字',0,'inputmode="numeric" pattern="[0-9]{4}"')}
      ${field('page','页码或章节',120)}
      ${field('keywords','检索关键词',300,'用空格分隔')}
    </div>
    <div class="ce-fields"><h3>适用范围与核对依据</h3>
      <p class="small muted">可先保存草稿。发布前请补全下方五项，并用自己的话概括原文。请勿填写个人信息、密钥或完整对话。</p>
    </div>
    ${field('model','适用型号',200,'选「其他仪器」时填写完整名称和型号')}
    <div class="ce-grid">
      ${field('question','问题现象',500,'资料能解释什么现象？',3)}
      ${field('conditions','适用条件',1600,'实验设置、环境与限制条件',3)}
      ${field('answer','资料摘要',2000,'原文对该现象的解释',5)}
      ${field('evidence','证据与局限',1200,'列出可核查的依据，注明尚未复测的部分',5)}
    </div>
  </form>`
}

function confirmation(action) {
  const approve = action==='approve'
  const risk = action==='retire' || action==='withdraw'
  return `<form class="stack ce-confirm ${risk?'ce-risk':''}" method="post" autocomplete="off" hidden>
    <p>${warnings[action]}</p>
    ${approve ?
      '<label class="check"><input type="checkbox" required>我已核对原文、型号和证据范围，确认资料已脱敏。</label>' :
      `<label class="field">${actions[action]}原因<textarea name="reason" rows="2" maxlength="500" required
        placeholder="将记入变更记录，请勿填写个人信息"></textarea></label>`}
    <div class="toolbar">
      <button type="submit" class="btn ${risk?'danger':'primary'}">确认${approve?'发布':actions[action]}</button>
      <button type="button" class="plain" data-cancel>取消</button>
    </div>
  </form>`
}

export function renderEditor(el, {row, seed, onClose, onSaved}) {
  const back = `<button class="plain ce-back" type="button">${icon('arrow')}返回列表</button>`
  if (!row && (seed?.display_only === true || displayOnly(seed?.provider))) {
    el.innerHTML = `<section class="card stack">${back}<p role="alert">该来源仅限临时查阅，不能保存。</p></section>`
    el.querySelector('.ce-back').onclick = onClose
    return
  }
  // A search result may prefill bibliographic metadata, never answer or verification text.
  const {instrument,model,origin,title,url,year,provider} = seed || {}
  const initial = row || {instrument,model,origin,title,url,year,provider}
  const status = row?.status
  const action = transition[status]
  const editing = !row || status==='draft' || status==='withdrawn'
  const heading = !row ? '新建补充资料' : status==='withdrawn' ? '修订已撤回资料' : '编辑补充资料'
  const reviewClass = action==='withdraw' || action==='retire' ? 'danger' : 'primary'
  const badge = status==='published' || status==='active' ? 'approved' : ''
  el.innerHTML = `<section class="card stack ce-editor">
    <div class="split">${back}
      ${row ? `<div class="toolbar"><span class="badge ${badge}">${esc(states[status])}</span>
        <span class="muted small">版本 ${esc(row.revision)}</span></div>` : ''}
    </div>
    ${editing ? `<h2>${heading}</h2>${draftForm(initial)}` : details(row)}
    <div class="ce-actions stack">
      <div class="toolbar">
        ${editing ? `<button type="button" class="btn primary" data-save>${icon('edit')}保存草稿</button>` : ''}
        ${action ? `<button type="button" class="btn ${reviewClass}" data-action="${action}" aria-expanded="false">
            ${actions[action]}</button>` : ''}
        <span class="small muted" data-state role="status"></span>
      </div>
      ${action ? confirmation(action) : ''}
      <p role="alert" tabindex="-1"></p>
      <div hidden data-reload><button type="button" class="btn">载入最新版本</button></div>
    </div>
    ${row ? history(row) : ''}
  </section>`
  const root = el.querySelector('.ce-editor')
  const find = selector=>root.querySelector(selector)
  const draft = find('.ce-draft'), review = find('.ce-confirm')
  const save = find('[data-save]'), toggle = find('[data-action]'), reload = find('[data-reload]')
  const state = find('[data-state]'), error = find('[role=alert]')
  const fields = ()=>Object.fromEntries([...new FormData(draft)].map(([k,v])=>[k,v.trim()]))
  const baseline = draft ? JSON.stringify(fields()) : null
  const dirty = ()=>draft && baseline!==JSON.stringify(fields())
  const unsaved = ()=>dirty() || review?.elements.reason?.value.trim()
  let busy = false, stale = false, currentId = row?.id
  guardEdits(root,()=>busy?'正在保存资料，确定要离开吗？':
    unsaved()?'资料尚未保存，确定要放弃修改吗？':'')

  function update() {
    if (busy) return
    if (draft) {
      const changed = dirty()
      save.disabled = stale || (status==='draft' && !changed)
      save.classList.toggle('primary', !save.disabled)
      state.textContent = changed ? '有未保存的修改' : status==='withdrawn' ?
        '保存后将转为草稿，需要重新审核。' : ''
    }
    if (toggle) toggle.disabled = stale || !!dirty()
  }

  function showReview(open) {
    review.hidden = !open
    review.reset()
    toggle.setAttribute('aria-expanded',String(open))
    error.textContent = ''
    if (open) review.querySelector('input,textarea').focus()
  }

  function showError(message) {
    error.textContent = message
    error.focus()
  }

  async function submit(body) {
    if (busy || stale) return
    busy = true
    root.setAttribute('aria-busy','true')
    const controls = root.querySelectorAll('button,input,textarea,select')
    controls.forEach(control=>control.disabled=true)
    state.textContent = '正在保存…'
    let record
    try {
      const path = row ? '/api/curator/'+encodeURIComponent(row.id) : '/api/curator'
      const payload = row ? {...body,revision:row.revision} : body
      record = (await api(path,payload)).record
      if (!root.isConnected) return
      currentId = record.id
      notify(saved[record.status])
      await onSaved(record)
    } catch (e) {
      if (!root.isConnected) return
      stale = !!record || (row && (e.status===409 || /资料已更新|状态已改变/.test(e.message)))
      reload.hidden = !stale
      if (review && stale) showReview(false)
      showError(record ? '已保存，但列表加载失败。请刷新查看最新版本。' : e.message)
    } finally {
      busy = false
      root.removeAttribute('aria-busy')
      controls.forEach(control=>control.disabled=false)
      state.textContent = ''
      update()
    }
  }

  find('.ce-back').onclick = ()=>{
    if (!busy && (!unsaved() || window.confirm('放弃未保存的修改并返回列表？'))) onClose()
  }
  reload.querySelector('button').onclick = async ()=>{
    if (unsaved() && !window.confirm('载入最新版本将放弃未保存的修改。继续吗？')) return
    try {
      const response = await api('/api/curator')
      const latest = response.records.find(item=>item.id===currentId)
      if (!root.isConnected) return
      if (latest) await onSaved(latest,response)
      else onClose()
    } catch (e) { showError(e.message) }
  }

  if (draft) {
    const url = draft.elements.url
    const refreshLink = ()=>find('[data-source]').innerHTML = sourceLink(url.value)
    refreshLink()
    draft.oninput = event=>{
      if (review && !review.hidden) showReview(false)
      event.target.setCustomValidity('')
      if (event.target===url) refreshLink()
      if (!stale) error.textContent = ''
      update()
    }
    save.onclick = ()=>draft.requestSubmit()
    draft.onsubmit = event=>{
      event.preventDefault()
      if (save.disabled) return
      for (const input of draft.elements) {
        if (hidden.test(input.value)) input.setCustomValidity('请移除此项中的隐藏字符。')
        if (input.required && !input.value.trim()) input.setCustomValidity('请填写此项。')
        if (input.maxLength>0 && input.value.length>input.maxLength)
          input.setCustomValidity('请缩短至 '+input.maxLength+' 字以内。')
      }
      if (!sourceLink(url.value)) url.setCustomValidity('请填写不含登录凭据、密钥或访问令牌的公开 HTTPS 链接。')
      if (displayOnly(draft.elements.provider.value))
        draft.elements.provider.setCustomValidity('该来源仅限临时查阅，不能保存。')
      if (draft.reportValidity()) submit(row ? {action:'edit',fields:fields()} : fields())
    }
  }
  if (review) {
    toggle.onclick = ()=>showReview(review.hidden)
    find('[data-cancel]').onclick = ()=>{showReview(false); toggle.focus()}
    review.onsubmit = event=>{
      event.preventDefault()
      if (review.hidden || dirty() || toggle.disabled) return
      const reason = review.elements.reason?.value.trim()
      if (action!=='approve' && !reason) return showError('请填写变更原因。')
      submit(reason ? {action,reason} : {action})
    }
  }
  update()
}
