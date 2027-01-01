import {api,esc,icon,notify,deviceList,exitWarning} from './common.js'
import {renderTickets} from './tickets.js'
import {renderLibrary,renderManuals} from './library.js'
import {renderHelp,observationLines} from './help.js'
import {renderCurator} from './curator.js'
import {renderDocuments} from './documents.js'
import {renderResearch} from './research.js'
import {mountFeedback} from './feedback.js'

const $ = selector=>document.querySelector(selector)
const dialog=$('#dialog')
const roles={admin:'管理员',engineer:'工程师',user:'实验用户'}
let session,info,seed,reference,dispose
const path=()=>(location.hash.slice(1)||(location.pathname==='/engineer'?'curator':'help')).split('/')
const active=()=>path()[0]||'help'
const reviewer=()=>['admin','engineer'].includes(session.user?.role)
const staffTitles={curator:'知识管理',documents:'手册与文件',tickets:'客户工单',team:'成员管理'}

function chrome(){
  const {user}=session,{llm}=info
  const nav={help:'仪器排障',library:'资料库',manuals:'仪器手册',research:'联网检索'}
  const staff=reviewer()?{...staffTitles,curator:'工程师后台'}:{}
  if(!reviewer())nav.tickets='我的工单'
  if(user?.role!=='admin')delete staff.team
  const links=items=>Object.entries(items).map(([key,label])=>
    `<a href="#${key}" ${key===active()?'aria-current="page"':''}>${icon(key)}${label}</a>`).join('')
  const model=llm.available?(llm.external?'外部模型可选':'本地模型已连接'):'本地资料检索'
  $('#side').innerHTML=`<a class="logo" href="#help"><img width="36" height="36" alt="" src="${new URL('./fixin.svg',import.meta.url)}">Fixin<small>v${esc(info.version)}</small></a>
    <nav aria-label="主导航">${links(nav)}
      ${reviewer()?`<span class="nav-divider" aria-hidden="true"></span>${links(staff)}`:''}</nav>
    <footer><span><i></i>${model}</span><small>${esc(llm.available?llm.model:'检索模式')} · v${esc(info.version)}</small></footer>`
  const title=Object.hasOwn(nav,active())?nav[active()]:(Object.hasOwn(staffTitles,active())?staffTitles[active()]:'仪器排障')
  const backstage=Object.hasOwn(staff,active())
  document.title=title+' · Fixin'
  $('#bar').innerHTML=`<div class="crumb">${backstage?'<a href="#curator">工程师后台</a>':'实验室'} <span>/</span> <b>${esc(title)}</b></div>
    <div class="toolbar">${user?`<span class="account">${icon('user')} ${esc(user.name)} · ${roles[user.role]}</span><button class="btn" id="logout">退出</button>`:
      `<a class="plain staff-entry" href="#curator">工程师入口</a><button class="btn" id="login">${icon('user')} ${session.needs_setup?'创建管理员账号':'登录 / 注册'}</button>`}</div>`
  if(user)$('#logout').onclick=async()=>{
    const warning=exitWarning()
    if(warning&&!confirm(warning))return
    try{
      await api('/api/logout',{})
      dispose?.()
      $('#main').replaceChildren()
      location.replace(location.pathname)
    }catch(e){notify(e.message)}
  }
  else $('#login').onclick=()=>auth()
}
function modal(title,body){
  dialog.innerHTML=`<div class="split"><h2 id="modal-heading">${title}</h2><button class="plain" id="close" aria-label="关闭">${icon('close')}</button></div>${body}`
  $('#close').onclick=()=>dialog.close()
  if(!dialog.open)dialog.showModal()
  dialog.scrollTop=0
}
dialog.onclose=()=>{if(!dialog.open)dialog.replaceChildren()}
function auth(next, create=session.needs_setup){
  const title=create?(session.needs_setup?'创建管理员账号':'注册账号'):'登录 Fixin'
  modal(title,`<form id="auth" class="stack">
    <p class="muted">${session.needs_setup?'首个注册账号负责管理成员和审核工单。后续注册的账号默认为实验用户。':'使用此实验室的本地账号。'}</p>
    <label class="field">账号名称<input required maxlength="48" name="name" autocomplete="username"></label>
    <label class="field">密码<input required minlength="8" maxlength="256" type="password" name="password" autocomplete="${create?'new':'current'}-password" placeholder="至少 8 个字符"></label>
    <div role="alert"></div><button class="btn primary">${title}</button>
    <button type="button" class="plain" id="switch">${create?'已有账号，登录':'注册新账号'}</button></form>`)
  const form=$('#auth')
  form.elements.namedItem('name').focus()
  $('#switch').onclick=()=>auth(next,!create)
  form.onsubmit=async e=>{
    e.preventDefault()
    const button=form.querySelector('button')
    button.disabled=true
    try{
      const data=await api(create?'/api/register':'/api/login',Object.fromEntries(new FormData(form)))
      session={user:data.user,needs_setup:false}
      dialog.close()
      chrome()
      if(next)next()
      else if(active()!=='help')route()
      notify('已登录 · '+roles[data.user.role])
    }catch(err){form.querySelector('[role=alert]').textContent=err.message}
    finally{button.disabled=false}
  }
}
async function team(el){
  const {users}=await api('/api/users')
  el.innerHTML=`<div class="stack"><h1>成员管理</h1><p class="muted">工程师可查看所有工单和附件，审核或撤回案例。角色更改后，该成员需要重新登录。</p>
    <div class="card">${users.map(u=>`<div class="person split"><div>${esc(u.name)} <span class="badge">${roles[u.role]}</span></div>
       ${u.role==='admin'?'':`<button class="btn" data-id="${esc(u.id)}" data-role="${u.role==='user'?'engineer':'user'}">${u.role==='user'?'设为工程师':'设为实验用户'}</button>`}</div>`).join('')}</div></div>`
  for(const button of el.querySelectorAll('button'))button.onclick=async()=>{
    if(!confirm('确定将此成员设为'+roles[button.dataset.role]+'吗？'))return
    try{
      await api('/api/users/'+button.dataset.id,{role:button.dataset.role},'PATCH')
      await team(el)
    }catch(e){notify(e.message)}
  }
}
// A result is a lead for review. Copy metadata only, never a web page or an AI solution.
const viewOnly=item=>item.display_only===true||/brave/i.test(String(item.provider))
function reviewLink(item){
  if(!reviewer()||viewOnly(item))return
  const {origin,provider,title,url,year,instrument,model}=item
  reference={origin,provider,title,url,year,instrument,model,owner:session.user.id}
  location.hash='curator'
}
function linkedTicket(item,q={},notes=[],answer){
  if(viewOnly(item))return
  const citation=`待核对的${item.origin==='paper'?'文献':'网页'} · ${item.title}\n${item.url}`
  submitTicket(q,[...notes,citation],answer)
}

function reportUse(row){
  if(!session.user)return auth(()=>reportUse(row))
  const {instrument,model,question}=row
  modal('反馈资料的使用结果',`<p class="scope-note">${esc(row.title)} · ${esc(model||'型号未指定')}</p>
    <div id="source-feedback"></div>`)
  mountFeedback($('#source-feedback'),{q:{instrument,model,question},source:row,user:()=>session.user,auth,
    onTicket:fields=>submitTicket({instrument,model,question:fields.question},[],null,fields)})
}
const ticketFields=[['attempts','已尝试的方法'],['solution','实际解决步骤'],['evidence','复测结果']]
function submitTicket(q,notes=[],answer,fields={}) {
  if(!session.user)return auth(()=>submitTicket(q,notes,answer,fields))
  const entry=reviewer()&&fields.engineer_entry===true
  const linked=!!fields.feedback_id
  const disabled=linked?'disabled':''
  const id=crypto.randomUUID()
  // A customer may have removed sensitive information when writing feedback.
  const evidence=linked?[]:observationLines(q.observations)
  const context=linked?(fields.context??''):[q.context,...notes,...evidence].filter(Boolean).join('\n')
  const transcript=answer&&!linked?`用户：${q.question}\n助手：${answer.title} ${answer.body}\n`:''
  const expanded=entry||linked||ticketFields.some(([key])=>fields[key])
  modal(entry?'补录已解决案例':'提交工单',`<form id="submitTicket" class="stack">
    ${entry?'<p class="muted small">记录已处理的客户问题。请先去除客户身份、联系方式和未公开数据。保存后可添加附件并审核案例。</p>':''}
    ${linked?'<p class="muted small">已采用反馈中确认的内容。此前的观察、对话与附件不会自动加入工单。请单独确认本次共享范围。</p>':''}
    <div class="pair"><label class="field">仪器类别<select required name="instrument" ${disabled}>
      <option value="">请选择仪器</option>${deviceList(q.instrument)}</select></label>
      <label class="field"><span data-ticket-model>具体型号</span><input name="model" maxlength="200" value="${esc(q.model)}" ${disabled}></label></div>
    <label class="field">${entry?'客户问题':'问题描述'}<textarea name="question" rows="2" maxlength="4000" required ${disabled}>${esc(q.question)}</textarea></label>
    ${evidence.length?'<p class="muted small">仅附上已确认的观察摘要。原文件需在提交后另行添加。</p>':''}
    <label class="field">实验条件${evidence.length?'及观察摘要':''}<textarea name="context" rows="${evidence.length?5:3}" maxlength="8000" placeholder="仪器版本、测量配置、适用条件">${esc(context)}</textarea></label>
    <details ${expanded?'open':''}><summary>已尝试的方法、解决步骤与复测结果</summary>
      <div class="stack">${ticketFields.map(([key,label])=>`<label class="field">${label}<textarea name="${key}" rows="2" maxlength="8000" ${entry&&key==='solution'?'required':''}>${esc(fields[key])}</textarea></label>`).join('')}</div>
    </details>
    ${entry?'<label class="field">客户反馈（仅工单内可见）<textarea name="customer_feedback" rows="2" maxlength="4000" placeholder="客户确认的结果、仍有的疑问"></textarea></label>':''}
    <label class="field">原始对话（选填）<textarea name="transcript" rows="3" maxlength="60000" placeholder="可粘贴已获授权的 AI 或工程师对话">${esc(transcript)}</textarea></label>
    <p class="muted small">原始记录仅提交人和审核人员可见。提交后可在工单内添加截图。共享前请核对授权并删除敏感信息。</p>
    <label class="check"><input type="checkbox" name="share">${entry?'已获客户授权，允许':'允许'}其他登录成员查看经审核的案例摘要</label>
    <div role="alert"></div><button type="submit" class="btn primary">${entry?'保存并生成审核草稿':'提交并生成审核草稿'}</button></form>`)
  const form=$('#submitTicket')
  function adjustModel(){
    const custom=form.instrument.value==='custom'
    form.querySelector('[data-ticket-model]').textContent=custom?'仪器名称和型号':'具体型号'
    form.model.placeholder=custom?'例如 光谱仪 SP-120':'请填写完整型号'
    form.model.required=entry||custom
  }
  adjustModel()
  if(!linked)form.instrument.onchange=()=>{form.model.value='';adjustModel()}
  form.onsubmit=async e=>{
    e.preventDefault()
    const alert=form.querySelector('[role=alert]')
    const data={...Object.fromEntries(new FormData(form)),share:form.share.checked,request_id:id}
    if(linked)Object.assign(data,{instrument:q.instrument,model:q.model,question:q.question,feedback_id:fields.feedback_id})
    if(entry)data.engineer_entry=true
    if(!data.question.trim()){
      alert.textContent='请输入具体问题。'
      form.question.focus()
      return
    }
    if(data.context.length>8000){
      alert.textContent='实验条件和摘要合计超过 8000 字，请精简后再提交。'
      form.context.focus()
      return
    }
    const btn=form.querySelector('[type=submit]')
    btn.disabled=true
    btn.textContent='正在整理记录…'
    try{
      const {ticket}=await api('/api/tickets',data)
      if(!form.isConnected)return
      dialog.close()
      location.hash='tickets/'+ticket.id
      notify(entry?'已保存，等待审核':'工单已提交')
    }catch(err){
      alert.textContent=err.message
      btn.disabled=false
      btn.textContent='重新提交'
    }
  }
}

function requireAccess(el,staffOnly){
  const signed=!!session.user
  const heading=staffOnly?'工程师后台':'我的工单'
  const description=signed?(active()==='team'?'只有管理员可以分配成员角色。':'此功能仅向工程师和管理员开放。请联系本实验室的管理员分配角色。'):
    staffOnly?'登录工程师或管理员账号，管理手册、文件、网页资料和客户案例。':'登录后可提交实验记录、上传截图，并查看工程师的审核结果。'
  el.innerHTML=`<div class="card empty stack"><h1>${heading}</h1><p>${description}</p>
    ${signed?'<a class="btn" href="#help">返回仪器排障</a>':`<button class="btn primary">${session.needs_setup?'创建管理员账号':'登录 / 注册'}</button>`}</div>`
  if(!signed)el.querySelector('button').onclick=()=>auth()
}
async function route(){
  dispose?.()
  dispose=null
  if(dialog.open)dialog.close()
  const el=document.createElement('section')
  $('#main').replaceChildren(el)
  window.scrollTo(0,0)
  try{
    const state=await Promise.all([api('/api/me'),api('/api/info')])
    if(!el.isConnected)return
    ;[session,info]=state
    chrome()
    const [page,id]=path()
    const staffOnly=['curator','documents','team'].includes(page)||(page==='tickets'&&id==='new')
    const item=reference&&reference.owner===session.user?.id?reference:null
    const question=seed
    reference=null
    seed=null
    let cleanup
    function useQuestion(r){
      seed={instrument:r.instrument,model:r.model,question:r.question,context:r.conditions,
        privateSource:['approved','curated','document'].includes(r.kind)}
      location.hash='help'
    }
    if(staffOnly&&(!reviewer()||(page==='team'&&session.user.role!=='admin')))requireAccess(el,true)
    else if(page==='library')await renderLibrary(el,id,useQuestion,reportUse)
    else if(page==='manuals')await renderManuals(el,info,useQuestion,reviewer(),reportUse)
    else if(page==='research')cleanup=renderResearch(el,{user:session.user,info,onTicket:linkedTicket,onSave:reviewLink})
    else if(page==='documents')cleanup=await renderDocuments(el,{user:session.user,info})
    else if(page==='curator')cleanup=await renderCurator(el,{user:session.user,seed:item})
    else if(page==='tickets'){
      if(!session.user)requireAccess(el,false)
      else if(id==='feedback'){
        await renderTickets(el,session.user)
        const mine=el.querySelector('#my-feedback')
        if(mine)mine.open=true
      }
      else if(id==='new'){
        history.replaceState(null,'','#tickets')
        const loading=renderTickets(el,session.user)
        submitTicket({},[],null,{engineer_entry:true})
        await loading
      }
      else await renderTickets(el,session.user,id)
    }
    else if(page==='team')await team(el)
    else cleanup=renderHelp(el,info,question,submitTicket,()=>session.user,auth,linkedTicket,reviewLink)
    if(typeof cleanup==='function'){
      if(el.isConnected)dispose=cleanup
      else cleanup()
    }
  }catch(e){
    el.innerHTML=`<p role="alert">${esc(e.message)}</p><button id="retry" class="btn">重试</button>`
    el.querySelector('#retry').onclick=route
  }
}
window.addEventListener('hashchange',event=>{
  const warning=exitWarning()
  if(warning&&!confirm(warning)){
    history.replaceState(null,'',event.oldURL)
    return
  }
  route()
})
window.addEventListener('beforeunload',event=>{
  if(exitWarning()){
    event.preventDefault()
    event.returnValue=true
  }
})
route()
