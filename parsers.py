"""Pure parsers used by OrganizeInvoices.

This module has zero runtime dependencies (no ``pandas``, no ``pdfplumber``)
so the parser logic can be smoke-tested in isolation. Anything that reads a
PDF, writes Excel or touches the filesystem with side effects stays in
``OrganizeInvoices.py``.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Optional


# =========================
# FILENAME
# =========================
def sanitize_filename(text: str) -> str:
    """Remove caracteres problemáticos e limita o tamanho do nome do arquivo."""
    text = re.sub(r"[^\w\s\-\.]", "", text, flags=re.UNICODE)
    text = re.sub(r"\s+", "_", text.strip())
    return text[:80] if text else "SEM_NOME"


def build_new_filename(
    data_emissao: Optional[datetime],
    numero_nota: Optional[str],
    emitente: Optional[str],
    original_suffix: str,
    sequence: int,
) -> str:
    """Monta o nome padronizado do arquivo de destino."""
    date_part = data_emissao.strftime("%Y-%m-%d") if data_emissao else "SEM_DATA"
    invoice_part = sanitize_filename(numero_nota or "SEM_NUMERO")
    emitente_part = sanitize_filename(emitente or "SEM_EMITENTE")
    return (
        f"{date_part}_NF_{invoice_part}_{emitente_part}_{sequence:03d}"
        f"{original_suffix.lower()}"
    )


# =========================
# HASH
# =========================
def file_md5(path: Path, chunk: int = 1024 * 1024) -> str:
    """Hash MD5 do conteúdo (usado para dedupe)."""
    digest = hashlib.md5()  # noqa: S324 — dedupe only, not security
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


# =========================
# DATAS
# =========================
_DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d")
_MIN_PLAUSIBLE_YEAR = 1990
# Year must be 4 digits to avoid greedy-alternation trap: `(?:\d{2}|\d{4})`
# stops at 2 digits because regex `|` prefers the leftmost branch, so
# "02/02/2024" used to capture "02/02/20" and then parse_date failed.
_DATE_RE = (
    r"([0-3]?\d[\/\-\.][0-1]?\d[\/\-\.]\d{4}|\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2})"
)


def parse_date(date_str: str) -> Optional[datetime]:
    """Converte string em ``datetime`` aceitando os formatos comuns.

    Datas claramente implausíveis (ano < 1990 ou mais de 1 ano no futuro) são
    rejeitadas para reduzir falso-positivo de números aleatórios no PDF.
    """
    date_str = date_str.strip()
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(date_str, fmt)
        except ValueError:
            continue
        if parsed.year < _MIN_PLAUSIBLE_YEAR:
            return None
        if parsed.year > datetime.now().year + 1:
            return None
        return parsed
    return None


# Cabeçalho de tabela do DANFE: o rótulo fica em uma linha e o valor na seguinte.
_EMISSION_HEADER_RE = re.compile(r"data\s+(?:d[ae]\s+)?emiss[aã]o", re.IGNORECASE)
_OTHER_DATE_LABEL_RE = re.compile(
    r"vencimento|pagamento|validade|impress[aã]o|recebimento|sa[ií]da|entrada",
    re.IGNORECASE,
)
# Sem rótulo, exige que a data não seja pedaço de um número maior.
_ISOLATED_DATE_RE = rf"(?<!\d){_DATE_RE}(?!\d)"


def _date_below_header(text: str) -> Optional[datetime]:
    """Data na linha logo abaixo do cabeçalho "DATA DA EMISSÃO" (DANFE).

    Só vale quando não há dúvida: o cabeçalho não traz outro rótulo de data e a
    linha de baixo tem uma única data. O cabeçalho pode ocupar duas linhas: uma
    linha sem números e sem outro rótulo de data entre os dois é pulada.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for index, header in enumerate(lines[:-1]):
        if not _EMISSION_HEADER_RE.search(header) or _OTHER_DATE_LABEL_RE.search(header):
            continue
        below = lines[index + 1]
        if (
            index + 2 < len(lines)
            and not re.search(r"\d", below)
            and not _OTHER_DATE_LABEL_RE.search(below)
        ):
            below = lines[index + 2]
        found = re.findall(_ISOLATED_DATE_RE, below)
        if len(found) == 1:
            parsed = parse_date(found[0])
            if parsed:
                return parsed
    return None


_DATE_COLUMN_RE = re.compile(
    rf"(?P<issue>emiss[aã]o)|compet[eê]ncia|{_OTHER_DATE_LABEL_RE.pattern}", re.IGNORECASE
)


def _date_by_column(text: str) -> tuple[Optional[datetime], bool]:
    """Data de emissão numa tabela com mais de um título de data, e se a tabela existe.

    ``VENCIMENTO EMISSÃO`` sobre ``10/05/2024 12/04/2024``: a data certa é a da
    mesma posição do título, e não a primeira. Os títulos podem estar numa linha
    só, com as datas nela ou abaixo, ou um em cada linha. Com números diferentes
    de títulos e de datas não há como saber: devolve ``(None, True)``.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    labels: list[bool] = []
    for index, line in enumerate(lines):
        first = re.search(_ISOLATED_DATE_RE, line)
        header = line[: first.start()] if first else line
        found = [bool(match.group("issue")) for match in _DATE_COLUMN_RE.finditer(header)]
        # Títulos um em cada linha: só linhas curtas, para não juntar frases.
        labels = (labels if len(line.split()) <= 4 and not first else []) + found
        if not found or True not in labels or len(labels) < 2:
            labels = labels if found else []
            continue

        dates = re.findall(_ISOLATED_DATE_RE, line)
        if len(dates) == 1:
            labels = []
            continue  # rótulo e data juntos: não é tabela
        for below in lines[index + 1:]:
            row = re.findall(_ISOLATED_DATE_RE, below)
            if not row or len(dates) >= len(labels):
                break
            dates += row
        if dates:
            if len(dates) != len(labels) or labels.count(True) != 1:
                return None, True
            return parse_date(dates[labels.index(True)]), True
    return None, False


def extract_date_with_confidence(text: str) -> tuple[Optional[datetime], bool]:
    """Extrai a data de emissão e diz se ela veio de um rótulo de emissão.

    1. Padrões explícitos de "data de emissão" / "emissão" / "dt. emissão"
       ganham prioridade absoluta; depois, a linha abaixo do cabeçalho
       "DATA DA EMISSÃO". Nesses casos devolve ``(data, True)``.
    2. No fallback genérico, **rejeita** datas próximas a labels como
       "vencimento", "pagamento", "validade", "impressão" ou "recebimento" —
       evita tratar vencimento como emissão. A data devolvida é só um palpite:
       ``(data, False)``, e a nota precisa de revisão.
    """
    if is_national_nfse(text):
        issued = _nfse_date(text)
        if issued:
            return issued, True

    normalized = " ".join(text.split())

    priority_patterns = [
        rf"data\s+de\s+emiss[aã]o[:\s]*{_DATE_RE}",
        rf"emiss[aã]o[:\s]*{_DATE_RE}",
        rf"dt\.?\s*emiss[aã]o[:\s]*{_DATE_RE}",
        rf"data\s+da\s+emiss[aã]o[:\s]*{_DATE_RE}",
    ]
    # Rótulo e data na mesma linha, sem outro título de data esperando a sua.
    for line in text.splitlines():
        match = re.search(rf"emiss[aã]o[:\s]*{_DATE_RE}", line, flags=re.IGNORECASE)
        parsed = parse_date(match.group(1)) if match else None
        if parsed:
            before = re.split(_DATE_RE, line[: match.start()])[-1]
            if not _DATE_COLUMN_RE.search(before) or not re.search(_ISOLATED_DATE_RE, line[match.end():]):
                return parsed, True

    parsed, table = _date_by_column(text)
    if parsed:
        return parsed, True

    if not table:
        for pattern in priority_patterns:
            match = re.search(pattern, normalized, flags=re.IGNORECASE)
            if match:
                parsed = parse_date(match.group(1))
                if parsed:
                    return parsed, True

        parsed = _date_below_header(text)
        if parsed:
            return parsed, True

    bad_label = re.compile(
        r"(vencimento|pagamento|validade|impress[aã]o|recebimento)[:\s]*$",
        re.IGNORECASE,
    )
    for match in re.finditer(_ISOLATED_DATE_RE, normalized):
        prefix = normalized[max(0, match.start() - 20): match.start()]
        if bad_label.search(prefix):
            continue
        parsed = parse_date(match.group(1))
        if parsed:
            return parsed, False
    return None, False


def extract_date(text: str) -> Optional[datetime]:
    """Só a data de ``extract_date_with_confidence``."""
    return extract_date_with_confidence(text)[0]


# =========================
# NFS-e NACIONAL (DANFSe)
# =========================
_NFSE_KEY_RE = re.compile(r"(?<!\d)\d{50}(?!\d)")
_NFSE_VALUES_RE = re.compile(rf"^(\d{{1,13}})\s+{_DATE_RE}\s+{_DATE_RE}(?:\s|\d|$)")
_NFSE_CITY_RE = re.compile(r"munic[ií]pio\s*(?:de|:)\s*(.+?)\s*[-/]\s*[A-Z]{2}\b", re.IGNORECASE)


def _nfse_key(text: str) -> Optional[str]:
    """Chave de acesso válida (50 dígitos) da NFS-e nacional.

    Posições: município (7), ambiente (1), tipo de inscrição (1), inscrição do
    prestador (14), número (13), ano e mês (4), código (9) e dígito verificador.
    """
    for match in _NFSE_KEY_RE.finditer(text):
        key = match.group(0)
        weights = [2 + i % 8 for i in range(49)]
        rest = sum(int(d) * w for d, w in zip(reversed(key[:49]), weights)) % 11
        if 1 <= int(key[38:40]) <= 12 and int(key[49]) == (0 if rest < 2 else 11 - rest):
            return key
    return None


def is_national_nfse(text: str) -> bool:
    """Diz se o texto é de uma NFS-e do modelo nacional."""
    return _nfse_key(text) is not None


def _nfse_date(text: str) -> Optional[datetime]:
    """Data de emissão: a segunda data da linha "número, competência, emissão"."""
    number = _nfse_key(text)[23:36].lstrip("0")
    for line in text.splitlines():
        match = _NFSE_VALUES_RE.match(line.strip())
        if match and match.group(1).lstrip("0") == number:
            return parse_date(match.group(3))
    return None


def _nfse_issuer(text: str) -> Optional[str]:
    """Nome do prestador: o primeiro abaixo de "Nome / Nome Empresarial"."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for header, below in zip(lines, lines[1:]):
        label = re.sub(r"\s", "", header).lower()
        if label.startswith("tomador"):
            return None
        if not label.startswith("nome/nomeempresarial"):
            continue
        # Na mesma linha vem o e-mail (v1.0) ou "Município / UF" (v2.0).
        name = re.sub(r"\s+(?:\S+@\S+|-)$", "", below)
        name, city_state = re.subn(r"\s*/\s*[A-Z]{2}\s+\d.*$", "", name)
        city = _NFSE_CITY_RE.search("\n".join(lines[:4]))
        if city_state and city and name.lower().endswith(" " + city.group(1).lower()):
            name = name[: -len(city.group(1))]
        return _clean_name(name)
    return None


# =========================
# NÚMERO DA NOTA
# =========================
_ACCESS_KEY_RE = re.compile(r"(?<!\d)\d{4}(?:[ .]?\d{4}){10}(?!\d)")
_NUMBER_VALUE = r"\s*[:\-]?\s*([0-9][0-9\.\-\/]{0,19})"
# "nº", "n°", "no", "n.º", com ou sem ponto no fim ("Nº.").
_NUMBER_LABEL = r"n(?:\.?[ºo°])?\.?"
_ADDRESS_BEFORE_RE = re.compile(
    r"\b(?:rua|av|avenida|rod|rodovia|travessa|alameda|pra[cç]a|estrada|"
    r"endere[cç]o|logradouro)\b(?!.*\b(?:nota|nf|danfe)\b)",
    re.IGNORECASE,
)
# "RPS Nº 5678": número de outro documento, citado na nota.
_OTHER_DOCUMENT_BEFORE_RE = re.compile(
    r"\b(?:rps|recibos?|pedidos?|contratos?|ordem|ordens)\b"
    r"(?!.*\b(?:nota|nfs?-?e?|danfe)\b)",
    re.IGNORECASE,
)
_NUMBER_TITLE_RE = re.compile(
    r"n[uú]mero\s+da\s+nota(?:\s+fiscal)?(?:\s+eletr[oô]nica)?", re.IGNORECASE
)
_DATE_TITLE_RE = re.compile(
    r"\b(?:data|hora|d[ae]|e|emiss[aã]o|compet[eê]ncia|vencimento)\b", re.IGNORECASE
)
_TIME_RE = r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)"
# O primeiro título diz o que é o documento: um DACTE cita as notas da carga.
_DOCUMENT_TITLE_RE = re.compile(
    r"(?P<cte>\bDACTE\b|documento\s+auxiliar\s+do\s+conhecimento)|"
    r"\bDANFE\b|documento\s+auxiliar\s+da\s+nota",
    re.IGNORECASE,
)


def _is_cte(text: str) -> bool:
    """Diz se o texto é de um conhecimento de transporte (DACTE)."""
    title = _DOCUMENT_TITLE_RE.search(text)
    return bool(title and title.group("cte"))


def _valid_access_key(normalized: str) -> Optional[str]:
    """Primeira chave de acesso válida do texto (só os 44 dígitos).

    Confere modelo, mês, CNPJ do emitente e dígito verificador, para não
    confundir a chave com código de barras de boleto. Os modelos são 55 e 65; num
    conhecimento de transporte, 57 e 67, porque as chaves 55 são das notas da carga.
    """
    models = ("57", "67") if _is_cte(normalized) else ("55", "65")
    for match in _ACCESS_KEY_RE.finditer(normalized):
        key = re.sub(r"\D", "", match.group(0))
        weights = [2 + i % 8 for i in range(43)]
        rest = sum(int(d) * w for d, w in zip(reversed(key[:43]), weights)) % 11
        check = 0 if rest < 2 else 11 - rest
        if (
            key[20:22] in models
            and 1 <= int(key[4:6]) <= 12
            and _validate_cnpj_digits(key[6:20])
            and int(key[43]) == check
        ):
            return key
    return None


def _number_from_access_key(normalized: str) -> Optional[str]:
    """Número da nota contido na chave de acesso."""
    key = _valid_access_key(normalized)
    if not key:
        return None
    number = key[25:34]
    return f"{number[:3]}.{number[3:6]}.{number[6:]}"


def extract_invoice_number(text: str) -> Optional[str]:
    """Extrai o número da nota fiscal.

    Padrões priorizam termos típicos de DANFE/NF-e antes de cair em "número"
    genérico (que casaria com telefone, CEP etc.). Se houver chave de acesso e
    o número impresso não combinar com ela, vale o da chave. Conhecimento de
    transporte sem a própria chave devolve ``None``: o "NF-e nº" impresso é da carga.
    """
    nfse_key = _nfse_key(text)
    if nfse_key:
        return nfse_key[23:36].lstrip("0") or None

    normalized = " ".join(text.split())

    from_key = _number_from_access_key(normalized)
    if _is_cte(normalized):
        return from_key

    printed = _number_below_title(text) or _printed_invoice_number(normalized)
    if from_key and (
        not printed or re.sub(r"\D", "", printed).lstrip("0")
        != re.sub(r"\D", "", from_key).lstrip("0")
    ):
        return from_key
    return printed


def _number_below_title(text: str) -> Optional[str]:
    """Número na linha abaixo de "Número da Nota", com ou sem a data ao lado.

    Só vale quando não há dúvida: fora datas, o cabeçalho não traz outro título e
    a linha de baixo tem um único número.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for header, below in zip(lines, lines[1:]):
        others, found = _NUMBER_TITLE_RE.subn(" ", header)
        if found != 1 or re.search(r"\w", _DATE_TITLE_RE.sub(" ", others)):
            continue
        value = re.sub(rf"{_ISOLATED_DATE_RE}|{_TIME_RE}", " ", below).strip()
        if re.fullmatch(r"[0-9][0-9\.\-\/]{0,19}", value):
            return value.strip(" .-/")
    return None


def _printed_invoice_number(normalized: str) -> Optional[str]:
    """Número da nota conforme os rótulos impressos no documento."""
    patterns = [
        rf"nf[\-\s]?e?\s+{_NUMBER_LABEL}{_NUMBER_VALUE}",
        rf"nfc[\-\s]?e?\s+{_NUMBER_LABEL}{_NUMBER_VALUE}",
        rf"nota\s+fiscal(?:\s+eletr[oô]nica)?\s*{_NUMBER_LABEL}{_NUMBER_VALUE}",
        # Aceita letras ("AB-123/4"), mas exige um dígito: não captura a
        # palavra seguinte ao rótulo.
        r"n[uú]mero\s+da\s+nota(?:\s+fiscal)?[:\s]*(?=[A-Z\-\/\.]*[0-9])([A-Z0-9\-\/\.]{1,20})",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized, flags=re.IGNORECASE)
        if match:
            value = match.group(1).strip(" .-/")
            if value and not re.fullmatch(_DATE_RE, value):
                return value

    # Rótulo genérico: "nº" isolado (não o fim de "ano" nem a palavra "no"), fora
    # de endereço e que não seja o de um RPS, recibo, pedido, contrato ou ordem.
    for match in re.finditer(
        r"(?<!\w)(?:[nN]\.?[º°]\.?|N[oO]\.?|no\.)\s*[:\-]?\s*([0-9][0-9\.\-\/]{1,19})",
        normalized,
    ):
        before = normalized[max(0, match.start() - 60): match.start()]
        if _ADDRESS_BEFORE_RE.search(before) or _OTHER_DOCUMENT_BEFORE_RE.search(before):
            continue
        value = match.group(1).strip(" .-/")
        if value:
            return value
    return None


# =========================
# CNPJ
# =========================
def _validate_cnpj_digits(digits: str) -> bool:
    """Valida CNPJ pelo dígito verificador (padrão Receita Federal)."""
    if len(digits) != 14 or len(set(digits)) == 1:
        return False

    def calc(slice_: str, weights: list[int]) -> int:
        total = sum(int(d) * w for d, w in zip(slice_, weights))
        rest = total % 11
        return 0 if rest < 2 else 11 - rest

    first = calc(digits[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    second = calc(digits[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return digits[-2:] == f"{first}{second}"


def _format_cnpj(digits: str) -> str:
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def access_key_confirms(text: str, issued: Optional[datetime]) -> bool:
    """Diz se há chave de acesso válida e se o mês dela é o da emissão."""
    nfse_key = _nfse_key(text)
    key = _valid_access_key(" ".join(text.split()))
    year_month = nfse_key[36:40] if nfse_key else key[2:6] if key else None
    return issued is not None and year_month == issued.strftime("%y%m")


def extract_cnpj(text: str) -> Optional[str]:
    """Retorna o CNPJ do emitente: o da chave de acesso ou o primeiro **válido**.

    A chave de acesso traz o CNPJ de quem emitiu; sem ela, vale o primeiro CNPJ
    fora do quadro do destinatário e, se não houver, o primeiro do texto.
    Exceção: séries 890 a 899 são notas avulsas, em que a chave traz o CNPJ do
    fisco.

    Antes a função aceitava qualquer sequência de 14 dígitos, gerando falso
    positivo em códigos de barras de boleto. Agora o dígito verificador é
    sempre conferido. O formato com pontuação é mantido na saída.
    """
    nfse_key = _nfse_key(text)
    if nfse_key and _validate_cnpj_digits(nfse_key[9:23]):
        return _format_cnpj(nfse_key[9:23])

    key = _valid_access_key(" ".join(text.split()))
    if key and not 890 <= int(key[22:25]) <= 899:
        return _format_cnpj(key[6:20])

    lines = [line.strip() for line in text.splitlines()]
    issuer_lines = [line for line, recipient in zip(lines, _recipient_lines(lines)) if not recipient]
    return _first_valid_cnpj("\n".join(issuer_lines)) or _first_valid_cnpj(text)


def _first_valid_cnpj(text: str) -> Optional[str]:
    for match in re.finditer(
        r"\b(\d{2})\.(\d{3})\.(\d{3})/(\d{4})-(\d{2})\b", text
    ):
        digits = "".join(match.groups())
        if _validate_cnpj_digits(digits):
            return match.group(0)

    for match in re.finditer(r"\b(\d{14})\b", text):
        digits = match.group(1)
        if _validate_cnpj_digits(digits):
            return _format_cnpj(digits)
    return None


# =========================
# EMITENTE
# =========================
# Rótulos e títulos que não fazem parte de um nome: o texto é cortado neles.
_NOT_A_NAME_RE = re.compile(
    r"\b(?:cnpj|cpf|data\s+d[ae]\s+(?:emiss|sa[ií]da|entrada)|inscri[cç][aã]o|insc\.|"
    r"endere[cç]o|bairro|cep|munic[ií]pio|telefone|fone\s*[:/(\d]|danfe|documento\s+auxiliar|"
    r"nota\s+fiscal|nf-?e\b|natureza\s+da|protocolo|chave\s+de\s+acesso|destinat[aá]rio|"
    r"valor\s+total|s[eé]rie\b|folha\b)|\bn[º°]|\d{2}\.\d{3}\.\d{3}/|(?<!\d)\d{14}(?!\d)",
    re.IGNORECASE,
)
_OPERATION_RE = re.compile(
    r"^(?:venda|remessa|devolu[cç][aã]o|transfer[eê]ncia|bonifica[cç][aã]o|presta[cç][aã]o)\b",
    re.IGNORECASE,
)
# Título de quadro, no começo da linha.
_SECTION_PREFIX = r"^(?:dados\s+d[oa]s?\s+|identifica[cç][aã]o\s+d[oa]\s+|nome\s+d[oa]\s+)?"
_RECIPIENT_SECTION_RE = re.compile(
    _SECTION_PREFIX + r"(?:destinat[aá]rio|tomador|cliente|sacado|comprador|transportador)",
    re.IGNORECASE,
)
_ISSUER_SECTION_RE = re.compile(
    _SECTION_PREFIX + r"(?:emitente|prestador|fornecedor)", re.IGNORECASE
)
_ISSUER_TITLE_RE = re.compile(
    r"^(?:dados|identifica[cç][aã]o)\s+do\s+emitente\b", re.IGNORECASE
)
_COMPANY_LABEL_RE = re.compile(r"raz[aã]o\s+social[:\s]*(.*)", re.IGNORECASE)
_DANFE_RECIPIENT_HEADER_RE = re.compile(
    r"raz[aã]o\s+social.*(?:data\s+d[ae]\s+emiss)", re.IGNORECASE
)
# Canhoto do DANFE. Exige "os produtos...", para não confundir com recibo
# ("Recebemos de FULANO a importância de..."), em que o nome é o do pagador.
_RECEIPT_STUB_RE = re.compile(
    r"recebemos\s+d[ea]\s+(.{3,100}?)[\s,]+(?:os|as)\s+"
    r"(?:produtos|mercadorias|servi[cç]os)\b",
    re.IGNORECASE,
)


def _clean_name(value: str) -> Optional[str]:
    """Nome sem os rótulos vizinhos, ou ``None`` se não sobrar um nome."""
    value = value.strip(" :-/|")
    label = _NOT_A_NAME_RE.search(value)
    if label:
        value = value[: label.start()].strip(" :-/|,")
    if len(re.findall(r"[^\W\d_]", value)) < 3 or _OPERATION_RE.match(value):
        return None
    return value


def _recipient_lines(lines: list[str]) -> list[bool]:
    """Diz, para cada linha, se ela está no quadro do destinatário (ou tomador)."""
    flags = []
    recipient = False
    for line in lines:
        if _RECIPIENT_SECTION_RE.search(line) or _DANFE_RECIPIENT_HEADER_RE.search(line):
            recipient = True
        elif _ISSUER_SECTION_RE.search(line):
            recipient = False
        flags.append(recipient)
    return flags


def extract_emitente(text: str, cnpj: Optional[str] = None) -> Optional[str]:
    """Tenta identificar o nome do emitente, sem usar o quadro do destinatário.

    1. Canhoto do DANFE: "Recebemos de NOME os produtos...".
    2. Rótulos explícitos ("razão social", "emitente", "fornecedor"), com o nome
       na mesma linha ou, no quadro "Identificação do emitente", na linha de baixo.
    3. Se não achar, e um ``cnpj`` for fornecido, o nome na linha do CNPJ (com ou
       sem pontuação) ou nas 3 linhas acima dela.
    """
    if is_national_nfse(text):
        return _nfse_issuer(text)

    stub = _RECEIPT_STUB_RE.search(" ".join(text.split()))
    if stub:
        name = _clean_name(stub.group(1))
        if name:
            return name

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    recipient = _recipient_lines(lines)

    for index, line in enumerate(lines[:80]):
        below = lines[index + 1] if index + 1 < len(lines) else ""
        if recipient[index]:
            continue
        company = _COMPANY_LABEL_RE.search(line)
        if company:
            name = _clean_name(company.group(1))
            if name:
                return name
        elif _ISSUER_TITLE_RE.search(line):
            name = _clean_name(below)
            if name and not _COMPANY_LABEL_RE.search(below):
                return name
        else:
            # "Fornecedor" sem dois-pontos pode ser parte do próprio nome.
            match = re.search(
                r"\b(?:emitente\b[:\s]*|fornecedor\s*:)(.+)", line, flags=re.IGNORECASE
            )
            name = _clean_name(match.group(1)) if match else None
            if name:
                return name

    if not cnpj:
        return None
    digits = re.sub(r"\D", "", cnpj)
    # Sem dígitos vizinhos: a chave de acesso também contém o CNPJ.
    cnpj_re = re.compile(rf"(?<!\d)(?:{digits}|{re.escape(_format_cnpj(digits))})(?!\d)")
    for index, line in enumerate(lines):
        match = cnpj_re.search(line)
        if not match or recipient[index]:
            continue
        for candidate in [line[: match.start()], *reversed(lines[max(0, index - 3): index])]:
            name = _clean_name(candidate)
            if name:
                return name
    return None
