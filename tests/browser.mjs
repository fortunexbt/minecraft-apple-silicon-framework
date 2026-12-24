// Drives the built page the way a person would, in two engines at two sizes.
//   python3 -m silicon_shader.site _site && node tests/browser.mjs _site SCREENSHOT_FOLDER
// Needs the playwright package and its chromium and webkit builds.
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { chromium, webkit } from 'playwright';

const [, , site, shots] = process.argv;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.avif': 'image/avif', '.webp': 'image/webp', '.woff2': 'font/woff2', '.png': 'image/png', '.webmanifest': 'application/manifest+json' };
const server = createServer(async (request, response) => {
  const path = normalize(new URL(request.url, 'http://x').pathname);
  try {
    const body = await readFile(join(site, path === '/' ? 'index.html' : path));
    response.writeHead(200, { 'content-type': TYPES[extname(path)] || 'text/html' }).end(body);
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise(ready => server.listen(0, '127.0.0.1', ready));
const base = `http://127.0.0.1:${server.address().port}/`;

const SIZES = {
  desktop: { viewport: { width: 1440, height: 900 } },
  phone: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
};

async function drive(page, shot) {
  const text = selector => page.locator(selector).textContent();
  const value = selector => page.locator(selector).getAttribute('aria-valuenow').then(Number);
  const show = selector => page.locator(selector).evaluate(node => node.scrollIntoView({ behavior: 'instant' }));
  const { width } = page.viewportSize();
  // The first screen clips its contents, so the page's scroll width can't show a column that runs off the edge.
  const fits = async () => assert.deepEqual(await page.locator('.runs :is(th, td, button)').evaluateAll(cells =>
    cells.filter(cell => cell.getBoundingClientRect().right > innerWidth).map(cell => cell.textContent)), []);

  const before = await value('#playhead');
  await page.waitForFunction(from => Number(document.getElementById('playhead').getAttribute('aria-valuenow')) > from + 0.5, before);

  const trace = await page.locator('#trace').boundingBox();
  await page.mouse.move(trace.x + trace.width * 0.2, trace.y + 40);
  await page.mouse.down();
  await page.mouse.move(trace.x + trace.width * 0.64, trace.y + 40, { steps: 8 });
  await page.mouse.up();
  assert.match(await text('#clock'), /open bay/);
  assert.match(await text('#here'), /Max 32 gains 3\.9 FPS/);
  await page.waitForTimeout(900);
  await shot('first-screen');

  const grip = await page.locator('.grip').boundingBox();
  await page.mouse.move(grip.x + 24, grip.y + 24);
  await page.mouse.down();
  await page.mouse.move(width * 0.75, grip.y, { steps: 8 });
  await page.mouse.up();
  assert.ok(Math.abs(await value('#split') - 75) < 3);
  await page.locator('#split').focus();
  await page.keyboard.press('Home');
  assert.equal(await value('#split'), 0);
  await page.locator('#playhead').focus();
  await page.keyboard.press('Home');
  assert.match(await text('#clock'), /^0\.0 s, beach/);

  await page.locator('.flight input[value="120"]').check({ force: true });
  assert.match(await text('#budget-label'), /120 FPS needs 8\.3 ms/);
  assert.ok(await page.locator('[name=hold][value="120"]').isChecked());
  await page.locator('.flight input[value="90"]').check({ force: true });

  await page.locator('[data-pick=b]').click();
  await page.locator('#choices button', { hasText: 'Clear Water 24' }).click();
  assert.match(await text('#verdict'), /may be faster/);
  await fits();
  assert.match(page.url(), /a=809f46ec986c&b=2ca24ee42443/);
  await page.locator('.event.stutter').first().click({ force: true });
  assert.ok(await page.locator('#stutter').isVisible());
  const [panel, brand] = [await page.locator('#stutter').boundingBox(), await page.locator('.brand').boundingBox()];
  assert.ok(panel.y >= brand.y + brand.height || panel.x >= brand.x + brand.width, 'the stutter panel covers the title');
  await page.waitForTimeout(900);
  await shot('stutter');

  await show('#choose .ask');
  await page.locator('#chip').selectOption({ label: 'M1' });
  assert.match(await text('#basis'), /Nobody has flown this route on an M1/);
  await page.locator('#chip').selectOption({ label: 'M4' });
  await page.locator('#screen').selectOption({ label: 'MacBook Pro 14-inch' });
  assert.match(await text('#basis'), /Measured on this chip and screen/);
  await page.waitForTimeout(600);
  await shot('for-this-mac');

  await page.locator('[name=count][value=flight]').check({ force: true });
  assert.equal(await page.locator('.contrast.wrong').count(), 2);
  await page.locator('[name=count][value=total]').check({ force: true });
  assert.equal(await page.locator('.contrast.wrong').count(), 0);
  await show('.second');
  await page.waitForTimeout(300);
  await shot('hidden-slowdowns');
  await show('#try');
  await page.waitForTimeout(300);
  await shot('try');

  await page.goto(`${base}?a=6b58f5016d5d&b=2b95d43aae2c&family=M3&tier=pro`);
  assert.equal(await text('.tag.left'), 'Vibrant 16');
  assert.equal(await page.locator('#chip option:checked').textContent(), 'M3 Pro');
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await fits();
}

for (const [name, engine] of Object.entries({ chromium, webkit })) {
  const browser = await engine.launch();
  for (const [size, options] of Object.entries(SIZES)) {
    const page = await (await browser.newContext(options)).newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => message.type() === 'error' && errors.push(message.text()));
    await page.goto(base);
    await drive(page, shot => page.screenshot({ path: join(shots, `${name}-${size}-${shot}.png`) }));
    assert.deepEqual(errors, []);
    console.log(`${name} ${size}: passed, no console errors`);
  }
  await browser.close();
}
server.close();
