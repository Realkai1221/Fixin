import {esc,icon} from './common.js'

const kinds={paper:{tier:2,title:'二级 · 学术文献'},web:{tier:3,title:'三级 · 网络资料'}}
const examples={
  awg:['waveform generator','impedance matching'],
  scope:['oscilloscope probe','probe compensation'],
  dmm:['digital multimeter','resistance measurement'],
  hall:['Hall effect','Hall voltage'],
  michelson:['Michelson interferometer','fringe visibility']
}

async function request(path,signal,body){
  const timeout=AbortSignal.timeout(20000)
  let response
  try{
    response=await fetch(path,{signal:AbortSignal.any([signal,timeout]),cache:'no-store',redirect:'error',
      ...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})})
  }catch{
    throw new Error(timeout.aborted?'检索超时，请稍后重试。':'无法连接 Fixin，请检查网络后重试。')
  }
  const data=await response.json().catch(()=>null)
  if(!response.ok){
    const fallback=response.status===429?'检索次数已达上限，请稍后再试或切换检索来源。':'检索服务暂不可用，请稍后重试。'
    throw new Error(typeof data?.detail==='string' && data.detail?data.detail:fallback)
  }
  if(!data)throw new Error('检索服务返回的数据不完整，请稍后重试。')
  return data
}

// Treat all provider metadata as untrusted, including titles and external links.
function hit(row,source){
  if(row?.origin!==source.kind || row.tier!==kinds[source.kind].tier || typeof row.title!=='string' || !row.title.trim())return null
  if(typeof row.url!=='string' || row.url.length>2048 || !row.url.startsWith('https://') || /[\\\s\p{C}]/u.test(row.url))return null
  let url
  try{url=new URL(row.url)}catch{return null}
  if(url.protocol!=='https:' || url.username || url.password || url.port ||
    !/^(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z][a-z0-9-]{1,62}$/.test(url.hostname) ||
    /\.(local|localhost|internal|lan)$/.test(url.hostname))return null
  const item={origin:row.origin,tier:row.tier,provider:source.name,title:row.title,url:url.href}
  for(const key of ['year','authors','venue','doi']){
    if(typeof row[key]==='string' && row[key].trim())item[key]=row[key]
  }
  const displayOnly=source.id==='brave' || row.display_only===true || /brave/i.test(row.provider)
  return {item,domain:url.hostname,displayOnly}
}

export function renderResearch(el,{question,user,onTicket,onSave}={}){
  const currentUser=()=>typeof user==='function'?user():user
  const reviewer=()=>['engineer','admin'].includes(currentUser()?.role)
  const canSave=()=>onSave && reviewer()
  const terms=Object.hasOwn(examples,question?.instrument)?examples[question.instrument]:['oscilloscope probe','Hall effect','Michelson interferometer']
  const lifetime=new AbortController()
  const watch=(node,event,fn)=>node.addEventListener(event,fn,{signal:lifetime.signal})
  let providers=[],kind='paper',pending=null,approved=null,results=[]
  el.innerHTML=`<section class="fx-research" aria-label="文献与网络检索">
    ${question?'':'<div class="intro"><h1>文献与网络检索</h1><p class="muted">按关键词查找公开资料，核对原文后再交给工程师判断。</p></div>'}
    <form class="${question?'':'card'}" autocomplete="off">
      <div class="fx-kinds" role="group" aria-label="来源分类">
        ${Object.entries(kinds).map(([key,k])=>`<button type="button" data-kind="${key}" aria-pressed="${key===kind}" disabled>${icon(key==='paper'?'paper':'search')} ${k.title}</button>`).join('')}
      </div>
      <div class="fx-fields">
        <label class="field">检索来源<select name="provider" disabled></select></label>
        <label class="field">公开关键词<input name="query" type="search" maxlength="160" minlength="2" required spellcheck="false" autocapitalize="off" placeholder="输入至少两个字符，建议使用英文"></label>
      </div>
      <div class="fx-examples small muted">试试${terms.map(term=>`<button type="button" data-example>${term}</button>`).join('')}</div>
      ${reviewer()?'<p class="small muted">工程师可直接前往<a href="#curator">知识管理</a>手动添加重要网页，无需检索或配置 API 密钥。</p>':''}
      <p class="small" aria-live="polite" data-note hidden></p>
      <div class="fx-disclosure">
        <p class="small muted">检索方可能记录关键词，请删去姓名、联系方式、序列号等敏感信息。Fixin 不会附上对话或实验数据。</p>
        <label class="check"><input type="checkbox" name="consent" disabled>
          <span>同意本次向 <strong data-destination></strong> 发送 <bdi data-preview></bdi></span></label>
      </div>
      <div class="toolbar">
        <button type="submit" class="btn primary" disabled>${icon('search')} 联网检索</button>
        <button type="button" class="btn" data-retry hidden>重新加载来源</button>
        <span class="small muted" role="status"></span>
      </div>
      <p role="alert"></p>
    </form>
    <div class="fx-results"></div>
  </section>`
  const root=el.firstElementChild
  const find=selector=>root.querySelector(selector)
  const {query,provider,consent}=find('form').elements
  const submit=find('[type=submit]'),retry=find('[data-retry]'),status=find('[role=status]'),error=find('[role=alert]')
  const output=find('.fx-results'),note=find('[data-note]'),buttons=root.querySelectorAll('[data-kind]')
  const active=()=>!lifetime.signal.aborted && root.parentElement===el
  const selected=()=>providers.find(p=>p.kind===kind && p.id===provider.value)
  const enabled=p=>p?.available===true && (p.id!=='brave'||!!currentUser())
  const text=()=>query.value.trim()
  const signature=()=>JSON.stringify([kind,provider.value,text()])
  // Catch obvious accidental pastes before even sending to Fixin. The server checks again.
  const sensitive=()=>/@|:\/\/|\bwww\.|(?:\d[ .()-]*){10}|\b(?:password|token|secret|api[-_ ]?key)[:= ]|\b(?:serial(?: number)?|s\/?n)(?:\s*[:=#]|\s+[a-z_-]*\d)|密码|密钥|序列号/iu.test(text().normalize('NFKC'))
  function update(){
    const source=selected()
    const unsafe=sensitive()
    const valid=enabled(source) && [...text()].length>=2 && text().length<=query.maxLength && !unsafe && !pending
    find('[data-destination]').textContent=source?`${source.name}（${source.domain}）`:'所选来源'
    find('[data-preview]').textContent=text()||'〔请先输入关键词〕'
    consent.disabled=!valid
    submit.disabled=!valid || !consent.checked || approved!==signature()
    note.textContent=!providers.length?'':!enabled(source)?source?.reason||'该来源暂不可用，请切换来源或登录。':
      unsafe?'关键词中可能有敏感信息，请移除链接、账号、序列号、长串数字或密钥。':
      source.id==='brave'?'受检索服务条款限制，Brave Search 结果仅供本次查看，不能加入工单或资料库。':''
    note.hidden=!note.textContent
  }
  function reset(){
    pending?.abort()
    pending=null
    approved=null
    consent.checked=false
    results=[]
    output.replaceChildren()
    if(providers.length)status.textContent=error.textContent=''
    update()
  }
  function choose(next){
    kind=next
    for(const button of buttons){
      button.disabled=false
      button.setAttribute('aria-pressed',button.dataset.kind===kind)
    }
    const options=providers.filter(p=>p.kind===kind)
    provider.replaceChildren(...options.map(p=>new Option(p.name+(enabled(p)?'':'（不可用）'),p.id)))
    provider.disabled=!options.length
    const first=options.find(enabled)
    if(first)provider.value=first.id
    reset()
  }
  async function load(){
    retry.hidden=true
    error.textContent=''
    status.textContent='正在加载检索来源…'
    try{
      const data=await request('/api/research/providers',lifetime.signal)
      if(!active())return
      if(!Array.isArray(data.providers) || !data.providers.length ||
        !data.providers.every(p=>p?.name && p.domain && p.id && Object.hasOwn(kinds,p.kind)))
        throw new Error('未能获取检索来源，请稍后重试。')
      providers=data.providers
      if(Number.isInteger(data.max_length) && data.max_length>=2)query.maxLength=Math.min(data.max_length,160)
      choose(providers.find(enabled)?.kind||'paper')
    }catch(e){
      if(!active())return
      retry.hidden=false
      status.textContent=''
      error.textContent=e.message
    }
  }
  function show(data,source){
    if(!Array.isArray(data.results))throw new Error('检索结果格式不完整，请更换来源后重试。')
    results=data.results.map(row=>hit(row,source)).filter(Boolean)
    if(!results.length){
      if(data.results.length)throw new Error('未找到可安全展示的来源链接，请更换检索来源。')
      status.textContent='未找到匹配资料。试试更短的英文关键词，或更换检索来源。'
      return
    }
    const time=new Date(data.retrieved_at)
    status.textContent=[source.name,`${results.length} 条线索`,Number.isNaN(+time)?'':time.toLocaleString('zh-CN')].filter(Boolean).join(' · ')
    output.innerHTML=`<p class="fx-warning small">${icon('shield')} 分级仅表示出处。以下资料未经实验室核实，不能直接作为操作依据，请核对原文、仪器型号和适用条件。</p>
      ${results.map(({item,domain,displayOnly},i)=>`<article class="fx-hit">
        <div class="toolbar small muted"><span class="badge">${kinds[item.origin].title}</span>${esc([item.provider,item.venue,item.year].filter(Boolean).join(' · '))}</div>
        <h3><bdi>${esc(item.title)}</bdi></h3>
        ${item.authors?`<p class="small muted">${esc(item.authors)}</p>`:''}
        ${item.doi?`<p class="small muted">DOI ${esc(item.doi)}</p>`:''}
        <div class="toolbar">
          <a class="sourcelink" data-link href="${esc(item.url)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">查看原文 · ${esc(domain)} ${icon('up')}</a>
          ${displayOnly?'<span class="muted small">仅限本次查看</span>':
            `${onTicket?`<button type="button" class="btn" data-ticket="${i}">${icon('tickets')} 加入工单</button>`:''}
             ${canSave()?`<button type="button" class="btn" data-save="${i}">${icon('bookmark')} 创建待审草稿</button>`:''}`}
        </div>
      </article>`).join('')}`
  }
  watch(output,'click',event=>{
    const button=event.target.closest('button[data-ticket],button[data-save]')
    if(!button || !active())return
    const row=results[button.dataset.ticket??button.dataset.save]
    if(!row || row.displayOnly)return
    if(button.hasAttribute('data-ticket'))onTicket?.({...row.item})
    else if(canSave())onSave({...row.item,...(question?.instrument?{instrument:question.instrument}:{}),...(question?.model?{model:question.model}:{})})
  })
  watch(find('form'),'submit',async event=>{
    event.preventDefault()
    if(!active() || pending || !consent.checked || approved!==signature() || !enabled(selected()))return
    const source=selected()
    const body={query:text(),kind,provider:source.id,consent:true}
    reset()
    const controller=new AbortController()
    pending=controller
    update()
    status.textContent='正在检索…'
    try{
      const data=await request('/api/research',controller.signal,body)
      if(active() && pending===controller)show(data,source)
    }catch(e){
      if(!active() || pending!==controller)return
      status.textContent=''
      error.textContent=e.message
    }finally{
      if(active() && pending===controller){
        pending=null
        update()
      }
    }
  })
  for(const button of buttons)watch(button,'click',()=>{if(button.dataset.kind!==kind)choose(button.dataset.kind)})
  for(const button of root.querySelectorAll('[data-example]'))watch(button,'click',()=>{
    query.value=button.textContent
    reset()
    query.focus()
  })
  watch(provider,'change',reset)
  watch(query,'input',reset)
  watch(consent,'change',()=>{
    approved=consent.checked && !consent.disabled?signature():null
    update()
  })
  watch(retry,'click',load)
  update()
  load()
  return ()=>{
    lifetime.abort()
    pending?.abort()
    results=[]
    root.remove()
  }
}
