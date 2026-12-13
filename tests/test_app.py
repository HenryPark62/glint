"""화면을 실제로 눌러 보는 테스트. 시연 순서대로 움직이고 모든 화면이 오류 없이 그려지는지 본다."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import ui

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("GLINT_DB", str(tmp_path / "ui.db"))
    monkeypatch.delenv("GLINT_JUDGE", raising=False)
    return AppTest.from_file(APP, default_timeout=60).run()


def click(app, label, nth=0):
    [b for b in app.button if b.label == label][nth].click().run()
    assert not app.exception, app.exception
    return [t.value for t in app.toast]


def page(app):
    return " ".join(h.proto.body for h in app.get("html"))


def graduation(app, value):
    next(s for s in app.selectbox if s.label == "졸업 예정 시기").set_value(value)
    return click(app, "저장하고 다시 판단")


def test_demo_story(app):
    assert "2027 캠퍼스 AI 해커톤 → 알림" in click(app, "다음 이벤트")[0]
    assert "침묵 (중복 공고)" in click(app, "다음 이벤트")[0]
    assert "예비 창업가 실전 프로그램 3기 → 보류" in click(app, "다음 이벤트")[0]
    assert "이번 주 공고 3건 중 <b>2건</b>만" in page(app)

    click(app, "메일 초안 보기")
    assert any("예비 창업가" in t.value for t in app.text_input if t.label == "제목")
    app.run()
    click(app, "발송 승인")
    assert "회신이 오면 다시 판단합니다" in page(app)
    click(app, "끝까지 재생")
    assert "지원 자격 확인됨" in page(app) and "마감일 변경" in page(app)

    click(app, "준비 목록 보기")
    assert "준비 목록" in page(app)
    app.run()
    click(app, "보내지 않기")
    assert "다시 묻지 않습니다" in page(app)


def test_profile_change_shows_what_moved_and_keeps_the_deadline_notice(app):
    click(app, "끝까지 재생")
    graduation(app, "2027-08")
    assert "공고 2건의 판단이 바뀌었습니다" in page(app)
    assert "마감일 변경" in page(app)
    graduation(app, "미정")
    assert "졸업 예정 시기가 언제인가요" in page(app)


def test_exclude_restore_block_and_reset(app):
    click(app, "다음 이벤트")
    click(app, "이번 활동 제외")
    assert "지금 확인할 공고가 없습니다" in page(app)
    click(app, "제외 취소")
    assert "추천" in page(app)
    click(app, "이 유형 추천 끄기")
    assert "추천 끈 유형" in page(app)
    click(app, "공고 보기")
    click(app, "처음 상태로")
    assert "아직 없습니다" in page(app)


def test_inbox(app):
    click(app, "수신함에 추가")
    click(app, "추가")
    assert app.error
    next(t for t in app.text_input if t.label == "공고 제목").set_value("가상 <b>해커톤</b>")
    next(t for t in app.text_area if t.label == "공고 원문").set_value("<script>x</script> 대학생 누구나 지원 가능, 12월 30일까지")
    click(app, "추가")
    body = page(app)
    assert "가상 &lt;b&gt;해커톤" in body and "<script>" not in body


def test_every_ledger_reason_and_action_has_a_label():
    from typing import get_args

    from glint.schema import ReasonCode

    shown_elsewhere = {"all_match", "eligibility_unclear", "eligibility_not_stated", "profile_incomplete", "other"}
    assert set(get_args(ReasonCode)) - shown_elsewhere <= set(ui.REASON)
