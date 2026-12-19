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
    "공모전": ["공모전", "경진대회", "챌린지", "대회", "competition", "contest"],
    "서포터즈": ["서포터즈", "기자단", "홍보대사", "앰버서더", "ambassador", "supporters"],
    "봉사": ["봉사", "volunteer", "volunteering"],
    "인턴": ["인턴", "intern", "internship"],
    "교육": ["부트캠프", "아카데미", "교육 수료", "교육과정", "교육 과정", "bootcamp"],
}

# 관심 주제. 프로필의 topics 에 넣을 이름과, CV·공고에서 찾을 낱말
TOPICS = {
    "AI": ["AI", "인공지능", "머신러닝", "딥러닝", "LLM", "생성형", "ChatGPT", "자연어", "컴퓨터 비전", "에이전트",
           "artificial intelligence", "machine learning", "deep learning", "NLP", "computer vision"],
    "데이터": ["데이터", "빅데이터", "SQL", "통계", "시각화", "Tableau", "태블로", "data", "analytics", "statistics"],
    "개발": ["개발", "프로그래밍", "코딩", "Python", "파이썬", "Java", "JavaScript", "React", "백엔드", "프론트엔드", "소프트웨어", "SW",
           "software", "programming", "developer", "backend", "frontend"],
    "디자인": ["디자인", "UX", "UI", "Figma", "피그마", "design"],
    "마케팅": ["마케팅", "광고", "홍보", "SNS", "브랜딩", "marketing", "branding"],
    "기획": ["기획", "PM", "프로덕트", "product manager", "planning"],
    "의료": ["의료", "헬스케어", "의학", "병원", "바이오", "보건", "healthcare", "medical", "medicine", "clinical"],
    "환경": ["환경", "ESG", "기후", "탄소", "친환경", "에너지", "climate", "sustainability", "environmental"],
    "금융": ["금융", "핀테크", "투자", "증권", "finance", "fintech", "investment"],
    "모빌리티": ["모빌리티", "자율주행", "드론", "mobility", "autonomous driving", "drone"],
    "콘텐츠": ["영상", "콘텐츠", "유튜브", "편집", "video", "YouTube"],
    "보안": ["보안", "해킹", "CTF", "security", "cybersecurity"],
    "사회": ["사회 문제", "사회공헌", "공공", "정책", "소셜", "social impact", "public policy"],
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
# 개인 정보 머리말 무리. 영어 머리말은 낱말 끝까지 맞아야 한다(「Telecom」, 「Named」 같은 줄은 지우지 않는다).
# 머리말 뒤에 값처럼 보이는 것이 있을 때만 개인 정보 줄로 본다(_personal_line). 「메일 자동 분류 프로젝트」는 경험 줄이다
_LABEL_GROUPS = {
    "name": r"이\s*름|성\s*명|name",
    "birth": r"생\s*년\s*월\s*일|생일|출생|나이|date\s*of\s*birth|birth\s*date|birthday|dob|d\.o\.b\.?",
    "address": r"주\s*소|거주지|address",
    "contact": r"연락처|전화(?:\s*번호)?|휴대\s*폰|핸드폰|이메일|메일|e-?mail|phone|mobile|tel|cell|h\.?\s?p",
    "sex": r"성별|gender",
}
_LABEL = "(?:" + "|".join(_LABEL_GROUPS.values()) + ")"
_GROUP_START = {k: re.compile(rf"^\W*(?:{v})(?![a-z])", re.I) for k, v in _LABEL_GROUPS.items()}
_LABELS_ANYWHERE = re.compile(rf"(?<![a-z]){_LABEL}(?![a-z])", re.I)
_BIRTH_LABEL = re.compile(r"(생\s*년\s*월\s*일|생일|출생|나이|birth|dob|d\.o\.b)", re.I)
_ADDRESS_LABEL = re.compile(r"(주\s*소|거주지|address)", re.I)
_BIRTH = re.compile(r"((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")
_BIRTH_YEAR = re.compile(r"((?:19|20)\d{2})\s*년생")
_YM = re.compile(r"((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})(?!\d)")
# 「가상대학교」, 「Gasang University」, 「Seoul National University」, 「University of Seoul」, 「Korea Institute of Science and Technology」
_SCHOOL = re.compile(
    r"([가-힣A-Za-z]{2,20}(?:대학교|대학|University|Univ\.?)"
    r"|(?:[A-Z][A-Za-z.&'\-]*\s+){1,4}(?:University|Univ\.|College|Institute(?:\s+of\s+[A-Z][A-Za-z]*(?:\s+(?:and\s+)?[A-Z][A-Za-z]*){0,3})?)"
    r"|University\s+of\s+[A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*){0,2})"
)
_HIGH_SCHOOL = re.compile(r"고등학교|high\s*school", re.I)
# 「산업공학과」 → 산업공학, 「경영학부」 → 경영학, 「컴퓨터공학전공」 → 컴퓨터공학
_MAJOR_TOKEN = re.compile(r"^([가-힣A-Za-z·]{1,19}학)[과부]$|^([가-힣A-Za-z·]{2,20})(?:학과|학부|전공)$")
_BULLET = re.compile(r"^[\s•·▪■□◦\-–—*●○▶►]+")
_EDU_STATE = re.compile(r"(재학|휴학|졸업|수료|입학|과정|학점|GPA|enrolled|graduat|expected|candidate|bachelor|master|ph\.?\s?d|\b[BM]\.\s?[AS]\b)", re.I)
# 영어 학력 줄의 학적과 학위
_EN_NOW = re.compile(r"\b(enrolled|expected|anticipated|candidate|present|current(?:ly)?|leave\s+of\s+absence|on\s+leave)\b", re.I)
_EN_LEAVE = re.compile(r"\b(leave\s+of\s+absence|on\s+leave)\b", re.I)
_EN_DONE = re.compile(r"\b(graduated|completed|conferred)\b", re.I)
_EN_EXPECTED = re.compile(r"\b(expected|anticipated)\b", re.I)
_EN_PHD = re.compile(r"\b(ph\.?\s?d\.?|doctor(?:al|ate)?)(?![a-z])", re.I)
_EN_MASTER = re.compile(r"\b(master'?s?|m\.\s?[as]\.?|m\.?eng|mba|graduate\s+school)(?![a-z])", re.I)
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_EN_MONTH_YEAR = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*,?\s*((?:19|20)\d{2})\b", re.I)
_NUM_MONTH_YEAR = re.compile(r"(?<![\d.])(\d{1,2})\s*/\s*((?:19|20)\d{2})(?!\d)")
_EN_MAJOR = (
    re.compile(r"\bmajor(?:ing)?\s*(?:in|[:：])\s*([A-Z][A-Za-z&]*(?:\s+(?:and\s+|&\s+)?[A-Z][A-Za-z&]*){0,4})"),
    re.compile(r"\b(?:Dept\.?|Department|School|Faculty)\s+of\s+([A-Z][A-Za-z&]*(?:\s+(?:and\s+|&\s+)?[A-Z][A-Za-z&]*){0,4})"),
    re.compile(r"\bin\s+([A-Z][A-Za-z&]*(?:\s+(?:and\s+|&\s+)?[A-Z][A-Za-z&]*){0,4})"),
    re.compile(r"([A-Z][A-Za-z&]*(?:\s+[A-Z][A-Za-z&]*){0,3})\s+major\b"),
)
# 자주 쓰는 영어 전공 이름 → 공고에 쓰는 한글 이름. 키워드 규칙이 「○○학 전공자만」을 한글로 비교하기 때문이다
MAJORS_EN = {
    "computer science": "컴퓨터과학", "computer science and engineering": "컴퓨터공학", "computer engineering": "컴퓨터공학",
    "software engineering": "소프트웨어학", "software": "소프트웨어학", "artificial intelligence": "인공지능학", "data science": "데이터사이언스",
    "industrial engineering": "산업공학", "industrial and systems engineering": "산업공학", "electrical engineering": "전기공학",
    "electrical and electronic engineering": "전기전자공학", "electronic engineering": "전자공학", "electronics engineering": "전자공학",
    "mechanical engineering": "기계공학", "chemical engineering": "화학공학", "civil engineering": "토목공학", "architecture": "건축학",
    "materials science and engineering": "신소재공학", "business administration": "경영학", "business": "경영학", "economics": "경제학",
    "statistics": "통계학", "mathematics": "수학", "physics": "물리학", "chemistry": "화학", "biology": "생명과학",
    "life science": "생명과학", "biological sciences": "생명과학", "medicine": "의학", "nursing": "간호학", "pharmacy": "약학",
    "psychology": "심리학", "sociology": "사회학", "political science": "정치외교학", "international studies": "국제학",
    "international relations": "국제관계학", "communication": "미디어커뮤니케이션학", "media and communication": "미디어커뮤니케이션학",
    "journalism": "언론정보학", "english language and literature": "영어영문학", "english literature": "영어영문학", "law": "법학",
    "education": "교육학", "visual design": "시각디자인", "industrial design": "산업디자인", "design": "디자인",
}
_HEADING = re.compile(
    r"^\W*(이력서|자기소개서|인적\s*사항|학력|학력\s*사항|경력|경력\s*사항|경험|대외\s*활동|활동|수상|수상\s*경력|프로젝트|동아리|자격증?|어학|"
    r"기술|기술\s*스택|스킬|skills?|봉사|교육|인턴|education|experience|projects?|awards?|"
    r"(?:work|professional|research|relevant)\s+experience|(?:extracurricular\s+)?activities|leadership|"
    r"honors?(?:\s*(?:&|and)\s*awards?)?|certifications?|languages?|volunteer(?:ing)?|publications?|"
    r"technical\s+skills|contact(?:\s+information)?|personal\s+(?:information|details))\W*$",
    re.I,
)
_ACTIVITY = re.compile(
    r"(수상|대상|최우수|우수상|장려상|입상|참가|참여|프로젝트|인턴|동아리|회장|부회장|운영진|팀장|리더|개발|연구|분석|기획|봉사|"
    r"해커톤|공모전|경진대회|서포터즈|기자단|스터디|교육|부트캠프|아카데미|창업|프로그램|"
    r"\b(?:award|winner|finalist|prize|participa\w*|project|intern\w*|club|president|team\s+lead\w*|leader|organizer|founder|"
    r"developed|built|designed|research\w*|analy[sz]\w*|volunteer\w*|hackathon|competition|contest|bootcamp|startup|program)\b)",
    re.I,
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


def _personal_line(line: str) -> bool:
    """개인 정보 줄인가. 머리말로 시작하고, 그 뒤에 값처럼 보이는 것이 있거나 머리말만 있는 줄이다.
    「이름: 김글리」, 「성명 김글리 생년월일 2002. 05. 14.」, 「연락처 010-…」은 개인 정보 줄,
    「메일 자동 분류 AI 개발 프로젝트」, 「나이키 마케팅 공모전」, 「이름 짓기 공모전 대상」은 아니다."""
    for group, rx in _GROUP_START.items():
        m = rx.match(line)
        if not m:
            continue
        rest = line[m.end():]
        if re.match(r"\s*[:：)\]|]", rest) or not re.sub(r"[\W_]", "", rest) or _LABELS_ANYWHERE.search(rest):
            return True  # 「이름: 」, 머리말만 있는 줄, 머리말이 여럿 있는 표의 줄
        value = rest.strip()
        if group == "name":  # 이름은 짧고, 활동을 나타내는 말이 없다(「이름 짓기 공모전 대상」은 경험 줄)
            return len(value.split()) <= 3 and not _ACTIVITY.search(value)
        if group == "birth":
            return bool(_BIRTH.search(value) or _BIRTH_YEAR.search(value) or re.search(r"만\s*\d{1,3}\s*세|^\d{1,3}\s*세?$", value))
        if group == "address":
            return bool(_region(value) or re.search(r"[가-힣]+(?:시|도|구|군)(?:\s|$)|[가-힣\d]+(?:로|길)\s*\d", value))
        if group == "contact":
            return bool("@" in value or _PHONE.search(value) or re.search(r"\d{3,}[-.\s]?\d{3,}", value))
        return bool(re.match(r"(남|여|남성|여성|male|female|m|f)(?![a-z])", value, re.I))  # sex
    return False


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
        if _personal_line(line):
            a, r = _personal_values(line, line, today)
            age, residence = age or a, residence or r
            if _labels_only(line):
                header = line
            hidden += 1
            continue
        # 맨 앞의 이름만 있는 줄(예: 「홍길동」, 「홍길동 (Hong Gildong)」)
        if i < 3 and not _HEADING.match(line) and (
            re.fullmatch(r"[가-힣]{2,4}(\s*\([A-Za-z .\-]+\))?", line) or re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+){1,2}", line)
            or re.fullmatch(r"[A-Z]{2,}(?: [A-Z]{2,}){1,2}", line)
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
        if _SCHOOL.search(line) and _EDU_STATE.search(line) or re.search(r"(학력|인적|education|contact|personal)", section, re.I):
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
    """학력 줄에서 학위 과정, 학적 상태, 졸업 예정 시기, 전공, 소속 대학을 읽는다. 한글과 영어 CV 를 모두 읽는다.
    지금 다니는 학교(재학·휴학·졸업 예정) 줄을 먼저 보고, 없으면 마지막으로 졸업한 대학 줄을 본다."""
    edu = [(i, x) for i, x in enumerate(lines) if _SCHOOL.search(x) and not _HIGH_SCHOOL.search(x)]
    edu = [(i, _edu_text(lines, i)) for i, _ in edu]
    now = [(i, x) for i, x in edu if re.search(r"(재학|휴학|졸업\s*예정|수료\s*예정|과정)", x) or _EN_NOW.search(x)]
    rank = lambda x: 3 if "박사" in x[1] or _EN_PHD.search(x[1]) else 2 if "석사" in x[1] or _EN_MASTER.search(x[1]) else 1  # noqa: E731
    pick = max(now, key=rank) if now else (edu[-1] if edu else None)
    out: dict = {}
    if pick is None:
        return out
    i, line = pick
    line = _edu_text(lines, i)
    school = _SCHOOL.search(line)
    if school:
        out["school"] = {"value": school[1].strip()[:60], "line": i}
    if re.search(r"석\s*박\s*(사)?\s*통합|integrated\s+(?:m\.?s\.?|master'?s?)\s*[-/–]?\s*ph\.?\s?d", line, re.I):
        degree = "석박통합"
    elif "박사" in line or _EN_PHD.search(line):
        degree = "박사"
    elif "석사" in line or "대학원" in line or _EN_MASTER.search(line):
        degree = "석사"
    else:
        degree = "학부"
    out["degree"] = {"value": degree, "line": i}
    if "휴학" in line or _EN_LEAVE.search(line):
        out["status"] = {"value": "휴학", "line": i}
    elif re.search(r"수료(?!\s*예정)", line):
        out["status"] = {"value": "수료", "line": i}
    elif re.search(r"(재학|졸업\s*예정|수료\s*예정|과정)", line) or _EN_NOW.search(line):
        out["status"] = {"value": "재학", "line": i}
    elif "졸업" in line or _EN_DONE.search(line):
        out["status"] = {"value": "졸업", "line": i}
    if re.search(r"졸업\s*예정", line) or _EN_EXPECTED.search(line):
        # 줄에서 가장 뒤에 나온 연월이 졸업 예정 시기다: 2027.02, 2027년 2월, Feb 2027, 02/2027
        dates = [(m.start(), int(m[1]), int(m[2])) for m in _YM.finditer(line)]
        dates += [(m.start(), int(m[2]), _MONTHS[m[1][:3].lower()]) for m in _EN_MONTH_YEAR.finditer(line)]
        dates += [(m.start(), int(m[2]), int(m[1])) for m in _NUM_MONTH_YEAR.finditer(line)]
        dates = [d for d in sorted(dates) if 1 <= d[2] <= 12]
        if dates:
            _, y, mm = dates[-1]
            out["expected_graduation"] = {"value": f"{y}-{mm:02d}", "line": i}
    major = _major_ko(line) or _major_en(line, school[1] if school else "")
    if major:
        out["major"] = {"value": major[:60], "line": i}
    return out


_DEGREE_LINE = re.compile(r"(학위|학사|석사|박사|전공|\bbachelor|\bmaster|ph\.?\s?d|\bmajor|\bminor|\bgpa|\b[BM]\.\s?[AS]\b|\bB\.?Eng)", re.I)


def _edu_text(lines: list[str], i: int) -> str:
    """학교 줄과, 학위·학적이 적힌 다음 줄(많아야 2줄)을 잇는다. 영어 CV 는 「Seoul National University」 다음 줄에
    「Bachelor of Science in …, Feb 2027 (expected)」처럼 따로 적는 일이 많다. 다음 학교나 고등학교, 칸 제목에서 멈춘다."""
    text = lines[i]
    for j in (i + 1, i + 2):
        if j >= len(lines) or _SCHOOL.search(lines[j]) or _HIGH_SCHOOL.search(lines[j]) or _HEADING.match(lines[j]):
            break
        if not (_DEGREE_LINE.search(lines[j]) or _EN_NOW.search(lines[j]) or re.search(r"(재학|휴학|졸업|수료)", lines[j])):
            break
        text += " " + lines[j]
    return text


def _major_ko(line: str) -> Optional[str]:
    """「산업공학과」 → 산업공학, 「컴퓨터공학 전공」, 「전공: 경영」."""
    tokens = re.split(r"[\s,()/]+", line)
    for k, tok in enumerate(tokens):
        m = _MAJOR_TOKEN.match(tok)
        name = m and (m[1] or m[2])
        if name and not re.search(r"(대학|대학원)$", name):
            return name
        if tok == "전공" and k > 0 and re.fullmatch(r"[가-힣A-Za-z·]{2,20}", tokens[k - 1]) and not _SCHOOL.search(tokens[k - 1]):
            return tokens[k - 1]
    lab = re.search(r"전공\s*[:：]\s*([가-힣A-Za-z· ]{2,30})", line)
    return lab[1].strip() if lab else None


def _major_en(line: str, school: str) -> Optional[str]:
    """「B.S. in Industrial Engineering」, 「Department of Economics」, 「Major: Statistics」. 흔한 전공은 한글 이름으로 바꾼다."""
    rest = line.replace(school, " ") if school else line
    for rx in _EN_MAJOR:
        m = rx.search(rest)
        if not m:
            continue
        name = re.sub(r"\s+", " ", m[1]).strip(" &")
        name = re.sub(r"\s+(?:and|&)$", "", name)
        if not name or _SCHOOL.search(name) or re.fullmatch(r"(?:Science|Arts|Engineering|Business)", name) and rx is _EN_MAJOR[2]:
            continue  # 「Bachelor of Science in …」의 「Science」만 잡힌 경우는 다음 규칙으로
        return MAJORS_EN.get(name.lower(), name)
    # 「Gasang University, Industrial Engineering (enrolled)」처럼 꾸밈말 없이 쓴 전공: 자주 쓰는 이름에서 찾는다(긴 이름부터)
    for name in sorted(MAJORS_EN, key=len, reverse=True):
        if len(name) > 6 and re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", rest, re.I):
            return MAJORS_EN[name]
    return None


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
