import {api,esc,icon,devices,deviceList,notify} from './common.js'
import {record,tag} from './library.js'

import {mountIntake} from './intake.js'
import {canSpeak,speak,stopSpeech} from './voice.js'
import {reportCard, saveReport} from './report.js'
import {assessmentHTML} from './trust.js'
import {mountFeedback} from './feedback.js'
import {renderResearch} from './research.js'

const origins={image:'图片',series:'测量数据',log:'日志',voice:'语音描述'}
export const observationLines=(items=[])=>items.map(o=>origins[o.source]+' · '+o.summary)

// Illustrative ideal waves only. Neither curve comes from a lab instrument.
function trace(amp) {
  return Array.from({length:337},(_,x)=> (x===0?'M':'L')+x+' '+(74-amp*Math.sin(x*Math.PI/64)).toFixed(2)).join(' ')
}
function preview(){
  return `<div class="scope-screen"><div class="split">
      <b>AWG5000 / 7000</b><span>示意波形</span></div>
    <svg viewBox="0 0 336 148" class="wave" role="img" aria-label="正弦波示例，实测峰峰值为设定的两倍">
      <defs><pattern id="grid" width="21" height="18.5" patternUnits="userSpaceOnUse"><path d="M21 0H0V18.5" stroke="#91c9d2" stroke-opacity=".32" fill="none"/></pattern></defs>
      <rect width="336" height="148" fill="url(#grid)"/>
      <path d="M0 74H336M168 0V148" stroke="#a3dfdf" stroke-opacity=".5" stroke-dasharray="3 4"/>
      <path d="${trace(28)}" fill="none" stroke="#fbc77f" stroke-width="2" stroke-dasharray="6 4"/>
      <path d="${trace(56)}" fill="none" stroke="#71ecd5" stroke-width="2.4"/>
    </svg>
    <div class="legend"><span>设定 <b>2 Vpp</b></span><span>读数 <b>4 Vpp</b></span></div></div>`
}
const topic=(d,key)=>`<button class="topic" data-demo="${key}"><span>${d.name}</span>${d.tag} ${icon('arrow')}</button>`
function examples(){
  return `<section class="example card flush">${preview()}
    <div class="examplebody"><span class="muted small">排障示例 · 信号发生器</span>
    <h2>为什么读数翻倍了？</h2><p>${devices.awg.example}</p>
    <button class="btn" data-demo="awg">试试这个问题 ${icon('arrow')}</button></div></section>`
}
function collection(c){
  return `<div class="section-head split"><h2>从资料库开始</h2><a href="#library">浏览全部 ${icon('arrow')}</a></div>
    <div class="collection">${[
      ['manuals','manuals','仪器手册',c.manuals],['library/student','chat','学生提问',c.students],
      ['library/case','tickets','专业案例',c.professional],['library/image','image','附图资料',c.illustrated]
    ].map(([path,symbol,title,count])=>`<a href="#${path}">${icon(symbol)}<span>${title}</span><strong>${count}</strong></a>`).join('')}</div>`
}
export function renderHelp(el,info,seed,send,user,auth,linkedTicket,reviewLink) {
  const external=info.llm.available&&info.llm.external
  let privateSource=!!seed?.privateSource
  const q=seed?{instrument:seed.instrument,model:seed.model,question:seed.question,context:seed.context}:
    {instrument:'awg',model:devices.awg.model,question:'',context:''}
  const notes=[]
  const $=selector=>el.querySelector(selector)
  let unmount,detachVoice,detachFeedback,detachResearch
  function leave(){
    detachFeedback?.()
    detachFeedback=null
    detachResearch?.()
    detachResearch=null
    unmount?.()
    unmount=null
    detachVoice?.()
    detachVoice=null
    stopSpeech()
  }
  function start(){
    leave()
    el.innerHTML=`<div class="intro"><h1>遇到了什么仪器问题？</h1><p class="muted">选好仪器和型号，描述异常。也可以上传截图或测量数据，核对读数后再排查。</p></div>
      <div class="help-grid">
        <form id="ask" class="stack card">
          <div class="pair"><label class="field">仪器类别<select name="instrument">${deviceList(q.instrument)}</select></label>
          <label class="field"><span data-model-label>具体型号</span><input maxlength="200" name="model" list="models" value="${esc(q.model)}"></label><datalist id="models"></datalist></div>
          <p class="muted small" data-custom hidden>请按实验室建档时的写法填写名称和型号。仅在本机匹配完整名称与型号相同的记录。登录后可用实验室审核的资料。</p>
          <label class="field">问题描述<textarea required name="question" maxlength="4000" rows="3" placeholder="仪器出现了什么异常？请写出预期结果、实际读数或错误代码。">${esc(q.question)}</textarea></label>
          <div id="intake"></div>
          <label class="field">实验条件 <span class="muted">（选填）</span><textarea rows="2" name="context" maxlength="4000" placeholder="例如频率、接线方式、负载和已尝试的操作">${esc(q.context)}</textarea></label>
          ${privateSource?'<p class="small muted">已带入实验室资料，本次仅在本机排查。</p>':
            external?'<label class="check"><input type="checkbox" name="allow_external">本次允许向 OpenAI 发送问题、实验条件和候选资料摘要</label>':''}
          <div class="split actions"><button class="plain" type="button" id="manual-ticket">${icon('tickets')} 直接提交工单</button>
          <button class="btn primary" type="submit">开始排查 ${icon('arrow')}</button></div>
        </form>${examples()}</div>
      <div class="topics">${Object.entries(devices).slice(1).filter(([,d])=>d.example).map(([key,d])=>topic(d,key)).join('')}</div>
      ${collection(info.counts)}`
    const form=$('#ask')
    function models(){
      const d=devices[form.instrument.value]
      const custom=form.instrument.value==='custom'
      const options=custom?(info.custom_models||[]):[d.model,d.other]
      $('[data-model-label]').textContent=custom?'仪器名称和型号':'具体型号'
      $('[data-custom]').hidden=!custom
      form.model.placeholder=custom?'例如 光谱仪 SP-120':'可留空或手动填写'
      form.model.required=custom
      $('#models').innerHTML=options.filter(Boolean).map(v=>`<option value="${esc(v)}"></option>`).join('')
      observations(q.observations||[])
    }
    models()
    form.instrument.onchange=()=>{form.model.value=devices[form.instrument.value].model;models()}
    function observations(items){
      q.observations=items
      if(form.allow_external){
        form.allow_external.disabled=!!items.length||form.instrument.value==='custom'
        if(form.allow_external.disabled)form.allow_external.checked=false
      }
    }
    unmount=mountIntake($('#intake'),form,observations,q.observations)
    function read(){
      if(!form.reportValidity())return false
      // Whitelist controls. File inputs, draft values and transcripts stay out of /ask.
      Object.assign(q,{instrument:form.instrument.value,model:form.model.value,question:form.question.value,
        context:form.context.value,setup:'',load:'',origin:'',
        allow_external:!privateSource&&form.instrument.value!=='custom'&&!q.observations.length&&!!form.allow_external?.checked})
      q.question=q.question.trim()
      q.model=q.model.trim()
      notes.length=0
      if(!q.question){form.question.focus();return false}
      return true
    }
    form.onsubmit=e=>{
      e.preventDefault()
      if(!read())return
      if(q.allow_external&&!user())return auth(ask)
      ask()
    }
    $('#manual-ticket').onclick=()=>{if(read())send(q,notes)}
    for(const button of el.querySelectorAll('[data-demo]')){
      button.onclick=()=>{
        const key=button.dataset.demo
        if((form.question.value.trim()||form.context.value.trim()||q.observations.length||$('#intake').classList.contains('in-open'))&&!confirm('使用示例会替换当前输入，继续吗？'))return
        privateSource=false
        Object.assign(q,{instrument:key,model:devices[key].model,question:devices[key].example,context:'',observations:[],setup:'',load:'',origin:'',allow_external:false})
        notes.length=0
        ask()
      }
    }
  }
  function clear(){
    privateSource=false
    Object.assign(q,{question:'',context:'',observations:[],allow_external:false,setup:'',origin:'',load:''})
    notes.length=0
    start()
  }
  async function ask(){
    leave()
    el.innerHTML=`<div class="stack diagnosis">
      <div class="split"><h1>仪器排障</h1><button class="btn" id="clear">${icon('plus')} 新问题</button></div>
      <section class="card stack"><div class="split"><span class="muted">${devices[q.instrument].name} · ${esc(q.model||'型号未指定')}</span><button class="plain" id="edit">${icon('edit')} 修改</button></div>
      <h2>${esc(q.question)}</h2>
      ${q.observations?.length?'<span class="muted small">已确认 '+q.observations.length+' 份观察摘要 · 仅在本机分析</span>':''}
      ${[q.context,...notes].filter(Boolean).map(v=>`<p class="muted pre">${esc(v)}</p>`).join('')}</section>
      <div id="response" aria-live="polite" class="stack"><p class="muted">正在核对仪器型号和资料…</p></div></div>`
    window.scrollTo(0,0)
    $('#edit').onclick=start
    $('#clear').onclick=clear
    const result=$('#response')
    try{
      const answer=await api('/api/ask',q)
      if(!result.isConnected)return
      const {kind,title,body,prompt,sources,mode}=answer
      const showTools=!answer.safety_stop&&kind!=='ask'
      const main=sources[0]
      const badge={rules:'条件判断',retrieval:'资料检索',model:'模型选取依据'}[mode]
      result.innerHTML=`<section class="card stack response ${kind}">
        <div class="toolbar muted small">${icon(kind==='guide'?'shield':kind==='ask'?'chat':'tickets')}
          ${badge} ${kind==='guide'||kind==='comparison'?tag(main):''}</div>
        <h2>${esc(title)}</h2>${kind==='comparison'?'<strong>外部案例仅供对照，尚未经本实验室复测。</strong>':''}<p class="pre">${esc(body)}</p>
        ${assessmentHTML(answer)}
        ${kind==='guide'||kind==='comparison'?`<div class="scope-note"><strong>适用条件</strong>${esc(main.conditions)}</div><p class="muted small">${esc(main.evidence)} · ${esc(main.source_title)} ${esc(main.page)}</p>`:''}
        ${prompt?`<div class="toolbar">${Object.entries(prompt.options).map(([k,v])=>`<button class="btn choice" data-answer="${k}">${esc(v)}</button>`).join('')}</div>`:''}
        <div class="toolbar"><button class="plain" id="read-aloud" hidden>朗读回答</button>
          <button class="plain" id="stop-reading" hidden>停止朗读</button></div>
        <div class="toolbar"><button class="btn ${kind==='refer'?'primary':''}" id="submit">${icon('tickets')} 转交工程师</button>
          ${answer.report?'':'<button class="plain" id="save-report">保存排查记录</button>'}</div>
        </section>
        ${showTools?'<div id="answer-feedback"></div>':''}
        ${reportCard(answer.report)}
        ${sources.length?`<h2>${kind==='guide'?'回答依据':kind==='comparison'?'案例出处':'相关线索'}</h2><div class="card flush">${sources.map((r,i)=>record(r,i===0)).join('')}</div>`:''}
        ${answer.leads?.length?`<h2>实验室补充资料</h2><div class="card flush">${answer.leads.map(r=>record(r)).join('')}</div>`:''}
        ${showTools?`<details class="card research-more"><summary>${icon('research')} 继续查找文献和网页</summary><div id="more-sources"></div></details>`:''}`
      const reading=$('#read-aloud'), stop=$('#stop-reading')
      const speech=title+'。'+body
      const detect=()=>{reading.hidden=!canSpeak(speech)}
      detect()
      globalThis.speechSynthesis?.addEventListener?.('voiceschanged',detect)
      detachVoice=()=>globalThis.speechSynthesis?.removeEventListener?.('voiceschanged',detect)
      reading.onclick=()=>{
        if(speak(speech))stop.hidden=false
        else notify('本机暂时无法朗读这段回答。')
      }
      stop.onclick=()=>{stopSpeech();stop.hidden=true}
      const save=$('#save-report')
      if(save)save.onclick=()=>saveReport(q,notes,answer)
      $('#submit').onclick=()=>{stopSpeech();send(q,notes,answer)}
      if(showTools){
        detachFeedback=mountFeedback($('#answer-feedback'),{q,answer,user,auth,
          onTicket:fields=>{stopSpeech();send(q,notes,answer,fields)}})
        const more=$('.research-more')
        more.ontoggle=()=>{
          if(!more.open||!more.isConnected||detachResearch)return
          detachResearch=renderResearch($('#more-sources'),{
            question:{instrument:q.instrument,model:q.model},user,info,
            onTicket:item=>linkedTicket(item,q,notes,answer),onSave:reviewLink
          })
        }
      }
      for(const button of result.querySelectorAll('[data-answer]')){
        button.onclick=()=>{
          const value=button.dataset.answer
          notes.push(body+' '+prompt.options[value])
          q[prompt.key]=value
          ask()
        }
      }
    }catch(e){
      result.innerHTML=`<div role="alert">${esc(e.message)}</div><div><button class="btn">重试</button></div>`
      result.querySelector('button').onclick=ask
    }
  }
  start()
  window.addEventListener('pagehide',leave)
  return ()=>{window.removeEventListener('pagehide',leave);leave()}
}
