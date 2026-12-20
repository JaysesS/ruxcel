// Exercise the generated site with the same Chrome channel locally and in CI.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {chromium} = require("../target/docs-browser/node_modules/playwright-core");

async function check(browser, base, width, errors) {
  const page = await browser.newPage({
    viewport: {width,height:900}, hasTouch: width === 320, reducedMotion:"reduce",
    permissions:["clipboard-read","clipboard-write"]
  });
  page.setDefaultTimeout(5000);
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("response",response=>{if(response.status()>=400) errors.push(response.url())});
  const go = async route=>{
    await page.goto(base+route);
    await page.evaluate(()=>document.fonts.ready);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),route);
  };
  await go("");
  if(width===320) {
    await page.locator("#menu").tap();
    assert(await page.locator("#sections").isVisible());
    await page.keyboard.press("Escape");
    assert(!(await page.locator("#sections").isVisible()));
  }
  await page.getByText("Get started",{exact:true}).click();
  await page.getByText("Open the guide").click();
  await page.getByText("Read the workbook",{exact:true}).click();
  assert(page.url().endsWith("/guides/read/"));
  await page.waitForLoadState("load");
  await page.keyboard.press("/");
  await page.fill("dialog input","nothing-found-4525");
  await page.getByText(/No matching pages/).waitFor();
  await page.keyboard.press("Escape");
  await page.keyboard.press("/");
  await page.fill("dialog input","Worksheet.write_matrix");
  await page.locator("#results a").filter({hasText:"Worksheet.write_matrix"}).waitFor();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await page.waitForURL(/api\/#ruxcel.Worksheet.write_matrix$/);
  await page.waitForLoadState("load");
  assert(await page.locator("details[open] .doc-overloads .doc-signature").count()===2);
  const routes=["","getting-started/","api/","benchmarks/",...fs.readdirSync("site/guides").map(s=>"guides/"+s+"/")];
  const checked = new Set();
  for(const route of routes) {
    await go(route);
    if(route==="benchmarks/") await require("./check_benchmarks.cjs")(page,width);
    const snippets=await page.locator('.snippet[data-label$=".py"]').all();
    for(const box of snippets) {
      const file=await box.getAttribute('data-label');
      const source=fs.readFileSync(path.join("examples",file),"utf8").trimEnd();
      assert.equal(await box.locator("code").textContent(),source,file);
      if(!await box.isVisible()) await box.locator("..").locator("summary").click();
      await box.locator(".copy").click();
      await box.getByText("Copied",{exact:true}).waitFor();
      assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),source,file);
      checked.add(file);
    }
    const cells=page.locator("button[data-cell]");
    if(!await cells.count()) continue;
    const picked=page.locator(".linked");
    for(const cell of await cells.all()) {
      if(width===320) await cell.tap();
      else await cell.click();
      const address=await cell.getAttribute("data-cell");
      assert(await picked.evaluate(el=>document.activeElement===el),route+address);
      const token=await picked.innerText();
      if(route.match(/(read|edit)/)) assert([await cell.innerText(),'"bugs.xlsx"','"'+address+'"'].includes(token));
      else assert.equal(token.replaceAll('"',''),(await cell.innerText())||'None',route+address);
      await page.keyboard.press("Enter");
      assert(await cell.evaluate(el=>document.activeElement===el),route+address);
    }
    await page.locator("[data-cell=B2]").click();
    if(route==="guides/create/") {
      assert.equal(await picked.textContent(),"24");
      await page.locator('.line.active [data-target="C2"]').click();
      assert.equal(await page.locator(".picked button").innerText(),"48");
    }
  }
  assert.equal(checked.size,17);
  await go("");
  await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{value:undefined}));
  await page.locator(".copy").click();
  assert.equal(await page.evaluate(()=>getSelection().toString()),fs.readFileSync("examples/create.py","utf8").trimEnd());
  await page.close();
  console.log(width,"px, 17 scripts, previews, navigation, search, clipboard");
}

(async()=>{
  const server=spawn("python3",["-u","-m","http.server","0","--bind","127.0.0.1","--directory","site"]);
  let browser;
  try {
    const [ready]=await once(server.stdout,"data");
    const base="http://127.0.0.1:"+ready.toString().match(/port (\d+)/)[1]+"/";
    const errors=[];
    browser=await chromium.launch({channel:"chrome"});
    for(const width of [1440,320]) await check(browser,base,width,errors);
    const page=await browser.newPage({javaScriptEnabled:false,viewport:{width:320,height:850}});
    for(const route of ["","getting-started/","guides/create/"]) {
      await page.goto(base+route);
      assert(await page.locator(".worksheet").isVisible());
      assert.equal(await page.locator(".split code").textContent(),fs.readFileSync("examples/create.py","utf8").trimEnd());
    }
    await page.goto(base+"benchmarks/");
    const data=await page.locator("#w1").allTextContents();
    if (data.length) {
      const count=JSON.parse(data[0]).reduce((total,point)=>total+Math.max(1,point.series.length),0);
      assert.equal(await page.locator(".w1-data tbody tr").count(),count);
      assert(await page.locator(".w1-data").isVisible());
    }
    assert.deepEqual(errors,[]);
  } finally {
    server.kill();
    await browser?.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
