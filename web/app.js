import { $, el } from "./dom.js";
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
};
const SOURCE = { faq: "FAQ", organizer_reply: "주최 측 회신 (시뮬레이션)" };
const KIND = { NOTIFY: "notify", HOLD: "hold", SILENT: "silent" };
// 실제 공고는 아직 Deep Agents 가 아니라 임시 키워드 규칙이 판단한다. 공고 묶음을 바꿀 때 알려 준다
const STUB_NOTE = " 아직은 AI 대신 임시 키워드 규칙으로 판단해요.";

/** 판단 표시. 색만으로 구분하지 않도록 언제나 「알림 · 자격 확인 필요 · 제외된 공고」 글자를 함께 보여 준다. */
const kind = (code) => KIND[code] || "failed";
const tag = (code) => el("span", { class: `tag ${kind(code)}` }, DECISION[code || "FAILED"]);

let S = null; // 서버가 준 현재 상태
let busy = false;
let filter = null; // 침묵 사유 필터
let fresh = new Set(); // 방금 판단이 바뀐 공고. 불이 켜지는 움직임을 한 번만 보여 준다

// --- 날짜와 문장 -------------------------------------------------------------------

const day = (iso) => `${+iso.slice(5, 7)}월 ${+iso.slice(8, 10)}일`;
const weekday = (iso) => "일월화수목금토"[new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)).getDay()];
const readable = (text) => String(text ?? "").replace(/\d{4}-\d{2}-\d{2}/g, day);
const month = (ym) => (ym ? `${ym.slice(0, 4)}년 ${+ym.slice(5)}월` : "미정");
const period = ({ start, end }) => `${start.slice(0, 4)}년 ${day(start)} ~ ${end.slice(0, 4) === start.slice(0, 4) ? "" : `${end.slice(0, 4)}년 `}${day(end)}`;

function left(c) {
  if (c.days_left === null) return "마감일 미정";
  if (c.days_left < 0) return "마감됨";
  return c.days_left ? `${c.days_left}일 남음` : "오늘 마감";
}

function me(p) {
  const grad = p.expected_graduation ? `${month(p.expected_graduation)} 졸업 예정` : "졸업 예정 시기 미정";
  return [p.degree, p.status, grad, p.major].filter(Boolean).join(" · ");
}

function verdict(c) {
  if (c.decision === null) return "확인하지 못했어요";
  if (c.decision === "SILENT") return c.alert === "no_longer_available" ? "이제 지원할 수 없어요" : "알리지 않았어요";
  if (c.decision === "NOTIFY") return c.confirmed ? "지원 자격이 확인됐어요" : "지원할 수 있어요";
  if (c.draft?.status === "sent_simulated") return "답을 기다리고 있어요";
  if (c.draft?.status === "rejected") return "자격이 아직 확인되지 않았어요";
  return c.question ? "한 가지만 알려 주세요" : "지원 자격을 확인해 보세요";
}

function outcome(j) {
  const title = plainTitle(j.title);
  if (j.decision === "NOTIFY") return `알림: ${title}. 지원할 수 있어요.`;
  if (j.decision === "HOLD") return `자격 확인 필요: ${title}. 지원 자격을 확인해 보세요.`;
  if (j.decision === "SILENT") return `알림에서 제외했어요: ${title} (${WHY[j.reason_code] || "알릴 필요가 없음"})`;
  return `확인 불가: ${title}. 근거를 확인하지 못했어요.`;
}

// --- 서버와 주고받기 ----------------------------------------------------------------

async function request(path, body) {
  // PDF 파일은 JSON 으로 감싸지 않고 그대로 보낸다
  const file = body instanceof Blob;
  const r = await fetch(path, body && {
    method: "POST",
    headers: { "content-type": file ? "application/pdf" : "application/json" },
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
  // Agent 가 원문을 읽는 데 시간이 걸리면 활동 기록 칸에 알려 준다. 금방 끝나면 깜빡이지 않게 보여 주지 않는다
  const reading = el("li", { class: "reading" }, el("p", {}, "공고를 읽고 있어요"));
  const slow = setTimeout(() => { $("feed").append(reading); reading.scrollIntoView({ block: "nearest" }); }, 400);
  try {
    const out = await request(path, body);
    S = out.state;
    fresh = new Set(out.judged.map((j) => j.opp_id));
    render();
    say(typeof done === "function" ? done(out) : done);
    return out;
  } catch (e) {
    say(e instanceof TypeError ? "서버에 연결하지 못했어요. 잠시 뒤 다시 눌러 주세요." : e.message, true);
    return null;
  } finally {
    clearTimeout(slow);
    reading.remove();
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

// --- 포스터 벽 --------------------------------------------------------------------

const button = (label, onclick, kind = "plain") => el("button", { type: "button", class: kind, onclick }, label);
const link = (label, href, kind = "plain") => el("a", { class: kind, href, target: "_blank", rel: "noopener noreferrer" }, label);

/** 공고 하나에서 할 수 있는 일. main 은 카드에 크게 보이고, rest 는 상세 화면에서 고른다. */
function actions(c, opened = false) {
  const open = () => detail(c);
  const run = (body, done) => async () => { if (await act({ opp_id: c.opp_id, ...body }, done)) $("sheet").close(); };
  if (c.decision === null) return { main: ["다시 판단하기", run({ action: "rejudge" }, "다시 판단했어요.")] };
  if (c.decision === "SILENT") {
    return { main: ["벽에서 내리기", run({ action: "exclude" }, "벽에서 내렸어요. 알림에서 제외한 공고에서 다시 볼 수 있어요.")] };
  }
  if (c.decision === "HOLD") {
    if (c.draft?.status === "pending") return { main: ["메일 초안 보기", () => mail(c)] };
    if (c.question) return { main: ["프로필 채우기", profile] };
    return { main: !opened && ["원문과 근거", open] };
  }
  return {
    main: opened ? (c.url ? ["신청 페이지 열기", c.url] : ["신청 안내", () => applyGuide(c)])
      : [c.confirmed ? "준비 목록 보기" : "상세 보기", open],
    rest: [
      ["이번 활동 제외", run({ action: "exclude" }, "이번 활동만 제외했어요. 같은 유형의 다른 공고는 계속 알려 드릴게요.")],
      c.category && ["이 유형 추천 끄기", run({ action: "block" }, `${c.category} 추천을 껐어요. 내 프로필에서 다시 켤 수 있어요.`)],
    ].filter(Boolean),
  };
}

const control = ([label, to], kind) => (typeof to === "string" ? link(label, to, kind) : button(label, to, kind));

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

const changed = (c) => Object.entries(c.changes)
  .filter(([k, v]) => v.old && k !== "eligibility")
  .map(([k, v]) => `${MOVED[k]} ${readable(v.old)}에서 ${readable(v.new)}로 바뀌었어요.`);

function card(c) {
  const soon = c.days_left !== null && c.days_left >= 0 && c.days_left <= 3;
  const notes = changed(c);
  const { main, rest } = actions(c);
  if (c.question && !c.draft) notes.push(c.question);
  if (c.similar.length) notes.push(`비슷한 공고(${c.similar.join(", ")})가 있지만 같은 활동인지 확실하지 않아 따로 보여 드려요.`);
  return el("article", { class: `lit ${kind(c.decision)}${c.decision === "SILENT" ? " out" : fresh.has(c.opp_id) ? " on" : ""}` },
    el("button", { type: "button", class: "poster-button", "aria-label": `${c.title} 원문과 근거 보기`, onclick: () => detail(c) }, poster(c)),
    el("div", { class: "verdict" }, tag(c.decision), el("span", { class: soon ? "due soon" : "due" }, left(c))),
    el("h2", {}, verdict(c)),
    el("p", { class: "why" }, readable(c.reason).split(/(?<=[.!?])\s/, 1)), // 나머지 설명은 상세 화면에 있다
    notes.map((n) => el("p", { class: "note" }, n)),
    el("div", { class: "row" }, main && control(main, "solid"), rest && el("button", { type: "button", class: "plain", "aria-label": "이번 활동 제외", onclick: rest[0][1] }, "제외")));
}

function renderWall() {
  const wall = $("wall");
  const x = wall.scrollLeft;
  // 마감 전 공고만 벽에 건다. 맨 위 건수(web.py 의 screen_counts)도 같은 기준으로 센다
  const order = (c) => c.days_left ?? 9999;
  const open = S.cards.filter((c) => order(c) >= 0).sort((a, b) => order(a) - order(b));
  const gone = S.cards.filter((c) => order(c) < 0);
  const seen = S.cards.length + S.silent.length;

  wall.classList.toggle("empty", !open.length);
  wall.replaceChildren(...(open.length ? open.map(card) : [el("p", {}, seen
    ? "지금은 알려 드릴 공고가 없어요. 맞는 공고가 오면 여기에 포스터가 켜져요."
    : "아직 받은 공고가 없어요. 아래에서 다음 공고를 받아 보세요.")]));
  wall.scrollLeft = x;
  $("closed").replaceChildren(...(gone.length ? [el("details", {},
    el("summary", {}, `마감된 공고 ${gone.length}건`),
    el("div", { class: "row" }, gone.map((c) => button(plainTitle(c.title), () => detail(c)))))] : []));
  wall.querySelector(".on")?.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
}

const spark = () => el("span", { class: "spark", "aria-hidden": "true" }, "✦");

/** 맨 위 인사와 건수. 건수는 공고가 도착했을 때가 아니라 지금 벽과 「알림에서 제외한 공고」에 보이는 것을 센다.
 *  그래서 회신이나 제외로 판단이 바뀌면 바로 따라 바뀌고, 세 건수를 더하면 N 이 된다. */
function renderSummary() {
  const n = S.counts;
  const total = n.NOTIFY + n.HOLD + n.SILENT + n.FAILED;
  $("summary").replaceChildren(
    el("h1", {}, S.nickname ? `안녕하세요, ${S.nickname} 님! ` : "안녕하세요! ", spark()),
    ...(total ? [
      el("p", { class: "count-line" }, "이번 주 공고 ", el("b", {}, `${total}건`), "을 확인했어요."),
      el("p", {}, "지원 가능한 기회와 자격 확인이 필요한 공고를 정리했어요."),
      el("div", { class: "counts" }, ["NOTIFY", "HOLD", "SILENT", "FAILED"].filter((k) => k !== "FAILED" || n[k])
        .map((k) => el("span", { class: `tag ${kind(k)}` }, `${DECISION[k]} ${n[k]}건`))),
    ] : [el("p", { class: "count-line" }, "아직 확인한 공고가 없어요. 아래에서 공고를 받아 보세요.")]));
}

function renderShelf() {
  const counts = {};
  for (const s of S.silent) counts[s.reason_code] = (counts[s.reason_code] || 0) + 1;
  if (!counts[filter]) filter = null;
  const chip = (code, label) => el("button", {
    type: "button", class: "chip", "aria-pressed": String(filter === code),
    onclick: () => { filter = code; fresh.clear(); renderShelf(); },
  }, label);
  const reasons = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const why = (s) => (s.reason_code === "duplicate" ? `${s.source}에 올라온 같은 공고` : WHY[s.reason_code] || "알릴 필요가 없음");
  const rows = S.silent.filter((s) => !filter || s.reason_code === filter);

  $("shelf").replaceChildren(...(S.silent.length ? [
    el("div", { class: "shelf-head" },
      el("h2", {}, `알림에서 제외한 공고 ${S.silent.length}건`),
      reasons.length > 1 && el("div", { class: "chips" }, chip(null, "전체"), reasons.map(([k, n]) => chip(k, `${WHY[k] || "기타"} ${n}`)))),
    el("div", { class: "shelf" }, rows.map((s) =>
      el("button", { type: "button", class: fresh.has(s.opp_id) ? "dim on" : "dim", onclick: () => silentDetail(s) },
        el("b", {}, plainTitle(s.title)), el("span", {}, why(s))))),
  ] : []));
}

// --- Agent 칸 (화면 이름: Glimy 활동 기록) ----------------------------------------------
// Deep Agents 가 들어올 자리. 지금은 장부에 남은 판단과 사용자의 행동을 시간 순으로 보여 준다.

/** Agent 가 남긴 판단 하나를 한 줄로. */
function did(f) {
  if (f.code === "SILENT") return f.alert === "no_longer_available" ? "이제 지원할 수 없어요" : WHY[f.reason_code] || "알릴 필요가 없음";
  if (f.code === "FAILED") return "근거를 확인하지 못했어요";
  if (f.alert === "changed") return `${Object.keys(f.changes).filter((k) => MOVED[k]).map((k) => MOVED[k]).join(", ")} 바뀌어서 다시 알려 드려요`;
  if (f.code === "HOLD") return "지원 자격을 확인해야 해요";
  return f.alert === "confirmed" ? "지원 자격이 확인됐어요" : "지원할 수 있어요";
}

/** 프로필을 바꾸면 여러 공고를 한꺼번에 다시 본다. 한 줄로 묶는다. */
function grouped(feed) {
  const out = [];
  for (const f of feed) {
    const last = out.at(-1);
    if (f.trigger === "user_action" && f.reason_code === "excluded_by_user") continue; // 바로 위에 '제외함'이 있다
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

function entry(f) {
  const when = el("time", {}, `${day(f.at)} ${f.at.slice(11, 16)}`);
  const name = button(plainTitle(f.title), () => openNotice(f), "name");
  if (f.kind === "action") return el("li", { class: "mine" }, el("p", {}, ACTION[f.code] || f.code), name);
  if (f.kind === "reminder") return el("li", {}, when, name, el("p", {}, `마감이 ${day(f.code)}이에요`));
  if (f.kind === "recheck") {
    const moved = f.all.filter((x) => x.before !== x.code).length;
    return el("li", {}, when, el("p", {}, `프로필이 바뀌어서 공고 ${f.all.length}건을 다시 봤어요. ${moved ? `${moved}건의 판단이 달라졌어요.` : "달라진 판단은 없어요."}`));
  }
  const from = f.trigger === "organizer_reply" ? "주최 측 회신" : f.source === "수신함" ? "붙여 넣은 글" : f.source;
  return el("li", { class: f.code === "SILENT" && !f.alert ? "quiet" : "" }, el("span", { class: "from" }, when, from), name, el("p", { class: "did" }, tag(f.code), did(f)));
}

function renderAgent() {
  const feed = $("feed");
  feed.replaceChildren(...(S.feed.length ? grouped(S.feed).map(entry) : [el("li", { class: "quiet" }, el("p", {}, "공고가 오면 어떻게 처리했는지 여기에 적어 둘게요."))]));
  const waiting = S.cards.filter((c) => c.decision === "HOLD" && c.draft?.status === "pending");
  $("asks").replaceChildren(...(waiting.length ? [
    el("p", {}, "주최 측에 지원 자격을 물어볼까요?"),
    el("ul", {}, waiting.map((c) => el("li", {}, el("b", {}, plainTitle(c.title)), button("메일 보기", () => mail(c), "solid")))),
  ] : []));
  feed.scrollTop = feed.scrollHeight;
}

function renderBar() {
  const r = S.replay;
  const step = () => act({ action: "step" }, ({ judged }) =>
    !judged.length ? "마감이 가까운 공고를 확인했어요." : judged.length > 1 ? `공고 ${judged.length}건을 다시 판단했어요.` : outcome(judged[0]));
  const all = () => act({ action: "play" }, ({ judged }) => `소식 ${judged.length}건을 확인했어요.`);
  const reset = () => act({ action: "reset" }, "벽을 비웠어요. 공고를 하나씩 받아 보세요.");
  const status = r.can_step ? `준비한 소식 ${r.total}건 중 ${r.done}건을 받았어요.`
    : r.waiting_reply ? "문의 메일을 보내면 주최 측 회신이 도착해요." : "준비한 소식을 모두 받았어요.";
  const limited = S.limit?.reached ? ` 오늘 모델 요청 한도(${S.limit.limit}회)를 다 써서 지금은 AI 대신 임시 키워드 규칙으로 판단해요.` : "";
  // 시연 예제와 실제 공고를 바꿔 본다. 실제 공고는 아직 임시 키워드 규칙이 판단하므로 바꿀 때 알려 준다
  const other = Object.keys(S.datasets).find((k) => k !== S.dataset);
  const name = (k) => S.datasets[k];
  const swap = () => act({ action: "dataset", dataset: other }, `${name(other)}로 바꿨어요.${
    other === "field" && S.judge === "stub" ? STUB_NOTE : ""}`);

  $("bar").replaceChildren(
    el("div", { class: "clock" }, el("span", {}, "시연 시계"), el("b", {}, `${day(S.clock)}(${weekday(S.clock)}) ${S.clock.slice(11, 16)}`)),
    // 바꾸기 버튼은 안내 문장 끝에 둔다. 휴대폰에서 위 줄의 시계와 버튼이 좁아지지 않게
    el("p", {}, el("b", {}, name(S.dataset)), ` · ${status}${limited} `, other && button(`${name(other)}로 보기`, swap)),
    el("div", { class: "row" },
      r.done > 0 && button("처음부터 다시 보기", reset),
      r.can_step && !r.only_replies && button("모두 받기", all),
      r.can_step && button(r.only_replies ? "주최 측 회신 받기" : "다음 공고 받기", step, "solid")));
}

function render() {
  renderSummary();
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
    if (t.kind === "action") return ACTION[t.code] || t.code;
    if (t.kind === "repost") return `${t.text}에서 같은 공고가 다시 와서 알리지 않았어요`;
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
  const repeated = silent && ["duplicate", "stale_repost"].includes(silent.reason_code);
  const marked = !repeated && c.original.some((s) => s.used);
  const replies = silent ? [] : c.evidence.filter((x) => x.source_type !== "notice" && x.quote);
  const facts = [
    ["주최", c.host],
    ["마감", c.deadline ? `${day(c.deadline)}(${weekday(c.deadline)}), ${left(c)}` : "공고에서 찾지 못함"],
    ["활동", c.activity_period && period(c.activity_period)],
    ["장소", c.location],
    ["받은 곳", [...new Set(c.sources)].join(", ")],
  ].filter(([, v]) => v);
  const hint = repeated ? `${silent.source}에 올라온 글과 같은 활동이라 다시 알리지 않았어요.`
    : marked ? "형광펜을 친 문장을 보고 판단했어요."
    : "원문의 특정 문장이 아니라 내 프로필 설정에 따라 판단했어요.";
  const { main, rest } = silent ? {} : actions(c, true);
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
      silent ? [] : changed(c).map((t) => el("p", {}, t)),
      el("dl", {}, facts.map(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      el("div", { class: "row" },
        silent?.can_restore && button("제외 취소하고 다시 판단", restore, "solid"),
        main && control(main, "solid")),
      rest && el("div", { class: "row more" }, rest.map((x) => control(x, "plain")))),
    el("div", { class: "paper" },
      !silent && c.checklist.length > 0 && block("준비 목록", el("ul", { class: "todo" }, c.checklist.map((i) =>
        el("li", {}, el("b", {}, readable(i.label)), el("span", {}, i.quote))))),
      replies.length > 0 && block(SOURCE[replies[0].source_type], replies.map((x) => el("p", { class: "original" }, el("mark", {}, x.quote)))),
      block(c.version > 1 ? "정정된 공고 원문" : "공고 원문",
        el("p", { class: "hint" }, hint),
        el("p", { class: "original" }, c.original.map((s) => (marked && s.used ? el("mark", {}, s.text) : s.text)))),
      block("내 학적", el("p", {}, me(S.profile))),
      historyOf(c)));
  d.classList.add(kind(silent ? "SILENT" : c.decision));
  d.style.setProperty("--font", `"${p.font}"`);
}

async function silentDetail(s) {
  try {
    detail(await request(`/api/notice/${encodeURIComponent(s.opp_id)}`), s);
  } catch {
    say("공고를 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요.", true);
  }
}

/** 신청 페이지 주소가 없는 공고의 신청 안내. 시연 예제는 지어낸 공고라 신청 페이지가 없다고 밝히고 실제 공고로 이끈다.
 *  붙여 넣은 글과 PDF 는 원문에서 신청 방법이 적힌 줄을 모아 보여 준다. */
function applyGuide(c) {
  const from = { 수신함: "붙여 넣은 공고라", "PDF 파일": "PDF로 올린 공고라" }[c.source];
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
    el("p", {}, c.days_left !== null && c.days_left < 0 ? `마감일이 지난 공고예요. ${lead}` : lead),
    how.length > 0 && list("원문에 적힌 신청 방법", how.map((l) => el("li", {}, l))),
    todo.length > 0 && list("준비 목록", todo.map((i) => el("li", {}, el("b", {}, readable(i.label)), el("span", {}, i.quote)))),
    el("div", { class: "row" },
      real && button(`${S.datasets[real]}로 보기`, swap, "solid"),
      button(demo ? "공고로 돌아가기" : "원문 보기", back, real ? "plain" : "solid")));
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
    field("mail-subject", "제목", subject),
    field("mail-body", "내용", body),
    el("div", { class: "row" },
      button("발송 승인", approveMail(c, () => ({ subject: subject.value, body: body.value })), "solid"),
      button("보내지 않기", rejectMail(c))));
}

$("composer").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("paste").value.trim();
  if (!S || !text) return;
  // 대화창처럼 보여 질문을 적을 수 있다. 아직 답할 수 없으므로 공고로 처리하지 않고 알려 준다
  if (text.length < 60 && !text.includes("\n")) return say("아직 질문에는 답하지 못해요. 공고 글을 통째로 붙여 넣어 주세요.", true);
  const title = text.split("\n", 1)[0].trim().slice(0, 200);
  if (await act({ action: "inbox", title, text }, ({ judged }) => outcome(judged.at(-1)))) $("paste").value = "";
};

const MAX_PDF = 10 * 1024 * 1024;

/** PDF 공고 한 건을 올린다. 서버가 글을 꺼내 붙여 넣은 공고와 똑같이 판단한다. */
function sendPdf(file) {
  if (!S || !file) return;
  if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") return say("PDF 파일만 올릴 수 있어요.", true);
  if (file.size > MAX_PDF) return say("PDF는 10MB까지 올릴 수 있어요.", true);
  act(file, ({ judged }) => outcome(judged.at(-1)), "/api/pdf");
}

$("open-pdf").onclick = () => $("pdf").click();
$("pdf").onchange = () => { sendPdf($("pdf").files[0]); $("pdf").value = ""; };
for (const name of ["dragenter", "dragover"]) {
  $("composer").addEventListener(name, (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    $("composer").classList.add("drop");
  });
}
$("composer").addEventListener("dragleave", (e) => !$("composer").contains(e.relatedTarget) && $("composer").classList.remove("drop"));
$("composer").addEventListener("drop", (e) => {
  if (!e.dataTransfer?.files.length) return;
  e.preventDefault();
  $("composer").classList.remove("drop");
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

function profile() {
  const p = S.profile;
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
        regions: checked("regions"),
        blocked_types: checked("blocked"),
        unavailable_periods: ranges.map(([start, end]) => ({ start, end })),
      },
    });
    if (!out) return;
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
    el("fieldset", {}, el("legend", {}, "갈 수 있는 지역 (고르지 않으면 제한 없음)"), picks("regions", REGIONS, p.regions)),
    el("fieldset", {}, el("legend", {}, "추천을 끈 유형"), picks("blocked", CATEGORIES, p.blocked_types)),
    el("fieldset", {}, el("legend", {}, "참여할 수 없는 기간"), periods, button("기간 추가", () => addPeriod())),
    el("div", { class: "row" }, el("button", { type: "submit", class: "solid" }, "저장하고 추천 업데이트"))));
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

// --- 휴대폰 아래 탭 -----------------------------------------------------------------
// 640px 이하에서만 보인다(style.css). 앞의 셋은 그 칸으로 옮겨 가고, 지금 보고 있는 칸의 탭을 표시한다.

function tabs() {
  const nav = $("tabs");
  const links = [...nav.querySelectorAll("a[data-tab]")];
  const mark = (key) => links.forEach((a) => (a.dataset.tab === key ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")));
  const motion = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
  const go = {
    wall: () => scrollTo({ top: 0, behavior: motion() }),
    shelf: () => $("shelf").scrollIntoView({ block: "start", behavior: motion() }),
    agent: () => $("agent").scrollIntoView({ block: "start", behavior: motion() }),
  };

  // 화면 위에서 15% 되는 곳의 가는 띠에 걸린 칸이 지금 보는 칸이다. 맨 아래까지 내리면 마지막 칸인 활동 기록을 표시한다
  const zones = [[document.querySelector(".top"), "wall"], [$("wall"), "wall"], [$("closed"), "wall"], [$("shelf"), "shelf"], [$("agent"), "agent"]];
  const seen = new Set();
  let end = false;
  let pinned = null; // 탭을 눌러 옮겨 가는 동안은 누른 탭을 그대로 둔다. 손가락이나 휠로 직접 움직이면 풀린다
  const update = () => {
    const key = pinned || (end && scrollY > 0 ? "agent" : zones.findLast(([z]) => seen.has(z))?.[1]);
    if (key) mark(key);
  };
  const band = new IntersectionObserver((list) => {
    for (const e of list) e.isIntersecting ? seen.add(e.target) : seen.delete(e.target);
    update();
  }, { rootMargin: "-15% 0px -84% 0px" });
  zones.forEach(([z]) => band.observe(z));

  // 아래 막대 두 개(시연 조작과 탭)의 높이. 안내를 그 위에 띄우고, 맨 아래까지 내렸는지 볼 때 쓴다
  let bottom = null;
  const dock = new ResizeObserver(() => {
    const h = $("bar").offsetHeight + nav.offsetHeight;
    document.documentElement.style.setProperty("--dock", `${h}px`);
    bottom?.disconnect();
    bottom = new IntersectionObserver(([e]) => { end = e.isIntersecting; update(); }, { rootMargin: `0px 0px ${8 - h}px 0px`, threshold: 1 });
    bottom.observe($("composer"));
  });
  dock.observe($("bar"));
  dock.observe(nav);

  for (const a of links) {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      pinned = a.dataset.tab;
      update();
      go[pinned]();
    });
  }
  for (const type of ["touchmove", "wheel", "keydown"]) addEventListener(type, () => { if (pinned) { pinned = null; update(); } }, { passive: true });
  nav.querySelector("[data-tab=profile]").onclick = () => $("open-profile").click();
  addEventListener("touchstart", () => {}, { passive: true }); // 아이폰 사파리는 이것이 있어야 :active 모습을 보여 준다
}
tabs();

// --- 부르는 이름: 로그인이 없는 동안의 임시 방법 ----------------------------------------
// 이름은 서버 장부(meta)에 두지만 Render 무료 서버는 잠들거나 다시 올릴 때 장부를 지운다. 그래서 브라우저에도 적어 두고,
// 장부에 저장한 이름이 없으면(nickname_saved) 화면을 열 때 한 번 되살려 보낸다. 계정이 생기면 계정의 닉네임으로 바꾸고 지운다.

const NICK_KEY = "glimy.nickname";
const NICK_MAX = 20; // web.py 의 NICKNAME_MAX, clean_nickname 과 같은 기준
const NICK_BAD = /[\u0000-\u001f\u007f-\u009f\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]/;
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
  () => { $("summary").replaceChildren(el("h1", {}, "안녕하세요! ", spark()), el("p", { class: "count-line" }, "공고를 불러오지 못했어요. 새로 고침해 주세요.")); },
);
