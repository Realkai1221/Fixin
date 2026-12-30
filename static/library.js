import {api, esc, devices, deviceList, icon} from './common.js'

const labels = {approved:'实验室已审核',manual:'手册摘录',question:'公开提问',case:'专业案例',reference:'其他参考',simulation:'仿真'}
const outcomes = {bench:'台架对照',teaching:'教学研究',requester:'提问人确认'}
const authors = {student:'学生自述',course:'课程相关',user:'用户',engineer:'工程师',instructor:'教师',manufacturer:'厂商'}
const pdf = (key,page=1)=>`/manuals/${key}.pdf#page=${page}`
const link = (url,name) => url ? `<a class="sourcelink" target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(name)} ${icon('up')}</a>`:''
const fact = (label,value)=> value ? `<div class="fact"><dt>${label}</dt><dd>${esc(value)}</dd></div>`:''
export function tag(r) {
  const kind = r.kind==='question' && r.author_role==='student' ? '学生提问'
    : r.kind==='reference' && r.author_role==='manufacturer' ? '厂商答疑'
    : r.kind==='manual' && r.instrument==='hall' ? '高校讲义' : labels[r.kind]
  return `<span class="badge ${r.kind}">${kind}</span>`
}
export function record(r, open=false) {
  const who = [authors[r.author_role],outcomes[r.outcome]].filter(Boolean).join(' · ')
  return `<details class="record" ${open?'open':''}>
    <summary><div class="meta">${tag(r)} ${esc(devices[r.instrument].name)} ${r.model?' / '+esc(r.model):''} ${r.image||r.media_status==='image'?icon('image'):''}</div>
      <h3>${esc(r.title)}</h3></summary>
    <div class="record-body">
      <dl>${fact('问题',r.question)}${fact('适用条件',r.conditions)}
      ${fact(r.kind==='question'?'公开讨论摘要':r.kind==='approved'?'解决方法':'资料摘要',r.answer)}
      ${fact('证据与限制',r.evidence || '原文未收录可确认的复测结果。')}
      ${fact('出处', [r.source_title,r.page].filter(Boolean).join(' · '))}
      ${fact(who || '来源说明', r.role_basis || who)}</dl>
      ${r.image?`<figure><a href="${esc(r.image)}" target="_blank" rel="noopener"><img src="${esc(r.image)}" alt="${esc(r.media_kind)}" loading="lazy"></a><figcaption>${esc(r.media_kind)} · 原始资料附图</figcaption></figure>`:''}
      <div class="toolbar">${r.pdf_page&&r.local_pdf?link(pdf(r.document||r.instrument,r.pdf_page),'本地 PDF 第 '+r.pdf_page+' 页'):''}
        ${r.pdf_page&&r.source_url?link(r.source_url.split('#')[0]+'#page='+r.pdf_page,'原文 PDF 第 '+r.pdf_page+' 页'):link(r.source_url,'查看原文')}
        ${link(r.comparison_url,'原文对照波形')} ${r.role_url!==r.source_url?link(r.role_url,'身份依据'):''}
        ${link(r.media_url,r.media_status==='unconfirmed'?'附图链接（未核实）':'原始附图')}
      </div>
    </div></details>`
}
export async function renderLibrary(el, filter, use) {
  const {records}=await api('/api/library')
  const kinds={all:'全部资料',student:'学生提问',case:'专业案例',image:'附图资料',approved:'实验室已审核',manual:'手册与讲义',question:'所有公开提问',reference:'其他参考',simulation:'仿真'}
  const match=(r,k)=>k==='all'||k===r.kind||(k==='student'&&r.kind==='question'&&r.author_role==='student')||(k==='image'&&(r.image||r.media_status==='image'))
  el.innerHTML=`<div class="stack">
    <div><h1>资料库</h1><p class="muted">公开资料保留原文与证据说明。实验室审核的共享案例仅登录后可见。</p></div>
    <div class="searchbar">
      <label class="search">${icon('search')}<input type="search" id="term" placeholder="搜索现象、型号或关键词" aria-label="搜索资料"></label>
      <select id="device" aria-label="仪器类别">${deviceList('',true)}</select>
      <select id="kind" aria-label="资料类型">${Object.entries(kinds).map(([k,v])=>`<option value="${k}" ${filter===k?'selected':''}>${v} (${records.filter(r=>match(r,k)).length})</option>`).join('')}</select>
    </div>
    <div class="muted small" id="count" aria-live="polite"></div>
    <div id="results" class="card flush"></div></div>`
  const $=id=>el.querySelector(id)
  function draw(){
    const tokens=$('#term').value.toLowerCase().trim().split(/\s+/)
    const kind=$('#kind').value, key=$('#device').value
    const rows=records.filter(r=>{
      if(!match(r,kind)||(key&&key!==r.instrument))return false
      const text=[r.model,devices[r.instrument].name,r.title,r.question,r.answer,r.conditions,r.source_title,r.evidence,r.keywords].join(' ').toLowerCase()
      return tokens.every(t=>text.includes(t))
    })
    $('#count').textContent=`共 ${rows.length} 条 · 展开条目查看条件和出处`
    $('#results').innerHTML=rows.map(r=>record(r)).join('')||'<p class="empty muted">没有符合条件的记录。</p>'
    $('#results').querySelectorAll('.record-body').forEach((body,i)=>{
      const button=document.createElement('button')
      button.className='btn'
      button.textContent='用此问题排查'
      button.onclick=()=>use(rows[i])
      body.querySelector('.toolbar').append(button)
    })
  }
  el.querySelector('.searchbar').oninput=draw
  draw()
}
export async function renderManuals(el,info) {
  const {records}=await api('/api/library')
  const manuals=records.filter(r=>r.kind==='manual')
  const keyOf=r=>r.document||r.instrument
  const catalog=new Map(manuals.map(r=>[keyOf(r),r]))
  const guides=[...catalog.values()]
  const bookName=key=>catalog.get(key)?.model
  el.innerHTML=`<div class="stack"><div><h1>仪器手册</h1>
    <p class="muted">${info.counts.manuals} 份厂商手册与 ${info.counts.guides} 份高校实验讲义。可搜索条目摘要，点击原文访问发布方网站。</p></div>
    <form class="searchbar"><label class="search">${icon('search')}<input type="search" minlength="2" maxlength="100" placeholder="例如 探头、DMM6500" aria-label="搜索手册" name="q"></label>
    <select aria-label="仪器类别" name="instrument">${deviceList('',true)}</select>
    <button class="btn primary">搜索摘要</button></form><div id="books" class="stack"></div></div>`
  const list=el.querySelector('#books'),form=el.querySelector('form')
  const inScope=r=>!form.instrument.value||form.instrument.value===r.instrument
  function searchLocal(){
    const enabled=guides.some(r=>inScope(r)&&info.pages[keyOf(r)])
    form.querySelector('button').textContent=enabled?'搜索摘要和本地 PDF':'搜索摘要'
    return enabled
  }
  let version=0
  function show(){
    version++
    searchLocal()
    list.innerHTML=guides.filter(inScope).map(r=>`<article class="book card">
        <span class="doc">${icon('manuals')}</span><div><span class="muted small">${devices[r.instrument].name} · ${info.pages[keyOf(r)]?info.pages[keyOf(r)]+' 页':r.local_pdf?'本地 PDF':'在线原文'}</span>
        <h3>${esc(r.model)}</h3><p class="muted small">${esc(r.source_title)}</p></div>
        <div class="toolbar">${link(r.source_url,'原文')}${r.local_pdf?link(pdf(keyOf(r)),'打开本地 PDF'):''}</div></article>`).join('')
  }
  form.instrument.onchange=()=>form.q.value.trim().length<2?show():form.requestSubmit()
  form.q.oninput=()=>{if(!form.q.value)show()}
  form.onsubmit=async event=>{
    event.preventDefault()
    if(form.q.value.trim().length<2)return show()
    const id=++version
    const tokens=form.q.value.trim().toLowerCase().split(/\s+/)
    const summaries=manuals.filter(r=>{
      if(!inScope(r))return false
      const text=[r.model,devices[r.instrument].name,r.title,r.question,r.answer,r.conditions,r.source_title,r.evidence,r.keywords].join(' ').toLowerCase()
      return tokens.every(t=>text.includes(t))
    })
    const indexed=searchLocal()
    list.textContent='正在查找…'
    let matches=[],warning=''
    try{
      if(indexed)matches=(await api('/api/manuals/search?'+new URLSearchParams(new FormData(form)))).matches
    }catch(e){warning='本地 PDF 搜索失败，请重试。'}
    if(version!==id)return
    list.innerHTML=`<div class="split"><span>匹配 ${summaries.length} 条摘要${indexed?' · 本地 PDF '+matches.length+' 页':''}</span><button class="btn" id="reset">返回手册</button></div>`
      +(warning?`<p role="alert">${warning}</p>`:'')
      +(summaries.length?`<div class="card flush">${summaries.map(row=>record(row)).join('')}</div>`:'')
      +matches.map(m=>`<article class="card"><h3>${link(pdf(m.document,m.page),bookName(m.document)+' · PDF 第 '+m.page+' 页')}</h3><p lang="en">…${esc(m.preview)}…</p></article>`).join('')
    el.querySelector('#reset').onclick=()=>{form.reset();show()}
  }
  show()
}
