// Mermaid 원본을 브라우저에서 배치한 뒤 도형의 좌표만 뽑는다. 그림 파일은 만들지 않는다.
// 사용: node extract.mjs <입력.json> <출력.json>   입력: [{id, src}]  출력: {id: {w, h, items: [...]}}
import fs from "fs";
import path from "path";
import { createRequire } from "module";
const CLI = process.env.MERMAID_CLI || "/opt/homebrew/lib/node_modules/@mermaid-js/mermaid-cli";
const require = createRequire(path.join(CLI, "package.json"));
const puppeteer = require("puppeteer");
const jobs = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const B = (w) => fs.readFileSync(new URL(`./fonts/NotoSansKR-${w}.ttf`, import.meta.url)).toString("base64");
const browser = await puppeteer.launch({ headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
await page.setViewport({ width: 4000, height: 3000 });
await page.setContent(`<style>@font-face{font-family:"Noto Sans KR";src:url(data:font/ttf;base64,${B("Regular")})}@font-face{font-family:"Noto Sans KR";font-weight:700;src:url(data:font/ttf;base64,${B("Bold")})}body{margin:0;font-family:"Noto Sans KR"}.node .nodeLabel,.cluster-label{font-weight:700}*{letter-spacing:.02em}</style><div id=o></div>`);
await page.addScriptTag({ path: path.join(CLI, "node_modules/mermaid/dist/mermaid.min.js") });
await page.evaluate(() => Promise.all(["400", "700"].map((w) => document.fonts.load(w + " 16px \"Noto Sans KR\"", "가"))));
const out = {};
for (const j of jobs) {
  out[j.id] = await page.evaluate(async (src, n, o) => {
    mermaid.initialize({ startOnLoad: false, securityLevel: "loose", theme: "neutral", fontFamily: "Noto Sans KR",
      flowchart: { htmlLabels: true, curve: "linear", nodeSpacing: 26 * (o.gap || 1), rankSpacing: 40 * (o.gap || 1), padding: 10, wrappingWidth: o.wrap || 260, useMaxWidth: false, subGraphTitleMargin: { top: 4, bottom: 10 } },
      sequence: { useMaxWidth: false, mirrorActors: false, actorFontSize: 16, noteFontSize: 16, messageFontSize: 16, actorMargin: 14, width: o.seq || 140, wrap: true, height: 46, messageMargin: 26, boxMargin: 6, noteMargin: 8 },
      state: { useMaxWidth: false } });
    const { svg } = await mermaid.render("m" + n, src);
    document.getElementById("o").innerHTML = svg;
    const root = document.querySelector("#o svg"), R = root.getBoundingClientRect();
    const vis = (e) => { const s = getComputedStyle(e), b = e.getBoundingClientRect(); return s.display !== "none" && s.visibility !== "hidden" && s.opacity !== "0" && (b.width > 0 || b.height > 0); };
    const box = (e) => { const b = e.getBoundingClientRect(); return { x: b.x - R.x, y: b.y - R.y, w: b.width, h: b.height }; };
    const paint = (e) => { const s = getComputedStyle(e); return { fill: s.fill, stroke: s.stroke, sw: parseFloat(s.strokeWidth) || 0, dash: s.strokeDasharray !== "none" && !/^0/.test(s.strokeDasharray) }; };
    const txt = (e) => { const c = e.cloneNode(true); c.querySelectorAll("br").forEach((b) => b.replaceWith("\n")); c.querySelectorAll("p").forEach((p) => p.append("\n")); return c.textContent.replace(/[ \t]+/g, " ").trim(); };
    const pts = (e) => { const m = e.getScreenCTM(), L = e.getTotalLength ? e.getTotalLength() : 0; const at = (x, y) => [m.a * x + m.c * y + m.e - R.x, m.b * x + m.d * y + m.f - R.y];
      if (e.tagName === "line") return [at(+e.getAttribute("x1"), +e.getAttribute("y1")), at(+e.getAttribute("x2"), +e.getAttribute("y2"))];
      const d = e.getAttribute("d");
      if (/^[ML\d\s,.\-e]+$/.test(d)) { const v = d.match(/-?[\d.]+(?:e-?\d+)?/g).map(Number), r = []; for (let i = 0; i < v.length; i += 2) r.push(at(v[i], v[i + 1])); return r; }
      return [...Array(9).keys()].map((i) => { const p = e.getPointAtLength((L * i) / 8); return at(p.x, p.y); }); };
    const items = [], T = (e) => ({ color: getComputedStyle(e).color, tfill: getComputedStyle(e).fill });
    const head = (e) => ({ end: !!(e.getAttribute("marker-end") && e.getAttribute("marker-end") !== "none"), start: !!(e.getAttribute("marker-start") && e.getAttribute("marker-start") !== "none") });
    if (root.querySelector("g.node")) {
      root.querySelectorAll("g.cluster").forEach((c) => { const r = c.querySelector("rect"), l = c.querySelector(".cluster-label"); if (!r) return; items.push({ t: "cluster", ...box(r), ...paint(r), text: l ? txt(l) : "", lb: l ? box(l) : null }); });
      root.querySelectorAll(".edgePaths path, path.transition").forEach((p) => { if (vis(p)) items.push({ t: "line", pts: pts(p), ...paint(p), ...head(p) }); });
      root.querySelectorAll("g.edgeLabel").forEach((l) => { const s = txt(l); if (s && vis(l)) items.push({ t: "label", ...box(l.querySelector("foreignObject") || l), text: s }); });
      root.querySelectorAll("g.node").forEach((g) => {
        const s = g.querySelector("rect, polygon, circle, path, ellipse"), l = g.querySelector(".label, .nodeLabel");
        let k = "round";
        if (s.tagName === "polygon") { const p = s.points; k = p.length === 4 && Math.abs(p[0].y - p[2].y) > 1 && Math.abs(p[1].y - p[3].y) < 1 && Math.abs(p[0].x - p[2].x) < 1 ? "diamond" : p.length === 6 ? "hexagon" : "rect"; }
        else if (s.tagName === "circle") k = "oval";
        else if (s.tagName === "path" && /a/i.test(s.getAttribute("d"))) k = "can";
        else if (s.tagName === "rect" && +s.getAttribute("rx") > 12) k = "pill";
        const use = s.tagName === "path" ? [...g.querySelectorAll("path,rect")].find((q) => getComputedStyle(q).fill !== "none") || s : s;
        items.push({ t: "node", k, ...box(s), ...paint(use), text: l ? txt(l) : "", color: l ? getComputedStyle(l.querySelector("span,p,div") || l).color : "" });
      });
    } else {
      root.querySelectorAll("rect, line, path, polygon, text").forEach((e) => {
        if (e.closest("defs, marker, symbol") || !vis(e)) return;
        const cls = e.getAttribute("class") || "";
        if (e.tagName === "text") items.push({ t: "text", ...box(e), text: txt(e), cls, bold: false });
        else if (e.tagName === "rect") items.push({ t: "node", k: "rect", ...box(e), ...paint(e), text: "", cls });
        else if (e.tagName === "polygon") items.push({ t: "node", k: "rect", ...box(e), ...paint(e), text: "", cls });
        else items.push({ t: "line", pts: pts(e), ...paint(e), ...head(e), cls });
      });
    }
    return { w: R.width, h: R.height, items };
  }, j.src, Math.random().toString(36).slice(2), j).catch((e) => ({ error: String(e) }));
}
fs.writeFileSync(process.argv[3], JSON.stringify(out));
await browser.close();
