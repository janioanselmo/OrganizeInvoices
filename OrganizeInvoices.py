#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Organizador cronológico de notas fiscais em PDF.

Funcionalidades:
- Lê PDFs de uma pasta de entrada (padrão: ``Notas/Entrada`` ao lado do script).
- Extrai texto do PDF.
- Tenta identificar data de emissão, número da nota, emitente e CNPJ.
- Valida o dígito verificador do CNPJ extraído.
- Deduplica por hash MD5 do conteúdo do PDF.
- Gera relatório em Excel.
- Copia os arquivos para pastas por ano/mês.
- Renomeia os arquivos em padrão cronológico.
- Faz append no log de erros (preserva histórico entre execuções).

Uso:
    python OrganizeInvoices.py [--base PATH] [--input PATH] [--output PATH]
                               [--report PATH] [--recursive] [--verbose]

Código de saída: 0 se todas as notas foram processadas, 1 se alguma deu ERRO,
                 2 para argumentos inválidos.

Estrutura padrão (relativa ao script ou a ``--base``):
    Notas/
    ├── Entrada/
    ├── Organizadas/
    └── Relatorios/

As dependências oficiais ficam em ``requirements.txt``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import pdfplumber
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

import ocr
from parsers import (
    access_key_confirms,
    build_new_filename,
    extract_cnpj,
    extract_date_with_confidence,
    extract_emitente,
    extract_invoice_number,
    file_md5,
    is_national_nfse,
)


# =========================
# CAMINHOS PADRÃO
# =========================
def script_dir() -> Path:
    """Pasta onde o script (ou o ``.exe`` empacotado) está.

    PyInstaller define ``sys._MEIPASS`` quando o programa está rodando como
    onefile/onefolder. Mesmo aí, queremos a pasta do executável real, não a
    temporária descompactada — daí o ``sys.executable``.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


DEFAULT_BASE = script_dir() / "Notas"


@dataclass(frozen=True)
class Paths:
    """Conjunto de pastas usado em uma execução."""

    base: Path
    input_dir: Path
    output_dir: Path
    report_dir: Path
    excel_report: Path
    error_log: Path

    @classmethod
    def from_base(cls, base: Path) -> "Paths":
        base = base.resolve()
        report = base / "Relatorios"
        return cls(
            base=base,
            input_dir=base / "Entrada",
            output_dir=base / "Organizadas",
            report_dir=report,
            excel_report=report / "relatorio_notas.xlsx",
            error_log=report / "log_erros.txt",
        )


# =========================
# MODELOS
# =========================
@dataclass
class NotaFiscalInfo:
    """Estrutura com os dados extraídos de um PDF de nota fiscal."""

    arquivo_original: str
    caminho_original: str
    data_emissao: Optional[datetime]
    numero_nota: Optional[str]
    emitente: Optional[str]
    cnpj: Optional[str]
    status: str
    mensagem: str
    nome_novo_arquivo: Optional[str]
    pasta_destino: Optional[str]


# =========================
# UTILITÁRIOS
# =========================
def ensure_directories(paths: Paths) -> None:
    """Cria as pastas necessárias, se não existirem."""
    paths.input_dir.mkdir(parents=True, exist_ok=True)
    paths.output_dir.mkdir(parents=True, exist_ok=True)
    paths.report_dir.mkdir(parents=True, exist_ok=True)


# =========================
# EXTRAÇÃO DE TEXTO
# =========================
def extract_text_from_pdf(pdf_path: Path) -> str:
    """Concatena o texto de todas as páginas do PDF."""
    pages_text = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if is_national_nfse(text):
                # Esse modelo tem espaços estreitos: com a folga padrão, as
                # palavras do nome do prestador saem coladas.
                text = page.extract_text(x_tolerance=1.5) or text
            if text.strip():
                pages_text.append(text)
    return "\n".join(pages_text)


# =========================
# CÓPIA E DEDUPE
# =========================
PARTIAL_MARK = ".parcial"


def move_without_overwrite(src: Path, dst: Path) -> Path:
    """Renomeia ``src`` para ``dst`` sem nunca substituir um arquivo existente.

    Se ``dst`` já existir, usa ``nome-2``, ``nome-3``... Devolve o caminho final.
    """
    attempt = 1
    candidate = dst
    while True:
        if not candidate.exists():
            try:
                os.rename(src, candidate)
                return candidate
            except FileExistsError:
                pass  # criado por outro processo neste instante
        attempt += 1
        candidate = dst.with_name(f"{dst.stem}-{attempt}{dst.suffix}")


class ContentIndex:
    """Acha, em toda a pasta de saída, um arquivo com o mesmo conteúdo.

    Agrupa por tamanho e só calcula o MD5 quando o tamanho coincide; cada
    arquivo é lido no máximo uma vez por execução.
    """

    def __init__(self, folder: Path) -> None:
        self._by_size: dict[int, list[Path]] = {}
        self._hashes: dict[Path, str] = {}
        if folder.exists():
            for path in sorted(folder.rglob("*")):
                if path.is_file() and PARTIAL_MARK not in path.suffixes:
                    self.add(path)

    def add(self, path: Path) -> None:
        self._by_size.setdefault(path.stat().st_size, []).append(path)

    def _md5(self, path: Path) -> str:
        if path not in self._hashes:
            self._hashes[path] = file_md5(path)
        return self._hashes[path]

    def find(self, src: Path, preferred_dir: Path) -> Optional[Path]:
        """Cópia de ``src`` já guardada, de preferência em ``preferred_dir``."""
        candidates = self._by_size.get(src.stat().st_size, [])
        if not candidates:
            return None
        src_hash = file_md5(src)
        same = [p for p in candidates if p.exists() and self._md5(p) == src_hash]
        return min(same, key=lambda p: p.parent != preferred_dir, default=None)


def copy_with_dedupe(
    src: Path, dst: Path, index: Optional[ContentIndex] = None
) -> tuple[Path, bool]:
    """Copia ``src`` para ``dst``, evitando duplicar conteúdo já presente.

    Retorna ``(caminho_final, novo)``. Se um arquivo com o mesmo conteúdo já
    existir no ``index`` (por padrão, só o diretório de destino), devolve o
    caminho dele e ``novo=False`` em vez de criar uma cópia extra. Isso evita
    inchaço quando o operador roda o script duas vezes com os mesmos PDFs na
    ``Entrada``.

    Se o nome de destino já for de outra nota, a cópia recebe um sufixo; nada
    é sobrescrito. A cópia é feita em arquivo temporário e só depois renomeada,
    para uma falha no meio não deixar um PDF incompleto com nome definitivo.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    if index is None:
        index = ContentIndex(dst.parent)
    existing = index.find(src, dst.parent)
    if existing:
        return existing, False
    partial = dst.with_name(f"{dst.stem}.{os.getpid()}{PARTIAL_MARK}{dst.suffix}")
    try:
        shutil.copy2(src, partial)
        final_path = move_without_overwrite(partial, dst)
    finally:
        partial.unlink(missing_ok=True)
    index.add(final_path)
    return final_path, True


# =========================
# PROCESSAMENTO DE UM PDF
# =========================
def process_pdf(
    pdf_path: Path, sequence: int, paths: Paths, index: Optional[ContentIndex] = None
) -> NotaFiscalInfo:
    """Processa um único PDF — extrai dados, copia e registra resultado."""
    try:
        text = extract_text_from_pdf(pdf_path)
        scanned = not text.strip()
        problem = ""
        if scanned:
            try:
                text = ocr.read_scanned_pdf(pdf_path)
            except ocr.OcrUnavailable as error:
                problem = f" Leitura da imagem indisponível: {error}."

        if not text.strip():
            return NotaFiscalInfo(
                arquivo_original=pdf_path.name,
                caminho_original=str(pdf_path.resolve()),
                data_emissao=None,
                numero_nota=None,
                emitente=None,
                cnpj=None,
                status="ERRO",
                mensagem=f"PDF sem texto extraível (provavelmente imagem escaneada).{problem}",
                nome_novo_arquivo=None,
                pasta_destino=None,
            )

        data_emissao, data_confirmada = extract_date_with_confidence(text)
        numero_nota = extract_invoice_number(text)
        cnpj = extract_cnpj(text)
        emitente = extract_emitente(text, cnpj=cnpj)
        # Letra trocada pelo OCR não aparece sozinha: só a chave de acesso, que
        # tem dígito verificador, prova o número, o CNPJ e o mês.
        ocr_confirmed = not scanned or access_key_confirms(text, data_emissao)

        if data_emissao:
            year_month_folder = (
                paths.output_dir
                / str(data_emissao.year)
                / f"{data_emissao.year}-{data_emissao.month:02d}"
            )
        else:
            year_month_folder = paths.output_dir / "SEM_DATA"

        new_filename = build_new_filename(
            data_emissao=data_emissao,
            numero_nota=numero_nota,
            emitente=emitente,
            original_suffix=pdf_path.suffix,
            sequence=sequence,
        )

        final_path, is_new = copy_with_dedupe(
            pdf_path, year_month_folder / new_filename, index
        )
        other_folder = not is_new and final_path.parent != year_month_folder

        if other_folder:
            mensagem = (
                f"Já organizada em outra pasta ({final_path.parent.name}) como "
                f"{final_path.name}; a leitura atual indica {year_month_folder.name}. "
                "Cópia não criada; confira a pasta."
            )
        elif not is_new:
            mensagem = f"Duplicado de {final_path.name}; cópia não criada."
        elif final_path.name != new_filename:
            mensagem = (
                f"Já existia outra nota com o nome {new_filename}; "
                f"gravada como {final_path.name}."
            )
        else:
            mensagem = ""

        if data_confirmada and other_folder:
            status = "REVISAR"
        elif data_confirmada:
            status = "OK"
            mensagem = mensagem or "Arquivo processado com sucesso."
        elif data_emissao:
            status = "REVISAR"
            mensagem = f"Data sem rótulo de emissão; confira a data e a pasta. {mensagem}".strip()
        else:
            status = "REVISAR"
            mensagem = f"Data não identificada automaticamente. {mensagem}".strip()

        if not numero_nota:
            status = "REVISAR"
            mensagem = f"Número da nota não encontrado; confira. {mensagem}".strip()

        if not ocr_confirmed:
            status = "REVISAR"
            mensagem = f"Nota lida da imagem, sem chave de acesso que confirme; confira tudo. {mensagem}"
        elif scanned:
            mensagem = f"Nota lida da imagem e confirmada pela chave de acesso. {mensagem}"

        return NotaFiscalInfo(
            arquivo_original=pdf_path.name,
            caminho_original=str(pdf_path.resolve()),
            data_emissao=data_emissao,
            numero_nota=numero_nota,
            emitente=emitente,
            cnpj=cnpj,
            status=status,
            mensagem=mensagem,
            nome_novo_arquivo=final_path.name,
            pasta_destino=str(final_path.parent.resolve()),
        )

    except Exception as exc:  # pylint: disable=broad-except
        return NotaFiscalInfo(
            arquivo_original=pdf_path.name,
            caminho_original=str(pdf_path.resolve()),
            data_emissao=None,
            numero_nota=None,
            emitente=None,
            cnpj=None,
            status="ERRO",
            mensagem=f"Falha no processamento: {exc}",
            nome_novo_arquivo=None,
            pasta_destino=None,
        )


# =========================
# RELATÓRIOS
# =========================
def _records_from_items(items: list[NotaFiscalInfo]) -> list[dict]:
    records = [
        {
            "arquivo_original": item.arquivo_original,
            "caminho_original": item.caminho_original,
            "data_emissao": (
                item.data_emissao.strftime("%Y-%m-%d") if item.data_emissao else None
            ),
            "numero_nota": item.numero_nota,
            "emitente": item.emitente,
            "cnpj": item.cnpj,
            "status": item.status,
            "mensagem": item.mensagem,
            "nome_novo_arquivo": item.nome_novo_arquivo,
            "pasta_destino": item.pasta_destino,
        }
        for item in items
    ]
    # Caracteres de controle vindos do PDF fariam o openpyxl recusar a planilha.
    return [
        {
            key: ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value
            for key, value in record.items()
        }
        for record in records
    ]


def _dated_name(path: Path, when: datetime) -> Path:
    return path.with_name(f"{path.stem}_{when:%Y%m%d_%H%M%S}{path.suffix}")


def generate_excel_report(items: list[NotaFiscalInfo], paths: Paths) -> Path:
    """Grava o relatório em Excel, sem apagar o da execução anterior.

    O relatório anterior é renomeado com a data e a hora em que foi gravado. Se
    ele estiver aberto, fica como está, o novo é salvo com timestamp e a função
    mostra o caminho efetivo.
    """
    df = pd.DataFrame(_records_from_items(items))
    if not df.empty:
        df = df.sort_values(
            by=["data_emissao", "arquivo_original"],
            ascending=[True, True],
            na_position="last",
        )

    target = paths.excel_report
    partial = target.with_name(f"{target.stem}{PARTIAL_MARK}{target.suffix}")
    with pd.ExcelWriter(partial, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="NotasOrganizadas")
        # Texto tirado do PDF que começa com "=" fica como texto, não fórmula.
        for row in writer.sheets["NotasOrganizadas"].iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    cell.data_type = "s"

    try:
        if target.exists():
            saved_at = datetime.fromtimestamp(target.stat().st_mtime)
            move_without_overwrite(target, _dated_name(target, saved_at))
        return move_without_overwrite(partial, target)
    except PermissionError:
        fallback = move_without_overwrite(partial, _dated_name(target, datetime.now()))
        print(
            f"\nAtenção: '{target.name}' está aberto em outro programa. "
            f"Salvei o relatório em '{fallback.name}'.",
            file=sys.stderr,
        )
        return fallback


def append_error_log(items: list[NotaFiscalInfo], paths: Paths) -> None:
    """Append no log de erros (preserva histórico entre execuções)."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "",
        "=" * 80,
        f"Execução em: {now_str}",
        "=" * 80,
    ]

    flagged = [item for item in items if item.status in {"ERRO", "REVISAR"}]
    if not flagged:
        lines.append("Nenhum arquivo precisou de revisão nesta execução.")
    else:
        for item in flagged:
            lines.append(f"Arquivo: {item.arquivo_original}")
            lines.append(f"Status: {item.status}")
            lines.append(f"Mensagem: {item.mensagem}")
            lines.append(f"Caminho: {item.caminho_original}")
            lines.append("-" * 80)

    with paths.error_log.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


# =========================
# CLI
# =========================
def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="OrganizeInvoices",
        description="Organiza PDFs de notas fiscais por data de emissão.",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=DEFAULT_BASE,
        help=f"Pasta base que contém Entrada/Organizadas/Relatorios (padrão: {DEFAULT_BASE}).",
    )
    parser.add_argument("--input", type=Path, default=None, help="Sobrescreve a pasta de entrada.")
    parser.add_argument("--output", type=Path, default=None, help="Sobrescreve a pasta de saída.")
    parser.add_argument("--report", type=Path, default=None, help="Sobrescreve a pasta de relatórios.")
    parser.add_argument(
        "--recursive", "-r", action="store_true", help="Lê também as subpastas da entrada."
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="Mostra detalhes por arquivo.")
    return parser.parse_args(argv)


def _paths_from_args(args: argparse.Namespace) -> Paths:
    paths = Paths.from_base(args.base)
    if args.input or args.output or args.report:
        report = (args.report or paths.report_dir).resolve()
        return Paths(
            base=paths.base,
            input_dir=(args.input or paths.input_dir).resolve(),
            output_dir=(args.output or paths.output_dir).resolve(),
            report_dir=report,
            excel_report=report / paths.excel_report.name,
            error_log=report / paths.error_log.name,
        )
    return paths


def find_pdfs(paths: Paths) -> tuple[list[Path], list[Path]]:
    """PDFs da entrada: ``(no primeiro nível, em subpastas)``.

    Ignora as pastas de saída e de relatórios quando são subpastas da entrada.
    """
    excluded = {
        folder for folder in (paths.output_dir, paths.report_dir)
        if paths.input_dir in folder.parents
    }
    top, nested = [], []
    for path in sorted(paths.input_dir.rglob("*")):
        if path.suffix.lower() != ".pdf" or not path.is_file():
            continue
        if path.parent == paths.input_dir:
            top.append(path)
        elif excluded.isdisjoint(path.parents):
            nested.append(path)
    return top, nested


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    paths = _paths_from_args(args)
    # O índice de duplicados varre toda a saída, inclusive as subpastas.
    input_dir, output_dir = paths.input_dir.resolve(), paths.output_dir.resolve()
    if output_dir == input_dir or output_dir in input_dir.parents:
        print(
            "A pasta de entrada (--input) deve ficar fora da pasta de saída (--output). "
            "Escolha outra saída, por exemplo uma subpasta Organizadas na entrada.",
            file=sys.stderr,
        )
        return 2
    ensure_directories(paths)

    pdf_files, nested = find_pdfs(paths)
    if args.recursive:
        pdf_files += nested
    elif nested:
        print(f"Aviso: {len(nested)} PDF(s) em subpastas não serão lidos; use --recursive.")

    if not pdf_files:
        print(f"Nenhum PDF encontrado em: {paths.input_dir}")
        print("Coloque os arquivos PDF dentro da pasta de entrada e execute novamente.")
        return 0

    print(f"Encontrados {len(pdf_files)} arquivos PDF.")
    print(f"Pasta base: {paths.base}")
    print("Processando...\n")

    index = ContentIndex(paths.output_dir)
    results: list[NotaFiscalInfo] = []
    for idx, pdf_file in enumerate(pdf_files, start=1):
        result = process_pdf(pdf_file, sequence=idx, paths=paths, index=index)
        results.append(result)
        if args.verbose:
            print(f"[{idx:03d}/{len(pdf_files):03d}] {pdf_file.name} -> {result.status} | {result.mensagem}")
        else:
            print(f"[{idx:03d}/{len(pdf_files):03d}] {pdf_file.name} -> {result.status}")

    excel_path = generate_excel_report(results, paths)
    append_error_log(results, paths)

    total_ok = sum(1 for item in results if item.status == "OK")
    total_revisar = sum(1 for item in results if item.status == "REVISAR")
    total_error = sum(1 for item in results if item.status == "ERRO")

    print("\nProcessamento concluído.")
    print(f"OK:      {total_ok}")
    print(f"REVISAR: {total_revisar}")
    print(f"ERRO:    {total_error}")
    print(f"Relatório Excel: {excel_path}")
    print(f"Log:             {paths.error_log}")
    return 1 if total_error else 0


if __name__ == "__main__":
    sys.exit(main())
