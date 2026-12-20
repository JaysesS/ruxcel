const assert = require("node:assert/strict");

module.exports = async function checkBenchmarks(page, width) {
  const values = page.locator("#w1");
  if (!(await values.count())) {
    assert(await page.getByText("Results pending verification").isVisible());
    assert.equal(await page.locator(".plot").count(), 0);
    return;
  }
  const points = JSON.parse(await values.textContent());
  assert.equal(points.length, 16);
  assert.equal(await page.getByRole("heading",{name:/Timing ranges/}).count(),0);
  const measurements = await page.locator(".w1-data tbody").textContent();
  const number = text => Number(text.split(" ")[0].replaceAll(",", ""));
  const plot = page.locator(".plot");
  const profiles = ["numbers", "repeated", "unique", "mixed"];
  const peers = ["openpyxl", "xlsxwriter"];
  for (const [peerIndex, peer] of peers.entries()) {
    await page.selectOption("#pair", {index:peerIndex});
    for (const [index, profile] of profiles.entries()) {
      await page.selectOption("#profile", {index});
      for (const [i, rows] of [10000, 100000].entries()) {
        const point = points.find(p => p.rows === rows && p.peer === peer && p.profile === profile);
        const button = page.locator("[data-field=size] button").nth(i);
        await (width === 320 ? button.tap() : button.click());
        assert.equal(await plot.getAttribute("aria-valuenow"), String(rows));
        assert.equal(await page.locator(".point.selected").count(), point.series.length);
        if (point.reason) {
          assert.equal(await page.locator("#benchmark-status").innerText(), point.reason);
          continue;
        }
        const readings = (await page.locator(".measure-row strong").allTextContents()).map(number);
        assert.equal(await page.locator("#benchmark-status").textContent(),"");
        for (const [lib, data] of point.series.entries()) {
          assert(measurements.includes(data.lo.toFixed(3) + "–" + data.hi.toFixed(3)));
          assert(measurements.includes(data.mode));
          data.numbers.forEach((v,m) => assert(Math.abs(readings[m*2+lib]-v) <= .000501));
        }
        for (const metric of [0,1,2]) {
          await page.locator("[data-field=metric] button").nth(metric).click();
          assert.equal(await plot.getAttribute("aria-valuenow"), String(rows));
          assert.equal(await page.locator("#profile").evaluate(el=>el.selectedIndex), index);
          const labels = await page.locator("#point-values strong").allTextContents();
          assert.deepEqual(labels.map(number), readings.slice(2*metric,2*metric+2));
          assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
        }
      }
    }
  }
  await plot.press("Home");
  assert.equal(await plot.getAttribute("aria-valuenow"), "10000");
  await plot.press("ArrowRight");
  assert.equal(await plot.getAttribute("aria-valuenow"), "100000");
  await plot.scrollIntoViewIfNeeded();
  const box = await plot.boundingBox();
  const y = box.y + box.height/2;
  await page.mouse.move(box.x+box.width-2,y);
  await page.mouse.down();
  await page.mouse.move(box.x+1,y,{steps:4});
  await page.mouse.up();
  assert.equal(await plot.getAttribute("aria-valuenow"), "10000");
  if (width === 320) {
    await page.touchscreen.tap(box.x+box.width-2,y);
    assert.equal(await plot.getAttribute("aria-valuenow"), "100000");
  }
  const url = page.url();
  await page.route(url, async route => {
    const response = await route.fetch();
    const html = await response.text();
    const missing = points.find(p=>p.peer==="openpyxl" && p.profile==="mixed" && p.rows===100000);
    missing.series = [];
    missing.reason = "Incomplete validation";
    await route.fulfill({response,body:html.replace(/(<script type="application\/json" id="w1">).*?(<\/script>)/s,
      (_,before,after)=>before+JSON.stringify(points)+after)});
  });
  await page.reload();
  assert.equal(await page.locator("#benchmark-status").innerText(),"Incomplete validation");
  assert.equal(await page.locator(".plot polyline").count(),0);
  assert.equal(await page.locator(".point.selected").count(),0);
  assert.equal(await page.locator(".b-track:visible").count(),0);
  await page.unroute(url);
};
