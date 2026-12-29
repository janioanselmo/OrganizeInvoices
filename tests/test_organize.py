"""Tests for the file-handling part (copy, report). No real invoice is used."""

import shutil

import openpyxl
import pandas as pd
import pytest

import OrganizeInvoices as app


@pytest.fixture
def paths(tmp_path, monkeypatch):
    paths = app.Paths.from_base(tmp_path)
    app.ensure_directories(paths)
    # The fake "PDFs" are plain text files.
    monkeypatch.setattr(
        app, "extract_text_from_pdf", lambda p: p.read_text(encoding="utf-8")
    )
    return paths


def run(paths, exit_code=0, **files):
    """Fill Entrada with ``files`` (as if the user had emptied it) and run."""
    shutil.rmtree(paths.input_dir)
    paths.input_dir.mkdir()
    for name, text in files.items():
        (paths.input_dir / f"{name}.pdf").write_text(text, encoding="utf-8")
    assert app.main(["--base", str(paths.base)]) == exit_code


def organized(paths):
    return sorted(p.read_text(encoding="utf-8") for p in paths.output_dir.rglob("*.pdf"))


def test_other_invoice_with_same_name_is_kept(paths):
    run(paths, a="primeira nota sem dados")
    run(paths, b="segunda nota sem dados")
    run(paths, c="terceira nota sem dados")
    assert organized(paths) == [
        "primeira nota sem dados", "segunda nota sem dados", "terceira nota sem dados",
    ]
    assert "Já existia outra nota" in pd.read_excel(paths.excel_report)["mensagem"][0]


def test_same_invoice_is_not_duplicated(paths):
    run(paths, a="mesma nota")
    run(paths, b="mesma nota")
    assert organized(paths) == ["mesma nota"]


def test_failed_copy_leaves_nothing_behind(paths, monkeypatch):
    def broken_copy(src, dst):
        dst.write_text("pela metade", encoding="utf-8")
        raise OSError("disco cheio")

    monkeypatch.setattr(app.shutil, "copy2", broken_copy)
    run(paths, exit_code=1, a="nota")
    assert organized(paths) == []
    assert pd.read_excel(paths.excel_report)["status"][0] == "ERRO"


def test_unlabelled_date_needs_review(paths):
    run(paths, a="Vencimento: 30/04/2024 30/05/2024", b="Emissão: 15/03/2024\nNota Fiscal Nº 4321")
    report = pd.read_excel(paths.excel_report).set_index("arquivo_original")
    assert report["status"]["a.pdf"] == "REVISAR"
    assert report["status"]["b.pdf"] == "OK"


def test_missing_number_needs_review(paths):
    run(paths, a="Emissão: 15/03/2024", b="Emissão: 15/03/2024\nNota Fiscal Nº 4321")
    report = pd.read_excel(paths.excel_report).set_index("arquivo_original")
    assert report["status"]["a.pdf"] == "REVISAR"
    assert "Número da nota não encontrado" in report["mensagem"]["a.pdf"]
    assert report["status"]["b.pdf"] == "OK"


def test_previous_report_is_preserved(paths):
    for name in ("jan", "fev", "mar"):
        run(paths, **{name: f"nota de {name}"})
    reports = list(paths.report_dir.glob("*.xlsx"))
    originals = {pd.read_excel(r)["arquivo_original"][0] for r in reports}
    assert len(reports) == 3
    assert originals == {"jan.pdf", "fev.pdf", "mar.pdf"}
    assert pd.read_excel(paths.excel_report)["arquivo_original"][0] == "mar.pdf"


def test_report_open_in_excel_is_left_alone(paths, monkeypatch):
    run(paths, jan="nota de jan")
    real_rename = app.os.rename

    def rename(src, dst):
        if src == paths.excel_report:
            raise PermissionError("aberto no Excel")
        real_rename(src, dst)

    monkeypatch.setattr(app.os, "rename", rename)
    run(paths, fev="nota de fev")
    assert pd.read_excel(paths.excel_report)["arquivo_original"][0] == "jan.pdf"
    assert len(list(paths.report_dir.glob("*.xlsx"))) == 2


def test_copy_with_dedupe(tmp_path):
    src = tmp_path / "src.pdf"
    src.write_text("AAAA")
    dst = tmp_path / "out" / "n.pdf"
    assert app.copy_with_dedupe(src, dst) == (dst, True)
    assert app.copy_with_dedupe(src, dst.with_name("other.pdf")) == (dst, False)
    src.write_text("BBBB")  # same size and name, other content
    assert app.copy_with_dedupe(src, dst) == (dst.with_name("n-2.pdf"), True)
    assert sorted(p.read_text() for p in dst.parent.iterdir()) == ["AAAA", "BBBB"]


def test_duplicate_in_another_folder_is_found_and_flagged(paths):
    old = paths.output_dir / "2024" / "2024-05" / "errada.pdf"
    old.parent.mkdir(parents=True)
    old.write_text("Emissão: 15/03/2024", encoding="utf-8")
    run(paths, a="Emissão: 15/03/2024")
    assert len(organized(paths)) == 1
    row = pd.read_excel(paths.excel_report).iloc[0]
    assert row["status"] == "REVISAR"
    assert "2024-05" in row["mensagem"] and "2024-03" in row["mensagem"]


def test_each_stored_file_is_hashed_at_most_once(paths, monkeypatch):
    texts = {f"n{i:02d}": f"Emissão: 15/03/2024 nota {i:02d}" for i in range(20)}
    run(paths, **texts)
    calls = []
    real = app.file_md5
    monkeypatch.setattr(app, "file_md5", lambda p: calls.append(p) or real(p))
    run(paths, **texts)
    assert len(organized(paths)) == 20
    assert len(calls) == 40  # before: 20 for the entries + 20 per entry


def test_subfolders_only_when_asked(paths, capsys):
    sub = paths.input_dir / "marco"
    sub.mkdir()
    (sub / "a.PDF").write_text("Emissão: 15/03/2024", encoding="utf-8")
    assert app.main(["--base", str(paths.base)]) == 0
    assert "--recursive" in capsys.readouterr().out
    assert organized(paths) == []
    assert app.main(["--base", str(paths.base), "--recursive"]) == 0
    assert len(organized(paths)) == 1


@pytest.mark.parametrize("output", ["input_dir", "base"])
def test_originals_cannot_be_indexed_as_copies(paths, capsys, output):
    original = paths.input_dir / "a.pdf"
    original.write_text("nota", encoding="utf-8")
    args = ["--base", str(paths.base), "--output", str(getattr(paths, output))]
    assert app.main(args) == 2
    error = capsys.readouterr().err
    assert "--input" in error and "--output" in error
    assert not paths.excel_report.exists()
    assert original.read_text(encoding="utf-8") == "nota"


@pytest.mark.parametrize("report", ["input_dir", "base"])
def test_report_at_or_above_input_keeps_nested_pdfs(paths, report):
    sub = paths.input_dir / "marco"
    sub.mkdir()
    (sub / "a.pdf").write_text("Emissão: 15/03/2024", encoding="utf-8")
    args = ["--base", str(paths.base), "--report", str(getattr(paths, report)), "-r"]
    assert app.main(args) == 0
    assert organized(paths) == ["Emissão: 15/03/2024"]


def test_output_inside_input_is_not_read(paths):
    args = ["--input", str(paths.base), "--output", str(paths.output_dir),
            "--report", str(paths.report_dir), "--recursive"]
    (paths.input_dir / "a.pdf").write_text("Emissão: 15/03/2024", encoding="utf-8")
    (paths.report_dir / "ignorar.pdf").write_text("relatório", encoding="utf-8")
    app.main(args)
    app.main(args)
    assert list(pd.read_excel(paths.excel_report)["arquivo_original"]) == ["a.pdf"]


def test_text_starting_with_equals_is_not_a_formula(paths):
    run(paths, a='Emitente: =HYPERLINK("http://x") \x02LTDA\nEmissão: 15/03/2024')
    sheet = openpyxl.load_workbook(paths.excel_report).active
    cell = next(c for c in sheet[2] if str(c.value).startswith("="))
    assert cell.data_type == "s"
    assert cell.value == '=HYPERLINK("http://x") LTDA'


def test_real_pdf_reading(tmp_path):
    """Synthetic DANFE-like PDF, read by pdfplumber."""
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    base = app.Paths.from_base(tmp_path)
    app.ensure_directories(base)
    pdf = canvas.Canvas(str(base.input_dir / "danfe.pdf"))
    for i, line in enumerate([
        "IDENTIFICAÇÃO DO EMITENTE",
        "FORNECEDOR FICTÍCIO LTDA",
        "NF-e Nº. 000.123.456 SÉRIE 1",
        "INSCRIÇÃO ESTADUAL CNPJ",
        "123456789 11.222.333/0001-81",
        "DESTINATÁRIO / REMETENTE",
        "NOME / RAZÃO SOCIAL CNPJ / CPF DATA DA EMISSÃO",
        "CLIENTE FICTÍCIO SA 11.444.777/0001-61 15/03/2024",
    ]):
        pdf.drawString(40, 800 - 20 * i, line)
    pdf.save()
    assert app.main(["--base", str(tmp_path)]) == 0
    row = pd.read_excel(base.excel_report).iloc[0]
    assert (row["emitente"], row["cnpj"]) == ("FORNECEDOR FICTÍCIO LTDA", "11.222.333/0001-81")
    assert (row["status"], row["data_emissao"]) == ("OK", "2024-03-15")
