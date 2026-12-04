// Grafana 화면 캡처 (헤드리스 Chrome + playwright-core). 호스트의 Chrome 을 쓰므로 브라우저 다운로드 없음.
//   설치(저장소 밖): mkdir -p $W && cd $W && npm i playwright-core@1.49
//   실행: NODE_PATH=$W/node_modules GRAFANA_PW=$(kubectl ... get secret grafana-admin ...) node capture-screenshots.js <out_dir> <trace_id>
// 비밀번호는 HTTP Basic 헤더로만 쓰이며 kiosk 모드라 화면에 사용자/자격증명이 나타나지 않는다. 파일/로그에 남기지 않는다.
const { chromium } = require('playwright-core');
const [out, TID] = process.argv.slice(2);
const base = 'http://192.168.67.28:30300';
const auth = 'Basic ' + Buffer.from('admin:' + process.env.GRAFANA_PW).toString('base64');
const dash = [['tk-red', '1-red'], ['tk-jvm', '2-jvm'], ['tk-business', '3-business'], ['tk-cluster', '4-cluster'], ['tk-network', '5-network']];
(async () => {
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
  const ctx = await b.newContext({ viewport: { width: 1600, height: 2300 }, extraHTTPHeaders: { Authorization: auth } });
  const page = await ctx.newPage();
  for (const [uid, name] of dash) {
    await page.goto(`${base}/d/${uid}?orgId=1&var-cluster=prod&from=now-30m&to=now&kiosk`, { waitUntil: 'networkidle', timeout: 90000 }).catch(() => {});
    await page.waitForTimeout(12000);
    await page.screenshot({ path: `${out}/dashboard-${name}.png`, fullPage: true });
    console.log('dashboard', name);
  }
  // Explore: Tempo trace
  const pane = (ds, q, qt) => encodeURIComponent(JSON.stringify({ a: { datasource: ds, queries: [{ refId: 'A', datasource: { type: ds, uid: ds }, ...q }], range: { from: 'now-3h', to: 'now' } } }));
  await page.setViewportSize({ width: 1600, height: 1100 });
  await page.goto(`${base}/explore?schemaVersion=1&orgId=1&panes=${pane('tempo', { queryType: 'traceql', query: TID })}`, { waitUntil: 'networkidle', timeout: 90000 }).catch(() => {});
  await page.waitForTimeout(8000);
  await page.screenshot({ path: `${out}/explore-1-tempo-trace.png`, fullPage: true });
  // span 클릭 -> "Logs for this span" (trace -> logs)
  try {
    await page.getByText('order-payment-service', { exact: false }).first().click({ timeout: 8000 });
    await page.waitForTimeout(1500);
    await page.getByRole('button', { name: /logs for this span/i }).first().click({ timeout: 8000 });
    await page.waitForTimeout(8000);
    await page.screenshot({ path: `${out}/explore-2-trace-to-logs.png`, fullPage: true });
    console.log('trace->logs clicked');
  } catch (e) { console.log('trace->logs click failed:', String(e).split('\n')[0]); }
  // Explore: Loki (trace_id 필터) -> derived field(Tempo trace) 링크
  await page.goto(`${base}/explore?schemaVersion=1&orgId=1&panes=${pane('loki', { expr: `{cluster="prod"} | trace_id="${TID}"`, queryType: 'range' })}`, { waitUntil: 'networkidle', timeout: 90000 }).catch(() => {});
  await page.waitForTimeout(8000);
  try { await page.locator('[aria-label="Log row"], [data-testid="logs-row"], tr').filter({ hasText: 'trace_id' }).first().click({ timeout: 6000 }); await page.waitForTimeout(2000); } catch (e) {}
  await page.screenshot({ path: `${out}/explore-3-loki-by-trace-id.png`, fullPage: true });
  try {
    await page.getByText('Tempo trace').first().click({ timeout: 8000 });
    await page.waitForTimeout(8000);
    await page.screenshot({ path: `${out}/explore-4-loki-to-tempo.png`, fullPage: true });
    console.log('loki->tempo clicked');
  } catch (e) { console.log('loki->tempo click failed:', String(e).split('\n')[0]); }
  await b.close();
})();
