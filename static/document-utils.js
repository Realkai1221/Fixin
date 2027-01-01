export const docKinds = {manual:'产品手册',paper:'研究文献',note:'实验记录',other:'其他资料'}
export const docStates = {draft:'草稿',published:'已发布',withdrawn:'已撤回'}

export function docKindOptions(selected,all=false){
  return (all?'<option value="">全部类型</option>':'') + Object.entries(docKinds)
    .map(([id,label])=>`<option value="${id}" ${id===selected?'selected':''}>${label}</option>`).join('')
}

export function docStatus(status){
  if(!Object.hasOwn(docStates,status))return '<span class="badge">未知状态</span>'
  return `<span class="badge doc-status-${status}">${docStates[status]}</span>`
}

export function docSize(bytes){
  if(bytes<1024)return bytes+' B'
  if(bytes<1048576)return (bytes/1024).toFixed(1)+' KiB'
  return (bytes/1048576).toFixed(1)+' MiB'
}

const dateFormat = new Intl.DateTimeFormat('zh-CN',{
  year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
})
export function docDate(iso){
  const date=new Date(iso)
  return iso&&Number.isFinite(date.getTime())?dateFormat.format(date):'—'
}

// Keep private text out of URLs and never replay an upload through a redirect.
export async function docRequest(path,{data,signal}={}){
  const options={signal,cache:'no-store',mode:'same-origin',redirect:'error'}
  if(data!==undefined){
    options.method='POST'
    if(data instanceof FormData) options.body=data
    else{
      options.body=JSON.stringify(data)
      options.headers={'Content-Type':'application/json'}
    }
  }
  let response
  try{
    response=await fetch(path,options)
  }catch(error){
    if(error.name==='AbortError')throw error
    throw new Error('暂时无法连接 Fixin，请检查服务后重试。')
  }
  const result=await response.json().catch(error=>{
    if(error.name==='AbortError')throw error
    return null
  })
  if(response.ok && result)return result
  const fallback={
    401:'登录已过期，请重新登录。',
    403:'仅工程师和管理员可以访问文件。',
    413:'单份文件不能超过 25 MiB。',
    422:'请检查输入的内容和长度。'
  }
  const message=typeof result?.detail==='string'?result.detail:fallback[response.status]
  const error=new Error(message||'文件服务暂时不可用，请稍后重试。')
  error.status=response.status
  if(response.status===409 && typeof result?.id==='string')error.id=result.id
  throw error
}

// Preserve UTF-16 offsets for textarea selection, even with expanding case mappings.
export function docFold(value){
  const lower=value.toLowerCase()
  return lower.length===value.length?lower:value.replace(/[A-Z]/g,c=>c.toLowerCase())
}
