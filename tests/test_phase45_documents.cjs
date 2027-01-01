// scripts/check_web.py starts a clean, disposable lab for this Playwright check.
const assert=require('node:assert/strict')
const fs=require('node:fs')
const {randomUUID}=require('node:crypto')
const {chromium}=require('playwright')

const port=Number(process.env.FIXIN_TEST_PORT)
assert.ok(Number.isInteger(port)&&port>0&&port<65536,'Set FIXIN_TEST_PORT to a disposable test server')
const base='http://127.0.0.1:'+port
const privateText='FixinSyntheticTrace', summary='FixinReviewedNote 仅限仿真示例。'
function samplePDF(){
  // ASCII-only content keeps PDF byte offsets deterministic.
  const content=`BT /F1 12 Tf 36 100 Td (${privateText} - Internal test log) Tj ET`
  const objects=[
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`
  ]
  let pdf='%PDF-1.4\n',xref='xref\n0 6\n0000000000 65535 f \n'
  objects.forEach((body,i)=>{
    xref+=String(pdf.length).padStart(10,'0')+' 00000 n \n'
    pdf+=`${i+1} 0 obj\n${body}\nendobj\n`
  })
  return Buffer.from(pdf+xref+`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${pdf.length}\n%%EOF\n`)
}

async function journey(browser){
  const admin=await browser.newContext(), engineer=await browser.newPage()
  const reader=await browser.newPage({viewport:{width:390,height:844}})
  const errors=[]
  for(const page of [engineer,reader]){
    page.setDefaultTimeout(8000)
    page.on('pageerror',e=>errors.push(e.message))
    page.on('response',r=>{if(r.status()>=400&&r.status()!==409)errors.push([r.status(),r.url()])})
    await page.route('**/*',route=>{
      const url=route.request().url()
      if(url.startsWith(base+'/')&&!url.includes(privateText))return route.continue()
      errors.push('Unexpected network request')
      return route.abort()
    })
  }
  const register=async(page,name)=>{
    const data={name,password:randomUUID()}
    const result=await page.request.post(base+'/api/register',{data})
    assert.equal(result.status(),200)
    return {...data,id:(await result.json()).user.id}
  }
  assert.equal((await (await admin.request.get(base+'/api/me')).json()).needs_setup,true)
  await register(admin,'setup')
  const {id,...data}=await register(engineer,'engineer')
  assert.ok((await admin.request.patch(base+'/api/users/'+id,{data:{role:'engineer'}})).ok())
  assert.ok((await engineer.request.post(base+'/api/login',{data})).ok())
  await register(reader,'student')
  await admin.clearCookies() // Verify guest visibility in this context after setup.
  assert.equal((await (await engineer.request.get(base+'/api/me')).json()).user.role,'engineer')
  await engineer.goto(base+'/#documents')
  assert.deepEqual(errors,[])
  const at=selector=>engineer.locator(selector)
  const file={name:'internal-test.pdf',mimeType:'application/pdf',buffer:samplePDF()}
  async function upload(){
    await at('[data-doc-upload]').click()
    await at('#doc-upload [name=file]').setInputFiles(file)
    await at('#doc-upload [name=instrument]').selectOption('scope')
    const consent=at('#doc-upload [name=authorized]')
    assert.equal(await consent.isChecked(),false)
    await consent.check()
    await at('[data-doc-submit]').click()
  }
  await upload()
  await at('[data-doc-preview]').click()
  await engineer.waitForFunction(t=>document.querySelector('#doc-text')?.value.includes(t),privateText)
  const link=at('a[download][href$="/download"]')
  const [download]=await Promise.all([engineer.waitForEvent('download'),link.click()])
  assert.deepEqual(fs.readFileSync(await download.path()),file.buffer)
  const original=new URL(await link.getAttribute('href'),base)
  assert.equal(original.origin,base)
  const fields={title:'示波器仿真记录',model:'QA-SCOPE',conditions:'测试台仿真信号',summary}
  for(const [name,value] of Object.entries(fields))await at('#doc-edit [name='+name+']').fill(value)
  engineer.once('dialog',dialog=>dialog.dismiss())
  await at('nav [href="#tickets"]').click()
  await engineer.waitForURL(base+'/#documents')
  assert.equal(await at('#doc-edit [name=summary]').inputValue(),summary)
  await at('[data-doc-save]').click()
  await at('[data-doc-message]').filter({hasText:'草稿已保存'}).waitFor()

  async function library(session){
    const response=await session.request.get(base+'/api/library')
    assert.equal(response.status(),200)
    const body=await response.text()
    assert.ok(!body.includes(privateText)&&!body.includes(file.name))
    return body.includes('FixinReviewedNote')
  }
  assert.equal(await library(reader),false)
  assert.equal(await at('[data-doc-authorize]').isChecked(),false)
  await at('[data-doc-authorize]').check()
  await at('[data-doc-approve]').click()
  await at('[data-doc-reason]').waitFor()
  assert.equal(await library(reader),true)
  assert.equal(await library(admin),false)
  assert.equal((await reader.request.get(original.href)).status(),403)
  await reader.goto(base+'/#library')
  await reader.locator('#kind').selectOption('document')
  await reader.locator('#term').fill('FixinReviewedNote')
  await reader.locator('#results .record summary').click()
  assert.ok((await reader.locator('#results').innerText()).includes(summary))
  assert.ok(await reader.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await reader.locator('nav [href="#manuals"]').click()
  await reader.locator('#books .record summary').click()
  assert.ok((await reader.locator('#books').innerText()).includes(summary))
  await reader.locator('.searchbar [name=q]').fill('FixinReviewedNote')
  await reader.locator('.searchbar button').click()
  await reader.locator('#reset').waitFor()
  assert.equal(await reader.locator('#books .record').count(),1)
  assert.ok(!(await reader.locator('#books').textContent()).includes(privateText))
  // A customer used a manual directly, without ever asking for a diagnosis.
  await reader.locator('#books .record summary').click()
  await reader.locator('#books [data-report-use]').click()
  await reader.locator('#source-feedback [value=solved]').check()
  await reader.locator('#source-feedback [name=question]').fill('仿真记录如何复核？')
  await reader.locator('#source-feedback [name=solution]').fill('使用示例模板复核记录')
  await reader.locator('#source-feedback [type=submit]').click()
  await reader.locator('#source-feedback [role=status] strong').waitFor()
  await reader.locator('#source-feedback a').click()
  await reader.locator('#my-feedback[open] [data-fb-rows] summary').click()
  const feedback=await reader.locator('#my-feedback').innerText()
  assert.ok(feedback.includes('直接查阅资料')&&feedback.includes(fields.title))
  assert.ok(!feedback.includes(privateText))

  // An in-flight list refresh must not steal focus from the search field.
  let release
  const typing=new Promise(resolve=>{release=resolve})
  await engineer.route('**/api/documents/search',async route=>{
    await typing
    await route.fallback()
  },{times:1})
  await at('[data-doc-back]').click()
  await at('#doc-search [name=q]').fill(privateText)
  release()
  await at('[data-doc-results] [data-doc-open]').waitFor()
  assert.equal(await at('#doc-search [name=q]:focus').count(),1)
  await engineer.keyboard.press('Enter')
  await at('[data-doc-open] .doc-snippet').filter({hasText:privateText}).waitFor()
  const [rejected]=await Promise.all([
    engineer.waitForResponse(r=>r.url()===base+'/api/documents'&&r.request().method()==='POST'),
    upload()
  ])
  assert.equal(rejected.status(),409)
  const duplicate=at('#doc-upload [data-doc-state=duplicate]')
  await duplicate.filter({hasText:'相同文件已归档'}).waitFor()
  await duplicate.locator('[data-doc-open]').click()
  await at('[data-doc-reason]').fill('结束仿真数据测试')
  await at('[data-doc-withdraw]').click()
  await at('[data-doc-reason]').waitFor({state:'hidden'})
  assert.equal(await library(reader),false)
  assert.deepEqual(errors,[])
}

async function run(){
  const browser=await chromium.launch()
  try{
    await journey(browser)
    console.log('Document review and library visibility OK')
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
