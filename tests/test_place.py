"""장소 줄로 거르는 지역 규칙. 장소가 아직 정해지지 않은 공고를 지역 밖으로 단정하지 않는다."""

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
])
def test_region_rule_asks_when_the_place_is_not_decided(make, place, regions, decision, code):
    r = make([with_place("A", place)], regions=regions)
    play_all(r)
    j = judgment(r, "A")
    assert (j["decision"], j["reason_code"]) == (decision, code), j["reason"]
    if decision == "HOLD":
        assert j["reason"].startswith("활동 장소가 아직 정해지지 않았어요") and "장소: " not in j["reason"]


def test_a_reason_to_exclude_comes_before_an_undecided_place(make):
    e = with_place("A", "추후 공지")
    e["payload"]["raw_text"] = e["payload"]["raw_text"].replace("지원 자격: 국내 대학생 (졸업 예정자 포함)", "지원 자격: 대학원생만 지원 가능")
    r = make([e], regions=["서울"])
    play_all(r)
    assert judgment(r, "A")["decision"] == "SILENT"


def test_undecided_place_is_left_to_the_agent(make):
    """규칙은 이 공고를 끝내지 않는다. Deep Agents 가 모델로 원문을 읽고 판단한다."""
    pytest.importorskip("deepagents")
    from glint.judge.deep_agent import DeepAgentJudge
    from test_deep_agent import Scripted

    model = Scripted()
    r = make([with_place("A", "추후 공지")], judge=DeepAgentJudge(model=model), regions=["서울"])
    play_all(r)
    a = r.db.one("SELECT model, steps FROM attempts WHERE event_id='A'")
    assert a["model"] == "Scripted" and a["steps"][0] == {"type": "rules", "result": "pass"} and model.requests == 2
