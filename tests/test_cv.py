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


def test_phone_numbers_with_the_country_code_are_removed():
    for phone in ("+82 10-1234-5678", "+82-10-1234-5678", "+821012345678", "+82 (0)10-1234-5678", "+82 010-1234-5678", "Tel. 82-10-1234-5678"):
        found = cv.read(f"Experience\n2025 AI hackathon team lead\nglimy@example.com | {phone}", TODAY)
        assert not any("1234" in x for x in found["lines"]), phone
    # 기간, 학점, 학번, 상금은 전화번호가 아니다
    kept = ["2025.03.02 ~ 2025.12.20 데이터 분석 동아리", "학점 3.82 / 4.5", "학번 2021-12345", "상금 1,000,000원, 참가팀 182팀"]
    assert all(x in cv.read("경험\n" + "\n".join(kept), TODAY)["lines"] for x in kept)


def test_english_labels_and_table_cvs_keep_no_personal_lines():
    found = cv.read("Glimy Kim\nAddress: 12 Gasang-ro, Seoul\nPhone: 010-1234-5678\nDate of Birth: 2002-05-14\nDOB: 2002.05.14\n"
                    "Education\nGasang University\nExperience\nTelecom data project, team lead\n2025 AI hackathon team lead", TODAY)
    assert found["lines"] == ["Education", "Gasang University", "Experience", "Telecom data project, team lead", "2025 AI hackathon team lead"]
    assert values(found)["age"] == 24
    # 표의 머리글 줄과 값 줄이 따로 빠진 PDF: 값 줄도 지우고, 만 나이와 시·도만 읽는다
    table = cv.read("이력서\n성명 생년월일 연락처\n김글리 2002. 05. 14. 010-0000-0000\n주소\n서울특별시 가상구 가상로 12\n"
                    "학력\n가상대학교 산업공학과 재학 (2027.02 졸업 예정)\n경험\n2025.07 교내 AI 해커톤 참가 (팀장)", TODAY)
    assert not any(w in x for x in table["lines"] for w in ("김글리", "2002", "가상로", "서울"))
    assert (values(table)["age"], values(table)["residence"], values(table)["major"]) == (24, "서울", "산업공학")
    assert table["lines"][-1] == "2025.07 교내 AI 해커톤 참가 (팀장)"
    # 머리말과 값이 한 줄에 여럿 있는 표: 이름 칸으로 시작해도 생년월일에서 만 나이를 읽는다
    row = cv.read("이 력 서\n성명 김글리 생년월일 2002. 05. 14.\n주소 서울특별시 가상구\n학력 사항\n가상대학교 산업공학과 재학", TODAY)
    assert (values(row)["age"], values(row)["residence"]) == (24, "서울") and row["hidden"] == 2


def test_english_cvs_fill_the_profile():
    one = values(cv.read("Glimy Kim\nglimy@example.com | +82 10-0000-0000\nEducation\n"
                         "Gasang University, B.S. in Industrial Engineering, expected graduation 2027.02 (enrolled)\n"
                         "Experience\n2025.07 Campus AI Hackathon, team lead", TODAY))
    assert {k: one[k] for k in ("school", "degree", "status", "expected_graduation", "major")} == {
        "school": "Gasang University", "degree": "학부", "status": "재학", "expected_graduation": "2027-02", "major": "산업공학"}
    assert one["interests"] == ["해커톤"] and "AI" in one["topics"]
    # 학교와 학위를 두 줄로 쓴 CV, 대문자 이름, 고등학교 줄
    two = cv.read("JIHO PARK\nEducation\nSeoul National University, Seoul\n"
                  "Bachelor of Science in Computer Science and Engineering, Mar 2022 - Feb 2027 (expected)\n"
                  "Gasang High School, graduated 2022\nWork Experience\nSoftware Engineering Intern, Gasang Tech", TODAY)
    assert "JIHO PARK" not in two["lines"]
    assert {k: values(two)[k] for k in ("school", "status", "expected_graduation", "major")} == {
        "school": "Seoul National University", "status": "재학", "expected_graduation": "2027-02", "major": "컴퓨터공학"}
    grad = values(cv.read("Education\nUniversity of Seoul, M.S. in Statistics, currently enrolled (2025 - present)\n"
                          "Gasang University, B.A. in Economics, graduated Feb 2025", TODAY))
    assert (grad["school"], grad["degree"], grad["status"], grad["major"]) == ("University of Seoul", "석사", "재학", "통계학")
    leave = values(cv.read("Education\nKorea Advanced Institute of Science and Technology (KAIST), Mechanical Engineering major, on leave of absence", TODAY))
    assert (leave["status"], leave["major"]) == ("휴학", "기계공학")
    plain = values(cv.read("Education\nGasang University, Industrial Engineering (enrolled)", TODAY))
    assert (plain["school"], plain["status"], plain["major"]) == ("Gasang University", "재학", "산업공학")


def test_lines_that_only_start_like_personal_labels_are_kept():
    kept = ["메일 자동 분류 AI 개발 프로젝트", "나이키 마케팅 공모전 장려상", "이름 짓기 공모전 대상", "전화 상담 봉사 (2023)",
            "주소 기반 상권 분석 프로젝트", "출생률 데이터 분석 (2024)", "Mobile app development project, 2024", "Phone case design contest winner"]
    found = cv.read("경험\n" + "\n".join(kept), TODAY)
    assert found["lines"][1:] == kept and found["hidden"] == 0
    # 값이 있는 개인 정보 줄은 그대로 지운다
    gone = cv.read("경험\n이름 김글리\n메일 glimy@example.com\n전화 010 1234 5678\n주소 부산광역시 가상구\n나이 만 22세\n성별 여\n2025 AI 해커톤 참가", TODAY)
    assert gone["lines"] == ["경험", "2025 AI 해커톤 참가"] and values(gone)["age"] == 22 and values(gone)["residence"] == "부산"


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
