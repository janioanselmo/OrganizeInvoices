"""Smoke tests for the OrganizeInvoices parsers.

The script handles real fiscal documents, so a regression in a regex would
silently start filing invoices under the wrong date or CNPJ. These tests
lock down the current behavior of each pure parser. They do NOT require a
real PDF — we feed the parsers raw text.
"""

from datetime import datetime

from parsers import (
    _validate_cnpj_digits,
    extract_cnpj,
    extract_date,
    extract_date_with_confidence,
    extract_emitente,
    extract_invoice_number,
    parse_date,
    sanitize_filename,
)


# ----------------------------------------------------------------------
# parse_date
# ----------------------------------------------------------------------
class TestParseDate:
    def test_brazilian_slash(self):
        assert parse_date("15/03/2024") == datetime(2024, 3, 15)

    def test_brazilian_dash(self):
        assert parse_date("15-03-2024") == datetime(2024, 3, 15)

    def test_brazilian_dot(self):
        assert parse_date("15.03.2024") == datetime(2024, 3, 15)

    def test_iso(self):
        assert parse_date("2024-03-15") == datetime(2024, 3, 15)

    def test_iso_slash(self):
        assert parse_date("2024/03/15") == datetime(2024, 3, 15)

    def test_invalid_text(self):
        assert parse_date("nada-aqui") is None

    def test_implausible_old_year(self):
        # Year < 1990 is rejected to avoid matching random sequences.
        assert parse_date("15/03/1899") is None

    def test_implausible_future_year(self):
        far_future = datetime.now().year + 5
        assert parse_date(f"15/03/{far_future}") is None


# ----------------------------------------------------------------------
# extract_date
# ----------------------------------------------------------------------
class TestExtractDate:
    def test_explicit_label_wins(self):
        text = (
            "Vencimento: 30/04/2024\n"
            "Data de emissão: 15/03/2024\n"
            "Outro campo qualquer 10/01/2023"
        )
        assert extract_date(text) == datetime(2024, 3, 15)

    def test_fallback_skips_due_date(self):
        # No explicit "emissão" label; fallback must skip dates preceded by
        # "vencimento".
        text = "Vencimento: 30/04/2024\nReferente a 15/03/2024"
        assert extract_date(text) == datetime(2024, 3, 15)

    def test_returns_none_when_no_plausible_date(self):
        assert extract_date("Documento sem nenhuma data dentro") is None

    def test_emissao_label_with_dot(self):
        text = "Dt. Emissão: 02/02/2024"
        assert extract_date(text) == datetime(2024, 2, 2)

    def test_labelled_date_is_trusted(self):
        assert extract_date_with_confidence("Emissão: 02/02/2024") == (
            datetime(2024, 2, 2), True)

    def test_unlabelled_date_is_only_a_guess(self):
        # The second due date gets past the "vencimento" filter: it must not
        # be reported as a confirmed issue date.
        date, trusted = extract_date_with_confidence("Vencimento: 30/04/2024 30/05/2024")
        assert trusted is False
        assert date == datetime(2024, 5, 30)

    def test_danfe_header_with_date_on_next_line_is_trusted(self):
        text = (
            "Protocolo 10/01/2024\n"
            "NOME / RAZÃO SOCIAL CNPJ / CPF DATA DA EMISSÃO\n"
            "CLIENTE FICTÍCIO LTDA 11.222.333/0001-81 15/03/2024"
        )
        assert extract_date_with_confidence(text) == (datetime(2024, 3, 15), True)

    def test_ambiguous_header_is_not_trusted(self):
        text = "DATA DA EMISSÃO DATA DE SAÍDA\n15/03/2024 20/03/2024"
        assert extract_date_with_confidence(text)[1] is False

    def test_date_inside_longer_number_is_ignored(self):
        assert extract_date("Código 99915/03/20241") is None


# ----------------------------------------------------------------------
# CNPJ
# ----------------------------------------------------------------------
class TestCnpj:
    # 11.222.333/0001-81 is a well-known valid CNPJ check-digit example.
    VALID_PUNCT = "11.222.333/0001-81"
    VALID_DIGITS = "11222333000181"

    def test_validate_punctuated(self):
        assert _validate_cnpj_digits(self.VALID_DIGITS) is True

    def test_validate_invalid_dv(self):
        # Same numbers, wrong final check digit.
        assert _validate_cnpj_digits("11222333000182") is False

    def test_validate_repeated_digits_rejected(self):
        # All zeros / all ones must NOT be considered valid even though the
        # arithmetic check digit happens to match.
        assert _validate_cnpj_digits("00000000000000") is False
        assert _validate_cnpj_digits("11111111111111") is False

    def test_extract_with_punctuation(self):
        text = f"Emitente Ltda CNPJ {self.VALID_PUNCT} Rua A 123"
        assert extract_cnpj(text) == self.VALID_PUNCT

    def test_extract_without_punctuation_returns_formatted(self):
        text = f"CNPJ {self.VALID_DIGITS} acabou."
        assert extract_cnpj(text) == self.VALID_PUNCT

    def test_extract_rejects_invalid_14_digit_run(self):
        # Looks like a 14-digit number (e.g. a slice of a payment-slip barcode)
        # but has invalid check digits — must be rejected.
        text = "Boleto 12345678901234 vencimento"
        assert extract_cnpj(text) is None


# ----------------------------------------------------------------------
# invoice number
# ----------------------------------------------------------------------
class TestExtractInvoiceNumber:
    def test_nfe_pattern(self):
        text = "NF-e Nº: 000.123.456 emitida em..."
        assert extract_invoice_number(text) == "000.123.456"

    def test_nota_fiscal_eletronica(self):
        text = "Nota fiscal eletrônica nº 987654"
        assert extract_invoice_number(text) == "987654"

    def test_generic_numero_da_nota(self):
        text = "Número da nota: AB-123/4"
        assert extract_invoice_number(text) == "AB-123/4"

    def test_no_match_returns_none(self):
        assert extract_invoice_number("Texto sem indicação de número") is None

    def test_dot_after_ordinal(self):
        text = "NF-e Nº. 000.123.456 Av. Brasil, nº 1234 ano 2024"
        assert extract_invoice_number(text) == "000.123.456"

    def test_year_and_address_are_not_the_number(self):
        assert extract_invoice_number("Compras do ano 2024") is None
        assert extract_invoice_number("Pagar no 15 dia útil") is None
        assert extract_invoice_number("Av. Brasil, nº 1234, Centro") is None

    def test_generic_label_after_address(self):
        text = "Av. Brasil, nº 1234, Centro. Nota nº 987"
        assert extract_invoice_number(text) == "987"

    def test_word_after_label_is_not_the_number(self):
        assert extract_invoice_number("Número da nota Data de emissão") is None
        assert extract_invoice_number("Número da nota fiscal: 4321") == "4321"

    # Fictitious key: UF 42, 03/2024, CNPJ 11.222.333/0001-81, model 55, no. 123456
    KEY = "4224 0311 2223 3300 0181 5500 1000 1234 5610 0000 0010"

    def _key(self):
        body = self.KEY.replace(" ", "")[:43]
        rest = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(body))) % 11
        return body + str(0 if rest < 2 else 11 - rest)

    def test_access_key_beats_wrong_label(self):
        text = f"Pedido Nº 777 CHAVE DE ACESSO {self._key()}"
        assert extract_invoice_number(text) == "000.123.456"

    def test_printed_format_is_kept_when_it_matches_the_key(self):
        text = f"NF-e Nº 123456 CHAVE DE ACESSO {self._key()}"
        assert extract_invoice_number(text) == "123456"

    def test_invalid_key_is_ignored(self):
        key = self._key()
        wrong = key[:-1] + str((int(key[-1]) + 1) % 10)
        assert extract_invoice_number(f"NF-e Nº 777 {wrong}") == "777"


# ----------------------------------------------------------------------
# issuer (all names and CNPJs are fictitious)
# ----------------------------------------------------------------------
class TestExtractEmitente:
    ISSUER = "11.222.333/0001-81"
    CLIENT = "11.444.777/0001-61"
    RECIPIENT = (
        "DESTINATÁRIO / REMETENTE\n"
        "NOME / RAZÃO SOCIAL CNPJ / CPF DATA DA EMISSÃO\n"
        f"CLIENTE FICTÍCIO SA {CLIENT} 15/03/2024\n"
    )

    def test_recipient_header_is_not_the_issuer(self):
        text = f"FORNECEDOR FICTÍCIO LTDA\nCNPJ {self.ISSUER}\n{self.RECIPIENT}"
        assert extract_emitente(text, self.ISSUER) == "FORNECEDOR FICTÍCIO LTDA"

    def test_recipient_header_without_section_title(self):
        header = self.RECIPIENT.split("\n", 1)[1]
        text = f"ACME FICTÍCIA LTDA\nCNPJ {self.ISSUER}\n{header}"
        assert extract_emitente(text, self.ISSUER) == "ACME FICTÍCIA LTDA"

    def test_recipient_is_never_returned(self):
        assert extract_emitente(self.RECIPIENT, self.CLIENT) is None
        text = f"{self.RECIPIENT}Razão social: CLIENTE FICTÍCIO SA"
        assert extract_emitente(text, self.CLIENT) is None

    def test_receipt_stub(self):
        text = (
            "RECEBEMOS DE ACME FICTÍCIA LTDA OS PRODUTOS E/OU SERVIÇOS CONSTANTES DA\n"
            f"NOTA FISCAL ELETRÔNICA INDICADA ABAIXO\n{self.RECIPIENT}"
        )
        assert extract_emitente(text) == "ACME FICTÍCIA LTDA"

    def test_payment_receipt_is_not_a_stub(self):
        assert extract_emitente("Recebemos de FULANO a importância de R$ 10,00") is None

    def test_danfe_block_title(self):
        text = f"IDENTIFICAÇÃO DO EMITENTE DANFE\nACME FICTÍCIA LTDA DANFE\n{self.RECIPIENT}"
        assert extract_emitente(text) == "ACME FICTÍCIA LTDA"

    def test_simple_labels(self):
        assert extract_emitente("Emitente: Acme Ltda") == "Acme Ltda"
        assert extract_emitente("Fornecedor: Acme Ltda") == "Acme Ltda"
        assert extract_emitente(f"Razão Social: Acme Ltda CNPJ: {self.ISSUER}") == "Acme Ltda"

    def test_service_invoice_sections(self):
        client = "TOMADOR DE SERVIÇOS\nNome/Razão Social: Cliente SA\n"
        issuer = "PRESTADOR DE SERVIÇOS\nNome/Razão Social: Acme Ltda\n"
        assert extract_emitente(issuer + client) == "Acme Ltda"
        assert extract_emitente(client + issuer) == "Acme Ltda"

    def test_cnpj_without_punctuation(self):
        text = "Acme Ltda\nCNPJ 11222333000181"
        assert extract_emitente(text, self.ISSUER) == "Acme Ltda"

    def test_name_on_the_cnpj_line(self):
        assert extract_emitente(f"Pedido 12\nAcme Ltda CNPJ {self.ISSUER}", self.ISSUER) == "Acme Ltda"

    def test_operation_is_not_a_name(self):
        text = f"VENDA DE MERCADORIA 1234567\nINSCRIÇÃO ESTADUAL CNPJ\n123 {self.ISSUER}"
        assert extract_emitente(text, self.ISSUER) is None

    def test_access_key_gives_the_issuer_cnpj(self):
        key = TestExtractInvoiceNumber()._key()
        assert extract_cnpj(f"Cliente {self.CLIENT}\n{key}") == self.ISSUER
        text = f"Outro Nome\nCHAVE DE ACESSO {key}\n{self.RECIPIENT}"
        assert extract_emitente(text, self.ISSUER) is None


# ----------------------------------------------------------------------
# sanitize_filename
# ----------------------------------------------------------------------
class TestSanitizeFilename:
    def test_keeps_simple_text(self):
        assert sanitize_filename("EmpresaTeste") == "EmpresaTeste"

    def test_replaces_spaces_with_underscore(self):
        assert sanitize_filename("Empresa Teste LTDA") == "Empresa_Teste_LTDA"

    def test_strips_forbidden_chars(self):
        assert sanitize_filename("a/b\\c:d*e?f") == "abcdef"

    def test_empty_falls_back(self):
        assert sanitize_filename("") == "SEM_NOME"
        assert sanitize_filename("   ") == "SEM_NOME"

    def test_caps_length(self):
        assert len(sanitize_filename("a" * 200)) == 80
