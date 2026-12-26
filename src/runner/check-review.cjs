// Optional UI smoke test using locally available Chrome and Playwright. No web requests.
const path = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require(require.resolve("playwright", {paths:[path.dirname(process.execPath),__dirname]}));
const dir = path.resolve(__dirname, "../../runs/r3-stage15");
const data = JSON.parse(fs.readFileSync(path.join(dir,"checks.json"),"utf8"));
(async () => {
  const browser = await chromium.launch({executablePath:process.env.R3_CHROME ||
    "C:/Program Files/Google/Chrome/Application/chrome.exe", headless:true, args:["--disable-background-networking"]});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:880}});
    await page.route(/^https?:/, route=>route.abort());
    let errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto(pathToFileURL(path.join(dir,"index.html")).href);
    assert.equal(await page.locator("#runs button").count(),data.runs.length);
    const video = page.locator("video");
    await page.waitForFunction(()=>document.querySelector("video").readyState>=1);
    assert.equal(await video.evaluate(v=>v.videoWidth),960);
    await page.locator("#events button.eye").nth(5).click();
    await page.waitForFunction(()=>{
      const v=document.querySelector("video");
      return v.currentTime>1.9 && !v.seeking && !v.paused && v.readyState>=3;
    });
    await video.evaluate(v=>v.pause());
    await page.screenshot({path:path.join(dir,"review-desktop.png")});
    if (data.runs.some(r=>r.series==="final" && r.case==="low")) {
      await page.locator("#comparison summary").click();
      await page.selectOption("#interval","before");
      assert.equal(await page.locator("#bands .bar").count(),2);
      const pair=page.locator("#pairs button").first();
      const choice=await pair.getAttribute("title");
      await pair.click();
      assert((await page.locator("#caseid").textContent()).includes(choice));
      await page.screenshot({path:path.join(dir,"review-compare.png")});
      await page.locator("#comparison summary").click();
    }
    await page.selectOption("#filter","fail");
    assert.equal(await page.locator("#runs button").count(),data.runs.filter(r=>!r.accepted).length);
    await page.selectOption("#filter","all");
    for (let r of data.runs) {
      await page.locator('[data-run="'+r.id+'"]').click();
      await page.waitForFunction(id=>{
        let v=document.querySelector("video");
        return v.currentSrc.includes(id) && v.readyState>=1 && !v.error;
      },r.id,{timeout:6000});
      assert(Math.abs(await video.evaluate(v=>v.duration)*1000-r.video.durationMs)<80);
      for (const href of await page.locator("#links a").evaluateAll(a=>a.map(x=>x.getAttribute("href"))))
        assert(fs.existsSync(path.resolve(dir, href)), href);
    }
    await page.setViewportSize({width:390,height:844});
    await page.waitForFunction(()=>document.querySelector("video").readyState>=2);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.waitForTimeout(400);
    await page.screenshot({path:path.join(dir,"review-mobile.png")});
    assert.deepEqual(errors,[]);
    console.log("PASS",data.runs.length,"videos: metadata, links, seeking, playback and responsive layout");
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
