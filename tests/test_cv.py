"""CV 읽기(glint/cv.py). 모델을 부르지 않는 규칙이므로 결과를 그대로 비교한다."""

import json
from datetime import date
from pathlib import Path

from glint import cv

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "web" / "cv-sample.txt").read_text(encoding="utf-8")
TODAY = date(2026, 12, 19)


def values(found):
    return {k: v["value"] if isinstance(v, dict) else [x["value"] for x in v] for k, v in found["suggest"].items()}


def test_personal_lines_are_removed_before_keeping():
    found = cv.read(SAMPLE, TODAY)
    kept = cv.keep(found, "2026-12-19T09:00")
    for secret in ("김글리", "Kim Glimy", "2002", "010-0000-0000", "glimy.sample@example.com", "가상로", "가상구"):
        assert secret not in kept, secret
    assert found["hidden"] == 5
    # 만 나이와 시·도만 읽고, 그것도 장부에는 남기지 않는다
    assert values(found)["age"] == 24 and values(found)["residence"] == "서울"
    assert '"age"' not in kept and "서울" not in kept


def test_sample_cv_fills_the_profile():
    v = values(cv.read(SAMPLE, TODAY))
    assert {k: v[k] for k in ("school", "degree", "status", "expected_graduation", "major")} == {
        "school": "가상대학교", "degree": "학부", "status": "재학", "expected_graduation": "2027-02", "major": "산업공학",
    }
    assert v["interests"] == ["해커톤", "창업", "공모전", "인턴"]
    assert {"AI", "데이터"} <= set(v["topics"])


def test_other_cv_shapes():
    grad = values(cv.read("홍길동\nhong@example.com, 010 1234 5678\n학력\n가상대학교 대학원 컴퓨터공학과 석사과정 재학 (2025.03 ~ 2027.02 졸업예정)\n"
                          "가상대학교 소프트웨어학부 졸업 (2025.02)\n경력\n- 자연어 처리 연구실 연구원, LLM 평가 연구\n- 2024 전국 AI 경진대회 최우수상", TODAY))
    assert (grad["degree"], grad["status"], grad["major"], grad["expected_graduation"]) == ("석사", "재학", "컴퓨터공학", "2027-02")
    leave = values(cv.read("이름: 박가상\n주소: 경기도 수원시\n나이: 만 22세\n경영학부 3학년 휴학 중, 가상대학교\n대외활동\n"
                           "가상은행 대학생 홍보대사 (SNS 콘텐츠 제작)\n교내 마케팅 동아리 회장", TODAY))
    assert (leave["status"], leave["major"], leave["age"], leave["residence"], leave["interests"]) == ("휴학", "경영학", 22, "경기", ["서포터즈"])
    done = cv.read("Kim Test\nE-mail: kim@example.com\nhttps://github.com/kimtest\nEducation\n가상대학교 의학과 졸업 (2024.02)\n"
                   "Experience\n2024 디지털 헬스케어 해커톤 대상", TODAY)
    assert "Kim Test" not in done["lines"] and not any("github" in x for x in done["lines"])
    assert (values(done)["status"], values(done)["major"]) == ("졸업", "의학")
    # 학력 줄은 경험으로 세지 않는다
    assert [done["lines"][e["line"]] for e in done["experiences"]] == ["2024 디지털 헬스케어 해커톤 대상"]


def test_fit_pairs_cv_lines_with_notice_lines():
    found = cv.read(SAMPLE, TODAY)
    raw = "2027 캠퍼스 AI 해커톤\n주최: 가상대학교 SW중심대학사업단\n지원 자격: 국내 대학(원)생\n신청 방법: 웹에서 접수"
    pairs = cv.fit(found, "2027 캠퍼스 AI 해커톤", raw, "해커톤")
    assert [(p["label"], p["kind"]) for p in pairs] == [("해커톤", "type"), ("AI", "topic")]
    assert pairs[1]["cv"].startswith("2025.07 교내 AI 해커톤")
    # 주최 줄(SW), 신청 방법 줄(웹), 「무관」 같은 줄로는 짝짓지 않는다
    assert cv.fit(found, "봄 공모", "봄 공모\n지원 자격: 전공·개발 경험 무관\n주최: SW 사업단", None) == []
    assert cv.fit(None, "2027 캠퍼스 AI 해커톤", raw, "해커톤") == []


def test_outline_does_not_write_sentences():
    found = cv.read(SAMPLE, TODAY)
    raw = "2027 캠퍼스 데이터 챌린지\n참가 자격: 국내 대학 재학생\n진행 방식: 전 과정 온라인\n제출 서류: 참가 신청서, 분석 계획서"
    o = cv.outline(found, "2027 캠퍼스 데이터 챌린지", raw, "공모전")
    assert [s["head"] for s in o["sections"]] == ["지원하게 된 계기", "관련 경험", "이 활동에서 하고 싶은 것", "마무리"]
    assert "제출 서류: 참가 신청서, 분석 계획서" in o["asks"]
    assert any("데이터 분석 동아리" in x for x in o["sections"][1]["cv"])
    assert "진행 방식: 전 과정 온라인" in o["sections"][2]["notice"]
    assert o["text"].count("여기에 적기") == 4 and o["has_cv"] and not o["close"]
    # 쓸 거리는 공고와 CV 에 있던 줄 그대로다. 새로 지은 문장이 없다
    lines = set(found["lines"]) | set(raw.split("\n"))
    assert all(x in lines for s in o["sections"] for x in s["notice"] + s["cv"])
    # CV 가 없어도 공고 쪽 뼈대는 나온다
    bare = cv.outline(None, "2027 캠퍼스 데이터 챌린지", raw, None)
    assert not bare["has_cv"] and all(not s["cv"] for s in bare["sections"])


def test_stored_value_is_checked():
    assert cv.stored("") is None and cv.stored("not json") is None and cv.stored(json.dumps([1])) is None
    found = cv.read(SAMPLE, TODAY)
    back = cv.stored(cv.keep(found, "2026-12-19T09:00"))
    assert back["lines"] == found["lines"] and cv.summary(back)["experiences"] == 5
