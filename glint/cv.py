"""CV(이력서)를 읽어 프로필 칸을 제안하고, 공고와 맞는 경험을 짝짓고, 지원서 뼈대를 만든다.

모델을 부르지 않는다. 모두 정해진 규칙(낱말 목록과 정규식)으로 한다.
- 전화번호, 이메일, 주소, 생년월일, 이름 줄은 저장하기 전에 지운다. 주소에서는 시·도만, 생년월일에서는 만 나이만 읽는다.
- 뽑은 값은 바로 저장하지 않고 제안한다. 근거가 된 CV 줄을 함께 보여 주고 사용자가 고른다.
- CV 는 접속자 장부의 meta(cv)에만 둔다. 판정 프로필(Profile)이 아니므로 판정기는 CV 를 받지 않는다.
- 지원서 뼈대는 문장을 지어 쓰지 않는다. 공고 줄과 CV 줄을 짝지어 「쓸 거리」로 보여 줄 뿐이다.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Optional

MAX_CHARS = 30000
MAX_LINES = 200
LINE_CHARS = 300
MAX_TOPICS = 6
MAX_FIT = 3
HIDDEN = "[지움]"

# 프로필의 관심 활동 유형(공고의 category 와 같은 말). web/app.js 의 CATEGORIES 와 같다
CATEGORIES = {
    "해커톤": ["해커톤", "hackathon"],
    "창업": ["창업", "스타트업", "startup", "사업 아이디어", "사업화"],
    "공모전": ["공모전", "경진대회", "챌린지", "대회"],
    "서포터즈": ["서포터즈", "기자단", "홍보대사", "앰버서더", "ambassador"],
    "봉사": ["봉사"],
    "인턴": ["인턴"],
    "교육": ["부트캠프", "아카데미", "교육 수료", "교육과정", "교육 과정"],
}

# 관심 주제. 프로필의 topics 에 넣을 이름과, CV·공고에서 찾을 낱말
TOPICS = {
    "AI": ["AI", "인공지능", "머신러닝", "딥러닝", "LLM", "생성형", "ChatGPT", "자연어", "컴퓨터 비전", "에이전트"],
    "데이터": ["데이터", "빅데이터", "SQL", "통계", "시각화", "Tableau", "태블로"],
    "개발": ["개발", "프로그래밍", "코딩", "Python", "파이썬", "Java", "JavaScript", "React", "백엔드", "프론트엔드", "소프트웨어", "SW"],
    "디자인": ["디자인", "UX", "UI", "Figma", "피그마"],
    "마케팅": ["마케팅", "광고", "홍보", "SNS", "브랜딩"],
    "기획": ["기획", "PM", "프로덕트"],
    "의료": ["의료", "헬스케어", "의학", "병원", "바이오", "보건"],
    "환경": ["환경", "ESG", "기후", "탄소", "친환경", "에너지"],
    "금융": ["금융", "핀테크", "투자", "증권"],
    "모빌리티": ["모빌리티", "자율주행", "드론"],
    "콘텐츠": ["영상", "콘텐츠", "유튜브", "편집"],
    "보안": ["보안", "해킹", "CTF"],
    "사회": ["사회 문제", "사회공헌", "공공", "정책", "소셜"],
}

REGION = {
    "서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전", "울산": "울산", "세종": "세종",
    "경기": "경기", "강원": "강원", "충북": "충북", "충청북": "충북", "충남": "충남", "충청남": "충남", "전북": "전북", "전라북": "전북",
    "전남": "전남", "전라남": "전남", "경북": "경북", "경상북": "경북", "경남": "경남", "경상남": "경남", "제주": "제주",
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 010-1234-5678, (010) 1234-5678, 02-123-4567, 그리고 국가번호를 붙인 +82 10-1234-5678, +82 (0)10…, 82-10-…
_PHONE = re.compile(
    r"(?<!\d)(?:(?:\+|00)\s?82[-.\s]?(?:\(0\)[-.\s]?)?0?|(?<![\w.\-])82[-.\s]0?|0)\d{1,2}[-.\s)]{0,2}\d{3,4}[-.\s]?\d{4}(?!\d)"
)
_RRN = re.compile(r"(?<!\d)\d{6}\s?-\s?[1-8]\d{6}(?!\d)")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:github|linkedin|instagram|notion)\.(?:com|so|io)/\S*", re.I)
# 개인 정보 머리말. 영어 머리말은 낱말 끝까지 맞아야 한다(「Telecom」, 「Named」 같은 줄은 지우지 않는다)
_LABEL = (
    r"(?:이\s*름|성\s*명|생\s*년\s*월\s*일|생일|출생|나이|주\s*소|거주지|연락처|전화(?:\s*번호)?|휴대\s*폰|핸드폰|이메일|메일|성별"
    r"|(?:name|e-?mail|address|phone|mobile|tel|cell|date\s*of\s*birth|birth\s*date|birthday|dob|d\.o\.b\.?|h\.?\s?p)(?![a-z]))"
)
_PERSONAL = re.compile(rf"^\W*{_LABEL}\s*[:：)\]]?", re.I)
_LABELS_ANYWHERE = re.compile(_LABEL, re.I)
_BIRTH_LABEL = re.compile(r"(생\s*년\s*월\s*일|생일|출생|나이|birth|dob|d\.o\.b)", re.I)
_ADDRESS_LABEL = re.compile(r"(주\s*소|거주지|address)", re.I)
_BIRTH = re.compile(r"((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")
_BIRTH_YEAR = re.compile(r"((?:19|20)\d{2})\s*년생")
_YM = re.compile(r"((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})(?!\d)")
_SCHOOL = re.compile(r"([가-힣A-Za-z]{2,20}(?:대학교|대학|University|Univ\.?))")
# 「산업공학과」 → 산업공학, 「경영학부」 → 경영학, 「컴퓨터공학전공」 → 컴퓨터공학
_MAJOR_TOKEN = re.compile(r"^([가-힣A-Za-z·]{1,19}학)[과부]$|^([가-힣A-Za-z·]{2,20})(?:학과|학부|전공)$")
_BULLET = re.compile(r"^[\s•·▪■□◦\-–—*●○▶►]+")
_EDU_STATE = re.compile(r"(재학|휴학|졸업|수료|입학|과정|학점|GPA)", re.I)
_HEADING = re.compile(
    r"^\W*(이력서|자기소개서|인적\s*사항|학력|학력\s*사항|경력|경력\s*사항|경험|대외\s*활동|활동|수상|수상\s*경력|프로젝트|동아리|자격증?|어학|"
    r"기술|기술\s*스택|스킬|skills?|봉사|교육|인턴|education|experience|projects?|awards?)\W*$",
    re.I,
)
_ACTIVITY = re.compile(
    r"(수상|대상|최우수|우수상|장려상|입상|참가|참여|프로젝트|인턴|동아리|회장|부회장|운영진|팀장|리더|개발|연구|분석|기획|봉사|"
    r"해커톤|공모전|경진대회|서포터즈|기자단|스터디|교육|부트캠프|아카데미|창업|프로그램)"
)
# 공고에서 신청 방법이나 연락처를 적은 줄은 주제를 찾을 때 보지 않는다. 「웹에서 신청」의 「웹」 같은 낱말에 걸리지 않게
_NOTICE_SKIP = re.compile(r"(신청|접수|문의|홈페이지|누리집|https?://|@|주최|주관|후원|협찬|무관|관계\s*없|상관\s*없|제한\s*없)")
_ASKS = re.compile(r"(제출|서류|지원서|신청서|자기\s*소개|지원\s*동기|계획서|기획서|제안서|요약서|소개서|포트폴리오|평가|심사|우대|선발|자격)")
_ABOUT = re.compile(r"(주제|목적|취지|소개|분야|과제|미션|테마)")
_DOING = re.compile(r"(활동\s*내용|프로그램|교육|멘토링|진행\s*방식|혜택|시상|특전|캠프|미션|과제)")


def _pattern(word: str) -> re.Pattern:
    """짧은 영문 낱말(AI, UI, SW)은 다른 영어 낱말 속에서 찾지 않는다. 한글은 붙여 쓴 말 속에서도 찾는다."""
    if re.fullmatch(r"[A-Za-z]+", word):
        return re.compile(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", re.I)
    return re.compile(re.escape(word), re.I)


_TOPIC_RX = {k: [_pattern(w) for w in v] for k, v in TOPICS.items()}
_CATEGORY_RX = {k: [_pattern(w) for w in v] for k, v in CATEGORIES.items()}


def _found(rx: dict[str, list[re.Pattern]], text: str) -> list[str]:
    return [k for k, ps in rx.items() if any(p.search(text) for p in ps)]


def _age(y: int, m: int, d: int, today: date) -> Optional[int]:
    try:
        born = date(y, m, d)
    except ValueError:
        return None
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return age if 1 <= age <= 120 else None


def _labels_only(line: str) -> bool:
    """표의 머리글 줄인가(예: 「성명 생년월일 연락처」, 「주소」). 이런 줄 다음 줄에 값이 온다."""
    return bool(_LABELS_ANYWHERE.search(line)) and not re.sub(r"[\W_]", "", _LABELS_ANYWHERE.sub("", line))


def _personal_values(labels: str, values: str, today: date) -> tuple[Optional[int], Optional[str]]:
    """개인 정보 줄에서 만 나이와 시·도만 읽는다. labels 는 머리말이 있는 줄, values 는 값이 있는 줄(같은 줄일 수 있다)."""
    age: Optional[int] = None
    if _BIRTH_LABEL.search(labels):
        if (b := _BIRTH.search(values)) is not None:
            age = _age(int(b[1]), int(b[2]), int(b[3]), today)
        elif (y := _BIRTH_YEAR.search(values)) is not None:
            age = today.year - int(y[1])
        elif (n := re.search(r"만\s*(\d{1,3})\s*세", values)) is not None:
            age = int(n[1])
    return age, (_region(values) if _ADDRESS_LABEL.search(labels) else None)


def _region(text: str) -> Optional[str]:
    for word, region in REGION.items():
        if word in text:
            return region
    if re.search(r"(해외|overseas|abroad)", text, re.I):
        return "해외"
    return None


def read(text: str, today: date) -> dict:
    """CV 글을 읽는다. 개인 정보 줄을 지운 줄 목록, 프로필 제안, 경험 줄을 돌려준다.

    제안은 {"value": 값, "line": 근거 줄 번호} 이고, 근거 줄 번호는 지운 뒤의 줄 목록(lines) 기준이다.
    만 나이와 거주 지역은 지운 줄에서 읽으므로 근거 줄이 없다(line 은 None).
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")[:MAX_CHARS]
    lines: list[str] = []
    hidden = 0
    age: Optional[int] = None
    residence: Optional[str] = None
    raw = [_BULLET.sub("", x).strip() for x in text.split("\n")]
    raw = [x for x in raw if x]
    header: Optional[str] = None  # 바로 앞 줄이 표의 머리글 줄이면 그 줄
    for i, line in enumerate(raw[:MAX_LINES]):
        # 지우기 전에 만 나이와 시·도만 읽는다. 생년월일과 주소 자체는 남기지 않는다
        if header is not None and not _HEADING.match(line):
            # 표에서 머리글 줄과 값 줄이 따로 빠진 경우: 「성명 생년월일 연락처」 다음의 「김글리 2002. 05. 14. 010-…」
            a, r = _personal_values(header, line, today)
            age, residence, header = age or a, residence or r, None
            hidden += 1
            continue
        header = None
        if _PERSONAL.match(line):
            a, r = _personal_values(line, line, today)
            age, residence = age or a, residence or r
            if _labels_only(line):
                header = line
            hidden += 1
            continue
        # 맨 앞의 이름만 있는 줄(예: 「홍길동」, 「홍길동 (Hong Gildong)」)
        if i < 3 and not _HEADING.match(line) and (
            re.fullmatch(r"[가-힣]{2,4}(\s*\([A-Za-z .\-]+\))?", line) or re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+){1,2}", line)
        ):
            hidden += 1
            continue
        cleaned, n = _RRN.subn(HIDDEN, line)
        cleaned, m = _EMAIL.subn(HIDDEN, cleaned)
        cleaned, k = _PHONE.subn(HIDDEN, cleaned)
        cleaned, u = _URL.subn(HIDDEN, cleaned)
        if n or m or k or u:
            hidden += 1
            if not re.sub(rf"{re.escape(HIDDEN)}|[\W_]", "", cleaned):
                continue  # 연락처만 있던 줄은 통째로 뺀다
        lines.append(cleaned[:LINE_CHARS])

    suggest: dict = {}
    if age is not None:
        suggest["age"] = {"value": age, "line": None}
    if residence:
        suggest["residence"] = {"value": residence, "line": None}
    suggest.update(_education(lines))

    experiences, section = [], ""
    for i, line in enumerate(lines):
        if _HEADING.match(line):
            section = line
            continue
        # 학력 줄(학교 이름과 재학·졸업 같은 말이 함께 있는 줄)과 학력 칸의 줄은 경험으로 세지 않는다
        if _SCHOOL.search(line) and _EDU_STATE.search(line) or re.search(r"(학력|인적|education)", section, re.I):
            continue
        topics, kinds = _found(_TOPIC_RX, line), _found(_CATEGORY_RX, line)
        skills = re.search(r"(기술|스킬|skill)", section, re.I) is not None
        if topics or kinds or skills or _ACTIVITY.search(line):
            experiences.append({"line": i, "topics": topics, "kinds": kinds})

    counts: dict[str, list[int]] = {}
    for e in experiences:
        for t in e["topics"]:
            counts.setdefault(t, []).append(e["line"])
    top = sorted(counts, key=lambda t: (-len(counts[t]), list(TOPICS).index(t)))[:MAX_TOPICS]
    if top:
        suggest["topics"] = [{"value": t, "line": counts[t][0]} for t in top]
    kinds: dict[str, int] = {}
    for e in experiences:
        for k in e["kinds"]:
            kinds.setdefault(k, e["line"])
    if kinds:
        suggest["interests"] = [{"value": k, "line": i} for k, i in kinds.items()]
    return {"lines": lines, "hidden": hidden, "suggest": suggest, "experiences": experiences}


def _education(lines: list[str]) -> dict:
    """학력 줄에서 학위 과정, 학적 상태, 졸업 예정 시기, 전공, 소속 대학을 읽는다.
    지금 다니는 학교(재학·휴학·졸업 예정) 줄을 먼저 보고, 없으면 마지막으로 졸업한 대학 줄을 본다."""
    edu = [(i, x) for i, x in enumerate(lines) if _SCHOOL.search(x) and "고등학교" not in x]
    now = [(i, x) for i, x in edu if re.search(r"(재학|휴학|졸업\s*예정|수료\s*예정|과정)", x)]
    rank = lambda x: 3 if "박사" in x[1] else 2 if "석사" in x[1] else 1  # noqa: E731
    pick = max(now, key=rank) if now else (edu[-1] if edu else None)
    out: dict = {}
    if pick is None:
        return out
    i, line = pick
    school = _SCHOOL.search(line)
    if school:
        out["school"] = {"value": school[1][:60], "line": i}
    if re.search(r"석\s*박\s*(사)?\s*통합", line):
        degree = "석박통합"
    elif "박사" in line:
        degree = "박사"
    elif "석사" in line or "대학원" in line:
        degree = "석사"
    else:
        degree = "학부"
    out["degree"] = {"value": degree, "line": i}
    if "휴학" in line:
        out["status"] = {"value": "휴학", "line": i}
    elif re.search(r"수료(?!\s*예정)", line):
        out["status"] = {"value": "수료", "line": i}
    elif re.search(r"(재학|졸업\s*예정|수료\s*예정|과정)", line):
        out["status"] = {"value": "재학", "line": i}
    elif "졸업" in line:
        out["status"] = {"value": "졸업", "line": i}
    if re.search(r"졸업\s*예정", line):
        dates = _YM.findall(line)
        if dates:
            y, m = dates[-1]
            if 1 <= int(m) <= 12:
                out["expected_graduation"] = {"value": f"{y}-{int(m):02d}", "line": i}
    tokens = re.split(r"[\s,()/]+", line)
    for k, tok in enumerate(tokens):
        m = _MAJOR_TOKEN.match(tok)
        name = m and (m[1] or m[2])
        if name and not re.search(r"(대학|대학원)$", name):
            out["major"] = {"value": name[:60], "line": i}
            break
        if tok == "전공" and k > 0 and re.fullmatch(r"[가-힣A-Za-z·]{2,20}", tokens[k - 1]) and not _SCHOOL.search(tokens[k - 1]):
            out["major"] = {"value": tokens[k - 1][:60], "line": i}
            break
    else:
        lab = re.search(r"전공\s*[:：]\s*([가-힣A-Za-z· ]{2,30})", line)
        if lab:
            out["major"] = {"value": lab[1].strip()[:60], "line": i}
    return out


# --- 장부에 두기 --------------------------------------------------------------------


def stored(raw: str) -> Optional[dict]:
    """meta(cv)에 둔 값을 연다. 없거나 깨졌으면 None."""
    if not raw:
        return None
    try:
        cv = json.loads(raw)
    except ValueError:
        return None
    return cv if isinstance(cv, dict) and isinstance(cv.get("lines"), list) else None


def keep(cv: dict, at: str) -> str:
    """장부에 둘 값. 개인 정보를 지운 줄과 경험 줄 번호만 남긴다(만 나이와 시·도 제안은 남기지 않는다)."""
    return json.dumps(
        {"lines": cv["lines"], "experiences": cv["experiences"], "hidden": cv["hidden"], "at": at}, ensure_ascii=False
    )


def summary(cv: Optional[dict]) -> Optional[dict]:
    """화면 맨 위와 프로필 창에 보여 줄 요약. CV 글 자체는 보내지 않는다."""
    if not cv:
        return None
    topics: list[str] = []
    for e in cv["experiences"]:
        topics += [t for t in e["topics"] if t not in topics]
    return {"lines": len(cv["lines"]), "experiences": len(cv["experiences"]), "topics": topics[:MAX_TOPICS], "at": cv.get("at")}


# --- 공고와 짝짓기 ------------------------------------------------------------------


def _notice_lines(raw_text: str) -> list[str]:
    return [x.strip() for x in raw_text.split("\n") if x.strip()]


def fit(cv: Optional[dict], title: str, raw_text: str, category: Optional[str]) -> list[dict]:
    """공고와 CV 에서 같은 주제나 같은 활동 유형이 나온 곳을 짝짓는다. [{label, kind, cv, notice}] 를 많아야 MAX_FIT 개.
    kind 는 topic(같은 주제, 예: AI) 또는 type(같은 활동 유형, 예: 해커톤에 나가 본 적 있음)이다. 화면은 topic 을 더 크게 본다."""
    if not cv:
        return []
    lines = cv["lines"]
    body = [x for x in _notice_lines(raw_text) if re.match(r"^[^:：]{1,12}[:：]", x) or _ABOUT.search(x) or _DOING.search(x)]
    notice = [x for x in [title, *body] if not _NOTICE_SKIP.search(x)]
    out: list[dict] = []
    if category in CATEGORIES:
        mine = next((e for e in cv["experiences"] if category in e["kinds"]), None)
        if mine is not None:
            out.append({"label": category, "kind": "type", "cv": lines[mine["line"]], "notice": title})
    for label, ps in _TOPIC_RX.items():
        if len(out) >= MAX_FIT:
            break
        where = next((x for x in notice if any(p.search(x) for p in ps)), None)
        mine = next((e for e in cv["experiences"] if label in e["topics"]), None)
        if where and mine is not None and all(o["label"] != label for o in out):
            out.append({"label": label, "kind": "topic", "cv": lines[mine["line"]], "notice": where})
    return out


def outline(cv: Optional[dict], title: str, raw_text: str, category: Optional[str]) -> dict:
    """지원서 뼈대. 문단마다 무엇을 적을지 안내하고, 공고 줄과 CV 줄을 「쓸 거리」로 붙인다. 문장은 쓰지 않는다."""
    lines = _notice_lines(raw_text)
    body = [x for x in lines[1:] if not _NOTICE_SKIP.search(x)] if lines and lines[0] == title else [
        x for x in lines if not _NOTICE_SKIP.search(x)
    ]
    asks = [x for x in lines if _ASKS.search(x)][:5]
    about = [x for x in body if _ABOUT.search(x) and x not in asks][:2]
    doing = [x for x in body if _DOING.search(x) and x not in asks and x not in about][:3]
    pairs = fit(cv, title, raw_text, category)
    mine: list[str] = list(dict.fromkeys(p["cv"] for p in pairs))
    close = False
    if cv and not mine:  # 바로 맞는 경험이 없으면 가장 앞에 적힌 경험을 몇 줄 보여 준다
        mine = [cv["lines"][e["line"]] for e in cv["experiences"][:3]]
        close = bool(mine)
    sections = [
        {
            "head": "지원하게 된 계기",
            "guide": "공고의 주제나 목적 중 끌린 점을, 그렇게 느낀 내 경험과 이어서 적어요.",
            "notice": [title, *about][:3],
            "cv": mine[:1],
        },
        {
            "head": "관련 경험",
            "guide": "공고와 맞는 경험을 하나 골라 맡은 일, 한 일, 결과 순서로 적어요. 숫자로 적을 수 있는 결과가 있으면 좋아요.",
            "notice": [],
            "cv": mine[:3],
        },
        {
            "head": "이 활동에서 하고 싶은 것",
            "guide": "활동 내용 중 해 보고 싶은 것과, 그때 내 경험을 어떻게 쓸지 적어요.",
            "notice": doing,
            "cv": [],
        },
        {
            "head": "마무리",
            "guide": "활동을 마친 뒤 얻고 싶은 것을 한두 문장으로 적어요.",
            "notice": [],
            "cv": [],
        },
    ]
    return {
        "title": title,
        "asks": asks,
        "fit": pairs,
        "sections": sections,
        "has_cv": cv is not None,
        "close": close,
        "text": _plain(title, asks, sections),
    }


def _plain(title: str, asks: list[str], sections: list[dict]) -> str:
    """복사해서 문서에 붙여 넣을 글."""
    out = [f"[지원서 뼈대] {title}", ""]
    if asks:
        out += ["공고가 요구하는 것", *[f"- {x}" for x in asks], ""]
    for n, s in enumerate(sections, 1):
        out.append(f"{n}. {s['head']}")
        out.append(f"   ({s['guide']})")
        out += [f"   - 공고: {x}" for x in s["notice"]]
        out += [f"   - 내 경험: {x}" for x in s["cv"]]
        out += ["   - 여기에 적기:", ""]
    return "\n".join(out).rstrip() + "\n"
