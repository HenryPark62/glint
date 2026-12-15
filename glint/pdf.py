"""PDF 공고에서 글을 꺼낸다.

글자층이 있는 PDF(한글·워드에서 저장한 파일, 웹에서 받은 공고문)만 읽는다. 스캔본이나 포스터 그림처럼 글자가
그림으로 들어 있는 PDF는 OCR 이 있어야 하므로 아직 받지 않고, 그 이유를 사용자에게 알려 준다.
꺼낸 글은 붙여 넣은 공고와 똑같이 파이프라인에 들어간다.
"""

from __future__ import annotations

import io
import re

from .normalize import MAX_RAW_CHARS, squash

MAX_BYTES = 10 * 1024 * 1024  # 공고문 PDF 는 보통 1MB 를 넘지 않는다
MAX_PAGES = 20  # 이보다 뒤쪽은 읽지 않는다. 지나치게 큰 파일로 서버가 오래 붙잡히지 않게 한다
MIN_CHARS = 20  # 공백을 뺀 글자 수가 이보다 적으면 글자층이 없는 PDF 로 본다

NOT_PDF = "PDF 파일이 아닙니다."
LOCKED = "암호가 걸린 PDF는 읽지 못합니다. 암호를 푼 파일을 올려 주세요."
BROKEN = "PDF를 읽지 못했습니다. 파일이 깨지지 않았는지 확인해 주세요."
EMPTY = "PDF에서 글자를 찾지 못했습니다. 스캔한 PDF나 그림으로 된 포스터는 아직 읽지 못합니다. 공고 글을 붙여 넣어 주세요."


def pdf_text(data: bytes) -> str:
    """PDF 의 글을 쪽 순서대로 이어 붙인다. 읽을 수 없으면 사용자에게 보일 문장을 담아 ValueError 를 낸다."""
    if b"%PDF-" not in data[:1024]:
        raise ValueError(NOT_PDF)
    from pypdf import PdfReader  # 화면 서버가 뜰 때가 아니라 PDF 를 처음 받을 때 불러온다

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as e:  # 깨진 파일은 pypdf 가 여러 종류의 예외를 낸다
        raise ValueError(BROKEN) from e
    if reader.is_encrypted:
        try:
            opened = reader.decrypt("")  # 열기 암호 없이 권한 암호만 걸린 파일은 그대로 읽힌다
        except Exception as e:
            raise ValueError(LOCKED) from e
        if not opened:
            raise ValueError(LOCKED)
    try:
        pages = [reader.pages[i] for i in range(min(len(reader.pages), MAX_PAGES))]
        text = "\n".join(page.extract_text() or "" for page in pages)
    except Exception as e:
        raise ValueError(BROKEN) from e

    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t ]+\n", "\n", text)  # 줄 끝 공백
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(squash(text)) < MIN_CHARS:
        raise ValueError(EMPTY)
    return text[:MAX_RAW_CHARS]


def title_of(text: str) -> str:
    """공고 제목. 공고문은 대개 첫 줄이 제목이다. pdf_text 가 돌려준 글은 비어 있지 않다."""
    return next((line.strip() for line in text.splitlines() if line.strip()), "PDF 공고")[:200]
