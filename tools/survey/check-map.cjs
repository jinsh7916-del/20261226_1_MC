// Check the local HTML produced by TABLE/MC-Survey-Report.py in a real browser.
const path = require('node:path')
const fs = require('node:fs')
const {pathToFileURL} = require('node:url')
const assert = require('node:assert/strict')
const {chromium} = require(require.resolve('playwright',{paths:[path.dirname(process.execPath), __dirname]}))
const folder = path.resolve(process.argv[2])
const read = f => JSON.parse(fs.readFileSync(path.join(folder,f),'utf8'))
const {zones,chunks} = read('survey.json')
const samples = [['village','bed'],['fortress','blaze_spawner'],['stronghold','frame_empty']]
const chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const evidence = path.join(folder,'evidence')
fs.mkdirSync(evidence,{recursive:true})
async function verify(){
 const browser = await chromium.launch({executablePath:chrome,headless:true})
 const page = await browser.newPage({viewport:{width:1300,height:1000},locale:'zh-CN'})
 const results = {browser:browser.version(), pageErrors:[], samples:[]}
 page.on('pageerror',err=>results.pageErrors.push(err.message))
 try {
  await page.goto(pathToFileURL(path.join(folder,'survey.html')).href)
  results.title = await page.title()
  results.coverage = await page.locator('h1').innerText()
  assert.equal(await page.locator('section').count(),6)
  const all = await page.locator('button.g').evaluateAll(el=>el.map(x=>[x.dataset.chunk,x.dataset.desc]))
  assert.deepEqual(all.map(x=>x[0]),zones.flatMap(a=>a.cells))
  assert.equal(new Set(all.map(x=>x[0])).size,718)
  for(const [key,desc] of all) {
   const lines=desc.split('\n')
   const h=chunks[key].hits
   assert.equal(lines.length,Math.max(h.length,1)+2)
   for (const hit of h) assert(lines.some(line=>line.endsWith('　'+hit.pos.join(' '))))
  }
  results.buttonsChecked=all.length
  for (const [zone,kind] of samples) {
   const cells = zones.find(a=>a.key===zone).cells
   let i=cells.findIndex(key=>chunks[key].hits.some(h=>h.kind===kind))
   assert(i>=0)
   const chunk=chunks[cells[i]]
   const hit=chunk.hits.find(h=>h.kind===kind)
   const section=page.locator('#'+zone),buttons=section.locator('button.g')
   assert.equal(await buttons.count(),cells.length)
   await page.locator('a[href="#'+zone+'"]').click()
   await buttons.nth((i+1)%cells.length).click()
   await buttons.nth(i).click()
   const detail=await section.locator('.detail').innerText()
   assert(detail.startsWith('区块 '+chunk.cx+', '+chunk.cz+' · 完整'))
   assert(detail.includes(hit.pos.join(' ')))
   assert.equal(await section.locator('button[aria-pressed=true]').count(),1)
   assert.equal(await buttons.nth(i).getAttribute('aria-pressed'),'true')
   await section.screenshot({path:path.join(evidence,zone+'.png')})
   await section.locator('summary').click()
   assert(await section.locator('table').isVisible())
   results.samples.push({zone,key:cells[i],kind:hit.kind,pos:hit.pos,detail,tableOpened:true})
  }
  await page.locator('#portal .detail a[href="loot.html#c04"]').click()
  assert.equal(await page.locator(':target').getAttribute('id'),'c04')
  await page.evaluate(()=>window.scrollTo(0,0))
  const rows=page.locator('tbody tr:visible')
  assert.equal(await rows.count(),43)
  await page.screenshot({path:path.join(evidence,'loot-page.png')})
  const input=page.locator('#q')
  await input.fill('末影珍珠')
  assert.equal(await rows.count(),1)
  assert.equal(await rows.first().getAttribute('id'),'c17')
  await page.locator('#reset').click()
  await page.locator('#group').selectOption({label:'平原村屋'})
  assert.equal(await rows.count(),3)
  await page.locator('#reset').click()
  await input.fill('fire_charge')
  assert.equal(await rows.first().getAttribute('id'),'c04')
  await page.locator('#reset').click()
  const proofs=await page.locator('tbody a').evaluateAll(async as=>Promise.all(as.map(async a=>{
   const img=new Image();img.src=a.href;await img.decode();return [img.naturalWidth,img.naturalHeight]
  })))
  assert(proofs.length===43 && proofs.every(([width,height])=>width===704 && [668,884].includes(height)))
  assert.equal(proofs.filter(x=>x[1]===884).length,1)
  await page.setViewportSize({width:390,height:844})
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await page.locator('a[href="survey.html"]').click()
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  results.loot={containers:43,images:proofs.length,query:['末影珍珠','fire_charge','平原村屋'],mobileWidth:390}
  assert.equal(results.pageErrors.length,0)
  console.log(results)
  fs.writeFileSync(path.join(evidence,'browser.json'), JSON.stringify(results,null,2)+'\n')
 } finally {await browser.close()}
}
verify().catch(e=>{console.error(e);process.exitCode=1})
