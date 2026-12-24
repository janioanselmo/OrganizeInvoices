"""Leitura de notas em imagem com o OCR que já vem no Windows 10 e 11.

Tudo roda no computador: nenhuma nota é enviada para a internet.
"""

import asyncio
import re
from pathlib import Path

SCALE = 3  # 216 pontos por polegada: letra miúda de nota sai legível
LANGUAGE = "pt-BR"


class OcrUnavailable(Exception):
    """O computador não tem o OCR do Windows ou o idioma português."""


def _engine():
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
    except ImportError as error:
        raise OcrUnavailable("OCR disponível só no Windows 10 ou mais novo") from error
    engine = OcrEngine.try_create_from_language(Language(LANGUAGE))
    if engine is None:
        raise OcrUnavailable("instale o idioma Português (Brasil) no Windows")
    return engine


async def _words(engine, image) -> list[tuple[float, float, float, str]]:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter

    writer = DataWriter()
    writer.write_bytes(image.convert("L").tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.GRAY8, image.width, image.height
    )
    result = await engine.recognize_async(bitmap)
    return [
        (box.x, box.y, box.height, word.text)
        for line in result.lines for word in line.words
        for box in [word.bounding_rect]
    ]


def join_rows(words: list[tuple[float, float, float, str]]) -> str:
    """Junta as palavras ``(x, y, altura, texto)`` em linhas, como no papel.

    O OCR devolve uma coluna de cada vez; o resto do programa espera a linha
    inteira, da esquerda para a direita.
    """
    rows: list[list] = []  # [centro, altura, palavras]
    for x, y, height, text in sorted(words, key=lambda w: w[1] + w[2] / 2):
        center = y + height / 2
        if rows and center - rows[-1][0] <= 0.5 * max(height, rows[-1][1]):
            rows[-1][2].append((x, text))
        else:
            rows.append([center, height, [(x, text)]])
    lines = (" ".join(text for _, text in sorted(row[2])) for row in rows)
    # A barra estreita entre palavras é lida como a letra I.
    return "\n".join(re.sub(r"(?<=\w) [Il1|] (?=(?:Nome|CPF|NIF)\b)", " / ", line) for line in lines)


def read_scanned_pdf(pdf_path: Path) -> str:
    """Texto de um PDF em imagem. Lança ``OcrUnavailable`` se não houver OCR."""
    import pypdfium2

    engine = _engine()
    pages = []
    with pypdfium2.PdfDocument(pdf_path) as pdf:
        for page in pdf:
            width, height = page.get_size()
            limit = type(engine).max_image_dimension / max(width, height)
            image = page.render(scale=min(SCALE, limit)).to_pil()
            pages.append(join_rows(asyncio.run(_words(engine, image))))
    return "\n".join(text for text in pages if text.strip())
