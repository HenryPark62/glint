"""GLINT 화면. 실행: streamlit run app.py"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

import pandas as pd
import streamlit as st

import ui
from glint.judge import load_judge
from glint.ledger import Ledger
from glint.pipeline import Pipeline
from glint.replay import DEFAULT_DB, SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer
from glint.schema import NoticePayload, Period, Profile

DB = os.environ.get("GLINT_DB", str(DEFAULT_DB))
EVENTS = os.environ.get("GLINT_EVENTS", str(SAMPLE_EVENTS))
PROFILE = os.environ.get("GLINT_PROFILE", str(SAMPLE_PROFILE))
CSS = Path(__file__).parent / "static" / "glint.css"

CATEGORIES = ["해커톤", "창업", "공모전", "서포터즈", "봉사", "인턴", "교육"]
REGIONS = [
    "서울", "경기", "인천", "강원", "대전", "세종", "충북", "충남", "광주",
    "전북", "전남", "대구", "경북", "부산", "울산", "경남", "제주", "온라인",
]  # fmt: skip
EVENT = {
    "new_notice": "공고 도착",
    "repost": "공고 도착",
    "correction": "공고 도착",
    "organizer_reply": "주최 측 회신 도착(시뮬레이션)",
    "profile_change": "프로필을 바꿨습니다",
    "deadline_tick": "마감이 가까운 공고를 확인했습니다",
}

st.set_page_config(page_title="GLINT", page_icon="✦", layout="wide")


@st.cache_resource
def judge():
    return load_judge()


def act(fn: Callable[[Pipeline], object], done: Optional[str] = None) -> None:
    """장부를 바꾸는 행동을 실행하고 화면을 새로 그린다."""
    st.session_state.pop("moved", None)
    with Ledger(DB) as db:
        try:
            with st.spinner("확인하고 있습니다"):
                result = fn(Pipeline(db, judge()))
            st.session_state.flash = ("ok", done or str(result))
        except ValueError as e:
            st.session_state.flash = ("error", str(e))
    st.rerun()


def outcome(db: Ledger, event_id: str, type_: str) -> str:
    """이벤트 하나의 처리 결과를 사용자 문장으로."""
    j = db.one("SELECT * FROM judgments WHERE event_id=? ORDER BY judgment_id DESC LIMIT 1", event_id)
    if j is None or type_ in ("profile_change", "deadline_tick"):
        return EVENT.get(type_, type_)
    why = f" ({ui.REASON[j['reason_code']]})" if j["reason_code"] in ui.REASON else ""
    return f"{EVENT[type_]}: {db.notice(j['opp_id']).title} → {ui.DECISION[j['decision'] or 'FAILED']}{why}"


# --- 대화 상자 ------------------------------------------------------------------


@st.dialog("공고 자세히 보기", width="medium")
def detail_dialog(opp_id: str) -> None:
    with Ledger(DB) as db:
        n, j = db.notice(opp_id), db.current_judgment(opp_id)
        spans = db.spans("notice", opp_id, n.version)
        history = db.timeline(opp_id)
        failed = db.all(
            "SELECT n, errors FROM attempts WHERE opp_id=? AND event_id=? AND ok=0 ORDER BY n", opp_id, j["event_id"]
        )
    st.html(
        f'<div class="g-head">{ui.chip(j["decision"])}</div><h2 class="g-title">{ui.e(n.title)}</h2>'
        f'<p class="g-reason">{ui.e(ui.korean_dates(j["reason"]))}</p>'
        + ui.proof([x for x in j["evidence"] if x["source_type"] != "notice"])
    )
    if items := j["next_action"].get("checklist"):
        st.html(ui.checklist(items))
    used = {x["span_id"] for x in j["evidence"] if x["source_type"] == "notice" and x["version"] == n.version}
    st.html(ui.original(n, spans, used))
    st.html(ui.timeline(history))
    if failed:
        with st.expander("근거를 확인하지 못한 이유"):
            for a in failed:
                st.text(f"{a['n']}번째 시도: {'; '.join(a['errors'])}")


@st.dialog("문의 메일 초안", width="medium")
def draft_dialog(draft_id: int) -> None:
    with Ledger(DB) as db:
        d = db.one("SELECT * FROM drafts WHERE draft_id=?", draft_id)
    st.html(ui.note("보내기 전에 고칠 수 있습니다. 이 버전에서는 발송과 회신을 시뮬레이션하며 실제 메일은 나가지 않습니다."))
    subject = st.text_input("제목", d["subject"])
    body = st.text_area("내용", d["body"], height=260)
    row = st.container(horizontal=True)
    if row.button("발송 승인", type="primary", key="dlg-yes"):
        act(lambda p: p.approve_draft(draft_id, subject, body), "문의를 보냈습니다 (시뮬레이션)")
    if row.button("보내지 않기", key="dlg-no"):
        act(lambda p: p.reject_draft(draft_id), "문의를 보내지 않았습니다. 자격은 미확정으로 남겨 둡니다")


@st.dialog("수신함에 추가", width="medium")
def inbox_dialog() -> None:
    st.html(ui.note("단톡방 글이나 메일 본문을 그대로 붙여 넣으세요. 다른 공고와 똑같이 확인해서, 맞지 않으면 침묵 기록에만 남깁니다."))
    with st.form("inbox", border=False):
        title = st.text_input("공고 제목")
        text = st.text_area("공고 원문", height=200)
        a, b = st.columns(2)
        host = a.text_input("주최 (선택)")
        category = b.selectbox("유형 (선택)", CATEGORIES, index=None, placeholder="선택")
        url = st.text_input("링크 (선택)")
        if not st.form_submit_button("추가", type="primary"):
            return
    if not (title.strip() and text.strip()):
        st.error("제목과 원문을 모두 입력해 주세요.")
        return
    payload = NoticePayload(
        title=title, host=host or None, category=category, url=url or None, source="수신함", raw_text=text
    )

    def add(p: Pipeline) -> str:
        p.add_to_inbox(payload)
        last = p.db.one("SELECT event_id FROM arrivals ORDER BY rowid DESC LIMIT 1")
        return outcome(p.db, last["event_id"], "new_notice")

    act(add)


# --- 확인할 공고 ------------------------------------------------------------------


def card(db: Ledger, j: dict, today: date) -> None:
    opp_id, decision = j["opp_id"], j["decision"]
    n = db.notice(opp_id)
    _, profile = db.profile(j["profile_version"])
    draft = db.latest_draft(opp_id)
    pending = decision == "HOLD" and draft is not None and draft["status"] == "pending"
    confirmed = decision == "NOTIFY" and any(x["source_type"] != "notice" for x in j["evidence"])
    reminded = db.one("SELECT 1 AS x FROM reminders WHERE opp_id=? AND deadline=?", opp_id, str(n.deadline)) is not None
    key = f"{opp_id}-{j['judgment_id']}"

    with st.container(key=f"card-{opp_id}"):
        st.html(
            ui.card_head(n, j, db.version_changes(opp_id), today, db.sources(opp_id), reminded)
            + ui.proof(j["evidence"], ui.describe(profile) if decision else None)
        )
        similar = db.one("SELECT candidates FROM arrivals WHERE opp_id=? AND match='new'", opp_id)["candidates"]
        if similar:
            names = ", ".join(db.notice(c).title for c in similar)
            st.html(ui.note(f"비슷한 공고({names})가 있지만 같은 활동인지 확실하지 않아 따로 보여 드립니다."))
        if decision == "HOLD" and not pending:
            if j["next_action"].get("type") == "ask_user":
                st.html(ui.note(j["next_action"]["question"]))
            elif draft and draft["status"] == "sent_simulated":
                st.html(ui.note("문의를 보냈습니다(시뮬레이션). 회신이 오면 다시 판단합니다."))
            else:
                st.html(ui.note("문의하지 않기로 했습니다. 자격은 미확정으로 두고 다시 묻지 않습니다."))

        row = st.container(horizontal=True, vertical_alignment="center")
        if pending:
            if row.button("메일 초안 보기", key=f"draft-{key}", type="primary"):
                draft_dialog(draft["draft_id"])
            if row.button("발송 승인", key=f"yes-{key}"):
                act(lambda p: p.approve_draft(draft["draft_id"]), "문의를 보냈습니다 (시뮬레이션)")
            if row.button("보내지 않기", key=f"no-{key}"):
                act(lambda p: p.reject_draft(draft["draft_id"]), "문의를 보내지 않았습니다. 자격은 미확정으로 남겨 둡니다")
        if decision is None and row.button("다시 판정", key=f"retry-{key}", type="primary"):
            act(lambda p: p.rejudge(opp_id), "다시 판정했습니다")

        label = "준비 목록 보기" if decision == "NOTIFY" else "원문 보기"
        if row.button(label, key=f"detail-{key}", type="primary" if decision == "NOTIFY" else "tertiary"):
            detail_dialog(opp_id)
        if confirmed and n.url and n.url.startswith(("https://", "http://")):
            row.link_button("신청 페이지 열기", n.url)
        if decision == "SILENT":
            if row.button("목록에서 지우기", key=f"ex-{key}"):
                act(lambda p: p.exclude_once(opp_id), "목록에서 지웠습니다. 침묵 기록에서 다시 볼 수 있습니다")
        elif decision != "HOLD" and row.button("이번 활동 제외", key=f"ex-{key}", type="tertiary"):
            act(lambda p: p.exclude_once(opp_id), "이번 활동만 제외했습니다. 같은 유형의 다른 공고는 계속 알려 드립니다")
        if decision == "NOTIFY" and not confirmed and n.category:
            if row.button("이 유형 추천 끄기", key=f"block-{key}", type="tertiary"):
                done = f"'{n.category}' 유형 추천을 껐습니다. 프로필에서 다시 켤 수 있습니다"
                act(lambda p: p.block_type(n.category, opp_id), done)


def cards_tab(db: Ledger, today: date) -> None:
    open_, closed = [], []
    for j in db.current_judgments():
        if j["decision"] == "SILENT" and j["alert"] != "no_longer_available":
            continue
        deadline = db.notice(j["opp_id"]).deadline
        (closed if deadline and deadline < today else open_).append(j)
    if not open_:
        st.html(ui.note("지금 확인할 공고가 없습니다. 맞는 공고가 도착하면 여기에 보여 드립니다."))
    for j in open_:
        card(db, j, today)
    if closed:
        with st.expander(f"마감된 공고 {len(closed)}건"):
            for j in closed:
                st.text(db.notice(j["opp_id"]).title)


# --- 침묵 기록 --------------------------------------------------------------------


def silent_tab(db: Ledger) -> None:
    rows = db.silent_log()
    if not rows:
        st.html(ui.note("아직 조용히 넘긴 공고가 없습니다. 알리지 않은 공고는 이유와 함께 여기에 남깁니다."))
        return
    counts: dict[str, int] = {}
    for r in rows:
        label = ui.REASON.get(r["reason_code"], "기타")
        counts[label] = counts.get(label, 0) + 1
    picked = st.pills(
        "알리지 않은 이유", sorted(counts, key=counts.get, reverse=True),
        format_func=lambda k: f"{k} {counts.get(k, 0)}", key="why",
    )  # fmt: skip
    for r in rows:
        if picked and ui.REASON.get(r["reason_code"], "기타") != picked:
            continue
        with st.container(key=f"silent-{r['judgment_id']}"):
            why, what, do = st.columns([1.5, 5, 1.2], vertical_alignment="top")
            why.html(ui.silent_why(r))
            what.html(ui.silent_row(r))
            if r["reason_code"] == "excluded_by_user":
                if do.button("제외 취소", key=f"restore-{r['judgment_id']}", type="tertiary"):
                    act(lambda p, o=r["opp_id"]: p.restore(o), "제외를 취소하고 다시 판단했습니다")
            elif do.button("공고 보기", key=f"sd-{r['judgment_id']}", type="tertiary"):
                detail_dialog(r["opp_id"])


# --- 프로필 ----------------------------------------------------------------------


def _graduation_options(current: Optional[str], today: date) -> list[str]:
    months = [f"{today.year + (today.month - 1 + i) // 12}-{(today.month - 1 + i) % 12 + 1:02d}" for i in range(84)]
    return ["미정", *sorted({*months, *([current] if current else [])})]


def profile_tab(db: Ledger, today: date) -> None:
    if "moved" in st.session_state:
        st.html(ui.profile_diff(st.session_state.moved))
    version, p = db.profile()
    degrees, statuses = ["학부", "석사", "박사", "석박통합"], ["재학", "휴학", "졸업", "수료"]
    grads = _graduation_options(p.expected_graduation, today)
    with st.form(f"profile-{version}"):
        st.html(ui.note("한 번만 설정하면 됩니다. 바꾸면 마감 전 공고를 새 조건으로 다시 판단합니다."))
        a, b, c = st.columns(3)
        degree = a.selectbox("학위 과정", degrees, degrees.index(p.degree))
        status = b.selectbox("학적 상태", statuses, statuses.index(p.status))
        grad = c.selectbox(
            "졸업 예정 시기", grads, grads.index(p.expected_graduation or "미정"),
            format_func=lambda v: v if v == "미정" else f"{v[:4]}년 {int(v[5:])}월",
        )  # fmt: skip
        major = st.text_input("전공", p.major)
        interests = st.multiselect("관심 활동 유형", list(dict.fromkeys([*CATEGORIES, *p.interests])), p.interests)
        regions = st.multiselect(
            "가능 지역", list(dict.fromkeys([*REGIONS, *p.regions])), p.regions, placeholder="비워 두면 제한 없음"
        )
        blocked = st.multiselect(
            "추천을 끈 유형", list(dict.fromkeys([*CATEGORIES, *p.blocked_types])), p.blocked_types, placeholder="없음"
        )
        st.markdown("참여할 수 없는 기간")
        table = pd.DataFrame(
            [{"시작": x.start, "끝": x.end} for x in p.unavailable_periods], columns=["시작", "끝"]
        ).astype("datetime64[ns]")
        edited = st.data_editor(
            table, num_rows="dynamic", hide_index=True, width="stretch",
            column_config={k: st.column_config.DateColumn(k, format="YYYY-MM-DD") for k in ("시작", "끝")},
        )  # fmt: skip
        if not st.form_submit_button("저장하고 다시 판단", type="primary"):
            return
    periods = [Period(start=r["시작"].date(), end=r["끝"].date()) for _, r in edited.dropna().iterrows()]
    if any(x.end < x.start for x in periods):
        st.error("참여할 수 없는 기간의 끝 날짜가 시작 날짜보다 빠릅니다.")
        return
    new = Profile(
        degree=degree, status=status, expected_graduation=grad, major=major, interests=interests,
        regions=regions, unavailable_periods=periods, blocked_types=blocked,
    )  # fmt: skip
    before = {j["opp_id"]: j["decision"] for j in db.current_judgments()}

    def save(pipe: Pipeline) -> str:
        pipe.update_profile(new)
        st.session_state.moved = [
            (pipe.db.notice(j["opp_id"]).title, before[j["opp_id"]], j["decision"])
            for j in pipe.db.current_judgments()
            if j["decision"] != before[j["opp_id"]]
        ]
        return f"프로필을 저장했습니다. 판단이 바뀐 공고 {len(st.session_state.moved)}건"

    act(save)


# --- 시연 도구 --------------------------------------------------------------------


def sidebar(db: Ledger) -> None:
    sb = st.sidebar
    r = Replayer(db, judge())
    now = datetime.fromisoformat(db.clock)
    sb.html(f'<p class="g-clock"><small>시연 시계</small>{ui.korean_date(now.date())} {now:%H:%M}</p>')

    total = db.one("SELECT COUNT(*) AS n FROM events WHERE origin='replay'")["n"]
    left, waiting = len(r.pending()), len(r.waiting_replies())
    sent = db.one("SELECT 1 AS x FROM drafts WHERE status='sent_simulated'") is not None
    can_step = left > waiting or (waiting > 0 and sent)
    sb.progress((total - left) / total if total else 1.0, f"이벤트 {total - left} / {total}")

    def finish(kind: str, text: str) -> None:
        st.session_state.pop("moved", None)
        st.session_state.flash = (kind, text)
        st.rerun()

    if sb.button("다음 이벤트", type="primary", width="stretch", disabled=not can_step):
        with st.spinner("공고를 확인하고 있습니다"):
            s = r.step()
        if s is None:
            finish("ok", "도착할 이벤트가 없습니다")
        elif s.ok:
            finish("ok", outcome(db, s.event_id, s.type))
        else:
            finish("error", f"{s.event_id} {s.note}")
    if sb.button("끝까지 재생", width="stretch", disabled=not can_step):
        with st.spinner("남은 이벤트를 처리하고 있습니다"):
            steps = list(r.play())
        finish("ok", f"이벤트 {len(steps)}건을 처리했습니다")
    if sb.button("처음 상태로", width="stretch", type="tertiary"):
        r.reset(EVENTS, PROFILE)
        finish("ok", "처음 상태로 되돌렸습니다")
    if waiting and left == waiting and not sent:
        sb.caption("주최 측 회신은 문의를 승인하면 도착합니다.")
    if judge().name == "stub":
        sb.caption("지금은 임시 규칙으로 판단합니다. Deep Agents 연결 전 확인용입니다.")
    else:
        sb.caption(f"판정기: {judge().name}")


def main() -> None:
    st.html(CSS)
    with Ledger(DB) as db:
        if not db.clock:
            Replayer(db, judge()).reset(EVENTS, PROFILE)
        sidebar(db)
        today = datetime.fromisoformat(db.clock).date()

        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.html('<div class="g-brand">GLINT ✦<span>넘치는 공고 속, 내 기회만 반짝.</span></div>')
            if st.button("수신함에 추가", icon=":material/add:"):
                inbox_dialog()
        if flash := st.session_state.pop("flash", None):
            if flash[0] == "ok":
                st.toast(flash[1], duration=6)
            else:
                st.error(flash[1])
        st.html(ui.week(db.week_arrivals()))

        cards, silent, prof = st.tabs(["확인할 공고", "침묵 기록", "프로필"])
        with cards:
            cards_tab(db, today)
        with silent:
            silent_tab(db)
        with prof:
            profile_tab(db, today)


main()
