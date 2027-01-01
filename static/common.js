export const devices = {
  awg:{name:'信号发生器',model:'Tektronix AWG5000 / 7000',other:'Tektronix AFG3000 Series',example:'发生器设为 2 Vpp，示波器却读到 4 Vpp，为什么？',tag:'幅度翻倍'},
  scope:{name:'示波器',model:'Tektronix TBS1000B',other:'Tektronix TBS1000B-EDU',example:'换成 10X 探头后，为什么电压读数相差十倍？',tag:'倍率不符'},
  dmm:{name:'数字万用表',model:'Keithley DMM6500',example:'万用表无法识别 U 盘，怎么检查？',tag:'存储设备'},
  hall:{name:'霍尔效应仪',model:'TeachSpin HE1-A',other:'DH4512NJ',example:'标定前两个通道的零点不同，怎么处理？',tag:'零点偏差'},
  michelson:{name:'迈克尔逊干涉仪',model:'PASCO OS-9255A',example:'干涉条纹持续晃动，如何排查？',tag:'条纹不稳'},
  custom:{name:'其他仪器',model:''},
}
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export async function api(path, data, method) {
  const r = await fetch(path, { method:method || (data === undefined ? 'GET':'POST'),
    ...(data === undefined ? {} : {body:JSON.stringify(data),headers:{'Content-Type':'application/json'}}) })
  const result = await r.json().catch(()=>null)
  if(!r.ok || !result) throw new Error(typeof result?.detail === 'string'? result.detail:'服务暂时不可用，请重试。')
  return result
}
let timer
// Keep only live editors eligible for navigation checks. Leaving a view
// removes its DOM, so no old draft or global event listener is retained.
const editors=new WeakMap()
export function guardEdits(root,warning){
  root.dataset.draftGuard=''
  editors.set(root,warning)
  return ()=>{
    const message=warning()
    return !message||window.confirm(message)
  }
}
export function exitWarning(){
  for(const node of document.querySelectorAll('[data-draft-guard]')){
    const message=editors.get(node)?.()
    if(message)return message
  }
  return ''
}
export function notify(msg) {
  const el = document.querySelector('#toast')
  el.textContent=msg
  el.hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>el.hidden=true,3500)
}
const paths = {
  help:'M2 12h5l3-9 4 18 3-9h5',
  library:'M3 5l8-3 10 4-9 4-9-4ZM3 11l9 4 9-4M3 16l9 4 9-4',
  manuals:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  research:'M17 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM2 10h15M9.5 2.5q-6 7.5 0 15 6-7.5 0-15ZM15 15.5 21 22',
  documents:'M4 5h7l2 3h7a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Zm0 6h16',
  curator:'M3 6a9 3.5 0 1 1 18 0A9 3.5 0 1 1 3 6ZM3 6v12c0 2 4 3.5 9 3.5M3 12c0 2 4 3.5 9 3.5M21 6v6M15 18l2.5 2.5 5-5',
  tickets:'M8 3h8v4H8ZM8 5H5v16h14V5h-3M9 12h6M9 16h4',
  team:'M15 20v-2a5 5 0 0 0-5-5H8a5 5 0 0 0-5 5v2M12.5 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0ZM17 4q5 3 0 6m1 4q4 1 3 6',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM5 20a7 6 0 0 1 14 0',
  arrow:'M4 12h16m-7-7 7 7-7 7', up:'M5 19 19 5M6 5h13v13', plus:'M4 12h16M12 4v16',
  close:'M5 5l14 14M5 19 19 5', check:'M4 12l5 5L20 6',search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
  shield:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6L12 2Zm-4 10 3 3 5-6',
  bookmark:'M6 3h12v18l-6-5-6 5Z', paper:'M5 2h9l5 5v15H5ZM14 2v6h5M9 12h6m-6 4h6',
  chat:'M20 15a3 3 0 0 1-3 3H9l-6 4V6q0-3 3-3h11q3 0 3 3v9ZM7 9h9M7 13h5',
  image:'M3 3h18v18H3ZM3 17l6-6 5 5 3-3 4 4M16 8h.1',
  edit:'M4 16 16 4l4 4L8 20l-5 1ZM13 7l4 4'
}
export const icon = name => `<svg class="ico" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`
export function deviceList(selected, all=false) {
  return (all?'<option value="">全部仪器</option>':'') + Object.entries(devices).map(([key,d])=>`<option value="${key}" ${key===selected?'selected':''}>${d.name}</option>`).join('')
}
