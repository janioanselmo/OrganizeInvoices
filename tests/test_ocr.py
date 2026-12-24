"""Notas em imagem: junção das linhas, prova pela chave e situação no relatório."""

import sys

import pytest

import ocr
import OrganizeInvoices as app
from parsers import access_key_confirms, extract_date
from test_parsers import TestNationalNfse as Nfse


def test_rows_are_joined_left_to_right():
    words = [
        (40, 200, 20, "Número"), (40, 230, 20, "17"), (900, 204, 16, "Emissão"),
        (470, 201, 20, "Competência"), (900, 229, 20, "28/05/2025"), (470, 231, 20, "28/05/2025"),
    ]
    assert ocr.join_rows(words) == "Número Competência Emissão\n17 28/05/2025 28/05/2025"


def test_slash_read_as_letter():
    assert ocr.join_rows([(0, 0, 9, "Nome"), (9, 0, 9, "I"), (12, 0, 9, "Nome"), (20, 0, 9, "Empresarial")]) == (
        "Nome / Nome Empresarial"
    )


def _process(monkeypatch, tmp_path, text):
    pdf = tmp_path / "nota.pdf"
    pdf.write_bytes(b"imagem")
    monkeypatch.setattr(app, "extract_text_from_pdf", lambda path: "")
    monkeypatch.setattr(ocr, "read_scanned_pdf", text)
    paths = app.Paths.from_base(tmp_path)
    app.ensure_directories(paths)
    return app.process_pdf(pdf, 1, paths)


def test_valid_key_confirms_the_scan(monkeypatch, tmp_path):
    text = Nfse()._v1()
    info = _process(monkeypatch, tmp_path, lambda path: text)
    assert (info.status, info.numero_nota, info.emitente) == ("OK", "39", "OFICINA EXEMPLO LTDA")
    assert "confirmada pela chave" in info.mensagem


@pytest.mark.parametrize("old, new", [
    ("12/08/2026", "12/09/2026"),  # mês diferente do da chave
    (Nfse()._key(), "chave ilegível"),
])
def test_scan_without_proof_needs_review(monkeypatch, tmp_path, old, new):
    text = Nfse()._v1().replace(old, new)
    info = _process(monkeypatch, tmp_path, lambda path: text)
    assert info.status == "REVISAR"
    assert "confira tudo" in info.mensagem


def test_no_ocr_is_an_error_with_the_reason(monkeypatch, tmp_path):
    def unavailable(path):
        raise ocr.OcrUnavailable("instale o idioma")

    info = _process(monkeypatch, tmp_path, unavailable)
    assert info.status == "ERRO"
    assert "instale o idioma" in info.mensagem


def test_no_key_never_confirms():
    assert not access_key_confirms("Data de emissão: 01/01/2026", extract_date("01/01/2026"))
    assert not access_key_confirms(Nfse()._v1(), None)


@pytest.mark.skipif(sys.platform != "win32", reason="usa o OCR do Windows")
def test_real_ocr_reads_a_scanned_page(tmp_path):
    from PIL import Image, ImageDraw, ImageFont

    page = Image.new("RGB", (1240, 1754), "white")
    font = ImageFont.truetype("arial.ttf", 30)
    ImageDraw.Draw(page).text((80, 100), "Data de emissão: 15/07/2025", "black", font)
    page.save(tmp_path / "nota.pdf", resolution=150)
    try:
        text = ocr.read_scanned_pdf(tmp_path / "nota.pdf")
    except ocr.OcrUnavailable as error:
        pytest.skip(str(error))
    assert "15/07/2025" in text
