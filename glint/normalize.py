"""원문 정규화: 근거 구간(span) 나누기, 날짜·자격 문장 추출."""

from __future__ import annotations

import re
import unicodedata
from calendar import monthrange
from datetime import date, timedelta
from typing import Optional

from .schema import Period, Span

MAX_RAW_CHARS = 20_000


def clean_text(raw: str) -> str:
    """저장·비교 기준이 되는 원문. 글자 내용은 바꾸지 않고 인코딩 차이만 없앤다."""
    text = unicodedata.normalize("NFC", raw).replace("\r\n", "\n").replace("\r", "\n")
    return text.strip("\n")


def squash(text: str) -> str:
    """비교용: NFKC + 공백 제거. 원문 위치 계산에는 쓰지 않는다."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


# 숫자와 영어는 읽는 소리로 받침을 가린다: 0(영) 3(삼) 6(육), m · n 으로 끝나면 「으로」
_RO_FINAL = set("036mn")


def ro(text: str) -> str:
    """text 뒤에 붙는 조사 「로」 또는 「으로」. 받침이 없거나 ㄹ 받침이면 「로」다. 끝의 괄호와 문장 부호는 건너뛴다."""
    last = re.sub(r"[\W_]+$", "", text)[-1:].lower()
    if "가" <= last <= "힣":
        return "로" if (ord(last) - 0xAC00) % 28 in (0, 8) else "으로"
    return "으로" if last in _RO_FINAL else "로"


# 마침표 뒤 공백에서 문장을 나누되, 숫자 뒤 마침표(2026. 12. 28.)에서는 나누지 않는다.
_SENTENCE_END = re.compile(r"(?<=[^\d\s][.!?])\s+")


def make_spans(raw_text: str) -> list[Span]:
    spans: list[Span] = []
    pos = 0
    for line in raw_text.split("\n"):
        starts = [0] + [m.end() for m in _SENTENCE_END.finditer(line)]
        for i, s in enumerate(starts):
            e = starts[i + 1] if i + 1 < len(starts) else len(line)
            piece = line[s:e]
            body = piece.strip()
            if not re.search(r"\w", body):
                continue
            start = pos + s + (len(piece) - len(piece.lstrip()))
            end = start + len(body)
            spans.append(
                Span(span_id=f"s{len(spans) + 1:02d}", start=start, end=end, text=raw_text[start:end])
            )
        pos += len(line) + 1
    return spans


# --- 날짜 -------------------------------------------------------------------

_DATE = re.compile(
    r"(?P<y>20\d{2})\s*(?:년|[.\-/])\s*(?P<m>\d{1,2})(?!\d)\s*(?:(?:월|[.\-/])\s*(?:(?P<d>\d{1,2})(?![\d:시]))?)?"
    r"|(?<![\d.])(?P<y5>2[4-9]|3\d)\s*\.\s*(?P<m5>\d{1,2})\s*\.\s*(?P<d5>\d{1,2})(?!\d)"  # 포스터의 26.12.28
    r"|(?<![\d.])(?P<m2>\d{1,2})\s*(?:월|[./\-])\s*(?P<d2>\d{1,2})(?![\d:시월억만천점%])"
    r"|(?<!\d)(?P<m3>\d{1,2})\s*월"
    r"|(?<=[~–\-])\s*(?P<d4>\d{1,2})\s*일"
)


def find_dates(text: str, ref: date) -> list[tuple[date, date]]:
    """문장 속 날짜를 (시작, 끝) 범위로 찾는다. '2027년 3월'은 3/1~3/31로 본다.

    연도가 없으면 같은 문장 앞 날짜의 연도를, 그것도 없으면 ref 이후 가장 가까운 연도를 쓴다.
    """
    out: list[tuple[date, date]] = []
    year: Optional[int] = None
    month: Optional[int] = None
    for m in _DATE.finditer(text):
        g = m.groupdict()
        explicit_year = g["y"] or (f"20{g['y5']}" if g["y5"] else None)
        mm = int(g["m"] or g["m5"] or g["m2"] or g["m3"] or month or 0)
        dd = g["d"] or g["d5"] or g["d2"] or g["d4"]
        if not 1 <= mm <= 12:
            continue
        if explicit_year:
            yy = int(explicit_year)
        elif year is not None:
            yy = year + (1 if month is not None and mm < month else 0)
        else:
            yy = ref.year if date(ref.year, mm, 28) >= ref - timedelta(days=60) else ref.year + 1
        last = monthrange(yy, mm)[1]
        if dd is not None and not 1 <= int(dd) <= last:
            continue
        year, month = yy, mm
        out.append((date(yy, mm, int(dd)), date(yy, mm, int(dd))) if dd else (date(yy, mm, 1), date(yy, mm, last)))
    return out


_DEADLINE_LABELS = [
    re.compile(r"마감"),
    re.compile(r"(접수|신청|모집|지원)\s*(기간|기한)"),
    re.compile(r"까지"),
    # 앞의 셋으로 못 찾을 때만 본다. 공고문 표의 일정 줄이나 짧은 머리말:
    # 「접수 2026. 12. 21.(월) ~ 2027. 1. 15.(금)」, 「서류 접수: 1. 15.」, 「모집: 12/21~1/15」. 「접수처」, 「지원 자격」은 아니다
    re.compile(r"^\W*(?:[가-힣]{1,4}\s*)?(접수|신청|모집|지원)\s*(?:\([^)]{0,10}\)\s*)?[:：|]?\s*(?=[~∼\d'])"),
]
_PERIOD_LABEL = re.compile(
    r"(활동|대회|행사|진행|프로그램|교육|운영)\s*(기간|일정|일시)|^\W*(일시|일정|기간)\s*[:：]"
)


# "(기존 12월 28일에서 변경)" 처럼 예전 날짜를 덧붙인 괄호
_OLD_DATE_NOTE = re.compile(r"\([^)]*(?:기존|당초|변경\s*전)[^)]*\)")


def extract_deadline(spans: list[Span], ref: date) -> Optional[date]:
    for label in _DEADLINE_LABELS:
        for s in spans:
            text = _OLD_DATE_NOTE.sub("", s.text)
            if not label.search(text) or "발표" in text:
                continue
            # 한 문장에 활동 일정이 섞여 있으면 '까지' 바로 앞 날짜가 마감일이다.
            if "까지" in text:
                text = text[: text.index("까지")]
            elif _PERIOD_LABEL.search(text):
                continue
            dates = find_dates(text, ref)
            if dates:
                return dates[-1][1]
    return None


def extract_period(spans: list[Span], ref: date) -> Optional[Period]:
    for s in spans:
        if _PERIOD_LABEL.search(s.text):
            dates = find_dates(s.text, ref)
            if dates and dates[0][0] <= dates[-1][1]:
                return Period(start=dates[0][0], end=dates[-1][1])
    return None


def extract_location(spans: list[Span]) -> Optional[str]:
    for s in spans:
        m = re.search(r"(?:장소|지역|활동지)\s*[:：]\s*(.+)", s.text)
        if m:
            return m[1].strip()
    return None


# 주최를 적은 줄의 머리말. 공고마다 「주최:」, 「주최기관:」, 「■ 주최 :」, 「1. 주최/주관:」, 「[주최] …」로 다르게 적고,
# 모델이 옮겨 적은 표와 웹에서 복사한 표는 「주최 | …」나 탭으로 나뉜다. 나누는 표시가 없는 줄(「주최 측에 문의」)은 읽지 않는다
_HOST_LABEL = re.compile(
    r"\s*(?:[^\w\s\[【(<]+\s*|(?:\d{1,2}|[가-하])[.)]\s*)?"
    r"(?:(?P<open>[\[【(<])\s*)?"
    r"(?:주\s*최(?:\s*(?:[·ㆍ/,&]|및)\s*주\s*관)?(?:\s*(?:기관|사))?|host(?:ed by)?)\s*"
    r"(?(open)[\]】)>]\s*[:：|]?|(?:[:：|]|\t))\s*(?P<host>[^|]+)",
    re.I,
)


def extract_host(spans: list[Span]) -> Optional[str]:
    """「주최: …」 줄에서 주최 기관. 붙여 넣은 글과 PDF 는 주최를 따로 받지 않아 원문에서 찾는다."""
    for s in spans:
        m = _HOST_LABEL.match(s.text)
        if m and m["host"].strip():
            return m["host"].strip()[:60]
    return None


# --- 지원 자격 문장 -----------------------------------------------------------

ELIGIBILITY = re.compile(
    r"자격|대상|재학|휴학|졸업|수료|대학원|대학생|대학\(원\)생|학부|석사|박사|전공자|지원\s*(가능|불가)|참(가|여)\s*(가능|불가)|누구나"
)
NEGATIVE = re.compile(r"불가|제외|제한|않|없|못")
_STATUS_TOKENS = [
    "대학원", "대학생", "학부", "석사", "박사", "재학", "휴학", "졸업예정", "졸업", "수료", "고등학생", "누구나",
]


def eligibility_spans(spans: list[Span]) -> list[Span]:
    return [s for s in spans if ELIGIBILITY.search(s.text)]


def eligibility_signature(spans: list[Span]) -> frozenset[tuple[str, bool]]:
    """자격 문장에서 (대상, 부정 여부)만 뽑는다.

    경로마다 문구와 서식이 달라도 뜻이 같으면 같은 값이 나오게 해서, 단순 재게시를
    자격 변경으로 잘못 보지 않게 한다.
    """
    sig: set[tuple[str, bool]] = set()
    for s in eligibility_spans(spans):
        text = s.text.replace("대학(원)생", "대학생,대학원생")
        for clause in re.split(r"[,;/·()]", text):
            c = squash(clause)
            neg = bool(NEGATIVE.search(c))
            rest = c
            for tok in _STATUS_TOKENS:
                if tok in rest:
                    sig.add((tok, neg))
                    rest = rest.replace(tok, " ")
            for m in re.finditer(r"([가-힣A-Za-z]+?)(?:관련)?(?:전공|학과|계열)", c):
                sig.add((f"전공:{m[1]}", neg))
            for m in re.finditer(r"\d(?:[~\-]\d)?학년", c):
                sig.add((m[0], neg))
    return frozenset(sig)
