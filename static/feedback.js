import {api, devices, esc, icon} from './common.js'

const outcomes={solved:'已解决', partial:'部分解决', unresolved:'未解决'}
const kinds={guide:'排查建议', comparison:'案例对照', refer:'转交建议', library:'直接查阅资料'}
export const feedbackLabel=({outcome,answer_kind})=>[outcomes[outcome],kinds[answer_kind]].filter(Boolean).join(' · ')
const fields=[
  ['context','实验条件与适用范围','记录设置、连接方式和环境条件'],
  ['attempts','已尝试的方法','做过哪些检查？哪些方法无效？'],
  ['solution','有效的步骤','只记录实际有效的操作，暂未解决可留空'],
  ['evidence','复测结果','记录复测条件、预期值与实测值，未复测可留空']
]
const ticketLink=id=>`<a class="btn" href="#tickets/${encodeURIComponent(id)}">查看关联工单 ${icon('arrow')}</a>`

export function mountFeedback(el,{q,answer={},source,user,auth,onTicket}){
  const {feedback_token}=answer
  if((!feedback_token&&!source)||answer.safety_stop||answer.kind==='ask')return el.replaceChildren()
  const {instrument,model}=q
  el.innerHTML=`<form class="card fb-capture" autocomplete="off">
    <fieldset class="stack">
      <div class="split">
        <h2>${source?'这条资料帮你解决问题了吗？':'自助排查解决问题了吗？'}</h2>
        <div class="toolbar" role="radiogroup" aria-label="排查结果">
          ${Object.entries(outcomes).map(([key,label])=>`<label class="btn">
            <input type="radio" name="outcome" value="${key}" required>${label}</label>`).join('')}
        </div>
      </div>
      <div class="stack" data-fb-details hidden>
        ${source?`<label class="field">你实际遇到的问题<textarea name="question" maxlength="4000" rows="2" required>${esc(q.question)}</textarea></label>`:''}
        <p class="muted small">以下内容选填。问题、仪器型号、参考来源和反馈仅本人及审核人员可见。不会附上此前的对话、实验条件、观察摘要或附件。保存前请移除个人信息和未公开的研究内容。</p>
        <div class="fb-fields">${fields.map(([key,label,hint])=>`<label class="field">${label}
          <textarea name="${key}" rows="3" maxlength="2000" placeholder="${hint}"></textarea></label>`).join('')}</div>
        <label class="check"><input name="share" type="checkbox">允许工程师将这条反馈转为工单草稿，审核通过后仅向登录成员共享脱敏摘要。</label>
        <p role="alert"></p>
        <div class="toolbar"><button type="submit" class="btn primary">保存反馈</button>
          <span class="muted small" role="status">${user()?'':'登录后才能保存'}</span></div>
      </div>
    </fieldset>
  </form>`
  const form=el.querySelector('form')
  const controls=form.querySelector('fieldset')
  const submit=form.querySelector('button')
  const status=form.querySelector('[role=status]')
  const error=form.querySelector('[role=alert]')
  let requestId
  form.onchange=()=>{form.querySelector('[data-fb-details]').hidden=false}
  form.onsubmit=async event=>{
    event.preventDefault()
    if(controls.disabled)return
    if(!user())return auth(()=>{
      status.textContent='已登录，请确认后保存。'
      submit.focus()
    })
    const {outcome,context,attempts,solution,evidence}=Object.fromEntries(new FormData(form))
    const question=source?form.elements.question.value.trim():q.question
    if(!question){form.elements.question.focus();return}
    const share=form.elements.share.checked
    error.textContent=''
    controls.disabled=true
    status.textContent='正在保存…'
    try{
      // Reuse the same key after a lost response. Never serialize the full question object.
      requestId??=crypto.randomUUID()
      const {feedback}=await api(source?'/api/feedback/library':'/api/feedback',{
        ...(source?{source_id:source.id}:{feedback_token}),
        request_id:requestId,instrument,model,question,
        outcome,context,attempts,solution,evidence,share
      })
      form.innerHTML=`<div class="split">
        <div role="status" tabindex="-1"><strong>${icon('check')} 已保存反馈 · ${esc(outcomes[feedback.outcome])}</strong>
          <p class="small muted">${feedback.share?'已授权转为草稿，摘要须经审核后才能共享。':'反馈仅本人及审核人员可见。'}
            ${!feedback.ticket_id&&feedback.outcome!=='solved'?'如需工程师跟进，请提交工单。':''}
            <a href="#tickets/feedback">我的反馈</a></p></div>
        ${feedback.ticket_id?ticketLink(feedback.ticket_id):
          '<button type="button" class="btn">将反馈带入工单</button>'}
      </div>`
      form.querySelector('[role=status]').focus()
      if(!feedback.ticket_id)form.querySelector('button').onclick=()=>onTicket({
        question,context,attempts,solution,evidence,feedback_id:feedback.id
      })
    }catch(err){
      error.textContent=err.message
      controls.disabled=false
      status.textContent=''
      submit.focus()
    }
  }
}

function entry(row,mine){
  const device=[devices[row.instrument]?.name,row.model].filter(Boolean).join(' · ')
  const source=[row.source_title,row.source_id].filter(Boolean).join(' · ')
  const time=new Date(row.created_at).toLocaleString('zh-CN',{dateStyle:'medium',timeStyle:'short'})
  const facts=[['回答类型',kinds[row.answer_kind]],['参考来源',source],...fields.map(([key,label])=>[label,row[key]])]
  return `<summary>
    <span class="meta">
      <span class="badge fb-${esc(row.outcome)}">${esc(outcomes[row.outcome])}</span>
      <span class="fb-device">${esc(device)}</span> <time datetime="${esc(row.created_at)}">${esc(time)}</time>
      <span>${row.share?'已授权共享摘要':row.revoked_at?'已撤销共享授权':'未授权共享摘要'}</span>
      ${row.ticket_id?'<span class="badge">已关联工单</span>':''}
    </span>
    <strong class="fb-question">${esc(row.question)}</strong>
  </summary>
  <div class="record-body">
    <dl>${facts.map(([key,value])=>`<div class="fact"><dt>${key}</dt><dd>${esc(value||'未记录')}</dd></div>`).join('')}</dl>
    <div class="toolbar">
      ${row.ticket_id?ticketLink(row.ticket_id):''}
      ${mine&&row.share?'<button type="button" class="btn danger" data-fb-action>撤销共享授权</button>':''}
      ${!mine&&row.share&&!row.ticket_id?'<button type="button" class="btn" data-fb-action>转为工单草稿</button>':''}
      <span role="status" tabindex="-1"></span>
    </div>
    <p role="alert"></p>
  </div>`
}

function bindEntry(details,row,mine){
  details.innerHTML=entry(row,mine)
  const action=details.querySelector('[data-fb-action]')
  if(!action)return
  action.onclick=async()=>{
    if(mine&&!confirm(`确定撤销这条反馈的共享授权吗？${row.ticket_id?'关联工单也将停止共享摘要。已保存的副本不受影响。':''}原始记录仍保留，供本人及审核人员查看。`))return
    action.disabled=true
    const error=details.querySelector('[role=alert]')
    error.textContent=''
    try{
      const result=await api(`/api/feedback/${encodeURIComponent(row.id)}/${mine?'revoke-share':'draft'}`,{})
      bindEntry(details,mine?result.feedback:{...row,ticket_id:result.ticket.id},mine)
      const status=details.querySelector('[role=status]')
      status.textContent=mine?'已撤销共享授权。':'已关联工单，请在工单中核对并审核。'
      status.focus()
      if(!mine)details.dispatchEvent(new CustomEvent('fixin-ticket-created',{bubbles:true}))
    }catch(err){
      action.disabled=false
      error.textContent=err.message
    }
  }
}

function list(el,mine,solvedOnly=false){
  const limit=mine?5:20
  el.innerHTML=`<section class="fb-list stack">
    ${mine?'':'<div><h2>自助排查反馈</h2><p class="small muted">结果由用户报告。转为工单草稿后，仍需核实适用范围、实际步骤和复测证据，并在审核前脱敏。</p></div>'}
    <div class="split">
      <div class="toolbar" role="group" aria-label="排查结果筛选" ${mine?'hidden':''}></div>
      <span class="small muted" role="status" tabindex="-1"></span>
      <button type="button" class="plain" data-fb-refresh>刷新</button>
    </div>
    <p role="alert"></p>
    <div data-fb-rows></div>
    <div class="toolbar" data-fb-pages hidden>
      <button type="button" class="btn" data-fb-prev>上一页</button>
      <span class="small muted"></span>
      <button type="button" class="btn" data-fb-next>下一页</button>
    </div>
  </section>`
  const panel=el.querySelector('.fb-list')
  const filters=panel.querySelector('[role=group]')
  const status=panel.querySelector('[role=status]')
  const error=panel.querySelector('[role=alert]')
  const rows=panel.querySelector('[data-fb-rows]')
  const pages=panel.querySelector('[data-fb-pages]')
  const refresh=panel.querySelector('[data-fb-refresh]')
  let offset=0,outcome=solvedOnly?'solved':''
  async function load(focus=false){
    refresh.disabled=true
    rows.replaceChildren()
    pages.hidden=true
    filters.replaceChildren()
    error.textContent=''
    status.textContent='正在读取反馈…'
    const params=new URLSearchParams({offset,limit})
    if(outcome)params.set('outcome',outcome)
    try{
      const {items,total,counts}=await api(`/api/feedback${mine?'/mine':''}?${params}`)
      if(!mine){
        const all=counts.solved+counts.partial+counts.unresolved
        filters.innerHTML=Object.entries({'':'全部',...outcomes}).map(([key,label])=>
          `<button type="button" class="btn" data-fb-filter="${key}" aria-pressed="${outcome===key}">${label} ${esc(key?counts[key]:all)}</button>`).join('')
        for(const button of filters.querySelectorAll('button'))button.onclick=()=>{
          outcome=button.dataset.fbFilter
          offset=0
          load(true)
        }
      }
      status.textContent=total?`共 ${total} 条反馈`:'暂无符合条件的反馈'
      rows.hidden=!items.length
      rows.className='card flush'
      for(const row of items){
        const details=document.createElement('details')
        details.className='record'
        bindEntry(details,row,mine)
        rows.append(details)
      }
      pages.hidden=total<=limit
      pages.querySelector('span').textContent=`第 ${offset/limit+1} / ${Math.ceil(total/limit)} 页`
      pages.querySelector('[data-fb-prev]').disabled=offset===0
      pages.querySelector('[data-fb-next]').disabled=offset+limit>=total
      if(focus)status.focus()
    }catch(err){
      status.textContent=''
      error.textContent=err.message
    }finally{
      refresh.disabled=false
    }
  }
  refresh.onclick=()=>load(true)
  panel.querySelector('[data-fb-prev]').onclick=()=>{offset-=limit;load(true)}
  panel.querySelector('[data-fb-next]').onclick=()=>{offset+=limit;load(true)}
  return load()
}

export const renderFeedbackDesk=(el,{solvedOnly=false}={})=>list(el,false,solvedOnly)
export const renderMyFeedback=el=>list(el,true)
