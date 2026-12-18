"""장소 줄로 거르는 지역 규칙. 지역 이름을 읽지 못한 장소(미정, 건물 이름만)는 지역 밖으로 단정하지 않는다."""

import pytest

from test_glint import judgment, make, notice_event, play_all  # noqa: F401


def with_place(eid, place):
    e = notice_event(eid)
    e["payload"]["raw_text"] = e["payload"]["raw_text"].replace("장소: 서울", f"장소: {place}")
    return e


@pytest.mark.parametrize("place, regions, decision, code", [
    ("부산", ["서울"], "SILENT", "region_mismatch"),                   # 지역이 정해져 있고 밖이면 그대로 제외
    ("추후 공지", ["서울"], "HOLD", "other"),                         # 정해지지 않았으면 묻는다
    ("미정", ["서울", "온라인"], "HOLD", "other"),
    ("확정 후 개별 안내", ["서울"], "HOLD", "other"),
    ("부산 (세부 장소 추후 공지)", ["서울"], "SILENT", "region_mismatch"),  # 지역은 적혀 있다
    ("서울 (세부 장소 추후 공지)", ["서울"], "NOTIFY", "all_match"),
    ("비대면 (Zoom)", ["부산", "온라인"], "NOTIFY", "all_match"),         # 온라인을 고른 사람에게는 비대면도 온라인
    ("비대면 (Zoom)", ["부산"], "SILENT", "region_mismatch"),            # 온라인을 고르지 않았으면 그 선택을 따른다
    ("온라인 (오프라인 장소 추후 안내)", ["부산", "온라인"], "NOTIFY", "all_match"),
    ("과학기술회관", ["서울"], "HOLD", "other"),                      # 건물 이름만 있으면 어느 지역인지 묻는다
    ("충남대학교 공학관", ["대전"], "HOLD", "other"),                  # 도 이름이 붙은 대학 이름은 지역으로 읽지 않는다
    ("잠실 실내 경기장", ["부산"], "HOLD", "other"),
    ("천안시 일원", ["서울", "경기"], "SILENT", "region_mismatch"),     # 시 이름으로 지역을 안다
    ("수원 컨벤션센터", ["경기"], "NOTIFY", "all_match"),
    ("경기도 수원시", ["서울"], "SILENT", "region_mismatch"),
    ("미국 버클리", ["서울", "온라인"], "SILENT", "region_mismatch"),
    ("부산 등", ["서울"], "HOLD", "other"),                            # 적힌 곳 말고도 열려 있으면 묻는다
    ("부산, 대구 등 5개 도시", ["서울"], "HOLD", "other"),
    ("부산 외 2곳", ["서울"], "HOLD", "other"),
    ("전국 각지", ["서울"], "HOLD", "other"),
    ("서울 등", ["서울"], "NOTIFY", "all_match"),
])
def test_region_rule_asks_when_the_place_is_not_decided(make, place, regions, decision, code):
    r = make([with_place("A", place)], regions=regions)
    play_all(r)
    j = judgment(r, "A")
    assert (j["decision"], j["reason_code"]) == (decision, code), j["reason"]
    if decision == "HOLD":
        if any(w in place for w in (" 등", " 외 ", "각지", "전국")):
            start = "활동 장소가 여러 곳으로 열려 있어요"
        elif any(w in place for w in ("추후", "미정", "확정")):
            start = "활동 장소가 아직 정해지지 않았어요"
        else:
            start = f"활동 장소({place})만으로는"
        assert j["reason"].startswith(start) and "장소: " not in j["reason"], j["reason"]


def test_a_reason_to_exclude_comes_before_an_undecided_place(make):
    e = with_place("A", "추후 공지")
    e["payload"]["raw_text"] = e["payload"]["raw_text"].replace("지원 자격: 국내 대학생 (졸업 예정자 포함)", "지원 자격: 대학원생만 지원 가능")
    r = make([e], regions=["서울"])
    play_all(r)
    assert judgment(r, "A")["decision"] == "SILENT"


@pytest.mark.parametrize("place", ["추후 공지", "과학기술회관"])
def test_place_without_a_region_is_left_to_the_agent(make, place):
    """규칙은 이 공고를 끝내지 않는다. Deep Agents 가 모델로 원문을 읽고 판단한다."""
    pytest.importorskip("deepagents")
    from glint.judge.deep_agent import DeepAgentJudge
    from test_deep_agent import Scripted

    model = Scripted()
    r = make([with_place("A", place)], judge=DeepAgentJudge(model=model), regions=["서울"])
    play_all(r)
    a = r.db.one("SELECT model, steps FROM attempts WHERE event_id='A'")
    assert a["model"] == "Scripted" and a["steps"][0] == {"type": "rules", "result": "pass"} and model.requests == 2


@pytest.mark.parametrize("elig, decision", [
    ("지원 자격: 일반대학원 등록 중인 학생(석사/박사 과정생)", "SILENT"),  # 대학원 과정만 적혀 있다
    ("지원 자격: 석사 이상 학위 소지자", "SILENT"),
    ("지원 자격: 대학생 및 대학원생", "HOLD"),                         # 학부생도 적혀 있다. 장소(건물 이름)만 묻는다
    ("지원 자격: 국내 대학(원)생, 졸업 예정자 포함", "HOLD"),
])
def test_graduate_only_eligibility_without_the_word_only(make, elig, decision):
    """지역 규칙이 건물 이름만 있는 장소를 더는 거르지 않아서, 자격 규칙이 대학원 전용 공고를 직접 걸러야 한다."""
    e = with_place("A", "계명대학교")
    e["payload"]["raw_text"] = e["payload"]["raw_text"].replace("지원 자격: 국내 대학생 (졸업 예정자 포함)", elig)
    r = make([e], regions=["대구"])
    play_all(r)
    j = judgment(r, "A")
    assert (j["decision"], j["reason_code"]) == ((decision, "ineligible") if decision == "SILENT" else (decision, "other")), j["reason"]
