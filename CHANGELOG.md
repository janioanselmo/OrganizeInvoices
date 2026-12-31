# Changelog

Histórico de versões do OrganizeInvoices.
OrganizeInvoices release history.

Formato: [Keep a Changelog](https://keepachangelog.com/).

---

## [Não lançado / Unreleased]

### 🇧🇷 PT-BR
- **Corrigido**: numa tabela com vencimento ou competência ao lado da emissão, a data sai da coluna certa; na dúvida, a nota fica `REVISAR`. Antes a primeira data entrava como emissão, com `OK`.
- **Corrigido**: o número do RPS (ou de recibo, pedido, contrato ou ordem) citado na nota não é mais tomado como número dela. O número na linha abaixo de "Número da Nota" passa a ser lido; na dúvida, `REVISAR`.
- **Corrigido**: conhecimento de transporte (DACTE) saía com o número e o CNPJ da nota da carga, com `OK`. Agora valem os da chave do próprio documento; sem ela, `REVISAR`.

### 🇺🇸 English
- **Fixed**: in a table with the due date or the accrual month beside the issue date, the date comes from the right column; in doubt, the invoice is flagged `REVISAR`. The first date used to be taken as the issue date, as `OK`.
- **Fixed**: the number of an RPS (or receipt, order or contract) mentioned in the invoice is no longer taken as its number. The number on the line below "Número da Nota" is now read; in doubt, `REVISAR`.
- **Fixed**: a transport document (DACTE) came out with the number and CNPJ of the cargo invoice, as `OK`. Those of its own access key are used now; without it, `REVISAR`.

## [v1.2.2] — 2026-12-29 — Nota sem número / Missing number

### 🇧🇷 PT-BR
- **Mudou**: nota sem número encontrado sai como `REVISAR`; antes saía `OK`.

### 🇺🇸 English
- **Changed**: an invoice whose number is not found is flagged `REVISAR`; it used to be `OK`.

## [v1.2.1] — 2026-12-28 — CNPJ do emitente / Issuer CNPJ

### 🇧🇷 PT-BR
- **Corrigido**: sem chave de acesso e com o quadro do destinatário antes do emitente, o relatório trazia o CNPJ do destinatário como `OK`.

### 🇺🇸 English
- **Fixed**: with no access key and the recipient block before the issuer, the report showed the CNPJ of the recipient as `OK`.

---

## [v1.2.0] — 2026-12-28 — OCR, NFS-e nacional e proteção das notas / OCR, national NFS-e and safer copies

### 🇧🇷 PT-BR
- **Novo**: notas em imagem são lidas com o OCR do Windows, sem internet, e conferidas pela chave de acesso.
- **Novo**: NFS-e do modelo nacional (DANFSe v1.0 e v2.0): data, número, CNPJ e nome do prestador. Antes saía como `REVISAR`, com "PrestadordoServiço" no lugar do nome.
- **Corrigido**: o cabeçalho "Data emissão", sem "de", também é reconhecido.
- **Corrigido**: uma nota podia ser sobrescrita por outra com o mesmo nome de destino (ex.: `SEM_DATA_NF_SEM_NUMERO_SEM_EMITENTE_001.pdf` em execuções diferentes). Agora a nova recebe sufixo, e a cópia é feita em arquivo temporário e só depois renomeada.
- **Corrigido**: data sem rótulo de emissão saía como `OK`; agora sai como `REVISAR`. A data na linha abaixo do cabeçalho "DATA DA EMISSÃO" do DANFE passa a ser reconhecida.
- **Corrigido**: número da nota tirado do endereço, do ano ou da palavra seguinte ao rótulo. `Nº.` com ponto é aceito, e a chave de acesso válida prevalece sobre um número diferente dela.
- **Corrigido**: o relatório da execução anterior era apagado; agora é renomeado com data e hora.
- **Corrigido**: o cabeçalho do quadro do destinatário ("NOME / RAZÃO SOCIAL CNPJ / CPF DATA DA EMISSÃO") virava nome do emitente. O quadro do destinatário (ou tomador) é ignorado, e o nome passa a vir do canhoto ("Recebemos de..."), dos rótulos ou da vizinhança do CNPJ. Rótulos vizinhos (CNPJ, DANFE, inscrição) são cortados do nome.
- **Corrigido**: o CNPJ do relatório é o da chave de acesso, quando houver; antes podia ser o do destinatário.
- **Corrigido**: emitente começado por `=` virava fórmula no Excel, e caracteres de controle do PDF impediam gravar o relatório.
- **Alterado**: duplicado é procurado em toda a pasta `Organizadas`. Se a cópia antiga estiver em outra pasta, a nota sai como `REVISAR`. Cada arquivo é lido no máximo uma vez por execução.
- **Alterado**: o programa termina com código 1 quando alguma nota dá `ERRO`.
- **Novo**: opção `--recursive`, para ler também as subpastas da entrada; sem ela, um aviso informa quantos PDFs ficaram de fora.

### 🇺🇸 English
- **Fixed**: an invoice could be overwritten by another with the same target name (e.g. `SEM_DATA_NF_SEM_NUMERO_SEM_EMITENTE_001.pdf` in different runs). The new one now gets a suffix, and the copy goes to a temporary file that is renamed only when complete.
- **Added**: scanned invoices are read with the Windows OCR, offline, and checked against the access key.
- **Added**: Brazilian national service invoices (DANFSe v1.0 and v2.0): date, number, CNPJ and issuer. They used to come out as `REVISAR`, with a label in place of the name.
- **Fixed**: the "Data emissão" header, without "de", is also recognized.
- **Fixed**: a date without an issue-date label was reported as `OK`; it is now `REVISAR`. The date on the line below the DANFE "DATA DA EMISSÃO" header is now recognized.
- **Fixed**: invoice number taken from the address, the year or the word after the label. `Nº.` with a dot is accepted, and a valid access key wins over a number that differs from it.
- **Fixed**: the previous run's report was erased; it is now renamed with date and time.
- **Fixed**: the header of the recipient block ("NOME / RAZÃO SOCIAL CNPJ / CPF DATA DA EMISSÃO") became the issuer name. The recipient block is ignored, and the name now comes from the receipt stub ("Recebemos de..."), the labels or the text around the CNPJ. Neighboring labels (CNPJ, DANFE, registration) are cut from the name.
- **Fixed**: the CNPJ in the report comes from the access key when there is one; it could be the recipient's before.
- **Fixed**: an issuer starting with `=` became an Excel formula, and control characters from the PDF prevented the report from being saved.
- **Changed**: duplicates are searched in the whole `Organizadas` folder. If the older copy is in another folder, the invoice is flagged `REVISAR`. Each file is read at most once per run.
- **Changed**: the program exits with code 1 when any invoice ends in `ERRO`.
- **New**: `--recursive` option, which also reads the input subfolders; without it, a notice tells how many PDFs were left out.

---

## [v1.1.0] — 2026-05-17 — Auditoria + endurecimento dos parsers / Audit + parser hardening

### 🇧🇷 PT-BR

#### Confiabilidade do caminho base
- `BASE_DIR` resolvido via `script_dir()` (`Path(__file__).resolve().parent`, ou `sys.executable` quando empacotado). Antes o caminho era `Path("notas")` relativo ao cwd — o `.exe` PyInstaller criava pastas em local inesperado.
- Capitalização alinhada: o código usa `Notas/Entrada/Organizadas/Relatorios` (igual aos diretórios reais no Windows do projeto).
- Novo CLI com `argparse`: `--base`, `--input`, `--output`, `--report`, `--verbose`.

#### Parsers mais robustos
- `parse_date` agora aceita `dd/mm/aaaa`, `dd-mm-aaaa`, `dd.mm.aaaa`, `yyyy-mm-dd`, `yyyy/mm/dd`, e rejeita anos absurdos (<1990 ou >ano atual + 1).
- `extract_date` rejeita datas precedidas de "vencimento", "pagamento", "validade", "impressão", "recebimento" no fallback genérico — evita confundir vencimento com emissão.
- `extract_cnpj` valida **dígito verificador** antes de aceitar. Antes pegava qualquer sequência de 14 dígitos (incluindo trechos de código de barras de boleto). Saída sempre formatada com pontuação.
- `extract_invoice_number` prioriza padrões de NF-e/NFC-e/"nota fiscal eletrônica" antes de cair em "número" genérico.
- `extract_emitente` recebe o CNPJ extraído e, se não achar label explícito, busca o nome **nas 3 linhas acima do CNPJ no texto** — heurística mais alinhada com o layout real de DANFEs.

#### Robustez de I/O
- `generate_excel_report` trata `PermissionError` (arquivo `.xlsx` aberto no Excel) gravando em fallback `_YYYYMMDD_HHMMSS.xlsx` em vez de explodir.
- `append_error_log` agora faz **append** com cabeçalho de timestamp, preservando histórico entre execuções (antes sobrescrevia).
- `copy_with_dedupe` evita duplicar PDFs idênticos (compara MD5 com arquivos do destino). Rodar 2× com a mesma entrada não infla mais a `Organizadas/`.

#### Arquitetura
- Novo módulo `parsers.py` com toda a lógica pura (data, CNPJ, número, emitente, sanitização, hash). Sem dependência de `pandas`/`pdfplumber` — torna os parsers testáveis isoladamente.
- `OrganizeInvoices.py` agora só cuida de I/O, CLI, Excel/log. ~300 linhas.

#### Governança
- Adicionado `LICENSE` (MIT, Copyright Jânio Anselmo).
- README enxugado, seção "Auditoria / Audit" com checklist genérico removida.
- Docstring do script corrigida (nome do arquivo certo, requirements alinhado com `requirements.txt`).
- Smoke tests em `tests/test_parsers.py` cobrindo data, CNPJ, número, sanitização (27 testes, todos passando).
- **Bug encontrado pelos testes**: `_DATE_RE` usava `(?:\d{2}|\d{4})` no ano, mas a alternância da regex prefere o ramo da esquerda — então `02/02/2024` capturava `02/02/20` e `parse_date` falhava. Corrigido para `\d{4}` direto. Bug existia em produção antes desta rodada.

### 🇺🇸 English

#### Base path reliability
- `BASE_DIR` resolved via `script_dir()` (`Path(__file__).resolve().parent`, or `sys.executable` when frozen). Previously the path was `Path("notas")` relative to the cwd — the PyInstaller `.exe` created folders in unexpected locations.
- Capitalization aligned: code now uses `Notas/Entrada/Organizadas/Relatorios` (matching the actual project directories on Windows).
- New CLI via `argparse`: `--base`, `--input`, `--output`, `--report`, `--verbose`.

#### More robust parsers
- `parse_date` now accepts `dd/mm/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy`, `yyyy-mm-dd`, `yyyy/mm/dd`, and rejects implausible years (<1990 or >current year + 1).
- `extract_date` rejects dates preceded by "vencimento", "pagamento", "validade", "impressão", "recebimento" in the generic fallback — avoids treating the due date as the issue date.
- `extract_cnpj` validates the **check digits** before accepting. Previously matched any 14-digit run (including parts of payment-slip barcodes). Output is always formatted with punctuation.
- `extract_invoice_number` prioritizes NF-e/NFC-e/"nota fiscal eletrônica" patterns before the generic "número".
- `extract_emitente` takes the extracted CNPJ and, if no explicit label is found, looks for the name **in the 3 lines above the CNPJ in the text** — closer to real DANFE layout.

#### I/O robustness
- `generate_excel_report` handles `PermissionError` (the `.xlsx` open in Excel) by writing a `_YYYYMMDD_HHMMSS.xlsx` fallback instead of crashing.
- `append_error_log` now **appends** with a timestamped header, preserving history between runs (previously overwrote).
- `copy_with_dedupe` avoids duplicating identical PDFs (MD5 comparison against destination files). Running twice on the same input no longer inflates `Organizadas/`.

#### Architecture
- New `parsers.py` module holding all pure logic (date, CNPJ, invoice number, issuer, sanitization, hash). No `pandas`/`pdfplumber` dependency — parsers are testable in isolation.
- `OrganizeInvoices.py` now handles only I/O, CLI, Excel/log. ~300 lines.

#### Governance
- Added `LICENSE` (MIT, Copyright Jânio Anselmo).
- Slimmed the README; removed the generic-checklist "Auditoria / Audit" section.
- Fixed the script docstring (right filename, requirements aligned with `requirements.txt`).
- Smoke tests in `tests/test_parsers.py` covering date, CNPJ, invoice number, sanitization (27 tests, all passing).
- **Bug caught by the tests**: `_DATE_RE` used `(?:\d{2}|\d{4})` for the year, but regex alternation prefers the left branch — so `02/02/2024` captured `02/02/20` and `parse_date` failed. Fixed to `\d{4}` directly. The bug existed in production before this round.

---

## [v1.0.0] — Base inicial / Initial baseline

- Leitura em lote de PDFs em `notas/entrada/` com `pdfplumber`.
- Extração heurística de data, número, emitente e CNPJ.
- Organização em `notas/organizadas/AAAA/AAAA-MM/`.
- Relatório consolidado em `relatorio_notas.xlsx`.
- Log de erros em `log_erros.txt`.
- Empacotamento PyInstaller (`OrganizeInvoices.spec`).
