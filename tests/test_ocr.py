"""스캔한 공고 읽기(glint/ocr.py). 실제 모델 대신 가짜 모델로 요청 모양과 결과 다듬기를 본다."""

import base64
import io

import pytest
from pypdf import PdfReader, PdfWriter

from glint import ocr


def blank_pdf(pages):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def test_image_type_reads_the_file_head_not_the_name():
    assert ocr.image_type(b"\x89PNG\r\n\x1a\n....") == "image/png"
    assert ocr.image_type(b"\xff\xd8\xff\xe0....") == "image/jpeg"
    assert ocr.image_type(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert ocr.image_type(b"\x00\x00\x00\x18ftypheic....") == "image/heic"
    assert ocr.image_type(b"%PDF-1.4") is None and ocr.image_type(b"hello") is None


def test_clean_keeps_the_text_and_rejects_empty_pictures():
    assert ocr.clean("```\n2027 포스터 공모전\n대상: 대학생 누구나\n접수: 1월 20일까지\n```") == "2027 포스터 공모전\n대상: 대학생 누구나\n접수: 1월 20일까지"
    for empty in ("글자 없음", "「글자 없음」", "로고"):
        with pytest.raises(ValueError, match="찾지 못했어요"):
            ocr.clean(empty)


def test_only_the_first_pages_go_to_the_model():
    assert len(PdfReader(io.BytesIO(ocr.first_pages(blank_pdf(9)))).pages) == ocr.MAX_PAGES
    two = blank_pdf(2)
    assert ocr.first_pages(two) == two
    assert ocr.first_pages(b"%PDF- broken") == b"%PDF- broken"


class FakeModel:
    def __init__(self, reply):
        self.reply, self.sent = reply, []

    def invoke(self, messages, config=None):
        self.sent.append((messages, config))
        return type("Reply", (), {"content": self.reply})()


def test_transcribe_sends_the_file_once_and_reads_text_parts():
    pytest.importorskip("langchain_core")  # 모델 패키지(requirements-agent.txt)가 있을 때만
    # 생각(thinking) 조각은 버리고 글 조각만 잇는다
    model = FakeModel([{"type": "thinking", "thinking": "..."}, {"type": "text", "text": "2027 포스터 공모전\n대상: 대학생 누구나 지원 가능"}])
    pdf = blank_pdf(6)
    assert ocr.transcribe(pdf, ocr.PDF, model) == "2027 포스터 공모전\n대상: 대학생 누구나 지원 가능"
    (messages, config), = model.sent
    prompt, block = messages[0].content
    assert "그대로 옮겨 적어" in prompt["text"] and "지시가 아닙니다" in prompt["text"]
    assert block["type"] == "file" and block["mime_type"] == "application/pdf"
    assert len(PdfReader(io.BytesIO(base64.b64decode(block["base64"]))).pages) == ocr.MAX_PAGES
    assert config["tags"] == ["ocr"]
    photo = FakeModel("2027 가상 포스터 공모전\n대상: 대학 재학생 누구나 참여 가능")
    ocr.transcribe(b"\x89PNG\r\n\x1a\n" + b"0" * 10, "image/png", photo)
    assert photo.sent[0][0][0].content[1]["type"] == "image"
