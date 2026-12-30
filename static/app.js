import {api,esc,icon,notify,devices} from './common.js'
import {renderTickets} from './tickets.js'
import {renderLibrary,renderManuals} from './library.js'
import {renderHelp, observationLines} from './help.js'

const $ = selector=>document.querySelector(selector)
const dialog=$('#dialog')
const roles={admin:'管理员',engineer:'工程师',user:'实验用户'}
let session,info,seed,disposeHelp
const path=()=>location.hash.substring(1).split('/')
const active=()=>path()[0]||'help'

function chrome(){
  const {user}=session,{llm}=info
  const nav={help:'仪器排障',library:'资料库',manuals:'仪器手册',tickets:user&&user.role!=='user'?'工程师工作台':'我的工单'}
  if(user?.role==='admin')nav.team='成员管理'
  const model=llm.available?(llm.external?'外部模型可选':'本地模型已连接'):'本地资料检索'
  $('#side').innerHTML=`<a class="logo" href="#help"><img width="36" height="36" alt="" src="/static/fixin.svg">Fixin</a>
    <nav>${Object.entries(nav).map(([key,label])=>`<a href="#${key}" ${key===active()?'aria-current="page"':''}>${icon(key)}${label}</a>`).join('')}</nav>
    <footer><span><i></i>${model}</span><small>${esc(llm.available?llm.model:'离线模式')} · v${esc(info.version)}</small></footer>`
  const title=nav[active()]||'仪器排障'
  document.title=title+' · Fixin'
  $('#bar').innerHTML=`<div class="crumb">实验室 <span>/</span> <b>${title}</b></div>
    <div class="toolbar">${user?`<span class="account">${icon('user')} ${esc(user.name)} · ${roles[user.role]}</span><button class="btn" id="logout">退出</button>`:
      `<button class="btn" id="login">${icon('user')} ${session.needs_setup?'创建管理员账号':'登录 / 注册'}</button>`}</div>`
  if(user)$('#logout').onclick=async()=>{
    try{await api('/api/logout',{});location.replace(location.pathname)}catch(e){notify(e.message)}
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
function submitTicket(q,notes,answer) {
  if(!session.user)return auth(()=>submitTicket(q,notes,answer))
  const id=crypto.randomUUID()
  const evidence=observationLines(q.observations)
  const context=[q.context,...notes,...evidence].filter(Boolean).join('\n')
  const transcript=answer?`用户：${q.question}\n助手：${answer.title} ${answer.body}\n`:''
  modal('提交工单',`<form id="submitTicket" class="stack">
    <p>${devices[q.instrument].name} · ${esc(q.model||'未填写型号')}</p>
    <strong>${esc(q.question)}</strong>
    ${evidence.length?'<p class="muted small">仅附上已确认的观察摘要。请在提交前删除敏感内容，原文件需另行添加。</p>':''}
    <label class="field">实验条件${evidence.length?'及观察摘要':''}<textarea name="context" rows="${evidence.length?6:2}" maxlength="8000">${esc(context)}</textarea></label>
    <label class="field">原始对话（可粘贴 AI 或工程师对话）<textarea name="transcript" rows="4" maxlength="60000" placeholder="按行填写条件、尝试、修复、复测">${esc(transcript)}</textarea></label>
    <details><summary>补充已尝试的方法、解决步骤与复测结果</summary>
      <div class="stack">${[['attempts','已尝试的方法'],['solution','实际解决步骤'],['evidence','复测结果']].map(([key,label])=>`<label class="field">${label}<textarea name="${key}" rows="2" maxlength="8000"></textarea></label>`).join('')}</div></details>
    <p class="muted small">原始记录仅提交人和审核人员可见。请先去除个人信息和未公开的研究内容。提交后可在工单中添加截图。</p>
    <label class="check"><input type="checkbox" name="share">允许其他登录成员查看经审核的案例摘要</label>
    <div role="alert"></div><button class="btn primary">提交并生成审核草稿</button></form>`)
  const form=$('#submitTicket')
  form.onsubmit=async e=>{
    e.preventDefault()
    if(form.context.value.length>8000){
      form.querySelector('[role=alert]').textContent='实验条件和摘要合计超过 8000 字，请精简后再提交。'
      form.context.focus()
      return
    }
    const btn=form.querySelector('button')
    btn.disabled=true
    btn.textContent='正在整理记录…'
    const data={instrument:q.instrument,model:q.model,question:q.question,request_id:id,
      ...Object.fromEntries(new FormData(form)),share:form.share.checked}
    try{
      const {ticket}=await api('/api/tickets',data)
      dialog.close()
      location.hash='tickets/'+ticket.id
      notify('工单已提交')
    }catch(err){
      form.querySelector('[role=alert]').textContent=err.message
      btn.disabled=false
      btn.textContent='重新提交'
    }
  }
}
async function route(){
  disposeHelp?.()
  disposeHelp=null
  if(dialog.open)dialog.close()
  const el=document.createElement('section')
  $('#main').replaceChildren(el)
  window.scrollTo(0,0)
  try{
    ;[session,info]=await Promise.all([api('/api/me'),api('/api/info')])
    if(!el.isConnected)return
    chrome()
    const [page,id]=path()
    if(page==='library')await renderLibrary(el,id,r=>{
      seed={instrument:r.instrument,model:r.model,question:r.question,context:r.conditions}
      location.hash='help'
    })
    else if(page==='manuals')await renderManuals(el,info)
    else if(page==='tickets'){
      if(session.user)await renderTickets(el,session.user,id)
      else{
        el.innerHTML='<div class="card empty stack"><h1>我的工单</h1><p>登录后可提交实验记录、上传截图，并查看工程师的审核结果。</p><button class="btn primary">登录 / 注册</button></div>'
        el.querySelector('button').onclick=()=>auth()
      }
    }
    else if(page==='team'&&session.user?.role==='admin')await team(el)
    else{disposeHelp=renderHelp(el,info,seed,submitTicket,()=>session.user,auth);seed=null}
  }catch(e){el.innerHTML=`<p role="alert">${esc(e.message)}</p><button id="retry" class="btn">重试</button>`;el.querySelector('#retry').onclick=route}
}
window.addEventListener('hashchange',route)
route()
