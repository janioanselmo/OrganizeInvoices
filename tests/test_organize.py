"""Tests for the file-handling part (copy, report). No real invoice is used."""

import shutil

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


def run(paths, **files):
    """Fill Entrada with ``files`` (as if the user had emptied it) and run."""
    shutil.rmtree(paths.input_dir)
    paths.input_dir.mkdir()
    for name, text in files.items():
        (paths.input_dir / f"{name}.pdf").write_text(text, encoding="utf-8")
    assert app.main(["--base", str(paths.base)]) == 0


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
    run(paths, a="nota")
    assert organized(paths) == []
    assert pd.read_excel(paths.excel_report)["status"][0] == "ERRO"


def test_unlabelled_date_needs_review(paths):
    run(paths, a="Vencimento: 30/04/2024 30/05/2024", b="Emissão: 15/03/2024")
    report = pd.read_excel(paths.excel_report).set_index("arquivo_original")
    assert report["status"]["a.pdf"] == "REVISAR"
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
