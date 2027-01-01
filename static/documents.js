import {deviceList,devices,esc,icon} from './common.js'
import {docKinds,docStates,docKindOptions,docSize,docStatus,docDate,docRequest,docFold} from './document-utils.js'
import {renderDocumentUpload} from './document-upload.js'
import {renderDocumentReview} from './document-review.js'

const pageSize=20
const states={'':'全部文件',...docStates}

function filters({q,instrument,kind,status}){
  return `<div class="doc-list stack">
    <header class="split">
      <div><h1 tabindex="-1">手册与文件</h1>
        <p class="muted">仅工程师和管理员可查看原件。审核发布后，登录成员可查阅整理好的内容。</p>
      </div>
      <button class="btn primary" data-doc-upload>${icon('plus')} 上传文件</button>
    </header>
    <div class="doc-tabs" role="group" aria-label="按归档状态筛选">
      ${Object.entries(states).map(([key,label])=>
        `<button data-doc-status="${key}" aria-pressed="${status===key}">${label}<span>—</span></button>`).join('')}
    </div>
    <div class="card flush">
      <form id="doc-search" role="search" method="post" autocomplete="off">
        <label>${icon('search')}<input type="search" name="q" maxlength="100" value="${esc(q)}"
          aria-label="搜索标题、文件名、型号或正文" placeholder="文件名、型号或正文"></label>
        <select name="instrument" aria-label="仪器类别">${deviceList(instrument,true)}</select>
        <select name="kind" aria-label="文件类型">${docKindOptions(kind,true)}</select>
        <button class="btn" type="submit">搜索</button>
      </form>
      <div class="split doc-summary">
        <span role="status" tabindex="-1" class="small muted"></span>
        <button class="plain" data-doc-reset hidden>清除筛选</button>
      </div>
      <div data-doc-results></div>
      <div class="doc-pages toolbar" hidden>
        <button class="btn" data-doc-prev>上一页</button><span class="small muted"></span>
        <button class="btn" data-doc-next>下一页</button>
      </div>
    </div>
  </div>`
}

function snippet(text,q){
  const pos=docFold(text).indexOf(docFold(q))
  if(!q || pos<0)return esc(text)
  const end=pos+q.length
  return esc(text.slice(0,pos))+'<mark>'+esc(text.slice(pos,end))+'</mark>'+esc(text.slice(end))
}

function row(doc,q){
  const title=doc.title||doc.filename
  const type=docKinds[doc.kind]
  const detail=[type,devices[doc.instrument]?.name,doc.model].filter(Boolean).join(' · ')
  const format=doc.format.toUpperCase()
  return `<li><button class="doc-row" data-doc-open="${esc(doc.id)}">
    <span class="doc-format">${esc(format)}</span>
    <span class="doc-identity">
      <strong>${esc(title)}</strong>
      <span class="muted small">${esc(detail)}</span>
      ${doc.filename!==title?`<span class="muted small">${esc(doc.filename)}</span>`:''}
      ${doc.original_available===false?'<span class="small">仅保留提取文本，未保存原件</span>':''}
      ${doc.snippet?`<span class="doc-snippet small">${snippet(doc.snippet,q)}</span>`:''}
    </span>
    <span class="doc-stamp small muted">
      <span>${esc(docDate(doc.updated_at))}</span>
      <span>${esc(docSize(doc.size))}${doc.pages?' · '+esc(doc.pages)+' 页':''}</span>
    </span>
    ${docStatus(doc.status)}${icon('arrow')}
  </button></li>`
}

export function renderDocuments(el,{user}){
  if(!['admin','engineer'].includes(user?.role)){
    el.innerHTML='<p role="alert">仅工程师和管理员可以访问手册与文件。</p>'
    return
  }
  const search={q:'',instrument:'',kind:'',status:'',offset:0,limit:pageSize}
  let child,request,closed=false

  function clear(){
    request?.abort()
    child?.()
    child=null
    el.replaceChildren()
  }

  function startRequest(){
    request?.abort()
    request=new AbortController()
    return request.signal
  }

  function upload(){
    clear()
    window.scrollTo(0,0)
    child=renderDocumentUpload(el,{onOpen:open,onClose:()=>list('upload')})
  }

  async function open(id,query){
    clear()
    window.scrollTo(0,0)
    const signal=startRequest()
    el.innerHTML='<p role="status">正在打开文件…</p>'
    try{
      const {document}=await docRequest('/api/documents/'+encodeURIComponent(id),{signal})
      if(signal.aborted || closed)return
      child=renderDocumentReview(el,{
        document,query,
        onChange:()=>{search.offset=0},
        onClose:()=>list(id)
      })
    }catch(error){
      if(signal.aborted || closed)return
      el.innerHTML=`<div class="card stack"><p role="alert">${esc(error.message)}</p>
        <div class="toolbar"><button class="btn" data-doc-back>返回文件列表</button>
        <button class="btn" data-doc-retry>重试</button></div></div>`
      el.querySelector('[data-doc-back]').onclick=()=>list(id)
      el.querySelector('[data-doc-retry]').onclick=()=>open(id,query)
    }
  }

  function list(returnTo){
    clear()
    el.innerHTML=filters(search)
    const $=selector=>el.querySelector(selector)
    const form=$('#doc-search'), tabs=[...el.querySelectorAll('[data-doc-status]')]
    const reset=$('[data-doc-reset]'), summary=$('[role=status]'), results=$('[data-doc-results]')
    const pages=$('.doc-pages'), prev=$('[data-doc-prev]'), next=$('[data-doc-next]')

    async function load(focus){
      const signal=startRequest()
      for(const button of tabs)button.setAttribute('aria-pressed',String(button.dataset.docStatus===search.status))
      reset.hidden=!(search.q||search.status||search.instrument||search.kind)
      summary.textContent='正在查询文件…'
      results.replaceChildren()
      pages.hidden=true
      try{
        const {documents,total,counts}=await docRequest('/api/documents/search',{data:search,signal})
        if(signal.aborted || closed)return
        if(!documents.length && search.offset){
          search.offset=0
          return load(focus)
        }
        for(const button of tabs){
          button.querySelector('span').textContent=counts[button.dataset.docStatus||'total']
        }
        summary.textContent=`共 ${total} 份文件 · 最近更新在前`
        if(documents.length)results.innerHTML=`<ul>${documents.map(doc=>row(doc,search.q)).join('')}</ul>`
        else results.innerHTML=`<div class="empty stack">
          ${icon('documents')}
          <h2>${counts.total?'没有匹配的文件':'还没有归档文件'}</h2>
          <p class="muted">${counts.total?'请调整关键词或清除筛选条件。':'先上传手册、文献或实验记录，再整理摘要和问答供成员查阅。'}</p>
        </div>`
        pages.hidden=total<=pageSize
        prev.disabled=search.offset===0
        next.disabled=search.offset+pageSize>=total
        pages.querySelector('span').textContent=`第 ${1+search.offset/pageSize} / ${Math.ceil(total/pageSize)} 页`
        // A delayed response must not steal focus from someone already typing.
        if(focus && document.activeElement===document.body){
          const record=[...results.querySelectorAll('[data-doc-open]')].find(b=>b.dataset.docOpen===focus)
          const target=focus==='upload'?$('[data-doc-upload]'):record||summary
          target.focus()
          target.scrollIntoView({block:'nearest'})
        }
      }catch(error){
        if(signal.aborted || closed)return
        summary.textContent='查询失败'
        results.innerHTML=`<div class="empty stack"><p role="alert">${esc(error.message)}</p>
          <button class="btn" data-doc-retry>重试</button></div>`
        $('[data-doc-retry]').onclick=()=>load(true)
      }
    }

    function apply(status=search.status){
      const values=Object.fromEntries(new FormData(form))
      Object.assign(search,values,{q:values.q.trim(),status,offset:0})
      load()
    }
    $('[data-doc-upload]').onclick=upload
    form.onsubmit=event=>{event.preventDefault();apply()}
    form.onchange=event=>{if(event.target.matches('select'))apply()}
    for(const button of tabs)button.onclick=()=>apply(button.dataset.docStatus)
    reset.onclick=()=>{
      for(const input of form.querySelectorAll('[name]'))input.value=''
      apply('')
      form.elements.q.focus()
    }
    results.onclick=event=>{
      const button=event.target.closest('[data-doc-open]')
      if(button)open(button.dataset.docOpen,button.querySelector('.doc-snippet')?search.q:'')
    }
    prev.onclick=()=>{search.offset-=pageSize;load(true)}
    next.onclick=()=>{search.offset+=pageSize;load(true)}
    load(returnTo)
  }

  list()
  return ()=>{closed=true;clear()}
}
