// 에이전트 정의 개편 보고 덱 생성기.
// 실행 (저장소 루트에서):
//   NODE_PATH=<pptxgenjs 가 설치된 node_modules> \
//   PPTX_APPLY_THEME=<pptx 스킬>/scripts/apply_theme.js \
//   node HUMAN/build_agent_refactor_deck.js
// PPTX_APPLY_THEME 이 없으면 테마 색을 쓰지 못해 Office 기본 색으로 열린다.
// 수치의 출처: 2026-12-22 작업 세션의 실제 명령 출력 (git HEAD 버전과 작업본 비교, 훅 시험, 검사 스크립트).
const path = require("path");
const pptxgen = require("pptxgenjs");

const OUT = path.join(__dirname, "agent-definitions-refactor-2026-12-22.pptx");
const THEME = {
  name: "Agent Refactor",
  headFontFace: "Apple SD Gothic Neo",
  bodyFontFace: "Apple SD Gothic Neo",
  colors: {
    dk1: "1F2933", lt1: "FFFFFF", dk2: "52606D", lt2: "F1F4F6",
    accent1: "0E7C7B", accent2: "C8553D", accent3: "E0A526",
    accent4: "3E5C76", accent5: "9AA5B1", accent6: "2F855A",
    hlink: "0E7C7B", folHlink: "52606D",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "에이전트 정의 개편 보고";
pres.author = "DEVOPS";
const C = pres.SchemeColor;
const W = 13.33;
const MX = 0.6;
const CW = W - MX * 2;
const FOOT = "DEVOPS · 에이전트 정의 개편 · 2026-12-22";

// ---- 글자 넘침 추정 (이 PC 에 렌더러가 없어 생성 시점에 계산으로 확인한다) ----
const warnings = [];
function textWidthIn(str, pt) {
  let em = 0;
  for (const ch of str) {
    const code = ch.codePointAt(0);
    if (code > 0x2e7f) em += 1.0;
    else if (ch === " ") em += 0.3;
    else if (/[A-Z0-9@#%&→]/.test(ch)) em += 0.62;
    else em += 0.52;
  }
  return (em * pt) / 72;
}
function estimateHeight(paragraphs, pt, w, gapPt = 0) {
  let lines = 0;
  for (const p of paragraphs) lines += Math.max(1, Math.ceil(textWidthIn(p, pt) / (w * 0.97)));
  return (lines * pt * 1.25 + (paragraphs.length - 1) * gapPt) / 72;
}
function fitCheck(label, paragraphs, pt, w, h, gapPt) {
  const need = estimateHeight(paragraphs, pt, w, gapPt);
  if (need > h + 0.02) warnings.push(`${label}: 필요 ${need.toFixed(2)}in > 상자 ${h.toFixed(2)}in`);
}

let current = null; // { slide, n }
let slideNo = 0;
let boxNo = 0;
function T(text, o) {
  const paragraphs = Array.isArray(text) ? text.map((r) => r.text) : String(text).split("\n");
  const gap = o.paraSpaceAfter || 0;
  fitCheck(`slide ${slideNo} "${paragraphs[0].slice(0, 18)}"`, paragraphs, o.fontSize, o.w, o.h, gap);
  const payload = Array.isArray(text)
    ? text.map((r, i) => ({
        text: r.text,
        options: Object.assign({ breakLine: i < text.length - 1 }, r.options || {}),
      }))
    : text;
  current.addText(payload, Object.assign({ isTextBox: true, margin: 0, valign: "top", objectName: `text-${slideNo}-${++boxNo}` }, o));
}
function card(x, y, w, h, color, name) {
  current.addShape(pres.ShapeType.roundRect, {
    x, y, w, h, rectRadius: 0.08, fill: { color: color || C.background2 }, line: { type: "none" },
    objectName: name || `card-${slideNo}-${++boxNo}`,
  });
}
function arrow(x, y, w, h, color) {
  current.addShape(pres.ShapeType.line, {
    x, y, w, h, line: { color: color || C.text2, width: 1.75, endArrowType: "triangle" },
    objectName: `arrow-${slideNo}-${++boxNo}`,
  });
}
function bullets(items, o) {
  T(items.map((t) => ({ text: t, options: { bullet: { indent: 16 } } })), Object.assign({ paraSpaceAfter: 6 }, o));
}

// ---- 레이아웃 ----
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: THEME.colors.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 2.35, w: CW, h: 1.3, fontSize: 44, bold: true, color: C.background1, align: "left", valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MX, y: 3.8, w: CW, h: 1.6, fontSize: 20, color: C.accent5, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 0.45, w: CW, h: 0.8, fontSize: 36, bold: true, color: C.text1, align: "left", valign: "top", margin: 0 }, text: "" } },
    { text: { text: FOOT, options: { x: MX, y: 7.0, w: 8, h: 0.3, fontSize: 10, color: C.accent5, margin: 0 } } },
  ],
  slideNumber: { x: W - MX - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
});
pres.defineSlideMaster({
  title: "CLOSING_DARK",
  background: { color: THEME.colors.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 0.45, w: CW, h: 0.8, fontSize: 36, bold: true, color: C.background1, align: "left", valign: "top", margin: 0 }, text: "" } },
    { text: { text: FOOT, options: { x: MX, y: 7.0, w: 8, h: 0.3, fontSize: 10, color: C.accent5, margin: 0 } } },
  ],
  slideNumber: { x: W - MX - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
});

function slide(masterName, sectionTitle, title, notes) {
  current = pres.addSlide({ masterName, sectionTitle });
  slideNo += 1;
  boxNo = 0;
  fitCheck(`slide ${slideNo} title`, [title], masterName === "TITLE_DARK" ? 44 : 36, CW, masterName === "TITLE_DARK" ? 1.3 : 0.8);
  current.addText(title, { placeholder: "title" });
  if (notes) current.addNotes(notes);
  return current;
}

// =====================================================================
const S0 = "개요";
const S1 = "무엇이 있었나";
const S2 = "어떻게 고쳤나";
const S3 = "무엇이 달라졌나";

// 1. 표지
pres.addSection({ title: S0 });
slide("TITLE_DARK", S0, "에이전트 정의 개편 보고",
  "대상은 .claude/agents 의 에이전트 7개, .claude/commands 의 커맨드 3개다. 기존 내용, 참고한 것, 고친 이유, 미친 영향 순서로 설명한다. 모든 수치는 2026-12-22 작업 세션에서 실제로 실행한 명령의 출력이다. 변경은 아직 커밋하지 않았다.");
current.addText("기존 내용 · 참고한 것 · 고친 이유 · 미친 영향\n2026-12-22 · 브랜치 review/full-audit-2026-12-22 · 작성 당시 미커밋 작업본 기준", { placeholder: "body" });

// 2. 결론
slide("CONTENT", S0, "결론: 상태를 빼고 구조로 강제했다",
  "세 가지를 바꿨다. 첫째, 에이전트 파일 안에 쌓여 있던 시점이 다른 상태 서술 세 겹을 없앴다. 상태는 CLAUDE.md 현재 상태와 PROGRESS.md 에만 둔다. 둘째, 7개 파일에 복사돼 있던 공통 블록을 한 파일로 옮겼다. 셋째, 글로만 지키던 규칙 두 가지를 훅으로, 드리프트 점검을 스크립트로 옮겼다.");
const stats = [
  ["3겹 → 0", "에이전트 파일 안의\n시점이 다른 상태 서술", C.accent2],
  ["7벌 → 1곳", "모든 파일에 복사돼 있던\n공통 블록", C.accent4],
  ["0 → 3", "가드 훅 2개와\n드리프트 검사 스크립트 1개", C.accent1],
];
stats.forEach(([big, label, color], i) => {
  const x = MX + i * 4.1;
  card(x, 1.65, 3.9, 2.75);
  T(big, { x: x + 0.3, y: 1.9, w: 3.3, h: 1.1, fontSize: 36, bold: true, color });
  T(label, { x: x + 0.3, y: 3.15, w: 3.3, h: 0.95, fontSize: 16, color: C.text2 });
});
T([
  { text: "왜: 낡은 서술이 최신 서술과 한 파일에 섞여 있어, 에이전트가 폐기된 이름과 지난 상태를 따를 수 있었다.", options: {} },
  { text: "영향: 에이전트 정의는 더 이상 세션마다 고칠 필요가 없고, 경계 위반은 실행 시점에 차단된다.", options: {} },
], { x: MX, y: 4.65, w: CW, h: 1.6, fontSize: 18, color: C.text1, paraSpaceAfter: 10 });
T("에이전트 = 역할과 지시문을 받은 AI 작업자 · 훅 = 도구를 실행하기 직전에 자동으로 도는 검사 · 드리프트 = 문서와 실제가 어긋나는 것", { x: MX, y: 6.4, w: CW, h: 0.35, fontSize: 13, color: C.text2 });

// 3. 세 겹 구조
pres.addSection({ title: S1 });
slide("CONTENT", S1, "기존 파일은 세 겹으로 쌓여 있었다",
  "기존 에이전트 파일 7개는 모두 같은 구조였다. 맨 위에 12월 6일 갱신 블록, 그 아래 12월 4일 현재 상태 블록, 맨 아래에 처음 쓴 초안 본문이 있었다. 어느 층이 맞는지는 '이 절이 아래보다 우선한다' 는 문구로만 정해졌다. 본문에는 검증 프로토콜과 자가 검증 커맨드가 있었는데 폐기된 초안의 이름을 쓰고 있었다.");
const layers = [
  ["1층 · 최신 갱신 (12-06)", "앱 버전, Gate 판정, 측정값, 최신 TS 번호", C.accent3, C.text1],
  ["2층 · 현재 상태 (12-04)", "설계 요약, 클러스터 상태, 진행, Git, 공통 규칙, 다음 할 일", C.accent4, C.background1],
  ["3층 · 초안 본문", "페르소나 문장, 책임, 금지 사항, 검증 커맨드 (폐기된 설계 기준)", C.accent2, C.background1],
];
layers.forEach(([head, body, fill, fg], i) => {
  const y = 1.65 + i * 1.6;
  card(MX, y, 6.2, 1.35, fill);
  T(head, { x: MX + 0.3, y: y + 0.2, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: fg });
  T(body, { x: MX + 0.3, y: y + 0.68, w: 5.6, h: 0.55, fontSize: 14, color: fg });
});
T("위 층이 아래 층보다 우선한다", { x: MX, y: 6.4, w: 6.2, h: 0.35, fontSize: 12, italic: true, color: C.text2 });
T("무엇이 문제였나", { x: 7.3, y: 1.65, w: 5.4, h: 0.4, fontSize: 20, bold: true, color: C.text1 });
bullets([
  "우선순위가 문구에만 의존했다. 아래 층을 지우지 않아 낡은 지시가 계속 읽혔다.",
  "세션을 마칠 때마다 7개 파일에 상태 블록을 덧붙였다. 덧붙일수록 모순이 늘었다.",
  "판정 기준(검증 프로토콜, 자가 검증 커맨드)이 가장 낡은 3층에 있었다.",
  "2층 블록은 7개 파일에 같은 글이 복사돼 있었다.",
], { x: 7.3, y: 2.2, w: 5.4, h: 4.2, fontSize: 15, color: C.text1, paraSpaceAfter: 10 });

// 4. 모순 표
slide("CONTENT", S1, "같은 파일 안에서 서로 모순됐다",
  "표의 가운데 열은 기존 파일의 12월 4일 절과 초안 본문에 적혀 있던 내용이고, 오른쪽 열은 같은 파일의 12월 6일 절 또는 CONTRACTS.md, PROGRESS.md 의 실제 값이다. 위 네 줄은 상태가 낡은 경우, 아래 네 줄은 설계 자체가 폐기된 경우다.");
const hdr = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text1 } } });
const rows = [
  [hdr("항목"), hdr("기존 파일의 아래 층"), hdr("실제 (개편 당시 · 계약 문서)")],
  ["Gate 2 · Gate 4", "FAIL", "PASS (12-05 재검증)"],
  ["서비스 이미지 태그", "0.1.3 · edge-gateway 0.1.4", "0.2.7"],
  ["트러블슈팅 번호", "\"TS-061 부터\"", "최신 TS-130"],
  ["포트폴리오 덱", "\"Marp/PPTX 는 아직 없음\"", "있음 (slides.md, build.sh)"],
  ["서비스 구성", "4개 (order-tx-service 등)", "7개 MSA"],
  ["네임스페이스", "hyperscale / data-ha", "ticketing / data"],
  ["클러스터", "4개 (staging 포함)", "core 프로필 3개"],
  ["관측 스택", "기존 platform 스택 재사용", "이 프로젝트가 한 번 설치"],
];
current.addTable(rows, {
  x: MX, y: 1.6, w: CW, colW: [2.7, 4.5, 4.93], fontSize: 14, color: C.text1,
  border: { type: "solid", pt: 0.75, color: THEME.colors.lt2 }, rowH: 0.52, valign: "middle",
  fill: { color: C.background1 }, margin: [0, 0.11, 0, 0.11], objectName: "contradiction-table",
});
T("출처: git HEAD 의 .claude/agents/*.md, CONTRACTS.md §2, PROGRESS.md §1", { x: MX, y: 6.45, w: CW, h: 0.3, fontSize: 11, color: C.text2 });

// 5. 중복 실측
slide("CONTENT", S1, "파일의 절반이 복사본이었다",
  "git HEAD 의 에이전트 파일 7개에서 빈 줄을 빼고, 7개 파일 모두에 글자 그대로 들어 있는 줄을 셌다. 16줄, 2,487자가 전부 같았다. 파일마다 본문 글자의 44~54% 다. 12월 6일 공통 줄처럼 거의 같지만 한두 글자 다른 줄은 이 수치에 넣지 않았으므로 실제 중복은 이보다 크다.");
current.addChart(pres.charts.BAR, [{
  name: "공통 블록 비율 (%)",
  labels: ["backend-tx", "devsecops", "gate-verifier", "infra-mw", "observability", "portfolio", "sre-chaos"],
  values: [44.3, 47.9, 50.0, 49.0, 48.6, 54.2, 51.2],
}], {
  x: MX, y: 1.6, w: 7.6, h: 4.9, barDir: "bar", chartColors: [THEME.colors.accent2],
  showTitle: true, title: "파일별 공통 블록 비율 (글자 수 기준, %)", titleFontSize: 14, titleFontFace: "+mn-lt", titleColor: THEME.colors.dk1,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt", dataLabelColor: THEME.colors.dk1,
  dataLabelFormatCode: "0.0",
  catAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 12, catAxisLabelColor: THEME.colors.dk2, catAxisOrientation: "maxMin",
  valAxisLabelFontFace: "+mn-lt", valAxisLabelFontSize: 11, valAxisLabelColor: THEME.colors.dk2, valAxisMinVal: 0, valAxisMaxVal: 60,
  valGridLine: { color: THEME.colors.lt2, size: 0.75 }, catGridLine: { style: "none" }, showLegend: false,
  objectName: "duplication-chart",
});
card(8.6, 1.6, 4.13, 2.5);
T("16줄 · 2,487자", { x: 8.9, y: 1.85, w: 3.6, h: 0.7, fontSize: 32, bold: true, color: C.accent2 });
T("7개 파일 전부에 글자 그대로 들어 있던 분량", { x: 8.9, y: 2.75, w: 3.6, h: 1.0, fontSize: 16, color: C.text2 });
T("한 곳을 고치면 나머지 여섯 곳이 어긋난다. 실제로 12-06 갱신 때 2층 블록은 고치지 않고 1층을 새로 얹었다.", { x: 8.6, y: 4.4, w: 4.13, h: 1.5, fontSize: 15, color: C.text1 });
T("실측: git HEAD 버전, 빈 줄 제외, 7개 파일 모두에 동일한 줄", { x: MX, y: 6.55, w: CW, h: 0.3, fontSize: 11, color: C.text2 });

// 6. 실제 비용
slide("CONTENT", S1, "낡은 지시는 실제로 비용을 냈다",
  "이 프로젝트에서 실제로 있었던 세 건이다. 첫째는 12월 22일, 18일 묵은 체크아웃을 읽고 문서 5개와 덱 22장을 쓴 일이다. 문서 5개는 main 에 머지됐다가 같은 날 되돌려졌고, 덱은 저장소 밖에 있었다. 둘째 TS-130 은 부하 생성기 옵션을 빠뜨려 측정이 무효가 되고 노드 OOM 이 난 일이다. 셋째 TS-129 는 로컬에서만 맞는 전제로 수정을 진행한 일이다. 아래 줄의 공통점은 발표자의 해석이다.");
const incidents = [
  ["2026-12-22", "묵은 체크아웃으로 쓴 문서", "18일 전 상태를 읽고 문서 5개와 덱 22장 작성. 문서 5개가 PR #2 로 main 에 머지됐다가 같은 날 PR #3 으로 되돌려짐.", "docs/discussion/2026-12-22-stale-docs"],
  ["TS-130", "기준과 다른 조건으로 측정", "생성기 옵션 누락. 측정 무효, prod-w2 노드 OOM 9건, 멱등키 6건 잔류.", "PROGRESS.md §3-8-3"],
  ["TS-129", "확인하지 않은 전제", "L1 캐시가 읽기 지연을 낮춘다는 전제. 로컬에서는 효과, prod 에서는 효과 없음.", "docs/reports/debates/ts129-*"],
];
incidents.forEach(([tag, head, body, src], i) => {
  const x = MX + i * 4.1;
  card(x, 1.65, 3.9, 3.75);
  T(tag, { x: x + 0.3, y: 1.9, w: 3.3, h: 0.4, fontSize: 14, bold: true, color: C.accent2 });
  T(head, { x: x + 0.3, y: 2.35, w: 3.3, h: 0.75, fontSize: 18, bold: true, color: C.text1 });
  T(body, { x: x + 0.3, y: 3.2, w: 3.3, h: 1.5, fontSize: 14, color: C.text1 });
  T(src, { x: x + 0.3, y: 4.85, w: 3.3, h: 0.4, fontSize: 10, color: C.text2 });
});
T("공통점 (해석): 셋 다 '기억해서 지켜야 하는 규칙' 이었다. 그래서 규칙을 글로 더 쓰는 대신, 시작 절차와 훅과 검사로 옮겼다.", { x: MX, y: 5.7, w: CW, h: 0.8, fontSize: 17, bold: true, color: C.text1 });

// 7. 참고한 것
pres.addSection({ title: S2 });
slide("CONTENT", S2, "참고한 것: 공개된 AI 작업 규칙 묶음 두 가지",
  "gstack 은 Garry Tan 의 Claude Code 스킬 묶음이고 로컬 사본을 읽었다. pstack 은 Lauren Tan 의 Cursor 스킬 묶음을 Claude Code 로 옮긴 포트이고 README 와 핵심 스킬 파일을 읽었다. 둘 다 통째로 설치하지 않고, 이 프로젝트의 실측 원칙과 맞는 것만 골라 옮겼다. gstack 의 말투 페르소나와 '완성도는 공짜' 원칙은 가져오지 않았다.");
const refs = [
  ["gstack", C.accent4, [
    "완료 상태 규약: DONE · DONE_WITH_CONCERNS · BLOCKED · NEEDS_CONTEXT",
    "원인 확인 전 수정 금지, 세 번 실패하면 멈추고 보고",
    "디렉토리 잠금과 위험 명령 차단을 훅으로 구현",
    "생성물은 원본과 템플릿을 고쳐 다시 생성",
  ]],
  ["pstack", C.accent1, [
    "브리프는 목표 먼저, 맥락은 파일 경로로 지시",
    "후속 작업은 새 에이전트, 메인이 diff 를 직접 확인",
    "독립 검증자가 못 돌았으면 Gate 는 닫힌 채로",
    "실행으로 증명된 지적만 판정에 사용",
    "숫자를 믿기 전에 무엇이 제한했는지 설명",
    "같은 지시를 두 번 쓰면 글 대신 구조로",
  ]],
];
refs.forEach(([name, color, items], i) => {
  const x = MX + i * 6.17;
  card(x, 1.65, 5.97, 4.1);
  T(name, { x: x + 0.3, y: 1.85, w: 5.3, h: 0.5, fontSize: 24, bold: true, color });
  bullets(items, { x: x + 0.3, y: 2.55, w: 5.4, h: 3.1, fontSize: 16, color: C.text1, paraSpaceAfter: 8 });
});
T("가져오지 않은 것: gstack 의 말투 · 브랜드 페르소나와 \"완성도는 공짜\" 원칙, pstack 의 다중 하네스 지원과 모델 배정표", { x: MX, y: 6.0, w: CW, h: 0.7, fontSize: 14, color: C.text2 });

// 8. 새 구조
slide("CONTENT", S2, "새 구조: 상태 · 규칙 · 역할 분리",
  "변하는 상태는 CLAUDE.md 현재 상태와 PROGRESS.md 에만 있다. 모든 에이전트에 공통인 규칙은 shared/operating-rules.md 한 곳에 있다. 에이전트 파일에는 변하지 않는 것만 남겼다. 훅은 에이전트가 실행되는 동안에만 걸리고, 검사 스크립트는 .claude 를 고친 뒤 실행한다.");
const node = (x, y, w, h, head, body, fill, fg) => {
  card(x, y, w, h, fill);
  T(head, { x: x + 0.25, y: y + 0.18, w: w - 0.5, h: 0.4, fontSize: 16, bold: true, color: fg });
  T(body, { x: x + 0.25, y: y + 0.62, w: w - 0.5, h: h - 0.75, fontSize: 14, color: fg });
};
node(MX, 1.7, 3.6, 1.6, "변하는 상태", "CLAUDE.md 현재 상태\nPROGRESS.md", C.accent3, C.text1);
node(MX, 3.75, 3.6, 1.6, "공통 규칙 (한 곳)", "shared/operating-rules.md\n시작 절차 · 경계 · 증거 · 보고", C.accent4, C.background1);
node(4.95, 2.45, 3.6, 2.15, "에이전트 7개", "책임 · 소유 경로\n실제로 틀렸던 것\n자가 검증 · 완료 조건", C.text1, C.background1);
node(9.3, 1.7, 3.43, 1.6, "가드 훅 2개", "소유 경로 밖 수정 차단\n검증자의 변경 명령 차단", C.accent1, C.background1);
node(9.3, 3.75, 3.43, 1.6, "검사 스크립트", "옛 이름 · 상태 스냅샷\n없는 경로 · 훅 누락", C.accent6, C.background1);
arrow(4.2, 2.5, 0.75, 0.55);
arrow(4.2, 4.55, 0.75, -0.55);
arrow(9.3, 2.5, -0.75, 0.55);
arrow(9.3, 4.55, -0.75, -0.55);
T("읽는다", { x: 4.05, y: 3.38, w: 0.9, h: 0.3, fontSize: 12, color: C.text2, align: "center" });
T("강제 · 검사", { x: 8.6, y: 3.38, w: 1.1, h: 0.3, fontSize: 12, color: C.text2, align: "center" });
T("에이전트 파일에는 날짜, 버전, Gate 판정, 할 일 목록을 쓰지 않는다. 그래서 세션이 끝나도 고칠 것이 없다.", { x: MX, y: 5.75, w: CW, h: 0.8, fontSize: 17, bold: true, color: C.text1 });

// 9. 파일 구성 전후
slide("CONTENT", S2, "에이전트 파일 구성, 전과 후",
  "왼쪽은 기존 파일의 구성, 오른쪽은 새 파일의 구성이다. 페르소나 문장('당신은 시니어 … 엔지니어입니다')은 뺐다. 역할 연기는 결과물의 질을 올리지 못하고 근거 없는 확신만 부추긴다고 판단했다. 대신 책임 한 문장과 완료 조건으로 정의했다. '실제로 틀렸던 것' 표는 TS 번호나 문서 절을 근거로 붙였다.");
const cols = [
  ["전", C.accent2, [
    "최신 갱신 블록 (날짜 · 버전 · Gate 판정)",
    "현재 상태 블록 (7개 파일 공통 복사)",
    "이 역할의 다음 할 일",
    "페르소나 문장: \"당신은 시니어 …\"",
    "초안 기준의 책임과 금지 사항",
    "옛 이름을 쓰는 검증 커맨드",
  ]],
  ["후", C.accent1, [
    "책임 한 문장",
    "공통 규칙을 먼저 읽으라는 지시",
    "소유 경로 표와 기준 문서",
    "흐름도 (Mermaid)",
    "이 영역에서 실제로 틀렸던 것 (TS 근거)",
    "자가 검증 명령 (존재를 확인한 경로)",
    "완료 조건",
  ]],
];
cols.forEach(([name, color, items], i) => {
  const x = MX + i * 6.17;
  card(x, 1.65, 5.97, 4.45);
  T(name, { x: x + 0.3, y: 1.82, w: 5.3, h: 0.55, fontSize: 28, bold: true, color });
  bullets(items, { x: x + 0.3, y: 2.6, w: 5.4, h: 3.4, fontSize: 17, color: C.text1, paraSpaceAfter: 8 });
});
T("페르소나는 뺐다. 역할 연기 대신 책임 · 경계 · 완료 조건으로 정의한다.", { x: MX, y: 6.3, w: CW, h: 0.4, fontSize: 15, bold: true, color: C.text1 });

// 10. 구조로 강제
slide("CONTENT", S2, "글 대신 구조로 강제한 세 가지",
  "첫 번째 훅은 실행 에이전트 6개의 Edit 와 Write 를 소유 경로 안으로 제한한다. 두 번째 훅은 gate-verifier 의 Bash 에서 변경 명령을 막는다. 검사 스크립트는 옛 이름, 상태 스냅샷, 없는 경로, 훅 누락을 잡는다. 시험은 훅 스크립트에 입력을 직접 넣어 실행한 결과다. 실제 서브에이전트가 실행되는 동안의 동작은 아직 확인하지 않았다.");
const guards = [
  ["guard-paths.py", "실행 에이전트 6개", "소유 경로 밖의 Edit · Write 를 차단한다.", "시험 8건: 허용 4 · 차단 4, 전부 기대대로", C.accent1],
  ["guard-readonly-bash.py", "gate-verifier", "커밋, 배포, 삭제, 부하 · 카오스 실행 같은 변경 명령을 차단한다.", "시험 27건: 차단 10/10 · 허용 17/17", C.accent4],
  ["check-agents.py", ".claude 전체", "옛 이름, 상태 스냅샷, 없는 경로, 훅 누락을 검사한다.", "새 파일 통과, 옛 gate-verifier.md 에서 검출", C.accent6],
];
guards.forEach(([name, who, what, test, color], i) => {
  const x = MX + i * 4.1;
  card(x, 1.65, 3.9, 3.9);
  T(name, { x: x + 0.3, y: 1.9, w: 3.3, h: 0.45, fontSize: 17, bold: true, color });
  T(who, { x: x + 0.3, y: 2.4, w: 3.3, h: 0.35, fontSize: 13, color: C.text2 });
  T(what, { x: x + 0.3, y: 2.95, w: 3.3, h: 1.25, fontSize: 15, color: C.text1 });
  T(test, { x: x + 0.3, y: 4.4, w: 3.3, h: 0.9, fontSize: 14, bold: true, color: C.text1 });
});
T("에이전트 7개의 훅 명령 문자열을 그대로 실행해 7/7 차단을 확인했다 (스크립트 단위 실측, 실제 서브에이전트 실행 중 동작은 미확인).", { x: MX, y: 5.85, w: CW, h: 0.8, fontSize: 15, color: C.text1 });

// 11. 영향
pres.addSection({ title: S3 });
slide("CONTENT", S3, "영향: 누구에게 무엇이 달라지나",
  "메인 세션은 세션을 마칠 때 에이전트 파일을 건드리지 않는다. TS 번호를 브리프로 할당하는 것은 기존 관행과 다르다. 실행 에이전트는 소유 경로 밖을 수정할 수 없다. gate-verifier 는 부하와 카오스를 직접 다시 돌릴 수 없고, 재측정이 필요하면 미검증으로 보고한다. 에이전트 정의의 크기는 48,297 바이트에서 30,119 바이트로 줄었다.");
const impact = [
  [hdr("대상"), hdr("달라진 것")],
  ["메인 세션", "세션 종료 때 CLAUDE.md · PROGRESS.md 만 갱신. 브리프 양식 사용, TS 번호 할당, diff 직접 확인"],
  ["실행 에이전트 6개", "시작 때 fetch 와 상태 파일 읽기. 소유 경로 밖 수정 차단. 보고는 상태 4종과 증거 라벨"],
  ["gate-verifier", "변경 명령 불가 (부하 · 카오스 재실행 포함). 실행 못 한 항목은 미검증. 조건부 PASS 없음"],
  ["문서", "DEVELOPMENT_PLAN.md 의 옛 이름 수정, CLAUDE.md 에 §5 에이전트 정의 관리 추가"],
];
current.addTable(impact, {
  x: MX, y: 1.6, w: 8.2, colW: [2.2, 6.0], fontSize: 14, color: C.text1,
  border: { type: "solid", pt: 0.75, color: THEME.colors.lt2 }, rowH: [0.5, 0.95, 0.95, 0.95, 0.95], valign: "middle",
  fill: { color: C.background1 }, margin: [0, 0.11, 0, 0.11], objectName: "impact-table",
});
card(9.1, 1.6, 3.63, 4.45);
T("−37.6%", { x: 9.4, y: 1.85, w: 3.1, h: 0.95, fontSize: 48, bold: true, color: C.accent1 });
T("에이전트 정의 7개의 크기", { x: 9.4, y: 2.95, w: 3.1, h: 0.4, fontSize: 15, color: C.text2 });
T("48,297 → 30,119 바이트", { x: 9.4, y: 3.4, w: 3.1, h: 0.4, fontSize: 15, bold: true, color: C.text1 });
T("공통 규칙 6,134 바이트는 한 파일에 따로 있다. 에이전트가 읽는 양은 줄고, 읽는 내용은 전부 현재 설계 기준이다.", { x: 9.4, y: 4.0, w: 3.1, h: 1.7, fontSize: 15, color: C.text1 });
T("실측: wc -c, git HEAD 버전과 작업본 비교", { x: MX, y: 6.45, w: CW, h: 0.3, fontSize: 11, color: C.text2 });

// 12. 미확인 · 다음
slide("CLOSING_DARK", S3, "확인하지 못한 것과 다음 후보",
  "확인하지 못한 것을 먼저 말한다. 훅은 스크립트 단위로만 시험했다. 에이전트 정의는 세션 시작 때 읽히므로 실제 동작은 다음 세션에서 확인해야 한다. 오른쪽은 이번 작업에서 드러난 빈자리다. 문서 영역에 담당 에이전트가 없고, 클러스터 기동과 세션 마무리 같은 반복 절차가 산문으로만 적혀 있다.");
T("확인하지 못한 것", { x: MX, y: 1.6, w: 5.8, h: 0.45, fontSize: 20, bold: true, color: C.accent3 });
bullets([
  "훅이 실제 서브에이전트 실행 중에 걸리는지 (다음 세션에서 확인)",
  "Edit · Write 훅 입력의 file_path 필드 (공식 문서에서 미확인, 없으면 통과)",
  "이 덱의 PowerPoint 화면 (LibreOffice 로는 전 쪽 확인)",
  "작성 당시 변경 전체가 미커밋 상태",
], { x: MX, y: 2.3, w: 5.8, h: 4.2, fontSize: 17, color: C.background1, paraSpaceAfter: 14 });
T("다음 후보", { x: 6.9, y: 1.6, w: 5.8, h: 0.45, fontSize: 20, bold: true, color: C.accent3 });
bullets([
  "문서 담당 에이전트 (docs · HOWTOUSE · edudoc 에 소유자가 없음)",
  "클러스터 기동 · 종료 스킬 (5단계 절차가 산문으로만 있음)",
  "세션 마무리 스킬 (상태 갱신과 작업 기록)",
  "릴리스 스킬 (빌드 → 스캔 → 푸시 → Sync → 스모크)",
  "토론 스킬과 Gate 밖 변경의 검증 커맨드",
  "세션 시작 때 원격과의 차이를 알리는 훅",
], { x: 6.9, y: 2.3, w: 5.8, h: 4.4, fontSize: 17, color: C.background1, paraSpaceAfter: 12 });

// =====================================================================
(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.PPTX_APPLY_THEME) {
    const { applyTheme } = require(process.env.PPTX_APPLY_THEME);
    await applyTheme(OUT, THEME);
    // 한글 글꼴: 테마의 동아시아 글꼴이 비어 있으면 뷰어가 명조 계열로 대체한다.
    const JSZip = require("jszip");
    const fs = require("fs");
    const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
    const themeFile = Object.keys(zip.files).find((n) => /^ppt\/theme\/theme\d+\.xml$/.test(n));
    let xml = await zip.file(themeFile).async("string");
    xml = xml.replace(/<a:ea typeface="[^"]*"\s*\/>/g, `<a:ea typeface="${THEME.bodyFontFace}"/>`);
    const clean = new JSZip(); // 폴더 항목 없이 다시 묶는다
    for (const name of Object.keys(zip.files)) {
      if (zip.files[name].dir) continue;
      clean.file(name, name === themeFile ? xml : await zip.file(name).async("nodebuffer"), { createFolders: false });
    }
    fs.writeFileSync(OUT, await clean.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
    console.log("theme applied (ea font set)");
  } else {
    console.log("WARN: PPTX_APPLY_THEME 미설정 — 테마 색 미적용");
  }
  console.log(`slides=${slideNo} -> ${OUT}`);
  if (warnings.length) {
    console.log("TEXT-FIT WARNINGS:\n" + warnings.join("\n"));
    process.exitCode = 1;
  } else {
    console.log("text-fit: 추정상 넘침 0");
  }
})();
