import { $, el } from "./dom.js";
import { icon } from "./icon.js";
import { look, plainTitle, poster } from "./poster.js";

const CATEGORIES = ["해커톤", "창업", "공모전", "서포터즈", "봉사", "인턴", "교육"];
const REGIONS = ["서울", "경기", "인천", "강원", "대전", "세종", "충북", "충남", "광주", "전북", "전남", "대구", "경북", "부산", "울산", "경남", "제주", "온라인"];
const FIELD = { deadline: "마감일", activity_period: "활동 일정", location: "장소", eligibility: "지원 자격" };
const MOVED = { deadline: "마감일이", activity_period: "활동 일정이", location: "장소가" };
// 화면에 보이는 판단 이름. 코드와 장부에서는 알림·보류·침묵(NOTIFY·HOLD·SILENT)이라 부른다
const DECISION = { NOTIFY: "알림", HOLD: "자격 확인 필요", SILENT: "제외된 공고", FAILED: "확인 불가" };
const WHY = {
  duplicate: "이미 본 공고",
  stale_repost: "정정되기 전 글",
  deadline_conflict: "같은 공고 · 마감일만 다름",
  excluded_by_user: "내가 제외함",
  type_blocked: "추천을 끈 유형",
  ineligible: "지원 자격이 다름",
  major_mismatch: "다른 전공만 가능",
  interest_mismatch: "관심 유형이 아님",
  schedule_conflict: "못 가는 기간과 겹침",
  region_mismatch: "갈 수 없는 지역",
  closed: "이미 마감됨",
};
const ACTION = {
  approve: "문의 메일 발송을 승인했어요 (시뮬레이션)",
  reject: "문의를 보내지 않기로 했어요",
  exclude_once: "이번 활동을 제외했어요",
  restore: "제외를 취소했어요",
  rejudge: "다시 판단해 달라고 했어요",
  block_type: "이 유형 추천을 껐어요",
  missed: "‘이건 알려 줬어야 해요’ · 알림으로 옮겼어요",
  missed_undo: "알림으로 옮긴 것을 되돌렸어요",
};
// 「이건 알려 줬어야 해요」에서 고르는 이유. 서버(glint/pipeline.py 의 MISSED_WHY)와 같은 값이다
const MISSED = {
  eligible: "지원 자격이 돼요",
  interested: "관심 있는 활동이에요",
  schedule: "일정이나 장소가 괜찮아요",
  other: "다른 이유가 있어요",
};
// Glimy 가 제외한 이유에 맞춰 먼저 골라 둘 이유. 프로필 때문에 제외한 경우에는 프로필을 고치는 길도 알려 준다
const MISSED_DEFAULT = { ineligible: "eligible", major_mismatch: "eligible", interest_mismatch: "interested", schedule_conflict: "schedule", region_mismatch: "schedule" };
const SOURCE = { faq: "FAQ", organizer_reply: "주최 측 회신 (시뮬레이션)" };
const KIND = { NOTIFY: "notify", HOLD: "hold", SILENT: "silent" };
// 판단마다 붙는 아이콘. 판단은 언제나 글자 + 아이콘 + 색으로 보여 준다
const ICON = { NOTIFY: "bell", HOLD: "q", SILENT: "archive", FAILED: "minus" };
const VERDICT_ICON = { NOTIFY: "checkc", HOLD: "q", SILENT: "archive", FAILED: "minus" };
const ACTION_ICON = { approve: "send", reject: "x", exclude_once: "off", restore: "undo", rejudge: "refresh", block_type: "off", missed: "bell", missed_undo: "undo" };
// 실제 공고는 아직 Deep Agents 가 아니라 임시 키워드 규칙이 판단한다. 공고 묶음을 바꿀 때 알려 준다
const STUB_NOTE = " 아직은 AI 대신 임시 키워드 규칙으로 판단해요.";
// 문의 메일의 네 단계. 카드와 상세 화면에 지금 어디까지 왔는지 보여 준다
const STEPS = ["메일 초안", "승인하고 보내기", "주최 측 회신", "다시 판단"];
// Deep Agents 판정기는 마감 시각이 없는 당일 마감 공고의 이유를 이 말로 시작한다(glint/judge/deep_agent.py)
const TODAY = /^\s*오늘 마감\s*[·・ㆍ]\s*마감 시간 확인 필요\s*[.:·]?\s*/;
const TODAY_NOTE = "오늘 마감 · 마감 시간 확인 필요";
/** 내 프로필에 적어서 답할 수 있는 질문(나이 · 거주 지역 · 소속 대학 · 졸업 예정 시기). 팀 · 선착순 · 참석 일정은 공고에서 확인한다 */
const PROFILE_Q = /만 나이|살고 있나요|어느 대학교|졸업 예정 시기/;
const asksProfile = (c) => Boolean(c.question) && PROFILE_Q.test(c.question);
const READING = "공고를 읽고 있어요";
const PEEK = { shelf: 8, feed: 5, asks: 3 }; // 처음에 보여 주는 개수. 더 있으면 「모두 보기」, 「전체 보기」로 편다

/** 판단 표시. 색만으로 구분하지 않도록 언제나 「알림 · 자격 확인 필요 · 제외된 공고」 글자와 아이콘을 함께 보여 준다. */
const kind = (code) => KIND[code] || "failed";
const tag = (code, text) => el("span", { class: `tag ${kind(code)}` }, icon(ICON[code] || ICON.FAILED), text ?? DECISION[code || "FAILED"]);
const star = () => el("span", { class: "gstar", "aria-hidden": "true" }, "✦");
const sr = (text) => el("span", { class: "sr" }, text);

let S = null; // 서버가 준 현재 상태
let busy = false;
let filter = null; // 침묵 사유 필터
let fresh = new Set(); // 방금 판단이 바뀐 공고. 불이 켜지는 움직임을 한 번만 보여 준다
let glints = new Set(); // 주최 측 회신으로 자격 확인 필요 → 알림이 된 공고. 반짝임을 한 번 보여 준다
let shelfOpen = false;
let feedOpen = false;
let asksOpen = false;
let pasted = ""; // 공고 넣기 창에 적다 만 글. 창을 닫았다 열어도 남긴다
let cvDraft = ""; // CV 넣기 창에 적다 만 글
const SORT_KEY = "glimy.sort";
let byFit = (() => { try { return localStorage.getItem(SORT_KEY) === "fit"; } catch { return false; } })(); // 「나와 맞는 순」

// --- 날짜와 문장 -------------------------------------------------------------------

const day = (iso) => `${+iso.slice(5, 7)}월 ${+iso.slice(8, 10)}일`;
const weekday = (iso) => "일월화수목금토"[new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)).getDay()];
const readable = (text) => String(text ?? "").replace(/\d{4}-\d{2}-\d{2}/g, day);
/** 받침에 맞는 조사. 끝이 한글이 아니면 받침이 없는 것으로 본다. 「로」는 ㄹ 받침 뒤에도 쓴다 */
const batchim = (text) => {
  const code = String(text).replace(/[^\p{L}\p{N}]+$/u, "").slice(-1).charCodeAt(0) - 0xac00;
  return code >= 0 && code < 11172 ? code % 28 : 0;
};
const ro = (text) => `${text}${[0, 8].includes(batchim(text)) ? "로" : "으로"}`;
const month = (ym) => (ym ? `${ym.slice(0, 4)}년 ${+ym.slice(5)}월` : "미정");
const period = ({ start, end }) => `${start.slice(0, 4)}년 ${day(start)} ~ ${end.slice(0, 4) === start.slice(0, 4) ? "" : `${end.slice(0, 4)}년 `}${day(end)}`;
const dateOf = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
/** 시연 시계(S.clock) 기준으로 마감까지 남은 날. 서버의 days_left 와 같은 셈이다 */
const daysLeft = (c) => (c.deadline ? Math.round((dateOf(c.deadline) - dateOf(S.clock)) / 864e5) : null);
/** 활동 기록의 날짜. 시연 시계 기준으로 오늘, 어제, 그 전은 날짜 */
const ago = (iso) => ({ 0: "오늘", 1: "어제" })[Math.round((dateOf(S.clock) - dateOf(iso)) / 864e5)] || day(iso);
const motion = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
const first = (text) => text.split(/(?<=[.!?])\s/, 1)[0]; // 첫 문장. 나머지 설명은 상세 화면에 있다

function left(c) {
  const d = daysLeft(c);
  if (d === null) return "마감일 미정";
  if (d < 0) return "마감됨";
  return d ? `${d}일 남음` : "오늘 마감";
}

function me(p) {
  const grad = p.expected_graduation ? `${month(p.expected_graduation)} 졸업 예정` : "졸업 예정 시기 미정";
  return [p.degree, p.status, grad, p.major].filter(Boolean).join(" · ");
}

function verdict(c) {
  if (c.decision === null) return "확인하지 못했어요";
  if (c.decision === "SILENT") return c.alert === "no_longer_available" ? "이제 지원할 수 없어요" : "알리지 않았어요";
  if (c.reason_code === "user_missed") return "내가 알림으로 옮겼어요";
  if (c.decision === "NOTIFY") return c.confirmed ? "지원 자격이 확인됐어요" : "지원할 수 있어요";
  if (c.draft?.status === "sent_simulated") return "답을 기다리고 있어요";
  if (c.draft?.status === "rejected") return "자격이 아직 확인되지 않았어요";
  return asksProfile(c) ? "한 가지만 알려 주세요" : "지원 자격을 확인해 보세요";
}

/** 티켓의 판단 줄. 자격 확인 필요는 문의가 어디까지 왔는지 아래 진행 표시가 따로 알려 주므로 승인된 이름을 그대로 쓴다 */
function line(c) {
  if (c.decision !== "HOLD") return verdict(c);
  return asksProfile(c) && !c.draft ? "한 가지만 알려 주세요" : "지원 자격을 확인해 보세요";
}

/** 이유를 「오늘 마감 · 마감 시간 확인 필요」와 나머지로 나눈다. 앞의 것은 눈에 띄는 띠로 따로 보여 준다 */
function reasonOf(c) {
  const text = readable(c.reason);
  const m = text.match(TODAY);
  return m ? [true, text.slice(m[0].length)] : [false, text];
}

function outcome(j) {
  const title = plainTitle(j.title);
  if (j.decision === "NOTIFY") return `알림: ${title}. 지원할 수 있어요.`;
  if (j.decision === "HOLD") return `자격 확인 필요: ${title}. 지원 자격을 확인해 보세요.`;
  if (j.reason_code === "duplicate") return `이미 받은 공고와 같은 활동이에요: ${title}. 원래 카드에 합쳤어요.`;
  if (j.reason_code === "deadline_conflict") return `이미 받은 공고와 같은 활동인데 마감일이 다르게 적혀 있어요: ${title}. 더 이른 날짜로 안내해요.`;
  if (j.decision === "SILENT") return `알림에서 제외했어요: ${title} (${WHY[j.reason_code] || "알릴 필요가 없음"})`;
  return `확인 불가: ${title}. 근거를 확인하지 못했어요.`;
}

/** 문의 메일이 네 단계(메일 초안 → 승인하고 보내기 → 주최 측 회신 → 다시 판단) 중 어디까지 왔는지. 문의가 없으면 null */
function inquiry(c) {
  const status = c.draft?.status;
  if (c.decision === "HOLD" && status === "pending") return { done: 1, label: "메일 초안이 준비됐어요" };
  if (c.decision === "HOLD" && status === "sent_simulated") return { done: 2, label: "주최 측 답장을 기다려요" };
  if (c.decision === "HOLD" && status === "rejected") return { done: 1, label: ACTION.reject, stop: true };
  if (c.decision === "NOTIFY" && c.confirmed && status === "sent_simulated") return { done: 4, label: "주최 측 회신으로 다시 판단했어요" };
  return null;
}

/** 진행 표시. 카드에는 막대 네 칸과 지금 상태, 상세 화면(full)에는 네 단계의 이름까지 보여 준다 */
function progress(st, full = false) {
  const state = (i) => (i < st.done ? "on" : i === st.done && !st.stop ? "now" : "");
  const label = el("p", { class: "state" }, st.label);
  if (!full) {
    label.prepend(el("span", { class: "track", "aria-hidden": "true" }, STEPS.map((_, i) => el("i", { class: state(i) }))));
    return label;
  }
  return el("div", { class: "steps-box" },
    el("ol", { class: "steps", "aria-label": "문의 진행" }, STEPS.map((name, i) => el("li", { class: state(i), "aria-current": state(i) === "now" ? "step" : null },
      el("span", { class: "n", "aria-hidden": "true" }, i < st.done ? icon("check") : String(i + 1)), name))),
    label);
}

// --- 서버와 주고받기 ----------------------------------------------------------------

async function request(path, body) {
  // PDF 와 사진 파일은 JSON 으로 감싸지 않고 그대로 보낸다. 파일 종류는 서버가 앞부분을 보고 다시 가린다
  const file = body instanceof Blob;
  const r = await fetch(path, body && {
    method: "POST",
    headers: { "content-type": file ? body.type || "application/octet-stream" : "application/json" },
    body: file ? body : JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (r.ok) return data;
  throw new Error(typeof data.detail === "string" ? data.detail : "입력한 내용을 다시 확인해 주세요.");
}

/** 버튼 하나를 처리한다. done 은 결과를 사용자에게 알릴 문장이거나, 그 문장을 만드는 함수다. */
async function act(body, done, path = "/api/act") {
  if (busy) return null;
  busy = true;
  document.body.classList.add("busy");
  // 판정기가 원문을 읽는 데 시간이 걸리면 안내 줄로 알려 준다. 금방 끝나면 깜빡이지 않게 보여 주지 않는다
  const slow = setTimeout(() => say(READING), 400);
  try {
    const out = await request(path, body);
    S = out.state;
    fresh = new Set(out.judged.map((j) => j.opp_id));
    // 주최 측 회신으로 자격 확인 필요 → 알림이 된 카드만 반짝인다
    const confirmed = new Set(S.cards.filter((c) => c.confirmed).map((c) => c.opp_id));
    glints = new Set(out.judged.filter((j) => j.before === "HOLD" && j.decision === "NOTIFY" && confirmed.has(j.opp_id)).map((j) => j.opp_id));
    render();
    say(typeof done === "function" ? done(out) : done);
    return out;
  } catch (e) {
    say(e instanceof TypeError ? "서버에 연결하지 못했어요. 잠시 뒤 다시 눌러 주세요." : e.message, true);
    return null;
  } finally {
    clearTimeout(slow);
    if ($("toast").textContent === READING) $("toast").classList.remove("show");
    busy = false;
    document.body.classList.remove("busy");
  }
}

let hide;
function say(text, bad = false) {
  if (!text) return;
  const t = $("toast");
  // 열린 대화 상자는 화면 맨 위 층에 그려지므로, 그 안으로 옮겨야 안내가 가려지지 않는다
  ($("sheet").open ? $("sheet") : document.body).append(t);
  t.textContent = text;
  t.className = `toast show${bad ? " bad" : ""}`;
  clearTimeout(hide);
  hide = setTimeout(() => t.classList.remove("show"), 6000);
}

// --- 티켓 카드 ---------------------------------------------------------------------

const button = (label, onclick, kind = "plain") => el("button", { type: "button", class: kind, onclick }, label);
const link = (label, href, kind = "plain") => el("a", { class: kind, href, target: "_blank", rel: "noopener noreferrer" }, label);

/** 공고 하나에서 할 수 있는 일. main 은 카드에 크게 보이고, rest 는 상세 화면에서 고른다.
 *  [이름, 할 일, 아이콘] 이다. 할 일이 주소면 새 창으로 연다. */
function actions(c, opened = false) {
  const open = () => detail(c);
  const run = (body, done) => async () => { if (await act({ opp_id: c.opp_id, ...body }, done)) $("sheet").close(); };
  const sent = c.draft?.status === "sent_simulated" && ["보낸 메일 보기", () => sentView(c), "mail"];
  if (c.decision === null) return { main: ["다시 판단하기", run({ action: "rejudge" }, "다시 판단했어요."), "refresh"] };
  if (c.decision === "SILENT") {
    return { main: ["벽에서 내리기", run({ action: "exclude" }, "벽에서 내렸어요. 알림에서 제외한 공고에서 다시 볼 수 있어요.")] };
  }
  if (c.decision === "HOLD") {
    if (c.draft?.status === "pending") return { main: ["메일 초안 보기", () => mail(c), "mail"] };
    if (sent) return { main: sent };
    // 프로필로 답할 수 있는 질문만 프로필을 연다. 당일 마감 · 팀 · 선착순 · 참석 일정은 공고 페이지에서 확인하게 한다
    if (asksProfile(c) && !reasonOf(c)[0]) return { main: ["프로필 채우기", profile, "user"] };
    if (opened && c.question && c.url) return { main: ["공고 페이지에서 확인하기", c.url] };
    return { main: !opened && ["원문과 근거", open] };
  }
  return {
    main: opened ? (c.url ? ["신청 페이지 열기", c.url] : ["신청 안내", () => applyGuide(c)])
      : [c.confirmed ? "준비 목록 보기" : "상세 보기", open, "chev"],
    rest: [
      ["이번 활동 제외", run({ action: "exclude" }, "이번 활동만 제외했어요. 같은 유형의 다른 공고는 계속 알려 드릴게요.")],
      c.category && ["이 유형 추천 끄기", run({ action: "block" }, `${c.category} 추천을 껐어요. 내 프로필에서 다시 켤 수 있어요.`)],
      c.reason_code === "user_missed" && ["알림으로 옮긴 것 되돌리기", run({ action: "missed_undo" }, ({ judged }) => `되돌렸어요. ${outcome(judged.at(-1))}`), "undo"],
      opened && sent,
    ].filter(Boolean),
  };
}

function control([label, to, ico], kind) {
  const b = typeof to === "string" ? link(label, to, kind) : button(label, to, kind);
  if (ico === "chev") b.append(icon(ico));
  else if (ico) b.prepend(icon(ico));
  return b;
}

/** 문의 메일의 승인과 거절. values 는 사용자가 초안 창에서 고친 문구다. */
const rejectMail = (c) => async () => {
  if (await act({ action: "reject", draft_id: c.draft.draft_id }, "문의를 보내지 않았어요. 지원 자격은 확인 전으로 남겨 둘게요.")) $("sheet").close();
};
/** 회신은 미리 준비해 둔 것만 온다. 이 문의에 올 회신이 있을 때만 받아 보라고 한다 */
const sentMail = (c) => ({ state }) => {
  if (!state.replay.reply_for.includes(c.opp_id)) return "문의를 보냈어요(시뮬레이션). 아직 주최 측 답이 오지 않았어요.";
  return state.replay.only_replies ? "문의를 보냈어요(시뮬레이션). 아래에서 주최 측 회신을 받아 보세요."
    : "문의를 보냈어요(시뮬레이션). 공고를 더 받다 보면 주최 측 회신도 도착해요.";
};
const approveMail = (c, values) => async () => {
  if (await act({ action: "approve", draft_id: c.draft.draft_id, ...values() }, sentMail(c))) $("sheet").close();
};

// 다른 게시처가 다르게 적은 마감일은 '바뀌었다'가 아니라 아래 deadlineNotes 로 알린다
const changed = (c) => Object.entries(c.changes)
  .filter(([k, v]) => v.old && k !== "eligibility" && !v.other_source)
  .map(([k, v]) => `${MOVED[k]} ${readable(v.old)}에서 ${ro(readable(v.new))} 바뀌었어요.`);
// 장부의 경로 이름 중 화면에 그대로 쓰기 어색한 것
const sourceName = (s) => ({ 수신함: "붙여 넣은 글" })[s] || s;
const deadlineNotes = (c) => (c.deadline_notes || []).map((d) =>
  `${sourceName(d.source)}에는 마감일이 ${day(d.date)}로 적혀 있어요. 게시처마다 달라서 더 이른 ${day(d.kept)}로 안내해요.`);

/** 티켓 위쪽의 남은 날. 시연 시계 기준이고, 당일 마감은 D-0 대신 「오늘 마감」 표시를 붙인다 */
function due(c) {
  const d = daysLeft(c);
  if (d === null) return el("b", { class: "none" }, "마감일 미정");
  const date = `${day(c.deadline)}(${weekday(c.deadline)})`;
  // 자격이 확인된 티켓은 남은 날 옆에 「자격 확인됨」 표시가 붙으므로 날짜는 읽는 사람에게만 알린다
  const when = (text) => (c.confirmed ? sr(` ${text}`) : el("span", {}, text));
  if (d < 0) return [el("b", { class: "none" }, "마감됨"), when(`${date} 마감`)];
  if (d === 0) return [el("b", { class: "today-badge" }, icon("alarm"), "오늘 마감"), when(date)];
  return [sr(`${d}일 남음, `), el("b", { "aria-hidden": "true" }, `D-${d}`), when(`${date} 마감`)];
}

const domId = (c) => `t-${c.opp_id.replace(/[^\w-]/g, "")}`;

/** 티켓 한 장: 포스터 + 판단 스티커, 절취선 아래에 남은 날, 제목, 판단, 이유, 바뀐 점, 문의 진행, 버튼 */
function card(c) {
  const k = kind(c.decision);
  const [today, why] = reasonOf(c);
  const { main } = actions(c);
  // 카드에는 아직 진행 중인 문의만 보여 준다. 끝난 문의의 네 단계는 상세 화면에 남는다
  const step = c.decision === "HOLD" && inquiry(c);
  const reply = c.confirmed && c.evidence.find((x) => x.source_type !== "notice" && x.quote);
  const notes = [];
  if (c.question && !c.draft && !today) notes.push(c.question);
  if (c.similar.length) notes.push(`비슷한 공고(${c.similar.join(", ")})가 있지만 같은 활동인지 확실하지 않아 따로 보여 드려요.`);
  const glint = glints.has(c.opp_id);
  const id = domId(c);
  const style = c.decision === "HOLD" && c.draft?.status === "sent_simulated" ? "outline" : "solid";
  return el("article", { class: `ticket ${k}${fresh.has(c.opp_id) ? " on" : ""}${glint ? " glint" : c.confirmed ? " confirmed" : ""}`, id, "aria-labelledby": `${id}-title` },
    glint && el("span", { class: "twinkles", "aria-hidden": "true" }, el("i"), el("i", { class: "dk" }), el("i"), el("i", { class: "dk" })),
    el("div", { class: "t-poster" },
      el("button", { type: "button", class: "poster-button", "aria-label": `${c.title} 원문과 근거 보기`, onclick: () => detail(c) }, poster(c)),
      el("span", { class: `sticker ${k}` }, icon(ICON[c.decision] || ICON.FAILED), DECISION[c.decision || "FAILED"])),
    el("div", { class: "stub" },
      el("p", { class: "dd" }, due(c), c.confirmed && el("span", { class: "confirmed-badge" }, el("span", { class: "star4", "aria-hidden": "true" }), "자격 확인됨")),
      el("h3", { id: `${id}-title` }, c.title),
      el("p", { class: "verdict" }, icon(VERDICT_ICON[c.decision] || VERDICT_ICON.FAILED), line(c)),
      today && el("p", { class: "changed today" }, icon("alarm"), TODAY_NOTE),
      why && el("p", { class: "why" }, first(why)),
      fitTopics(c).length > 0 && el("p", { class: "fit" }, icon("spark"), `내 경험과 맞아요 · ${fitTopics(c).join(", ")}`),
      changed(c).map((t) => el("p", { class: "changed" }, icon("edit"), t)),
      deadlineNotes(c).map((t) => el("p", { class: "changed" }, icon("alarm"), t)),
      reply && el("p", { class: "reply-q" }, el("b", {}, SOURCE[reply.source_type] || "주최 측 회신"), `“${reply.quote}”`),
      notes.map((n) => el("p", { class: "note" }, n)),
      step && progress(step),
      el("div", { class: "go" }, main && control(main, style))));
}

function renderWall() {
  const wall = $("wall");
  const x = wall.scrollLeft;
  // 마감 전 공고만 벽에 건다. 맨 위 건수(web.py 의 screen_counts)도 같은 기준으로 센다
  const order = (c) => daysLeft(c) ?? 9999;
  // 「나와 맞는 순」이면 CV 와 같은 주제가 많은 공고부터, 같으면 마감이 가까운 순서
  const ahead = (a, b) => (byFit && S.cv ? fitScore(b) - fitScore(a) : 0) || order(a) - order(b);
  const open = S.cards.filter((c) => order(c) >= 0).sort(ahead);
  const gone = S.cards.filter((c) => order(c) < 0);
  const seen = S.cards.length + S.silent.length;

  renderSort();
  wall.classList.toggle("empty", !open.length);
  $("spot-count").replaceChildren(...(open.length ? [String(open.length), sr("건")] : []));
  wall.replaceChildren(...(open.length ? open.map(card) : [el("p", { class: "empty-note" }, seen
    ? "지금은 알려 드릴 공고가 없어요. 맞는 공고가 오면 여기에 포스터가 켜져요."
    : "아직 받은 공고가 없어요. 아래에서 다음 공고를 받아 보세요.")]));
  wall.scrollLeft = x;
  $("closed").replaceChildren(...(gone.length ? [el("details", {},
    el("summary", {}, `마감된 공고 ${gone.length}건`),
    el("div", { class: "row" }, gone.map((c) => button(plainTitle(c.title), () => detail(c)))))] : []));
  pager();
  const lit = wall.querySelector(".ticket.glint") || wall.querySelector(".ticket.on");
  if (lit) bring(lit);
}

// 메뉴를 눌러 고정해 둔 표시를 푼다. tabs() 가 채운다
let unpin = () => {};

/** 방금 바뀐 티켓이 보이게 줄을 옆으로 넘기고, 화면 밖이면 티켓 줄까지 올리거나 내린다 */
function bring(t, always = false) {
  const wall = $("wall");
  const pad = parseFloat(getComputedStyle(wall).scrollPaddingLeft) || 0;
  const r = t.getBoundingClientRect();
  const w = wall.getBoundingClientRect();
  if (always || r.left < w.left + pad - 1 || r.right > w.right - pad + 1) {
    wall.scrollTo({ left: wall.scrollLeft + r.left - w.left - pad, behavior: motion() });
  }
  const head = document.querySelector(".top");
  const top = getComputedStyle(head).position === "sticky" ? head.offsetHeight : 0;
  const dock = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--dock")) || 0;
  if (always || r.top < top || r.bottom > innerHeight - dock) {
    const y = scrollY + $("spot").getBoundingClientRect().top - top - 8;
    // 맨 위와 거의 같은 자리면 머리말까지 보이게 맨 위로 올린다
    scrollTo({ top: y < 200 ? 0 : y, behavior: motion() });
    unpin();
  }
}

// 티켓 줄 넘기기. 넓은 화면은 이전·다음 버튼으로, 휴대폰은 손가락으로 넘기고 아래 점이 위치를 알려 준다
function rowSize() {
  const wall = $("wall");
  const t = wall.querySelector(".ticket");
  const cs = getComputedStyle(wall);
  const gap = parseFloat(cs.columnGap) || 0;
  const inner = wall.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const step = t ? t.offsetWidth + gap : 1;
  return { step, per: Math.max(1, Math.floor((inner + gap + 1) / step)), n: wall.querySelectorAll(".ticket").length };
}

function pager() {
  const wall = $("wall");
  const { step, per, n } = rowSize();
  const over = n > 0 && wall.scrollWidth > wall.clientWidth + 2;
  $("pager").hidden = !over;
  $("swipe").hidden = !over;
  const atStart = wall.scrollLeft <= 2;
  const atEnd = wall.scrollLeft + wall.clientWidth >= wall.scrollWidth - 2;
  $("prev").setAttribute("aria-disabled", String(atStart));
  $("next").setAttribute("aria-disabled", String(atEnd));
  const at = atEnd ? Math.max(0, n - per) : Math.min(n - 1, Math.round(wall.scrollLeft / step));
  const end = Math.min(n, at + per);
  $("pos").textContent = over ? `${per > 1 ? `${at + 1}–${end}` : at + 1} / ${n}` : "";
  $("dots").replaceChildren(...(!over ? [] : n <= 8
    ? Array.from({ length: n }, (_, i) => el("i", { class: i >= at && i < end ? "on" : "" }))
    : [el("span", {}, `${at + 1} / ${n}`)]));
}

function page(dir) {
  const { step, per } = rowSize();
  $("wall").scrollBy({ left: dir * per * step, behavior: motion() });
}
$("prev").onclick = () => page(-1);
$("next").onclick = () => page(1);
let paging = 0;
$("wall").addEventListener("scroll", () => { cancelAnimationFrame(paging); paging = requestAnimationFrame(pager); }, { passive: true });
new ResizeObserver(() => pager()).observe($("wall"));

/** 휴대폰의 판단별 바로 가기. 그 판단의 첫 티켓으로 줄을 넘기거나, 제외된 공고 칸으로 내려간다 */
function jump(code) {
  if (code === "SILENT") return $("shelf").scrollIntoView({ block: "start", behavior: motion() });
  const t = $("wall").querySelector(`.ticket.${kind(code)}`);
  if (!t) return;
  bring(t, true);
  t.querySelector(".poster-button").focus({ preventScroll: true });
}

/** 확인한 공고 N건이 살펴볼 몇 건으로 걸러지는 모습. 칸이 넘치면 앞의 몇 칸만 두고 「+N」으로 줄인다 */
function strip(n) {
  const kept = [...Array(n.NOTIFY).fill("NOTIFY"), ...Array(n.HOLD).fill("HOLD"), ...Array(n.FAILED).fill("FAILED")];
  const slots = 11;
  const keep = Math.min(kept.length, slots - Math.min(n.SILENT, 5));
  const out = Math.min(n.SILENT, slots - keep);
  const fit = (list, room) => (list.length <= room ? list : [...list.slice(0, room - 1), `+${list.length - room + 1}`]);
  const cell = (k) => (k.startsWith("+") ? el("span", { class: "more" }, k) : el("span", { class: kind(k) }, k !== "SILENT" && icon(ICON[k])));
  return el("div", { class: "cells", "aria-hidden": "true" },
    fit(kept, keep).map(cell),
    kept.length > 0 && n.SILENT > 0 && el("span", { class: "gap" }, icon("chev")),
    fit(Array(n.SILENT).fill("SILENT"), out).map(cell));
}

/** 휴대폰의 판단별 원형 바로 가기(스토리 모양). 건수는 넓은 화면의 건수 표시와 같다 */
function rings(n, keys) {
  const wall = S.cards.filter((c) => (daysLeft(c) ?? 0) >= 0);
  const firstOf = { NOTIFY: wall.find((c) => c.decision === "NOTIFY"), HOLD: wall.find((c) => c.decision === "HOLD"), FAILED: wall.find((c) => c.decision === null), SILENT: S.silent[0] };
  return el("nav", { class: "rings", "aria-label": "판단별로 보기" }, keys.map((k) => {
    const item = firstOf[k];
    const body = [
      el("span", { class: `ring ${kind(k)}`, "aria-hidden": "true" }, el("span", { class: "in" }, item && poster(item)), el("span", { class: "cnt" }, String(n[k]))),
      el("b", {}, icon(ICON[k]), DECISION[k]),
      sr(` ${n[k]}건`),
    ];
    return item && n[k] ? el("button", { type: "button", class: `ring-link ${kind(k)}`, onclick: () => jump(k) }, body)
      : el("span", { class: `ring-link ${kind(k)} zero` }, body);
  }));
}

/** 인사와 건수. 건수는 공고가 도착했을 때가 아니라 지금 벽과 「알림에서 제외한 공고」에 보이는 것을 센다.
 *  그래서 회신이나 제외로 판단이 바뀌면 바로 따라 바뀌고, 세 건수를 더하면 N 이 된다. */
function renderSummary() {
  const n = S.counts;
  const total = n.NOTIFY + n.HOLD + n.SILENT + n.FAILED;
  const keys = ["NOTIFY", "HOLD", "SILENT", "FAILED"].filter((k) => k !== "FAILED" || n[k]);
  $("summary").replaceChildren(
    el("p", { class: "greet" }, S.nickname ? `안녕하세요, ${S.nickname} 님! ` : "안녕하세요! ", star()),
    ...(total ? [
      el("p", { class: "count-line" }, "이번 주 공고 ", el("b", {}, `${total}건`), "을 확인했어요."),
      el("p", { class: "sub" }, "지원 가능한 기회와 자격 확인이 필요한 공고를 정리했어요."),
      el("div", { class: "sort" }, strip(n), el("div", { class: "counts" }, keys.map((k) => tag(k, `${DECISION[k]} ${n[k]}건`)))),
      rings(n, keys),
      S.calendar_count > 0 && el("p", { class: "cal-all" },
        control([`마감일 캘린더에 모두 넣기 · ${S.calendar_count}건`, () => saveCalendar(null), "cal"], "plain")),
    ].filter(Boolean) : [el("p", { class: "count-line" }, "아직 확인한 공고가 없어요. 아래에서 공고를 받아 보세요.")]));
}

// --- 처음 온 사람용 둘러보기 ---------------------------------------------------------
// 심사하는 분이 README 없이도 핵심 흐름(문의 메일 승인 → 회신 받기 → 프로필 바꾸기)을 따라가게 한다.
// 시연 예제에만 문의와 회신이 준비돼 있으므로 실제 공고에서는 보이지 않는다. 닫으면 맨 아래 시연 줄에서 다시 연다.
const TOUR_KEY = "glimy.tour";              // "off" 이면 닫은 것
const TOUR_PROFILE_KEY = "glimy.tour.profile"; // 프로필을 저장했으면 "1". 처음부터 다시 보면 지운다
const kept = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const keep = (k, v) => { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* 저장소를 막은 브라우저에서는 이번에만 */ } };
let tourOff = kept(TOUR_KEY) === "off";

function tourSteps() {
  const r = S.replay;
  // 회신을 준비해 둔 공고의 메일을 먼저 연다. 다른 메일을 승인하면 회신이 오지 않는다
  const drafts = S.cards.filter((c) => c.decision === "HOLD" && c.draft?.status === "pending");
  const answerable = drafts.find((c) => r.reply_prepared_for.includes(c.opp_id));
  const pending = answerable || drafts[0];
  const replied = S.cards.some((c) => c.confirmed) || S.silent.some((s) => /회신/.test(s.reason || ""));
  const sent = replied || S.cards.some((c) => c.draft?.status === "sent_simulated");
  const ready = r.can_step && r.only_replies && r.reply_for.length > 0;
  const play = () => act({ action: "play" }, ({ judged }) => `소식 ${judged.length}건을 확인했어요.`);
  const reply = () => act({ action: "step" }, ({ judged }) => (judged.length ? outcome(judged[0]) : "회신을 확인했어요."));
  return [
    {
      title: "문의 메일 승인하기",
      text: "자격이 애매한 공고는 주최 측에 물어볼 메일을 미리 써 둬요. 읽어 보고 승인해 보세요. 실제로 보내지는 않아요.",
      done: sent,
      act: pending ? ["메일 초안 보기", () => mail(pending), "mail"] : r.can_step && !r.only_replies ? ["공고 모두 받기", play, "play"] : null,
    },
    {
      title: "주최 측 회신 받기",
      text: "미리 준비해 둔 회신이 와요. Glimy가 회신을 읽고 지원할 수 있는지 다시 판단해요.",
      done: replied,
      // 회신을 준비하지 않은 메일만 승인했으면, 회신이 오는 메일을 열어 준다
      act: ready ? ["회신 받기", reply, "next"] : sent && answerable ? [`‘${plainTitle(answerable.title)}’ 메일 보기`, () => mail(answerable), "mail"] : null,
      wait: sent ? "준비한 회신을 모두 받았어요." : "1번에서 메일을 승인하면 받을 수 있어요.",
    },
    {
      title: "내 프로필 바꿔 보기",
      text: "졸업 시기나 관심 유형을 바꾸면 마감 전 공고를 다시 판단해요.",
      done: kept(TOUR_PROFILE_KEY) === "1",
      act: ["프로필 열기", profile, "user"],
    },
  ];
}

function renderTour() {
  const box = $("tour");
  const on = S.dataset === "sample" && !tourOff;
  box.hidden = !on;
  if (!on) return box.replaceChildren();
  const steps = tourSteps();
  const now = steps.findIndex((s) => !s.done);
  const close = () => {
    tourOff = true;
    keep(TOUR_KEY, "off");
    renderTour();
    renderBar();
    say("둘러보기를 닫았어요. 맨 아래 시연 줄의 ‘둘러보기’로 다시 열 수 있어요.");
  };
  box.replaceChildren(...[
    el("div", { class: "tour-head" },
      el("h2", { id: "tour-title" }, now < 0 ? ["다 둘러봤어요 ", star()] : "처음이라면 이렇게 둘러보세요"),
      el("button", { type: "button", class: "tour-x", "aria-label": "둘러보기 닫기", onclick: close }, icon("x"))),
    el("ol", { class: "tour-steps" }, steps.map((s, i) =>
      el("li", { class: s.done ? "done" : i === now ? "now" : "" },
        el("span", { class: "n", "aria-hidden": "true" }, s.done ? icon("check") : String(i + 1)),
        el("div", {},
          el("p", { class: "t" }, s.title, s.done && el("small", {}, " · 했어요")),
          // 지금 할 단계만 설명과 버튼을 펼친다. 휴대폰에서 공고 카드를 너무 밀어내지 않게
          i === now && el("p", { class: "d" }, s.text),
          i === now && s.act && control(s.act, "solid"),
          i === now && !s.act && s.wait && el("p", { class: "wait" }, s.wait))))),
    now < 0 && el("p", { class: "tour-end" }, "이제 직접 ‘공고 넣기’로 단톡방 공고를 붙여 넣어 보세요."),
  ].filter(Boolean)); // replaceChildren 은 false 를 글자로 넣는다
}

function reopenTour() {
  tourOff = false;
  keep(TOUR_KEY, null);
  renderTour();
  renderBar();
  $("tour").scrollIntoView({ behavior: motion(), block: "center" });
}

// 휴대폰(640px 이하)에서는 둘러보기를 「이번 주 챙길 공고」 카드 아래에 둔다. 첫 화면에 공고 카드가 먼저 보이게.
// 보이는 순서와 읽는 순서(키보드, 화면 읽기)가 같도록 CSS 로 순서만 바꾸지 않고 자리를 옮긴다. 넓어지면 인사 아래로 돌려놓는다
const PHONE = matchMedia("(max-width: 640px)");
function placeTour() {
  const box = $("tour");
  if (PHONE.matches) { if (box.previousElementSibling !== $("spot")) $("spot").after(box); }
  else if (box.previousElementSibling !== $("summary")) $("summary").after(box);
}
PHONE.addEventListener("change", placeTour);
placeTour();

/** 캘린더 파일(.ics)을 받는다. c 가 없으면 마감 전인 알림·자격 확인 필요 공고를 모두.
 *  서버가 내려받기(attachment)로 보내므로 화면은 그대로 남고, 휴대폰은 캘린더 앱이 받아 준다. */
function saveCalendar(c) {
  location.href = c ? `/api/calendar/${encodeURIComponent(c.opp_id)}.ics` : "/api/calendar.ics";
  say(c ? "캘린더 파일을 받았어요. 파일을 열면 마감일과 활동 기간이 캘린더에 들어가요."
    : `캘린더 파일을 받았어요. 파일을 열면 공고 ${S.calendar_count}건의 마감일이 캘린더에 들어가요.`);
}

/** 머리말: 프로필 버튼의 이름, 메뉴의 제외된 공고 수 */
function renderHeader() {
  const nick = S.nickname;
  $("who-av").replaceChildren(nick ? [...nick][0] : icon("user"));
  $("who-name").replaceChildren(...(nick ? [`${nick} 님`, el("small", {}, " · 프로필")] : ["내 프로필"]));
  $("menu-silent").replaceChildren(...(S.counts.SILENT ? [String(S.counts.SILENT), sr("건")] : []));
}

/** 알림에서 제외한 공고: 흐린 포스터와 두 줄 이유, 이유별로 거르는 칩 */
function renderShelf() {
  const counts = {};
  for (const s of S.silent) counts[s.reason_code] = (counts[s.reason_code] || 0) + 1;
  if (!counts[filter]) filter = null;
  const chip = (code, label, count) => el("button", {
    type: "button", class: "chip", "aria-pressed": String(filter === code),
    onclick: () => { filter = code; fresh.clear(); renderShelf(); },
  }, label, count !== undefined && el("b", {}, ` ${count}`));
  const reasons = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const why = (s) => (s.reason_code === "duplicate" ? `${sourceName(s.source)}에 올라온 같은 공고`
    : s.reason_code === "deadline_conflict" ? `${sourceName(s.source)}에 올라온 같은 공고 · 마감일만 다름` : WHY[s.reason_code] || "알릴 필요가 없음");
  const rows = S.silent.filter((s) => !filter || s.reason_code === filter);
  const more = rows.length > PEEK.shelf;
  const shown = shelfOpen || !more ? rows : rows.slice(0, PEEK.shelf);

  $("shelf").replaceChildren(...(S.silent.length ? [
    el("div", { class: "panel-h" },
      el("h2", {}, "알림에서 제외한 공고 ", el("span", { class: "count" }, String(S.silent.length), sr("건"))),
      el("p", { class: "hint" }, "흐리게 보관해 뒀어요"),
      more && el("button", {
        type: "button", class: "more", "aria-expanded": String(shelfOpen), "aria-controls": "pile",
        onclick: () => { shelfOpen = !shelfOpen; renderShelf(); },
      }, shelfOpen ? "접기" : "모두 보기", icon("chev"))),
    el("ul", { class: `pile${shelfOpen ? " open" : ""}`, id: "pile" }, shown.map((s) =>
      el("li", {}, el("button", { type: "button", class: fresh.has(s.opp_id) ? "pile-item on" : "pile-item", onclick: () => silentDetail(s) },
        el("span", { class: "thumb", "aria-hidden": "true" }, poster(s)),
        sr(`${plainTitle(s.title)}, ${why(s)}`),
        el("small", { "aria-hidden": "true" }, WHY[s.reason_code] || "알릴 필요가 없음"))))),
    reasons.length > 1 && el("div", { class: "reasons", role: "group", "aria-label": "제외 이유로 거르기" },
      chip(null, "전체"), reasons.map(([k, count]) => chip(k, WHY[k] || "기타", count))),
  ].filter(Boolean) : []));
}

// --- Agent 칸 (화면 이름: Glimy 활동 기록) ----------------------------------------------
// 장부에 남은 판단과 사용자의 행동을 영수증처럼 한 줄씩, 최근 것부터 보여 준다.
// 판정기가 판단한 줄은 「판단 과정」을 펼쳐 Deep Agents 가 거친 단계(규칙 확인·모델 요청·자료 읽기·결론·근거 확인)를 볼 수 있다.

/** Agent 가 남긴 판단 하나를 한 줄로. */
function did(f) {
  if (f.code === "SILENT") return f.alert === "no_longer_available" ? "이제 지원할 수 없어요" : WHY[f.reason_code] || "알릴 필요가 없음";
  if (f.code === "FAILED") return "근거를 확인하지 못했어요";
  if (f.alert === "changed" && f.changes.deadline?.other_source) return `${f.changes.deadline.other_source}에 더 이른 마감일이 적혀 있어서 다시 알려 드려요`;
  if (f.alert === "changed") return `${Object.keys(f.changes).filter((k) => MOVED[k]).map((k) => MOVED[k]).join(", ")} 바뀌어서 다시 알려 드려요`;
  if (f.code === "HOLD") return "지원 자격을 확인해야 해요";
  if (f.reason_code === "user_missed") return "알려 주신 대로 알림에 두었어요";
  return f.alert === "confirmed" ? "지원 자격이 확인됐어요" : "지원할 수 있어요";
}

/** 프로필을 바꾸면 여러 공고를 한꺼번에 다시 본다. 한 줄로 묶는다. */
function grouped(feed) {
  const out = [];
  for (const f of feed) {
    const last = out.at(-1);
    if (f.trigger === "user_action" && ["excluded_by_user", "user_missed"].includes(f.reason_code)) continue; // 바로 위에 사용자가 한 일이 있다
    if (f.trigger !== "profile_change") out.push(f);
    else if (last?.event_id === f.event_id) last.all.push(f);
    else out.push({ ...f, kind: "recheck", all: [f] });
  }
  return out;
}

async function openNotice(f) {
  const c = S.cards.find((x) => x.opp_id === f.opp_id);
  // 정정으로 제목이 바뀐 공고는 같은 제목의 기록이 없다. 벽에도 없으면 그 공고의 가장 최근 침묵 기록을 연다
  const same = S.silent.filter((s) => s.opp_id === f.opp_id);
  const silent = same.find((s) => s.title === f.title) || (!c && same[0]);
  return c && f.code !== "SILENT" ? detail(c) : silent ? silentDetail(silent) : c && detail(c);
}

// --- 판단 과정: 판정기가 거친 단계(장부 attempts.steps, 서버 web.judge_trail) ----------------------
// Deep Agents 판정기는 규칙 확인 → 모델 요청 → 읽기 도구 → 답 순서로 단계를 남긴다. 임시 키워드 규칙은 단계를 남기지 않는다
const TOOL = { read_notice: "공고 원문", get_profile: "내 프로필", get_history: "이전 기록", read_faq: "FAQ", read_reply: "주최 측 회신" };
const JUDGE = { deep_agent: "Deep Agents", stub: "임시 키워드 규칙" };
// 모델 대신 키워드 규칙이 판단한 이유(서버 judge/limit.py 의 instead). [판단 과정 옆 요약, 판단 과정 한 줄]
const INSTEAD = {
  error: ["모델이 답하지 못해 대신 판단", "Deep Agents가 답하지 못해 임시 키워드 규칙이 대신 판단했어요."],
  paused: ["모델이 답하지 못해 대신 판단", "조금 전 모델 서비스에 오류가 나서, 잠시 임시 키워드 규칙이 대신 판단했어요."],
  limit: ["요청 한도를 다 써서 대신 판단", "오늘 모델 요청 한도를 다 써서 임시 키워드 규칙이 대신 판단했어요."],
  visitor: ["요청 한도를 다 써서 대신 판단", "이 브라우저에서 오늘 쓸 수 있는 모델 요청을 다 써서 임시 키워드 규칙이 대신 판단했어요."],
};
const insteadOf = (t) => t.steps?.find((s) => s.type === "instead");
const howOpen = new Set(); // 펼쳐 둔 「판단 과정」. 화면을 다시 그려도 펼친 채로 둔다
const thousands = (n) => n.toLocaleString("ko-KR");

/** 판단 과정 버튼 옆의 짧은 요약 */
function howSummary(h) {
  const swap = insteadOf(h.tries.at(-1));
  if (swap) return `${JUDGE.stub} · ${(INSTEAD[swap.why] || INSTEAD.error)[0]}`;
  if (h.requests) return `${JUDGE.deep_agent} · 모델 요청 ${h.requests}회`;
  // 규칙에서 끝난 판단(모델 요청 0회). 규칙을 통과했는데 모델을 부르기 전에 멈춘 경우는 판정기 이름만 쓴다
  const ruled = h.tries.at(-1).steps?.some((s) => s.type === "rules" && !["pass", "skipped_on_retry"].includes(s.result));
  if (ruled) return `${JUDGE.deep_agent} · 규칙으로 바로 판단`;
  return JUDGE[h.judge] || h.judge;
}

/** 시도 하나를 줄 목록으로. 이어서 부른 읽기 도구는 한 줄로 묶는다 */
function tryLines(t) {
  if (!t.steps) return [{ ico: "list", text: "임시 키워드 규칙으로 판단했어요. 모델은 부르지 않았어요." }];
  const out = [];
  const swap = insteadOf(t);
  if (swap) out.push({ ico: "list", text: (INSTEAD[swap.why] || INSTEAD.error)[1] });
  let asked = 0;
  for (const s of t.steps) {
    const last = out.at(-1);
    if (s.type === "rules") {
      out.push({ ico: "list", text: s.result === "pass" ? "규칙 확인: 바로 거를 조건이 없어서 Deep Agents에게 넘겼어요"
        : s.result === "skipped_on_retry" ? "다시 판단하는 중이라 규칙 확인은 건너뛰었어요"
        : `규칙 확인: ${WHY[s.result] || "규칙에 걸림"} · 모델은 부르지 않았어요` });
    } else if (s.type === "model_request") {
      out.push({ ico: "spark", text: `모델에게 물었어요 (${++asked}번째)` });
    } else if (s.type === "tool") {
      // 읽기 도구가 아니거나 다른 공고를 읽으려던 요청은 서버가 막는다(deep_agent.scope_problem). 막은 것은 따로 한 줄
      if (!s.ok) out.push({ ico: "off", text: `막은 요청: ${TOOL[s.name] || s.name}${s.refused ? ` · ${s.refused}` : ""}`, bad: true });
      else if (last?.read) last.read.push(TOOL[s.name] || s.name);
      else out.push({ ico: "doc", read: [TOOL[s.name] || s.name] });
    } else if (s.type === "answer") {
      out.push({ ico: ICON[s.decision] || "checkc", text: `결론: ${DECISION[s.decision] || "알 수 없음"}` });
    }
  }
  if (t.ok) out.push({ ico: "check", text: "근거 확인: 판단에 쓴 문장을 원문에서 찾았어요" });
  else if (t.answered) out.push({ ico: "x", text: `근거 확인: 원문에서 찾지 못했어요${t.problem ? ` · ${t.problem}` : ""}`, bad: true });
  else out.push({ ico: "minus", text: `판단하다 멈췄어요${t.problem ? ` · ${t.problem}` : ""}`, bad: true });
  if (t.run_id) out.push({ ico: "link", run: t.run_id });
  return out;
}

/** 판정 시도의 실행 ID 한 줄. 화면에는 앞 8자리만 쓰고, 「복사」는 전체 ID를 복사한다.
 *  LangSmith 추적이 켜져 있으면(S.tracing) LangSmith 에서 이 시도의 추적을 찾는 ID 이고, 꺼져 있으면 장부에만 남는 ID 다 */
function runLine(id) {
  const label = S.tracing ? "LangSmith 기록" : "실행 ID";
  const what = S.tracing ? "LangSmith 기록 ID" : "실행 ID";
  const code = el("code", { class: "run-id", title: id }, id.length > 12 ? `${id.slice(0, 8)}…` : id);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(id);
      say(`${what}를 복사했어요`);
    } catch {
      // 복사를 막은 브라우저: 전체 ID를 보여 주고 골라 둔다
      code.textContent = id;
      getSelection().selectAllChildren(code);
      say("ID를 골라 뒀어요. 길게 누르거나 Ctrl+C로 복사해 주세요");
    }
  };
  return el("span", { class: "run" }, el("span", { class: "run-label" }, label), code,
    el("button", { type: "button", class: "copy-btn", "aria-label": `${what} ${id} 복사`, onclick: copy }, icon("copy"), "복사"));
}

/** 활동 기록 한 줄 아래의 「판단 과정」 펼치기 */
function how(f) {
  const h = f.how;
  if (!h) return null;
  const key = `${f.event_id}|${f.opp_id}`;
  const id = `how-${key.replace(/[^\w-]/g, "_")}`;
  const open = howOpen.has(key);
  const lines = h.tries.flatMap((t, i) => [
    h.tries.length > 1 && el("li", { class: "try" }, `${i + 1}번째 시도${!i ? "" : insteadOf(t) ? " (키워드 규칙이 대신)" : " (다시 판단)"}`),
    ...tryLines(t).map((x) => el("li", { class: x.bad ? "bad" : "" },
      el("span", { class: "step-ic", "aria-hidden": "true" }, icon(x.ico)),
      x.run ? runLine(x.run) : el("span", {}, x.read ? `자료 읽기: ${x.read.join(" · ")}` : x.text))),
  ]).filter(Boolean);
  const meta = [h.model, h.tokens != null && `토큰 ${thousands(h.tokens)}`, h.requests > 0 && h.ms >= 100 && `${(h.ms / 1000).toFixed(1)}초`].filter(Boolean);
  return el("div", { class: "how" },
    el("button", { type: "button", class: "how-btn", "aria-expanded": String(open), "aria-controls": id,
      onclick: () => { open ? howOpen.delete(key) : howOpen.add(key); renderAgent(); } },
    "판단 과정", icon("chevd"), el("small", {}, howSummary(h))),
    el("ol", { class: "how-list", id, hidden: !open, "aria-label": "판단 과정" }, lines),
    open && meta.length > 0 && el("p", { class: "how-meta" }, meta.join(" · ")));
}

// --- 바로 알림과 하루 한 번 묶음 알림 ------------------------------------------------
// 서버가 알린 줄마다 바로(instant) 보낼지, 다음 오전 9시 묶음(digest)에 넣을지 정해 준다(web.py 의 delivery).
// 실제로 휴대폰 알림을 보내지는 않는다. 「모두 바로」를 고르면 묶지 않고 모두 바로 보낸 것으로 보여 준다
const ALERTS_KEY = "glimy.alerts"; // "all" 이면 모두 바로. 기본은 급한 것만 바로, 나머지는 하루 한 번
const BUNDLE_HOUR = 9; // 묶음을 보내는 시각. web.py 의 BUNDLE_HOUR 와 같다
let alertsAll = kept(ALERTS_KEY) === "all";

function deliveryOf(f) {
  if (!f.delivery) return null;
  return f.delivery === "instant" || alertsAll ? "now" : "later";
}

function renderDigest() {
  const items = S.feed.filter((f) => f.delivery === "digest");
  const clock = S.clock.slice(0, 16);
  const times = [...new Set(items.map((f) => f.bundle_at))].sort();
  const next = times.find((t) => t > clock);
  const pick = next || times.at(-1);
  const seen = new Set();
  const group = items.filter((f) => f.bundle_at === pick && !seen.has(f.opp_id) && seen.add(f.opp_id));
  const choose = (all) => () => {
    alertsAll = all;
    keep(ALERTS_KEY, all ? "all" : null);
    renderAgent();
    say(all ? "모든 알림을 바로 보내요." : "급한 알림만 바로, 나머지는 매일 오전 9시에 모아서 보내요.");
  };
  const opt = (label, all) => el("button", { type: "button", "aria-pressed": String(alertsAll === all), onclick: choose(all) }, label);
  const when = pick && `${day(pick)}(${weekday(pick)}) 오전 ${BUNDLE_HOUR}시`;
  $("digest").replaceChildren(...[
    el("div", { class: "digest-h" },
      el("h3", { id: "digest-title" }, icon("clock"), "알림 받는 방식"),
      el("div", { class: "seg", role: "group", "aria-label": "알림 받는 방식" }, opt("급한 것만 바로", false), opt("모두 바로", true))),
    el("p", {}, alertsAll ? "모든 알림을 받는 즉시 보내요."
      : `마감 3일 이내, 주최 측 회신, 마감 변경은 바로 보내고, 나머지는 매일 오전 ${BUNDLE_HOUR}시에 모아서 보내요.`),
    !alertsAll && group.length > 0 && el("details", {},
      el("summary", {}, `${next ? "다음 묶음" : "최근 묶음"} · ${when}${next ? "" : "에 보냄"} · ${group.length}건`, icon("chevd")),
      el("ul", {}, group.map((f) => el("li", {}, button(plainTitle(f.title), () => openNotice(f), "name"))))),
    el("p", { class: "note" }, "시연에서는 휴대폰 알림을 실제로 보내지 않아요."),
  ].filter(Boolean));
}

/** 활동 기록 한 줄: 시각과 날짜, 아이콘, 문장과 공고 이름, 판단 표시 */
function entry(f) {
  const sent = deliveryOf(f);
  const dl = sent && el("span", { class: `dl ${sent}` }, sent === "now" ? " · 바로 알림" : " · 묶음 알림");
  const row = (cls, ico, text, what, badge, extra) => el("li", { class: cls },
    el("time", { datetime: f.at }, f.at.slice(11, 16), el("small", {}, ago(f.at))),
    el("span", { class: "ic", "aria-hidden": "true" }, icon(ico)),
    el("div", { class: "line" }, el("p", {}, text), (what || dl) && el("p", { class: "what" }, what, dl)),
    badge, extra);
  const name = f.title && button(plainTitle(f.title), () => openNotice(f), "name");
  if (name) name.title = plainTitle(f.title);
  if (f.kind === "action") return row("mine", ACTION_ICON[f.code] || "user", ACTION[f.code] || f.code, name);
  if (f.kind === "reminder") {
    const c = S.cards.find((x) => x.opp_id === f.opp_id);
    return row(kind(c ? c.decision : "NOTIFY"), "alarm", `마감이 ${day(f.code)}이에요`, name, c && tag(c.decision));
  }
  if (f.kind === "recheck") {
    const moved = f.all.filter((x) => x.before !== x.code).length;
    return row("mine", "refresh", `프로필이 바뀌어서 공고 ${f.all.length}건을 다시 봤어요. ${moved ? `${moved}건의 판단이 달라졌어요.` : "달라진 판단은 없어요."}`);
  }
  const from = f.trigger === "organizer_reply" ? "주최 측 회신" : f.source === "수신함" ? "붙여 넣은 글" : f.source;
  const ico = f.trigger === "organizer_reply" ? "spark" : f.alert === "changed" ? "edit" : { NOTIFY: "bell", HOLD: "q", SILENT: "skip" }[f.code] || "minus";
  return row(`${kind(f.code)}${f.code === "SILENT" && !f.alert ? " quiet" : ""}`, ico, did(f),
    [name, from && el("span", { class: "src" }, ` · ${from}`)], tag(f.code), how(f));
}

function renderAgent() {
  const all = grouped(S.feed).reverse();
  const shown = feedOpen ? all : all.slice(0, PEEK.feed);
  $("feed").replaceChildren(...(all.length ? shown.map(entry) : [el("li", { class: "empty" }, el("p", {}, "공고가 오면 어떻게 처리했는지 여기에 적어 둘게요."))]));
  const more = $("feed-more");
  more.hidden = all.length <= PEEK.feed;
  more.setAttribute("aria-expanded", String(feedOpen));
  more.replaceChildren(feedOpen ? "접기" : "전체 보기", icon("chev"));
  const waiting = S.cards.filter((c) => c.decision === "HOLD" && c.draft?.status === "pending");
  // 문의할 공고가 많으면(Deep Agents 판정기는 자격 확인 필요를 많이 낸다) 앞의 몇 건만 두고 나머지는 펼쳐 본다
  const asks = asksOpen ? waiting : waiting.slice(0, PEEK.asks);
  const rest = waiting.length - PEEK.asks;
  $("asks").replaceChildren(...(waiting.length ? [
    el("p", {}, icon("mail"), "주최 측에 지원 자격을 물어볼까요?"),
    el("ul", { id: "asks-list" }, asks.map((c) => el("li", {}, el("b", {}, plainTitle(c.title)), button("메일 보기", () => mail(c), "outline")))),
    rest > 0 && el("button", { type: "button", class: "more", "aria-expanded": String(asksOpen), "aria-controls": "asks-list",
      onclick: () => { asksOpen = !asksOpen; renderAgent(); } }, asksOpen ? "접기" : `${rest}건 더 보기`, icon("chev")),
  ].filter(Boolean) : []));
  $("tab-badge").hidden = !waiting.length;
  $("tab-badge").replaceChildren(sr("결정할 일 "), String(waiting.length), sr("건"));
  renderDigest();
}
$("feed-more").onclick = () => { feedOpen = !feedOpen; renderAgent(); };

function renderBar() {
  const r = S.replay;
  const step = () => act({ action: "step" }, ({ judged }) =>
    !judged.length ? "마감이 가까운 공고를 확인했어요." : judged.length > 1 ? `공고 ${judged.length}건을 다시 판단했어요.` : outcome(judged[0]));
  const all = () => act({ action: "play" }, ({ judged }) => `소식 ${judged.length}건을 확인했어요.`);
  const reset = () => { keep(TOUR_PROFILE_KEY, null); return act({ action: "reset" }, "벽을 비웠어요. 공고를 하나씩 받아 보세요."); };
  const status = r.can_step ? `준비한 소식 ${r.total}건 중 ${r.done}건을 받았어요.`
    : r.waiting_reply ? "문의 메일을 보내면 주최 측 회신이 도착해요." : "준비한 소식을 모두 받았어요.";
  const limited = S.limit?.reached ? ` 오늘 모델 요청 한도(${S.limit.limit}회)를 다 써서 지금은 AI 대신 임시 키워드 규칙으로 판단해요.`
    : S.limit?.visitor?.reached ? ` 이 브라우저에서 오늘 쓸 수 있는 모델 요청(${S.limit.visitor.limit}회)을 다 써서 지금은 AI 대신 임시 키워드 규칙으로 판단해요.`
    // 모델 서비스 오류(요청 한도 초과·시간 초과·연결 실패) 뒤에는 서버가 잠깐 모델을 부르지 않는다(judge/limit.py 의 PAUSE_SECONDS)
    : S.limit?.paused ? ` 조금 전 모델 서비스에 오류가 나서, ${Math.max(1, Math.ceil(S.limit.paused / 60))}분쯤 임시 키워드 규칙이 대신 판단해요.`
    // 미리 판정해 둔 장부가 없으면 서버가 첫 장부를 키워드 규칙으로 채운다. 새로 판단하는 공고부터 모델이 판단한다
    : S.judge !== "stub" && S.seed_judge === "stub" ? " 처음 받아 둔 공고는 임시 키워드 규칙이 미리 판단했어요. 새로 판단하는 공고부터 Deep Agents가 판단해요." : "";
  // 시연 예제와 실제 공고를 바꿔 본다. 실제 공고는 아직 임시 키워드 규칙이 판단하므로 바꿀 때 알려 준다
  const other = Object.keys(S.datasets).find((k) => k !== S.dataset);
  const name = (k) => S.datasets[k];
  const swap = () => act({ action: "dataset", dataset: other }, `${name(other)}로 바꿨어요.${
    other === "field" && S.judge === "stub" ? STUB_NOTE : ""}`);
  const clock = `${day(S.clock)}(${weekday(S.clock)}) ${S.clock.slice(11, 16)}`;
  const go = (label, onclick, ico, key, cls = "") => el("button", { type: "button", class: `act ${cls}`.trim(), "data-act": key, onclick }, icon(ico), label);

  $("bar").replaceChildren(
    el("div", { class: "clock" }, el("span", { class: "pill" }, icon("clock"), "시연"), el("span", {}, "시연 시계 ", el("b", {}, clock))),
    el("p", { class: "status" }, el("b", {}, name(S.dataset)), ` · ${status}${limited}`),
    // 심사하는 분이 시뮬레이션과 실제 AI 판단을 구분할 수 있게, 지금 누가 판단하는지 적어 둔다
    el("span", { class: "judge" }, S.judge === "stub" ? "판단: 임시 키워드 규칙" : "판단: Deep Agents"),
    el("div", { class: "acts" },
      r.can_step && go(r.only_replies ? "주최 측 회신 받기" : "다음 공고 받기", step, "next", "step", "go"),
      r.can_step && !r.only_replies && go("모두 받기", all, "play", "all"),
      r.done > 0 && go("처음부터 다시 보기", reset, "reset", "reset"),
      other && go(`${name(other)}로 보기`, swap, "globe", "dataset"),
      S.dataset === "sample" && tourOff && go("둘러보기", reopenTour, "spark", "tour")));
  $("chip-clock").textContent = `${day(S.clock)} ${S.clock.slice(11, 16)}`;
  $("to-demo").setAttribute("aria-label", `시연 조작 보기, 시연 시계 ${clock}`);
}

function render() {
  renderHeader();
  renderSummary();
  renderTour();
  renderWall();
  renderShelf();
  renderAgent();
  renderBar();
}

// --- 공고 상세 ---------------------------------------------------------------------

function sheet(kind, ...content) {
  const d = $("sheet");
  const kept = d.contains($("toast")) && $("toast"); // 창 안으로 옮겨 둔 안내는 내용을 바꿔도 지우지 않는다
  d.className = kind;
  d.removeAttribute("style");
  d.replaceChildren(
    el("button", { type: "button", class: "close", onclick: () => d.close() }, "닫기"),
    ...[...content.flat(), kept].filter(Boolean));
  if (!d.open) d.showModal();
  d.scrollTop = 0;
  return d;
}

const block = (title, ...body) => el("section", {}, el("h3", {}, title), body);

function historyOf(c) {
  const line = (t) => {
    if (t.kind === "judgment") return `${DECISION[t.code]}: ${readable(t.text)}`;
    if (t.kind === "action" && t.code === "missed") {
      const why = [MISSED[t.detail.why], t.detail.note && `“${t.detail.note}”`].filter(Boolean).join(" · ");
      return why ? `${ACTION.missed} (${why})` : ACTION.missed;
    }
    if (t.kind === "action") return ACTION[t.code] || t.code;
    if (t.kind === "repost" && t.code === "deadline_conflict") return `${sourceName(t.text)}에서 같은 공고가 왔는데 마감일이 달라서, 더 이른 날짜로 안내해요`;
    if (t.kind === "repost") return `${sourceName(t.text)}에서 같은 공고가 다시 와서 알리지 않았어요`;
    if (Number(t.code) === 1) return `${t.text}에서 공고가 왔어요`;
    return `${t.text}에서 바뀐 내용이 왔어요 (${Object.keys(t.detail).map((k) => FIELD[k]).join(", ")})`;
  };
  return el("details", {},
    el("summary", {}, "처리 이력"),
    el("ol", { class: "log" }, c.timeline.map((t) =>
      el("li", {}, el("time", {}, `${day(t.at)} ${t.at.slice(11, 16)}`), el("span", {}, line(t))))));
}

/** 공고 하나의 상세. 왼쪽은 판단 색 바탕에 판단을, 오른쪽은 흰 종이에 원문과 근거를 보여 준다.
 *  silent 는 침묵 기록에서 열었을 때의 기록이다. 중복 글이면 원래 공고의 현재 판단과 다를 수 있다. */
function detail(c, silent = null) {
  const p = look(c);
  const repeated = silent && ["duplicate", "stale_repost", "deadline_conflict"].includes(silent.reason_code);
  const marked = !repeated && c.original.some((s) => s.used);
  const replies = silent ? [] : c.evidence.filter((x) => x.source_type !== "notice" && x.quote);
  const facts = [
    ["주최", c.host],
    ["마감", c.deadline ? `${day(c.deadline)}(${weekday(c.deadline)}), ${left(c)}${c.deadline_notes?.length ? " · 게시처마다 다름" : ""}` : "공고에서 찾지 못함"],
    ["활동", c.activity_period && period(c.activity_period)],
    ["장소", c.location],
    ["받은 곳", [...new Set(c.sources.map(sourceName))].join(", ")],
  ].filter(([, v]) => v);
  const hint = repeated ? `${sourceName(silent.source)}에 올라온 글과 같은 활동이라 다시 알리지 않았어요.`
    : !silent && c.reason_code === "user_missed" ? "내가 알림으로 옮긴 공고예요. 지원하기 전에 원문의 지원 자격을 직접 확인해 주세요."
    : marked ? "형광펜을 친 문장을 보고 판단했어요."
    : "원문의 특정 문장이 아니라 내 프로필 설정에 따라 판단했어요.";
  const { main, rest } = silent ? {} : actions(c, true);
  const st = !silent && inquiry(c);
  const restore = async () => {
    let text;
    if (await act({ action: "restore", opp_id: c.opp_id }, ({ judged }) => { text = outcome(judged.at(-1)); })) {
      $("sheet").close();
      say(text);
    }
  };

  const d = sheet("detail",
    el("div", { class: "say" },
      el("p", { class: "label" }, tag(silent ? "SILENT" : c.decision), silent ? WHY[silent.reason_code] || "알릴 필요가 없음" : verdict(c)),
      el("h2", { id: "sheet-title" }, plainTitle(silent ? silent.title : c.title)),
      el("p", { class: "lead" }, readable(silent ? silent.reason : c.reason)),
      silent ? [] : [...changed(c), ...deadlineNotes(c)].map((t) => el("p", {}, t)),
      st && progress(st, true),
      el("dl", {}, facts.map(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      el("div", { class: "row" },
        silent?.can_restore && button("제외 취소하고 다시 판단", restore, "solid"),
        silent?.can_missed && control(["이건 알려 줬어야 해요", () => missedSheet(c, silent), "bell"], "outline"),
        main && control(main, "solid"),
        !silent && control(["지원서 뼈대", () => outlineSheet(c), "edit"], "outline"),
        !silent && c.calendar && control(["캘린더에 넣기", () => saveCalendar(c), "cal"], "outline")),
      rest && el("div", { class: "row more" }, rest.map((x) => control(x, "plain")))),
    el("div", { class: "paper" },
      !silent && c.missed && block("내가 남긴 의견", el("p", {}, [MISSED[c.missed.why], c.missed.note && `“${c.missed.note}”`].filter(Boolean).join(" · "))),
      !silent && c.checklist.length > 0 && block("준비 목록", el("ul", { class: "todo" }, c.checklist.map((i) =>
        el("li", {}, el("b", {}, readable(i.label)), el("span", {}, i.quote))))),
      replies.length > 0 && block(SOURCE[replies[0].source_type], replies.map((x) => el("p", { class: "original" }, el("mark", {}, x.quote)))),
      !silent && c.fit?.length > 0 && block("내 경험과 맞는 점", el("ul", { class: "todo fit-list" }, c.fit.map((f) => el("li", {},
        el("b", {}, f.kind === "topic" ? `같은 주제 · ${f.label}` : `해 본 활동 · ${f.label}`),
        el("span", {}, `공고: ${f.notice}`),
        el("span", {}, `내 CV: ${f.cv}`))))),
      block(c.version > 1 ? "정정된 공고 원문" : "공고 원문",
        el("p", { class: "hint" }, hint),
        el("p", { class: "original" }, c.original.map((s) => (marked && s.used ? el("mark", {}, s.text) : s.text)))),
      block("내 학적", el("p", {}, me(S.profile))),
      historyOf(c)));
  d.classList.add(kind(silent ? "SILENT" : c.decision));
  d.style.setProperty("--font", `"${p.font}"`);
}

/** 「이건 알려 줬어야 해요」. 알리지 않은 공고를 사용자가 알림으로 옮긴다. 고른 이유와 적은 말은 처리 이력에 남고,
 *  판정기(모델)는 부르지 않는다. 옮긴 카드의 상세에서 되돌릴 수 있다. */
function missedSheet(c, s) {
  const pick = MISSED_DEFAULT[s.reason_code] || "other";
  const note = el("textarea", { id: "missed-note", rows: "3", maxlength: "200", placeholder: "예: 학교 공지에는 우리 과도 지원할 수 있다고 나와 있어요" });
  const byProfile = s.reason_code in MISSED_DEFAULT;
  const onsubmit = async (e) => {
    e.preventDefault();
    const why = e.target.querySelector("input[name=missed-why]:checked")?.value;
    if (!why) return say("어떤 점이 달랐는지 골라 주세요.", true);
    const title = plainTitle(s.title);
    if (await act({ action: "missed", opp_id: c.opp_id, why, note: note.value.trim() || null },
      `알림으로 옮겼어요: ${title}. 마음이 바뀌면 카드 상세에서 되돌릴 수 있어요.`)) $("sheet").close();
  };
  sheet("form missed", el("form", { class: "composer", onsubmit },
    el("h2", { id: "sheet-title" }, "이건 알려 줬어야 해요"),
    el("p", {}, `「${plainTitle(s.title)}」${batchim(plainTitle(s.title)) ? "을" : "를"} 알림으로 옮길게요. Glimy가 알리지 않은 이유: ${readable(s.reason)}`),
    el("fieldset", {}, el("legend", {}, "어떤 점이 달랐나요?"),
      el("div", { class: "picks" }, Object.entries(MISSED).map(([v, label]) =>
        el("label", {}, el("input", { type: "radio", name: "missed-why", value: v, checked: v === pick }), el("span", {}, label))))),
    el("label", { for: "missed-note" }, "더 알려 줄 것 (선택)"),
    note,
    byProfile && el("div", { class: "missed-profile" },
      el("p", { class: "hint" }, "내 조건이 바뀐 거라면 ‘내 프로필’에서 고쳐 주세요. 비슷한 공고도 새 조건으로 다시 판단해요."),
      control(["내 프로필 열기", profile, "user"], "plain")),
    el("p", { class: "hint" }, "알림으로 옮길 때는 AI를 다시 부르지 않아요. 고른 이유는 처리 이력에 남아요."),
    el("div", { class: "row" },
      el("button", { type: "submit", class: "solid" }, icon("bell"), "알림으로 옮기기"),
      button("취소", () => $("sheet").close(), "plain"))));
}

async function silentDetail(s) {
  try {
    detail(await request(`/api/notice/${encodeURIComponent(s.opp_id)}`), s);
  } catch {
    say("공고를 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요.", true);
  }
}

/** 신청 페이지 주소가 없는 공고의 신청 안내. 시연 예제는 지어낸 공고라 신청 페이지가 없다고 밝히고 실제 공고로 이끈다.
 *  붙여 넣은 글, PDF, 사진은 원문에서 신청 방법이 적힌 줄을 모아 보여 준다. */
function applyGuide(c) {
  const from = { 수신함: "붙여 넣은 공고라", "PDF 파일": "PDF로 올린 공고라", "스캔한 PDF": "스캔한 PDF로 올린 공고라", "포스터 사진": "사진으로 올린 공고라" }[c.source];
  const demo = !from && S.dataset === "sample";
  const real = demo && Object.keys(S.datasets).find((k) => k !== S.dataset);
  const how = demo ? [] : c.original.map((s) => s.text).join("").split("\n").map((l) => l.trim())
    .filter((l) => /(신청|지원|접수|참가) ?(방법|처|하기)|신청 ?:|문의|홈페이지|누리집|https?:\/\//.test(l));
  const todo = c.checklist.filter((i) => !how.includes(i.quote)); // 위에서 보여 준 줄은 준비 목록에서 뺀다
  const lead = demo ? "시연을 위해 만든 가상의 공고라 신청 페이지가 없어요. 실제 공고에서는 이 자리에서 주최 측 신청 페이지가 열려요."
    : from ? `${from} 신청 페이지로 바로 가는 버튼이 없어요. 신청 방법은 원문에서 확인해 주세요.`
    : "공고에 신청 페이지 주소가 없어요. 신청 방법은 원문에서 확인해 주세요.";
  // 아래 바의 「실제 공고로 보기」와 같은 동작이다
  const swap = async () => {
    const note = real === "field" && S.judge === "stub" ? STUB_NOTE : "";
    if (await act({ action: "dataset", dataset: real }, `${S.datasets[real]}로 바꿨어요.${note}`)) $("sheet").close();
  };
  // 상세 화면으로 돌아간다. 붙여 넣은 글이면 원문이 보이는 곳까지 내려 준다
  const back = () => {
    detail(c);
    if (!demo) $("sheet").querySelector(".hint")?.closest("section").scrollIntoView({ block: "start" });
  };
  const list = (title, items) => el("fieldset", {}, el("legend", {}, title), el("ul", { class: "todo" }, items));
  sheet("form",
    el("h2", { id: "sheet-title" }, "신청 안내"),
    el("p", {}, daysLeft(c) !== null && daysLeft(c) < 0 ? `마감일이 지난 공고예요. ${lead}` : lead),
    how.length > 0 && list("원문에 적힌 신청 방법", how.map((l) => el("li", {}, l))),
    todo.length > 0 && list("준비 목록", todo.map((i) => el("li", {}, el("b", {}, readable(i.label)), el("span", {}, i.quote)))),
    el("div", { class: "row" },
      real && button(`${S.datasets[real]}로 보기`, swap, "solid"),
      button(demo ? "공고로 돌아가기" : "원문 보기", back, real ? "plain" : "solid"),
      control(["지원서 뼈대", () => outlineSheet(c), "edit"], "plain")));
}

// --- 메일 초안 --------------------------------------------------------------------

const field = (id, label, control) => {
  control.id = id;
  return [el("label", { for: id }, label), control];
};

function mail(c) {
  const subject = el("input", { type: "text", maxlength: "300" });
  const body = el("textarea", { rows: "12", maxlength: "5000" });
  subject.value = c.draft.subject;
  body.value = c.draft.body;
  sheet("form",
    el("h2", { id: "sheet-title" }, "문의 메일 초안"),
    el("p", {}, "보내기 전에 고칠 수 있어요. 발송과 회신은 시뮬레이션이라 실제 메일은 나가지 않아요."),
    progress(inquiry(c) || { done: 1, label: "메일 초안이 준비됐어요" }, true),
    field("mail-subject", "제목", subject),
    field("mail-body", "내용", body),
    el("div", { class: "row" },
      button("발송 승인", approveMail(c, () => ({ subject: subject.value, body: body.value })), "solid"),
      button("보내지 않기", rejectMail(c))));
}

/** 승인해서 보낸(시뮬레이션) 문의 메일을 다시 본다. 고칠 수는 없다 */
function sentView(c) {
  const st = inquiry(c);
  sheet("form",
    el("h2", { id: "sheet-title" }, "보낸 문의 메일"),
    el("p", {}, "발송은 시뮬레이션이라 실제 메일은 나가지 않았어요."),
    st && progress(st, true),
    el("dl", { class: "sent" }, el("dt", {}, "제목"), el("dd", {}, c.draft.subject), el("dt", {}, "내용"), el("dd", { class: "sent-body" }, c.draft.body)),
    el("div", { class: "row" }, button("원문과 근거", () => detail(c), "solid")));
}

// --- 공고 넣기: 붙여 넣은 글, PDF, 포스터 사진 ------------------------------------------
// 넓은 화면은 머리말의 「공고 넣기」, 휴대폰은 활동 기록 칸 맨 위의 같은 버튼으로 연다. PDF 와 사진은 화면 어디에 끌어다 놓아도 된다.
// 글자가 든 PDF 는 서버가 모델 없이 읽고, 스캔한 PDF 와 사진은 AI 모델이 글자를 읽는다(서버가 S.reads_scans 로 알려 준다).

function composer() {
  const text = el("textarea", {
    id: "paste", rows: "8", maxlength: "20000", required: true,
    placeholder: "단톡방 글이나 메일로 받은 공고를 그대로 붙여 넣어 주세요. PDF나 포스터 사진은 여기에 끌어다 놓아도 돼요",
    oninput: () => { pasted = text.value; },
  });
  text.value = pasted;
  const file = el("input", { type: "file", id: "pdf", accept: NOTICE_FILES, hidden: true, onchange: () => { sendPdf(file.files[0]); file.value = ""; } });
  const onsubmit = async (e) => {
    e.preventDefault();
    const value = text.value.trim();
    if (!S || !value) return;
    // 대화창처럼 보여 질문을 적을 수 있다. 아직 답할 수 없으므로 공고로 처리하지 않고 알려 준다
    if (value.length < 60 && !value.includes("\n")) return say("아직 질문에는 답하지 못해요. 공고 글을 통째로 붙여 넣어 주세요.", true);
    const title = value.split("\n", 1)[0].trim().slice(0, 200);
    if (await act({ action: "inbox", title, text: value }, ({ judged }) => outcome(judged.at(-1)))) {
      pasted = "";
      $("sheet").close();
    }
  };
  sheet("form add", el("form", { id: "composer", class: "composer", onsubmit },
    el("h2", { id: "sheet-title" }, "공고 넣기"),
    el("p", {}, "단톡방 글, 메일, PDF 공고문, 포스터 사진을 넣으면 지원할 수 있는지 판단해요."),
    el("label", { for: "paste" }, "공고 확인 맡기기"),
    text,
    file,
    el("div", { class: "row" },
      el("button", { type: "submit", class: "solid" }, "확인하기"),
      el("button", { type: "button", class: "outline", id: "open-pdf", onclick: () => file.click() }, icon("clip"), "PDF나 사진 올리기")),
    S.reads_scans && el("p", { class: "hint", id: "scan-note" }, "글자가 없는 스캔본과 포스터 사진은 AI 모델이 글자를 읽어요. 하루 판단 횟수에 1회로 세요."),
    // LangSmith 추적이 켜져 있으면(S.tracing) 판정기가 읽은 공고 글이 추적 기록에 남는다
    S.tracing && el("p", { class: "hint", id: "trace-note" }, S.reads_scans ? "넣은 공고 글과 사진은 판단 기록(LangSmith)에 남아요." : "넣은 공고 글은 판단 기록(LangSmith)에 남아요.")));
  text.focus();
}
for (const b of document.querySelectorAll("[data-open=add]")) b.onclick = () => S && composer();

const MAX_PDF = 10 * 1024 * 1024;
const NOTICE_FILES = "application/pdf,.pdf,image/png,image/jpeg,image/webp,image/heic,.png,.jpg,.jpeg,.webp,.heic";
const isPdf = (f) => /\.pdf$/i.test(f.name) || f.type === "application/pdf";
const isPhoto = (f) => /\.(png|jpe?g|webp|heic)$/i.test(f.name) || /^image\/(png|jpeg|webp|heic)$/.test(f.type);

/** PDF 나 포스터 사진 공고 한 건을 올린다. 서버가 글을 꺼내 붙여 넣은 공고와 똑같이 판단한다. */
async function sendPdf(file) {
  if (!S || !file) return;
  if (!isPdf(file) && !isPhoto(file)) return say("PDF나 사진(PNG, JPG) 파일만 올릴 수 있어요.", true);
  if (file.size > MAX_PDF) return say(`${isPdf(file) ? "PDF는" : "사진은"} 10MB까지 올릴 수 있어요.`, true);
  const done = ({ judged, read_by_model }) => `${read_by_model ? "AI 모델이 글자를 읽었어요. " : ""}${outcome(judged.at(-1))}`;
  const out = await act(file, done, "/api/pdf");
  if (out && $("sheet").open && $("sheet").classList.contains("add")) $("sheet").close();
}

// 화면 어디에든 PDF 나 사진을 끌어다 놓으면 올린다. 끄는 동안만 안내 막을 띄운다
const carriesFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
let dragging = 0;
const dropOff = () => { dragging = 0; document.body.classList.remove("dropping"); };
addEventListener("dragenter", (e) => {
  if (!carriesFiles(e)) return;
  e.preventDefault();
  dragging++;
  document.body.classList.add("dropping");
});
addEventListener("dragover", (e) => {
  if (!carriesFiles(e)) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = "copy";
});
addEventListener("dragleave", (e) => { if (carriesFiles(e) && --dragging <= 0) dropOff(); });
addEventListener("drop", (e) => {
  if (!carriesFiles(e)) return;
  e.preventDefault();
  dropOff();
  sendPdf(e.dataTransfer.files[0]);
});

// --- 프로필 -----------------------------------------------------------------------

function select(values, value, show = (v) => v) {
  return el("select", {}, values.map((v) => el("option", { value: v ?? "", selected: v === value }, show(v))));
}

function picks(name, all, on) {
  return el("div", { class: "picks" }, [...new Set([...all, ...on])].map((v) =>
    el("label", {}, el("input", { type: "checkbox", name, value: v, checked: on.includes(v) }), el("span", {}, v))));
}

function graduationMonths(current) {
  const year = +S.clock.slice(0, 4), first = +S.clock.slice(5, 7) - 1;
  const months = Array.from({ length: 84 }, (_, i) => `${year + Math.floor((first + i) / 12)}-${String(((first + i) % 12) + 1).padStart(2, "0")}`);
  return [null, ...new Set([...(current ? [current] : []), ...months])].sort();
}

/** 내 프로필 창. over 는 CV 에서 고른 값이다. 창에 넣어 두기만 하고, 「저장하고 추천 업데이트」를 눌러야 저장한다 */
function profile(over = {}) {
  if (over instanceof Event) over = {}; // 버튼에 바로 걸었을 때 넘어오는 클릭 이벤트
  const p = { ...S.profile, ...over };
  const degree = select(["학부", "석사", "박사", "석박통합"], p.degree);
  const status = select(["재학", "휴학", "졸업", "수료"], p.status);
  const grad = select(graduationMonths(p.expected_graduation), p.expected_graduation, month);
  const major = el("input", { type: "text", maxlength: "60" });
  major.value = p.major;
  // 부르는 이름은 판정 프로필과 따로 저장한다(web.py 의 DEFAULT_NICKNAME, 아래 remember). 계정이 생기면 계정의 닉네임이 된다
  const nickname = el("input", { type: "text", maxlength: String(NICK_MAX), autocomplete: "nickname", placeholder: "예: 란신", "aria-describedby": "pf-nickname-hint" });
  nickname.value = S.nickname;
  // 선택 입력. 비워 두면 나이·거주지·소속 대학 요건이 있는 공고는 자격 확인 필요(보류)로 남는다
  const age = el("input", { type: "number", min: "1", max: "120", inputmode: "numeric", placeholder: "비워 둬도 돼요" });
  age.value = p.age ?? "";
  const residence = select([null, ...new Set([...REGIONS.filter((r) => r !== "온라인"), "해외", ...(p.residence ? [p.residence] : [])])], p.residence ?? null, (v) => v ?? "선택 안 함");
  const school = el("input", { type: "text", maxlength: "60", placeholder: "비워 둬도 돼요" });
  school.value = p.school ?? "";
  const topics = el("input", { type: "text", maxlength: "200", placeholder: "예: AI, 의료, 환경, 마케팅" });
  topics.value = (p.topics ?? []).join(", ");
  const periods = el("div", { class: "periods" });
  const addPeriod = (x = {}) => {
    const row = el("div", {},
      el("input", { type: "date", "aria-label": "시작 날짜", value: x.start }), "부터",
      el("input", { type: "date", "aria-label": "끝 날짜", value: x.end }), "까지",
      button("지우기", () => row.remove()));
    periods.append(row);
  };
  p.unavailable_periods.forEach(addPeriod);

  const onsubmit = async (e) => {
    e.preventDefault();
    const checked = (name) => [...e.target.querySelectorAll(`[name=${name}]:checked`)].map((i) => i.value);
    const ranges = [...periods.children].map((r) => [...r.querySelectorAll("input")].map((i) => i.value)).filter(([a, b]) => a || b);
    if (ranges.some(([a, b]) => !a || !b)) return say("참여할 수 없는 기간은 시작과 끝을 모두 골라 주세요.", true);
    const named = tidyName(nickname.value);
    const renamed = named !== S.nickname;
    const out = await act({
      action: "profile",
      nickname: named,
      profile: {
        degree: degree.value,
        status: status.value,
        expected_graduation: grad.value || null,
        major: major.value.trim(),
        age: age.value ? Number(age.value) : null,
        residence: residence.value || null,
        school: school.value.trim() || null,
        interests: checked("interests"),
        topics: topics.value.split(",").map((t) => t.trim()).filter(Boolean),
        regions: checked("regions"),
        blocked_types: checked("blocked"),
        unavailable_periods: ranges.map(([start, end]) => ({ start, end })),
      },
    });
    if (!out) return;
    keep(TOUR_PROFILE_KEY, "1"); // 둘러보기의 세 번째 단계. act 가 이미 다시 그렸으므로 둘러보기만 다시 그린다
    renderTour();
    remember(S.nickname); // 지운 이름도 빈 값으로 적어 둔다. 서버가 장부를 잃어도 기본 이름으로 돌아가지 않게
    // 이름을 바꿨는데 판단이 바뀐 공고는 없으면, 결과 창 대신 짧게 알려 준다
    const moved = out.judged.filter((j) => j.before !== j.decision);
    if (renamed && !moved.length) {
      $("sheet").close();
      return say(S.nickname ? `이제 ${S.nickname} 님이라고 부를게요.` : "이제 이름 없이 인사할게요.");
    }
    profileResult(moved);
  };
  sheet("form", el("form", { onsubmit },
    el("h2", { id: "sheet-title" }, "내 프로필"),
    el("p", {}, "한 번만 적어 두면 돼요. 바꾸면 마감 전 공고를 새 조건으로 다시 판단해요."),
    Object.keys(over).length > 0 && el("p", { class: "hint cv-filled" }, icon("doc"), "CV에서 고른 항목을 넣어 뒀어요. 확인하고 아래 ‘저장하고 추천 업데이트’를 눌러야 저장돼요."),
    cvRow(),
    field("pf-nickname", "부르는 이름", nickname),
    el("p", { class: "hint", id: "pf-nickname-hint" }, "첫 화면 인사에만 써요. 지원 자격 판단에는 쓰지 않아요."),
    el("div", { class: "cols" },
      el("div", {}, field("pf-degree", "학위 과정", degree)),
      el("div", {}, field("pf-status", "학적 상태", status)),
      el("div", {}, field("pf-grad", "졸업 예정 시기", grad)),
      el("div", {}, field("pf-major", "전공", major)),
      el("div", {}, field("pf-age", "만 나이 (선택)", age)),
      el("div", {}, field("pf-residence", "거주 지역 (선택)", residence)),
      el("div", {}, field("pf-school", "소속 대학 (선택)", school))),
    el("fieldset", {}, el("legend", {}, "관심 활동 유형"), picks("interests", CATEGORIES, p.interests)),
    field("pf-topics", "관심 주제 (선택, 쉼표로 구분. 유형이나 주제 중 하나만 맞아도 추천해요)", topics),
    el("fieldset", {}, el("legend", {}, "갈 수 있는 지역 (고르지 않으면 제한 없음)"), picks("regions", REGIONS, p.regions)),
    el("fieldset", {}, el("legend", {}, "추천을 끈 유형"), picks("blocked", CATEGORIES, p.blocked_types)),
    el("fieldset", {}, el("legend", {}, "참여할 수 없는 기간"), periods, button("기간 추가", () => addPeriod())),
    el("div", { class: "row" }, el("button", { type: "submit", class: "solid" }, "저장하고 추천 업데이트")),
    // 판정기는 프로필을 읽어 판단하므로 추적이 켜져 있으면 프로필 값이 기록에 남는다. 부르는 이름과 CV 원문은 판정기에 보내지 않는다
    S.tracing && el("p", { class: "hint", id: "trace-note" }, "저장한 프로필은 판단 기록(LangSmith)에 남아요. 부르는 이름과 CV 원문은 남지 않아요.")));
}

function profileResult(moved) {
  sheet("form",
    el("h2", { id: "sheet-title" }, moved.length ? `공고 ${moved.length}건의 판단이 바뀌었어요` : "판단이 바뀐 공고는 없어요"),
    el("p", {}, `저장한 프로필: ${me(S.profile)}`),
    moved.length > 0 && el("ul", { class: "moved" }, moved.map((j) => el("li", {},
      el("b", {}, plainTitle(j.title)),
      el("span", {}, tag(j.before), "→", tag(j.decision))))),
    el("div", { class: "row" }, button("벽으로 돌아가기", () => $("sheet").close(), "solid")));
}

// --- CV: 프로필 채우기, 나와 맞는 공고, 지원서 뼈대 -----------------------------------------------
// 모두 서버의 규칙(glint/cv.py)으로 하고 모델은 부르지 않는다. CV 는 지원 자격 판단(판정기)에 보내지 않는다.

const CV_CLEARED = "넣어 둔 CV를 지웠어요. 프로필에 넣은 값은 그대로예요.";
const fitTopics = (c) => (c.fit || []).filter((f) => f.kind === "topic").map((f) => f.label);
const fitScore = (c) => (c.fit || []).reduce((n, f) => n + (f.kind === "topic" ? 2 : 1), 0);

/** 티켓 줄 머리의 순서 고르기. CV 가 없으면 CV 넣기 버튼을 둔다 */
function renderSort() {
  const box = $("sort");
  if (!S.cv) {
    box.removeAttribute("role");
    box.replaceChildren(control(["CV로 나와 맞는 공고 보기", () => cvSheet(), "doc"], "outline"));
    return;
  }
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", "공고 순서");
  const pick = (on, label) => el("button", {
    type: "button", "aria-pressed": String(byFit === on),
    onclick: () => {
      if (byFit === on) return;
      byFit = on;
      try { localStorage.setItem(SORT_KEY, on ? "fit" : "due"); } catch { /* 저장소를 막은 브라우저에서는 이번에만 */ }
      renderWall();
      $("wall").scrollLeft = 0;
      say(on ? "내 경험과 같은 주제가 많은 공고부터 보여 드려요." : "마감이 가까운 공고부터 보여 드려요.");
    },
  }, label);
  box.replaceChildren(pick(false, "마감 순"), pick(true, "나와 맞는 순"));
}

/** 내 프로필 창 안의 CV 줄 */
function cvRow() {
  const row = el("div", { class: "cv-row" });
  const fill = () => row.replaceChildren(...(S.cv
    ? [el("span", {}, icon("doc"), `CV 넣어 둠 · 경험 ${S.cv.experiences}줄`),
      button("다시 넣기", () => cvSheet()),
      button("CV 지우기", async () => { if (await act({ action: "cv_clear" }, CV_CLEARED)) fill(); })]
    : [el("span", {}, "CV를 넣으면 학력과 관심 주제를 채워 드려요."), control(["CV로 채우기", () => cvSheet(), "doc"], "outline")]));
  fill();
  return row;
}

/** CV 넣기 창. after 는 다 읽은 뒤 「나중에 하기」로 돌아갈 곳(예: 지원서 뼈대) */
function cvSheet(after = null) {
  const text = el("textarea", {
    id: "cv-text", rows: "10", maxlength: "30000", required: true,
    placeholder: "CV(이력서) 내용을 그대로 붙여 넣어 주세요. 학력, 경험, 수상, 기술을 읽어요",
    oninput: () => { cvDraft = text.value; },
  });
  text.value = cvDraft;
  const read = (out) => {
    if (!out) return;
    cvDraft = "";
    cvResult(out.found, after);
  };
  const file = el("input", {
    type: "file", id: "cv-pdf", accept: "application/pdf,.pdf", hidden: true,
    onchange: async () => {
      const f = file.files[0];
      file.value = "";
      if (!f) return;
      if (!/\.pdf$/i.test(f.name) && f.type !== "application/pdf") return say("PDF 파일만 올릴 수 있어요.", true);
      if (f.size > MAX_PDF) return say("PDF는 10MB까지 올릴 수 있어요.", true);
      read(await act(f, "CV를 읽었어요. 프로필에 넣을 항목을 골라 주세요.", "/api/cv/pdf"));
    },
  });
  const sample = async () => {
    try {
      const r = await fetch("/static/cv-sample.txt");
      if (!r.ok) throw new Error();
      text.value = cvDraft = await r.text();
      text.focus();
      say("예시 CV를 넣었어요. 지어낸 사람의 CV예요. ‘CV 읽기’를 눌러 보세요.");
    } catch {
      say("예시 CV를 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요.", true);
    }
  };
  const onsubmit = async (e) => {
    e.preventDefault();
    if (!S || !text.value.trim()) return;
    read(await act({ text: text.value }, "CV를 읽었어요. 프로필에 넣을 항목을 골라 주세요.", "/api/cv"));
  };
  sheet("form cv", el("form", { onsubmit, class: "composer" },
    el("h2", { id: "sheet-title" }, "CV 넣기"),
    el("p", {}, "학력과 경험을 읽어 내 프로필 칸을 채우고, 공고마다 내 경험과 맞는 점을 보여 드려요. 지원서 뼈대에도 써요."),
    el("p", { class: "privacy" }, "전화번호, 이메일, 주소, 생년월일, 이름 줄은 저장하지 않아요. 주소에서는 시·도만, 생년월일에서는 만 나이만 읽어요. CV는 지원 자격 판단에 보내지 않고, AI 모델도 부르지 않아요."),
    el("label", { for: "cv-text" }, "CV 내용"),
    text,
    file,
    el("div", { class: "row" },
      el("button", { type: "submit", class: "solid" }, "CV 읽기"),
      el("button", { type: "button", class: "outline", onclick: () => file.click() }, icon("clip"), "PDF 올리기"),
      button("예시 CV 넣어 보기", sample),
      S.cv && button("넣어 둔 CV 지우기", async () => { if (await act({ action: "cv_clear" }, CV_CLEARED)) cvSheet(after); }))));
  text.focus();
}

const CV_FIELDS = [
  ["degree", "학위 과정"], ["status", "학적 상태"], ["expected_graduation", "졸업 예정 시기"], ["major", "전공"],
  ["school", "소속 대학"], ["age", "만 나이"], ["residence", "거주 지역"],
];

/** CV 에서 찾은 값을 보여 주고, 프로필에 넣을 것을 고르게 한다. 지금 프로필과 다른 값만 미리 골라 둔다 */
function cvResult(found, after) {
  const p = S.profile, sg = found.suggest;
  const show = (k, v) => (k === "expected_graduation" ? month(v) : k === "age" ? `만 ${v}세` : String(v));
  // 근거 줄은 처음 나올 때만 보여 준다. 학력 한 줄에서 학위·학적·전공을 함께 읽는 일이 많다
  const shown = new Set();
  const from = (s) => {
    const key = s.line ?? "personal";
    if (shown.has(key)) return null;
    shown.add(key);
    return el("small", { class: "src" }, s.line == null ? "생년월일·주소 줄에서 읽었어요. 그 줄은 저장하지 않았어요." : `CV: ${found.lines[s.line]}`);
  };
  const rows = CV_FIELDS.filter(([k]) => sg[k]).map(([k, label]) => {
    const same = p[k] === sg[k].value;
    return el("label", { class: "pick-row" },
      el("input", { type: "checkbox", name: "cv-pick", value: k, checked: !same }),
      el("span", {},
        el("b", {}, `${label}: ${show(k, sg[k].value)}`, same ? el("small", {}, " · 지금과 같아요") : null),
        from(sg[k])));
  });
  const fresh = (k, have) => (sg[k] || []).map((x) => x.value).filter((v) => !(have || []).includes(v));
  const kinds = fresh("interests", p.interests), topics = fresh("topics", p.topics);
  const put = (e) => {
    const box = e.target.closest("dialog");
    const checked = (name) => [...box.querySelectorAll(`[name=${name}]:checked`)].map((i) => i.value);
    const over = Object.fromEntries(checked("cv-pick").map((k) => [k, sg[k].value]));
    const addK = checked("cv-interests"), addT = checked("cv-topics");
    if (addK.length) over.interests = [...new Set([...p.interests, ...addK])];
    if (addT.length) over.topics = [...new Set([...(p.topics || []), ...addT])].slice(0, 10);
    if (!Object.keys(over).length) return say("고른 항목이 없어요. 넣을 항목을 골라 주세요.", true);
    profile(over);
  };
  const any = rows.length || kinds.length || topics.length;
  sheet("form",
    el("h2", { id: "sheet-title" }, "CV에서 찾은 것"),
    el("p", {}, `경험 ${found.experiences}줄을 읽었어요.`,
      found.hidden ? ` 개인 정보가 있는 ${found.hidden}줄은 지우고 저장했어요.` : "",
      " 공고 카드에 내 경험과 맞는 점이 표시돼요."),
    !any && el("p", { class: "hint" }, "프로필에 넣을 항목은 찾지 못했어요."),
    rows.length > 0 && el("fieldset", {}, el("legend", {}, "프로필에 넣을 항목"), rows),
    kinds.length > 0 && el("fieldset", {}, el("legend", {}, "관심 활동 유형에 더하기"), picks("cv-interests", kinds, kinds)),
    topics.length > 0 && el("fieldset", {}, el("legend", {}, "관심 주제에 더하기"), picks("cv-topics", topics, topics)),
    el("div", { class: "row" },
      any && button("고른 항목 프로필에 넣기", put, "solid"),
      button(after ? "나중에 하기" : any ? "나중에 하기" : "공고 보기", () => (after ? after() : $("sheet").close()), any ? "plain" : "solid")));
}

/** 지원서 뼈대. 문단마다 무엇을 쓸지 안내하고, 공고 줄과 CV 줄을 쓸 거리로 붙인다. 문장은 쓰지 않는다 */
async function outlineSheet(c) {
  let o;
  try {
    o = await request(`/api/outline/${encodeURIComponent(c.opp_id)}`);
  } catch (e) {
    return say(e instanceof TypeError ? "서버에 연결하지 못했어요. 잠시 뒤 다시 눌러 주세요." : e.message, true);
  }
  const item = (who, text) => el("li", {}, el("b", {}, who), el("span", {}, text));
  const copy = async (e) => {
    try {
      await navigator.clipboard.writeText(o.text);
      say("지원서 뼈대를 복사했어요. 문서에 붙여 넣고 ‘여기에 적기’를 채워 보세요.");
    } catch {
      // 복사를 막은 브라우저에서는 글을 펼쳐 골라 둔다
      const box = e.target.closest("dialog");
      let raw = box.querySelector(".outline-raw");
      if (!raw) {
        raw = el("textarea", { class: "outline-raw", rows: "10", readonly: true, "aria-label": "지원서 뼈대 글" });
        raw.value = o.text;
        box.querySelector(".outline-actions").before(raw);
      }
      raw.focus();
      raw.select();
      say("뼈대를 골라 뒀어요. 길게 누르거나 Ctrl+C로 복사해 주세요.");
    }
  };
  sheet("form skeleton",
    el("h2", { id: "sheet-title" }, "지원서 뼈대"),
    el("p", {}, `${plainTitle(o.title)} 지원서에 무엇을 쓸지 정리했어요. Glimy는 공고와 내 CV에서 쓸 거리만 짝지어 드리고, 문장은 직접 써요.`),
    !o.has_cv && el("p", { class: "cv-row" }, el("span", {}, "CV를 넣으면 내 경험도 함께 짝지어 드려요."), control(["CV 넣기", () => cvSheet(() => outlineSheet(c)), "doc"], "outline")),
    o.close && el("p", { class: "hint" }, "이 공고와 바로 맞는 경험은 찾지 못했어요. CV 앞쪽의 경험을 가져왔으니 가장 가까운 것을 골라 보세요."),
    o.asks.length > 0 && el("fieldset", {}, el("legend", {}, "공고가 요구하는 것"), el("ul", { class: "todo" }, o.asks.map((x) => el("li", {}, x)))),
    el("ol", { class: "outline-list" }, o.sections.map((s) => el("li", {},
      el("h3", {}, s.head),
      el("p", { class: "hint" }, s.guide),
      s.notice.length + s.cv.length > 0 && el("ul", { class: "todo" }, s.notice.map((x) => item("공고", x)), s.cv.map((x) => item("내 경험", x)))))),
    el("div", { class: "row outline-actions" },
      control(["뼈대 복사", copy, "copy"], "solid"),
      button("공고로 돌아가기", () => detail(c))));
}

// --- 메뉴와 휴대폰 아래 탭 ------------------------------------------------------------
// 넓은 화면의 머리말 메뉴와 휴대폰(640px 이하)의 아래 탭은 같은 세 칸(공고 · 제외된 공고 · 활동 기록)으로 옮겨 가고,
// 지금 보고 있는 칸을 표시한다. 휴대폰의 프로필 탭은 내 프로필 창을 연다.

function tabs() {
  const nav = $("tabs");
  const links = [...document.querySelectorAll("#menu a[data-tab], #tabs a[data-tab]")];
  const mark = (key) => links.forEach((a) => (a.dataset.tab === key ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")));
  const go = {
    wall: () => scrollTo({ top: 0, behavior: motion() }),
    shelf: () => ($("shelf").childElementCount ? $("shelf") : $("agent")).scrollIntoView({ block: "start", behavior: motion() }),
    agent: () => $("agent").scrollIntoView({ block: "start", behavior: motion() }),
  };

  // 화면 위에서 15% 되는 곳의 가는 띠에 걸린 칸이 지금 보는 칸이다. 맨 아래까지 내리면 마지막 칸인 활동 기록을 표시한다
  const zones = [[document.querySelector(".stage"), "wall"], [$("shelf"), "shelf"], [$("agent"), "agent"]];
  const seen = new Set();
  let end = false;
  let pinned = null; // 메뉴를 눌러 옮겨 가는 동안은 누른 메뉴를 그대로 둔다. 손가락이나 휠로 직접 움직이면 풀린다
  const update = () => {
    const key = pinned || (end && scrollY > 0 ? "agent" : zones.findLast(([z]) => seen.has(z))?.[1] || "wall");
    mark(key);
  };
  const band = new IntersectionObserver((list) => {
    for (const e of list) e.isIntersecting ? seen.add(e.target) : seen.delete(e.target);
    update();
  }, { rootMargin: "-15% 0px -84% 0px" });
  zones.forEach(([z]) => band.observe(z));
  let queued = 0;
  addEventListener("scroll", () => {
    cancelAnimationFrame(queued);
    queued = requestAnimationFrame(() => {
      const atEnd = innerHeight + scrollY >= document.documentElement.scrollHeight - 8;
      if (atEnd !== end) { end = atEnd; update(); }
    });
  }, { passive: true });

  // 휴대폰 아래에 떠 있는 탭 막대의 높이. 안내를 그 위에 띄우고, 바뀐 티켓으로 옮겨 갈 때 쓴다.
  // 넓은 화면의 시연 조작은 페이지 맨 끝에 있어서 가리는 것이 없다
  const measure = () => {
    const phone = getComputedStyle(nav).display !== "none";
    const h = phone ? nav.offsetHeight + 12 : 0;
    document.documentElement.style.setProperty("--dock", `${h}px`);
  };
  const dock = new ResizeObserver(measure);
  dock.observe(nav);

  for (const a of links) {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      pinned = a.dataset.tab;
      update();
      go[pinned]();
    });
  }
  unpin = () => { if (pinned) { pinned = null; update(); } };
  for (const type of ["touchmove", "wheel", "keydown"]) addEventListener(type, unpin, { passive: true });
  nav.querySelector("[data-tab=profile]").onclick = () => S && profile();
  // 휴대폰 머리말의 시연 시계를 누르면 맨 아래 시연 조작 카드로 내려가고, 첫 버튼에 포커스를 둔다
  $("to-demo").onclick = () => {
    scrollTo({ top: document.documentElement.scrollHeight, behavior: motion() });
    $("bar").querySelector("button")?.focus({ preventScroll: true });
  };
  addEventListener("touchstart", () => {}, { passive: true }); // 아이폰 사파리는 이것이 있어야 :active 모습을 보여 준다
}
tabs();

// --- 부르는 이름: 로그인이 없는 동안의 임시 방법 ----------------------------------------
// 이름은 서버 장부(meta)에 두지만 Render 무료 서버는 잠들거나 다시 올릴 때 장부를 지운다. 그래서 브라우저에도 적어 두고,
// 장부에 저장한 이름이 없으면(nickname_saved) 화면을 열 때 한 번 되살려 보낸다. 계정이 생기면 계정의 닉네임으로 바꾸고 지운다.

const NICK_KEY = "glimy.nickname";
const NICK_MAX = 20; // web.py 의 NICKNAME_MAX, clean_nickname 과 같은 기준
const NICK_BAD = /[\u0000-\u001f\u007f-\u009f​‎‏‪-‮⁠⁦-⁩﻿]/;
const tidyName = (v) => v.replace(/\s+/g, " ").trim();

function remember(name) {
  try { localStorage.setItem(NICK_KEY, name); } catch { /* 저장소를 막은 브라우저에서는 서버 장부에만 남긴다 */ }
}

function forget() {
  try { localStorage.removeItem(NICK_KEY); } catch { /* 위와 같다 */ }
}

async function revive() {
  let kept = null;
  try { kept = localStorage.getItem(NICK_KEY); } catch { return; }
  if (kept === null || S.nickname_saved) return;
  const name = tidyName(kept);
  if ([...name].length > NICK_MAX || NICK_BAD.test(name)) return forget();
  if (name === S.nickname) return;
  try {
    S = (await request("/api/act", { action: "nickname", nickname: name })).state;
    renderSummary();
    renderHeader();
  } catch (e) {
    if (!(e instanceof TypeError)) forget(); // 서버가 받지 않는 이름이면 버린다. 연결이 안 됐을 때는 다음에 다시 해 본다
  }
}

// --- 시작 ------------------------------------------------------------------------

$("open-profile").onclick = () => S && profile();
// 창 바깥의 어두운 바탕을 눌렀을 때만 닫는다. 휴대폰에서 화면을 꽉 채운 창의 빈 곳을 눌러서는 닫히지 않게
$("sheet").addEventListener("click", (e) => {
  const r = $("sheet").getBoundingClientRect();
  const inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
  if (e.target === $("sheet") && !inside) $("sheet").close();
});
$("sheet").addEventListener("close", () => document.body.append($("toast")));

request("/api/state").then(
  (s) => { S = s; render(); revive(); },
  () => { $("summary").replaceChildren(el("p", { class: "greet" }, "안녕하세요! ", star()), el("p", { class: "count-line" }, "공고를 불러오지 못했어요. 새로 고침해 주세요.")); },
);
