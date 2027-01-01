import {api, devices, deviceList, esc, icon, notify} from './common.js'
import {renderEditor} from './curator-editor.js'
import {renderFeedbackDesk} from './feedback.js'

const builtins = {manual:'手册与讲义', question:'公开提问', case:'专业案例', reference:'其他参考', simulation:'仿真'}
const origins = {web:'网页资料', paper:'学术文献', manual:'仪器手册'}
const sourceStates = {active:'使用中', retired:'已停用'}
const leadStates = {draft:'草稿', published:'已发布', withdrawn:'已撤回'}
const ticketStates = {open:'待处理', draft:'审核中', approved:'已审核', withdrawn:'已撤回'}
const ticketOrigins = {customer:'客户提交',engineer:'工程师代录',self:'自助解决',feedback:'反馈转交'}
const localDate = new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit'})

function entry(row) {
  const ticket = row.kind==='ticket'
  const external = row.kind==='curated'
  const labels = ticket ? ticketStates : external ? leadStates : sourceStates
  const kind = ticket ? ticketOrigins[row.origin]||'客户工单' : external ? origins[row.origin] : builtins[row.kind]
  const shared = ticket && row.status==='approved' && row.share
  const visibility = shared ? '已共享摘要' : row.share ? '已授权 · 尚未共享' : '仅工单内可见'
  const detail = ticket ? visibility : row.provider || row.trust?.label
  const stamp = row.updated_at || row.history?.at(-1)?.at || ''
  const device = [devices[row.instrument]?.name, row.model].filter(Boolean).join(' · ')
  const text = [device,row.title,row.question,row.answer,row.evidence,row.conditions,row.keywords,
    row.url,row.source_title,row.source_url,row.provider,kind].join(' ').toLowerCase()
  return {row, ticket, shared, kind, detail, stamp, device, text, state:labels[row.status]}
}

function rowHTML(item,i) {
  const {row,ticket,kind,detail,stamp,device,state} = item
  const badge = ['active','published','approved'].includes(row.status) ? 'approved' :
    ['draft','open'].includes(row.status) ? 'cd-waiting' : ''
  const title = row.title || (ticket ? '工单待整理' : '未命名资料')
  const time = Date.parse(stamp)
  const body = `<span class="cd-title"><strong>${esc(title)}</strong>
      <span class="small muted">${esc([device,detail].filter(Boolean).join(' · '))}</span></span>
    <span class="cd-kind">${esc(kind)}</span>
    <span class="badge ${badge}">${esc(state)}</span>
    <span class="small muted cd-date">${Number.isFinite(time)?localDate.format(time):''}</span>${icon('arrow')}`
  return ticket ?
    `<a class="cd-row" href="#tickets/${encodeURIComponent(row.id)}">${body}</a>` :
    `<button class="cd-row" data-index="${i}" data-record="${esc(row.id)}">${body}</button>`
}

function metric(number,caption) {
  return `<strong>${esc(number)}</strong> ${esc(caption)}`
}

function shortcut(name, label, number, caption, attribute) {
  const tag = attribute.startsWith('href') ? 'a' : 'button'
  return `<${tag} class="cd-link" ${attribute}>
    <span class="cd-label">${icon(name)}${label}</span>
    <span class="cd-metric">${metric(number,caption)}</span>
    ${icon(name==='research'?'plus':'arrow')}</${tag}>`
}

function options(label, choices, selected) {
  return `<option value="">${label}</option>` + Object.entries(choices).map(([key,value])=>
    `<option value="${key}" ${key===selected?'selected':''}>${value}</option>`).join('')
}

function showList(host, group, filters, edit) {
  const {kinds,states,description} = group
  host.innerHTML = `<div class="cd-filters">
    <label class="search">${icon('search')}<input type="search" maxlength="160" placeholder="搜索标题、型号或关键词"
      aria-label="搜索记录" value="${esc(filters.search)}"></label>
    <select name="instrument" aria-label="仪器类别">${deviceList(filters.instrument,true)}</select>
    <select name="kind" aria-label="资料分类">${options('全部分类',kinds,filters.kind)}</select>
    <select name="status" aria-label="记录状态">${options('全部状态',states,filters.status)}</select>
  </div>
  <div class="cd-summary split muted small"><span>${description}</span><span role="status"></span></div>
  <div class="cd-results"></div>`
  const results = host.querySelector('.cd-results')
  const controls = host.querySelector('.cd-filters')
  const search = controls.querySelector('input')
  function draw() {
    const {items} = group
    const tokens = filters.search.trim().toLowerCase().split(/\s+/)
    const matches = items.filter(({row,text,shared})=>{
      const category = row.kind==='ticket' && group.sharing ? shared?'shared':'private' :
        row.kind==='curated' ? row.origin : row.kind
      return (!filters.instrument || row.instrument===filters.instrument) &&
        (!filters.kind || category===filters.kind || (group.sharing && row.origin===filters.kind)) &&
        (!filters.status || row.status===filters.status) && tokens.every(token=>text.includes(token))
    })
    host.querySelector('[role="status"]').textContent = `共 ${matches.length} 条`
    results.innerHTML = matches.map(rowHTML).join('') ||
      `<p class="empty muted">${items.length?'没有符合筛选条件的记录。':group.empty}</p>`
    results.onclick = event=>{
      const button = event.target.closest('button[data-index]')
      if (button) edit(matches[button.dataset.index].row)
    }
  }
  search.oninput = ()=>{filters.search=search.value; draw()}
  for (const choice of controls.querySelectorAll('select')) {
    choice.onchange = ()=>{filters[choice.name]=choice.value; draw()}
  }
  draw()
  return draw
}

export async function renderCurator(el,{user,seed}) {
  if (!['engineer','admin'].includes(user?.role)) {
    el.innerHTML = '<p role="alert">知识管理仅向工程师和管理员开放。</p>'
    return
  }
  const load = ()=>api('/api/curator')
  el.innerHTML = '<p class="muted" role="status">正在加载知识管理…</p>'
  let data, selected, filters
  try {
    data = await load()
  } catch (error) {
    if (!el.isConnected) return
    el.innerHTML = `<div class="stack"><p role="alert">${esc(error.message)}</p>
      <div><button class="btn">重新加载知识管理</button></div></div>`
    el.querySelector('button').onclick = ()=>renderCurator(el,{user,seed})
    return
  }
  if (!el.isConnected) return
  const blocked = seed && (seed.display_only===true || /brave/i.test(seed.provider) ||
    !['paper','web'].includes(seed.origin))

  function edit(row,initial) {
    const host = document.createElement('div')
    el.replaceChildren(host)
    renderEditor(host,{
      row,seed:initial,
      onClose:()=>dashboard(row?.id || ''),
      async onSaved(record,latest) {
        data = latest || await load()
        if (!host.isConnected) return
        if (!row) {
          selected = 'curated'
          filters = null
        }
        edit(data.records.find(r=>r.id===record.id) || record)
      }
    })
    host.querySelector('button')?.focus({preventScroll:true})
    window.scrollTo(0,0)
  }

  function dashboard(focusId) {
    const {records,tickets,documents,feedback} = data
    const recent = (a,b)=>b.stamp.localeCompare(a.stamp)
    const curated = records.filter(r=>r.kind==='curated').map(entry).sort(recent)
    const installed = records.filter(r=>r.kind!=='curated').map(entry)
    const caseList = rows=>rows.map(t=>entry({...t,kind:'ticket'})).sort(recent)
    const pending = rows=>[...rows,...curated].filter(i=>['open','draft'].includes(i.row.status)).sort(recent)
    const caption = rows=>`份 · ${rows.filter(c=>c.shared).length} 份已共享`
    const cases = caseList(tickets)
    const queue = pending(cases)
    const groups = {
      pending:{label:'待处理', items:queue, kinds:{ticket:'客户工单',...origins},
        states:{open:'待处理',draft:'审核中 / 草稿'}, empty:'工单与补充资料均已处理。',
        description:'按最近更新排列，包含待处理工单与补充资料草稿。'},
      curated:{label:'补充资料', items:curated, kinds:origins, states:leadStates,
        description:'网页与文献经审核后仅供登录成员查证。',empty:'点击「添加网页」录入网址，或从文献检索中保存资料。'},
      tickets:{label:'工单案例', items:cases, kinds:{...ticketOrigins,shared:'已共享摘要',private:'未共享'}, sharing:true,
        states:ticketStates,description:'打开工单核对客户记录、解决步骤与复测结果。',empty:'暂无工单，可补录工程师已解决的案例。'},
      installed:{label:'内置资料', items:installed, kinds:builtins, states:sourceStates,
        description:'停用后，资料库和排障问答将排除此条目。',empty:'暂无内置资料。'},
      feedback:{label:'排障反馈', count:feedback.total}
    }
    el.innerHTML = `<div class="cd-desk stack">
      <div class="split">
        <h1>知识管理</h1>
        <div class="toolbar"><a class="btn" href="#research">${icon('search')}文献与网页检索</a>
          <a class="btn primary" href="#tickets/new">${icon('plus')}补录已解决案例</a></div>
      </div>
      ${blocked?'<p role="alert">此检索来源仅限查阅，无法保存为补充资料。</p>':''}
      <div class="cd-links">
        ${shortcut('documents','上传手册与文件',documents.total,`份 · ${documents.draft} 份草稿`,'href="#documents"')}
        ${shortcut('research','添加网页',curated.length,'条补充资料','data-create')}
        ${shortcut('tickets','客户工单',cases.length,caption(cases),'href="#tickets"')}
        ${shortcut('chat','自助解决',feedback.solved,'条用户反馈','data-solved')}
      </div>
      <section class="card flush">
        <div class="cd-tabs" role="group" aria-label="管理分类">
          ${Object.entries(groups).map(([key,g])=>`<button data-group="${key}">${g.label}
            <span>${esc(g.count ?? g.items.length)}</span></button>`).join('')}
        </div>
        <div class="cd-panel"></div>
      </section>
    </div>`
    const tabs = el.querySelectorAll('[data-group]')
    const panel = el.querySelector('.cd-panel')
    let refresh = 0, redraw
    // Keep the feedback view, including its current page and expanded rows, intact.
    panel.addEventListener('fixin-ticket-created',async ()=>{
      const request = ++refresh
      try {
        const latest = await load()
        if (!panel.isConnected || request!==refresh) return
        data.tickets = latest.tickets
        const rows = caseList(data.tickets)
        groups.tickets.items = rows
        groups.pending.items = pending(rows)
        el.querySelector('[href="#tickets"] .cd-metric').innerHTML = metric(rows.length,caption(rows))
        for (const key of ['tickets','pending']) {
          el.querySelector(`[data-group="${key}"] span`).textContent = groups[key].items.length
        }
        if (selected==='pending' || selected==='tickets') redraw()
      } catch {
        if (panel.isConnected && request===refresh) notify('工单已生成，列表更新失败。请刷新页面查看。')
      }
    })
    function select(key,fromShortcut=false) {
      if (key!==selected || !filters) filters = {search:''}
      selected = key
      for (const tab of tabs) tab.setAttribute('aria-pressed',String(tab.dataset.group===key))
      const host = document.createElement('div')
      panel.replaceChildren(host)
      if (key==='feedback') {
        host.className='cd-feedback'
        Promise.resolve(renderFeedbackDesk(host,{solvedOnly:fromShortcut})).catch(error=>{
          host.innerHTML = `<p role="alert">${esc(error.message)}</p>`
        })
      } else redraw = showList(host,groups[key],filters,edit)
      if (fromShortcut) el.querySelector('[aria-pressed="true"]').focus()
    }
    for (const tab of tabs) tab.onclick = ()=>select(tab.dataset.group)
    el.querySelector('[data-create]').onclick = ()=>edit(null,{origin:'web'})
    el.querySelector('[data-solved]').onclick = ()=>select('feedback',true)
    select(selected || (queue.length?'pending':curated.length?'curated':'installed'))
    if (focusId!==undefined) {
      const previous = [...el.querySelectorAll('[data-record]')].find(b=>b.dataset.record===focusId)
      const restore = previous || el.querySelector(focusId?'[aria-pressed="true"]':'[data-create]')
      restore.focus()
    }
  }
  if (seed && !blocked) edit(null,seed)
  else dashboard()
}
