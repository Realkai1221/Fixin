import {api, esc, devices, deviceList, icon} from './common.js'
import {trustHTML, tierName} from './trust.js'

const labels = {approved:'实验室已审核',manual:'手册摘录',question:'公开提问',case:'专业案例',reference:'其他参考',simulation:'仿真',curated:'收藏链接',document:'文件摘要'}
const origins = {manual:'手册',paper:'文献',web:'网页',note:'笔记',other:'其他'}
const tiers = {1:'一级',2:'二级',3:'三级',none:'未分级'}
const outcomes = {bench:'台架对照',teaching:'教学研究',requester:'提问人确认'}
const authors = {student:'学生自述',course:'课程相关',user:'用户',engineer:'工程师',instructor:'教师',manufacturer:'厂商'}
const pdf = (key,page=1)=>`/manuals/${key}.pdf#page=${page}`
function link(url,name,showHost=false) {
  if(typeof url!=='string'||!url)return ''
  if(showHost||!/^\/manuals\/[\w-]+\.pdf#page=\d+$/.test(url)){
    if(!/^https:\/\//i.test(url)||/[\s\\]/.test(url))return ''
    try {
      const parsed=new URL(url)
      if(parsed.username||parsed.password)return ''
      if(showHost)name+=' · '+parsed.hostname
    }catch{return ''}
  }
  return `<a class="sourcelink" target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(name)} ${icon('up')}</a>`
}
const fact = (label,value)=> value ? `<div class="fact"><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`:''
const imageOf = r => r.kind!=='document'&&/^\/evidence\/[\w.-]+\.(png|jpe?g|webp)$/i.test(r.image)?r.image:''
function recordLinks(r) {
  if(r.kind==='document')return '<span class="muted small">此处仅展示审核后的摘要与问答，原件由工程师管理。</span>'
  if(r.kind==='curated')return link(r.source_url,'查看原文',true)
  return `${r.pdf_page&&r.local_pdf?link(pdf(r.document||r.instrument,r.pdf_page),'本地 PDF 第 '+r.pdf_page+' 页'):''}
    ${r.pdf_page&&r.source_url?link(r.source_url.split('#')[0]+'#page='+r.pdf_page,'原文 PDF 第 '+r.pdf_page+' 页'):link(r.source_url,'查看原文')}
    ${link(r.comparison_url,'原文对照波形')} ${r.role_url!==r.source_url?link(r.role_url,'身份依据'):''}
    ${link(r.media_url,r.media_status==='unconfirmed'?'附图链接（未核实）':'原始附图')}`
}
export function tag(r) {
  const key=Object.hasOwn(labels,r.kind)?r.kind:'reference'
  const kind = r.kind==='question' && r.author_role==='student' ? '学生提问'
    : r.kind==='reference' && r.author_role==='manufacturer' ? (r.trust?.tier===1?'厂商发布':'厂商员工回复')
    : r.kind==='manual' && r.instrument==='hall' ? '高校讲义' : labels[key]
  return `<span class="badge ${key}">${kind}</span>`
}
export function record(r, open=false) {
  const who = [authors[r.author_role],outcomes[r.outcome]].filter(Boolean).join(' · ')
  const image=imageOf(r)
  const supplemental=r.kind==='curated'||r.kind==='document'
  const origin=supplemental&&Object.hasOwn(origins,r.origin)?origins[r.origin]:''
  return `<details class="record" ${open?'open':''}>
    <summary><div class="meta">${tag(r)} ${trustHTML(r)} ${esc(devices[r.instrument]?.name)} ${r.model?' / '+esc(r.model):''} ${image||r.media_status==='image'?icon('image'):''}</div>
      <h3>${esc(r.title)}</h3></summary>
    <div class="record-body">
      <dl>${fact('问题',r.question)}${fact('适用条件',r.conditions)}
      ${fact(r.kind==='question'?'公开讨论摘要':r.kind==='approved'?'解决方法':'资料摘要',r.answer)}
      ${fact('证据与限制',r.evidence || '此条目暂无可核对的复测记录。')}
      ${fact('复测情况',r.trust?.retest)}
      ${fact('出处', [origin,r.source_title,r.page].filter(Boolean).join(' · '))}
      ${fact('来源分级',r.trust?.reason)}
      ${fact(r.kind==='approved'?'审核说明':who || '来源说明', r.role_basis || who)}</dl>
      ${image?`<figure><a href="${esc(image)}" target="_blank" rel="noopener"><img src="${esc(image)}" alt="${esc(r.media_kind)}" loading="lazy"></a><figcaption>${esc(r.media_kind)} · 原始资料附图</figcaption></figure>`:''}
      <div class="toolbar">${recordLinks(r)}</div>
    </div></details>`
}
function enableQuestions(host,rows,use,feedback){
  host.querySelectorAll('.record-body').forEach((body,i)=>{
    const row=rows[i]
    if(row&&feedback){
      const report=document.createElement('button')
      report.className='plain'
      report.type='button'
      report.dataset.reportUse=''
      report.textContent='反馈使用结果'
      report.onclick=()=>feedback(row)
      body.querySelector('.toolbar').append(report)
    }
    if(!row?.question?.trim()||!use)return
    const button=document.createElement('button')
    button.className='btn'
    button.textContent=['approved','curated','document'].includes(row.kind)?'用此问题排查（仅本机）':'用此问题排查'
    button.onclick=()=>use(row)
    body.querySelector('.toolbar').append(button)
  })
}

const labManual=r=>['document','curated'].includes(r.kind)&&r.origin==='manual'
export async function renderLibrary(el, filter, use, feedback) {
  const {records}=await api('/api/library')
  const kinds={all:'全部资料',student:'学生提问',case:'专业案例',image:'附图资料',approved:'实验室已审核',curated:'收藏链接',document:'文件摘要',manual:'手册与讲义',question:'所有公开提问',reference:'其他参考',simulation:'仿真'}
  const match=(r,k)=>k==='all'||k===r.kind||(k==='manual'&&labManual(r))||
    (k==='student'&&r.kind==='question'&&r.author_role==='student')||(k==='image'&&(imageOf(r)||r.media_status==='image'))
  el.innerHTML=`<div class="stack">
    <div><h1>资料库</h1><p class="muted">实验室分享的案例、收藏链接和文件摘要仅供登录成员查阅。</p>
      <details class="small"><summary>如何理解来源分级？</summary>
        <p>一级包括厂商正式资料和有复测记录的实验室审核案例。二级包括文献、讲义与技术文章。三级包括网页与公开讨论。仿真或来源待核实的资料暂不分级。</p>
        <p>分级只说明来源，不能代表答案准确率。展开条目可核对适用条件、证据和复测情况。</p>
      </details></div>
    <div class="searchbar trust-filters">
      <label class="search">${icon('search')}<input type="search" id="term" placeholder="搜索现象、型号或关键词" aria-label="搜索资料"></label>
      <select id="device" aria-label="仪器类别">${deviceList('',true)}</select>
      <select id="kind" aria-label="资料类型">${Object.entries(kinds).map(([k,v])=>`<option value="${k}" ${filter===k?'selected':''}>${v} (${records.filter(r=>match(r,k)).length})</option>`).join('')}</select>
      <select id="tier" aria-label="来源分级"><option value="">全部级别</option>${Object.entries(tiers).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select>
    </div>
    <div class="muted small" id="count" aria-live="polite"></div>
    <div id="results" class="card flush"></div></div>`
  const $=id=>el.querySelector(id)
  function draw(){
    const tokens=$('#term').value.toLowerCase().trim().split(/\s+/)
    const kind=$('#kind').value, key=$('#device').value, tier=$('#tier').value
    const rows=records.filter(r=>{
      if(!match(r,kind)||(key&&key!==r.instrument)||(tier&&tier!==tierName(r)))return false
      const text=[r.model,devices[r.instrument]?.name,r.title,r.question,r.answer,r.conditions,r.source_title,r.source_url,r.page,r.evidence,r.keywords,origins[r.origin],r.trust?.label].join(' ').toLowerCase()
      return tokens.every(t=>text.includes(t))
    })
    $('#count').textContent=`共 ${rows.length} 条 · 展开条目查看条件和出处`
    $('#results').innerHTML=rows.map(r=>record(r)).join('')||'<p class="empty muted">没有符合条件的记录。</p>'
    enableQuestions($('#results'),rows,use,feedback)
  }
  el.querySelector('.searchbar').oninput=draw
  draw()
}
export async function renderManuals(el,info,use,reviewer=false,feedback) {
  const {records}=await api('/api/library')
  const manuals=records.filter(r=>r.kind==='manual')
  const lab=records.filter(labManual)
  const keyOf=r=>r.document||r.instrument
  const catalog=new Map(manuals.map(r=>[keyOf(r),r]))
  const guides=[...catalog.values()]
  const bookName=key=>catalog.get(key)?.model
  el.innerHTML=`<div class="stack"><div class="split"><div><h1>仪器手册</h1>
    <p class="muted">${info.counts.manuals} 份厂商手册与 ${info.counts.guides} 份高校实验讲义。${lab.length?'另有 '+lab.length+' 条实验室手册摘要与问答。':''}</p></div>
    ${reviewer?'<a class="btn" href="#documents">管理手册与文件</a>':''}</div>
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
    const extra=lab.filter(inScope)
    const books=guides.filter(inScope)
    list.innerHTML=(extra.length?`<h2>实验室手册摘录</h2>
      <div class="card flush">${extra.map(row=>record(row)).join('')}</div>`:'')
      +(extra.length&&books.length?'<h2>内置手册与讲义</h2>':'')
      +books.map(r=>`<article class="book card">
        <span class="doc">${icon('manuals')}</span><div><span class="muted small">${devices[r.instrument].name} · ${info.pages[keyOf(r)]?info.pages[keyOf(r)]+' 页':r.local_pdf?'本地 PDF':'在线原文'}</span>
        <h3>${esc(r.model)}</h3><p class="muted small">${esc(r.source_title)}</p></div>
        <div class="toolbar">${link(r.source_url,'原文')}${r.local_pdf?link(pdf(keyOf(r)),'打开本地 PDF'):''}</div></article>`).join('')
    enableQuestions(list,extra,use,feedback)
    if(!books.length&&!extra.length)list.innerHTML='<p class="muted empty">此类别暂无可查阅的手册。</p>'
  }
  form.instrument.onchange=()=>form.q.value.trim().length<2?show():form.requestSubmit()
  form.q.oninput=()=>{if(!form.q.value)show()}
  form.onsubmit=async event=>{
    event.preventDefault()
    if(form.q.value.trim().length<2)return show()
    const id=++version
    const tokens=form.q.value.trim().toLowerCase().split(/\s+/)
    const summaries=[...lab,...manuals].filter(r=>{
      if(!inScope(r))return false
      const text=[r.model,devices[r.instrument].name,r.title,r.question,r.answer,r.conditions,r.source_title,r.evidence,r.keywords].join(' ').toLowerCase()
      return tokens.every(t=>text.includes(t))
    })
    const indexed=searchLocal()
    list.textContent='正在查找…'
    let matches=[],warning=''
    try{
      if(indexed)matches=(await api('/api/manuals/search',Object.fromEntries(new FormData(form)))).matches
    }catch(e){warning='本地 PDF 搜索失败，请重试。'}
    if(version!==id)return
    list.innerHTML=`<div class="split"><span>匹配 ${summaries.length} 条摘要${indexed?' · 本地 PDF '+matches.length+' 页':''}</span><button class="btn" id="reset">返回手册</button></div>`
      +(warning?`<p role="alert">${warning}</p>`:'')
      +(summaries.length?`<div class="card flush">${summaries.map(row=>record(row)).join('')}</div>`:'')
      +matches.map(m=>`<article class="card"><h3>${link(pdf(m.document,m.page),bookName(m.document)+' · PDF 第 '+m.page+' 页')}</h3><p lang="en">…${esc(m.preview)}…</p></article>`).join('')
    enableQuestions(list,summaries,use,feedback)
    el.querySelector('#reset').onclick=()=>{form.reset();show()}
  }
  show()
}
