import {api,esc,icon,devices} from './common.js'
import {record} from './library.js'

// Add a citation to an editable, private discussion. Never copy a suggested fix
// into the customer's message or the engineer's review fields automatically.
export function mountTicketLibrary(panel,ticket){
  const note=panel.querySelector('#ticket-note')
  if(!note)return
  const draft=note.elements.message
  const root=document.createElement('details')
  root.className='ticket-library'
  root.innerHTML=`<summary>${icon('library')} 查阅资料并回复</summary>
    <p class="muted small">仅查阅${esc(devices[ticket.instrument].name)}的现有资料。请核对型号、条件和原文。此处不会向外部服务发送客户问题。</p>
    <form class="toolbar">
      <input type="search" maxlength="100" autocomplete="off" name="query" aria-label="工单内查找资料" placeholder="输入型号、症状或关键词">
      <button class="btn" type="submit">${icon('search')} 查找</button>
    </form>
    <p class="muted small" role="status"></p>
    <div class="ticket-hits"></div>
    <div class="toolbar" hidden><button type="button" class="btn" data-back>上一页</button>
      <button type="button" class="btn" data-next>下一页</button></div>`
  note.before(root)
  const form=root.querySelector('form')
  const output=root.querySelector('.ticket-hits')
  const status=root.querySelector('[role=status]')
  const pages=root.lastElementChild
  const [prev,next]=pages.children
  const url='/api/tickets/'+encodeURIComponent(ticket.id)+'/references'
  let version=0,offset=0,query=''
  async function list(start){
    const request=++version
    pages.hidden=true
    output.replaceChildren()
    status.textContent='正在查找…'
    try{
      const {records,total}=await api(url,{query,offset:start})
      if(version!==request||!root.isConnected)return
      offset=start
      status.textContent=total?`第 ${start+1}–${start+records.length} 条，共 ${total} 条 · 相同型号优先`:'没有找到资料，请换一个关键词。'
      output.innerHTML=records.map(row=>record(row)).join('')
      output.querySelectorAll('.record-body').forEach((body,i)=>{
        const row=records[i]
        const button=document.createElement('button')
        button.className='btn'
        button.type='button'
        button.textContent=row.model_match?'将出处加入回复草稿':'型号未确认，仅供查阅'
        button.disabled=!row.model_match
        button.onclick=async()=>{
          button.disabled=true
          try{
            // The source may have been withdrawn or edited in a second tab.
            const {records:[current]}=await api(url,{source_id:row.id})
            if(!button.isConnected||version!==request)return
            if(!current?.model_match||JSON.stringify(row)!==JSON.stringify(current)){
              status.textContent='资料已更新或撤回。请重新查找并核对。'
              output.replaceChildren()
              return
            }
            const cite=[row.title,row.page,row.source_url].filter(Boolean).join(' · ')
            const text=[draft.value.trimEnd(),`参考出处（请核对适用条件） ${cite}`].filter(Boolean).join('\n')
            if(text.length>draft.maxLength){
              status.textContent='回复过长，请精简原有文字后再加入出处。'
              return
            }
            draft.value=text
            draft.focus()
            draft.setSelectionRange(text.length,text.length)
            status.textContent='出处已加入下方草稿。核对并添加记录后，客户才能看到。'
          }catch(e){status.textContent=e.message}
          finally{button.disabled=false}
        }
        body.append(button)
      })
      pages.hidden=total<=5
      prev.disabled=start===0
      next.disabled=start+records.length>=total
    }catch(e){if(version===request)status.textContent=e.message}
  }
  root.ontoggle=()=>{
    if(root.open){query=form.elements.query.value.trim();list(0)}
    else{version++;output.replaceChildren();pages.hidden=true}
  }
  form.onsubmit=e=>{e.preventDefault();query=form.elements.query.value.trim();list(0)}
  prev.onclick=()=>list(Math.max(0,offset-5))
  next.onclick=()=>list(offset+5)
}
