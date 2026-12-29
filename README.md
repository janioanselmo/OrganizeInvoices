# OrganizeInvoices

Utilitário CLI em Python para organizar notas fiscais em PDF por data de emissão, gerar relatório Excel e registrar arquivos que precisam de revisão.

> Histórico completo de versões: [`CHANGELOG.md`](./CHANGELOG.md)
> Full release history: [`CHANGELOG.md`](./CHANGELOG.md)

---

## 🇧🇷 PT-BR

### Visão geral

O script lê PDFs de notas fiscais, extrai texto com `pdfplumber`, identifica data de emissão, número da nota, emitente e CNPJ, valida o dígito verificador do CNPJ e copia os arquivos para uma estrutura cronológica em `Notas/Organizadas/`. Também gera um relatório `.xlsx` e um log de erros.

### Funcionalidades

- Leitura em lote de PDFs.
- Extração heurística de data, número, emitente e CNPJ.
- **Validação do dígito verificador** do CNPJ.
- **Dedupe por MD5** em toda a pasta `Organizadas/`: rodar 2× com a mesma entrada não duplica arquivos.
- Nome do emitente tirado do canhoto, dos rótulos ou da vizinhança do CNPJ; o quadro do destinatário é ignorado, também na escolha do CNPJ.
- **Nada é sobrescrito**: se o nome de destino já for de outra nota, a nova recebe um sufixo (`-2`, `-3`...) e o relatório avisa.
- Número da nota conferido com a chave de acesso (44 dígitos), quando ela aparece no texto.
- Data sem rótulo de emissão é tratada como palpite: a nota é organizada, mas sai como `REVISAR`.
- Nota sem número encontrado também sai como `REVISAR`.
- Organização em pastas por ano/mês.
- Renomeação cronológica.
- Relatório `.xlsx` por execução, com os anteriores preservados; **fallback automático** se o arquivo estiver aberto no Excel.
- **Append** no log de erros (preserva histórico entre execuções).
- CLI com `argparse` (`--base`, `--input`, `--output`, `--report`, `--recursive`, `--verbose`).
- Empacotamento com PyInstaller.

### Estrutura padrão

```text
Notas/
├── Entrada/        # coloque seus PDFs aqui
├── Organizadas/    # PDFs organizados por ano/mês (gerado)
└── Relatorios/     # relatorio_notas.xlsx + log_erros.txt (gerado)
```

A pasta `Notas/` é criada ao lado do script (`OrganizeInvoices.py`) ou do executável empacotado. Para usar outra base, passe `--base CAMINHO`.

### Instalação

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Execução

```powershell
python OrganizeInvoices.py
```

Opções:

```powershell
python OrganizeInvoices.py --base "D:\Notas" --verbose
python OrganizeInvoices.py --input "C:\Downloads\NFs" --output "D:\Arquivo\NFs"
```

| Flag | Descrição |
|---|---|
| `--base PATH` | Pasta base com `Entrada/Organizadas/Relatorios` (padrão: ao lado do script). |
| `--input PATH` | Sobrescreve a pasta de entrada. |
| `--output PATH` | Sobrescreve a pasta de saída. |
| `--report PATH` | Sobrescreve a pasta de relatórios. |
| `--recursive` `-r` | Lê também as subpastas da entrada. |
| `--verbose` `-v` | Mostra mensagem detalhada por arquivo. |

A entrada não pode ser a própria saída nem ficar dentro dela. Nesse caso o índice de duplicados encontraria os próprios originais. Você pode usar uma subpasta da entrada como saída, por exemplo, `Entrada/Organizadas`.

O código de saída é 0 quando todas as notas foram processadas, 1 quando alguma deu `ERRO` e 2 para argumentos inválidos.

### Saídas geradas

| Caminho | Conteúdo |
|---|---|
| `Notas/Organizadas/AAAA/AAAA-MM/` | PDFs copiados e renomeados |
| `Notas/Organizadas/SEM_DATA/` | PDFs sem data identificada |
| `Notas/Relatorios/relatorio_notas.xlsx` | Relatório da última execução |
| `Notas/Relatorios/relatorio_notas_AAAAMMDD_HHMMSS.xlsx` | Relatórios das execuções anteriores |
| `Notas/Relatorios/log_erros.txt` | Log com append entre execuções |

### Empacotamento

```powershell
pyinstaller OrganizeInvoices.spec
```

O executável é gerado em `dist/`.

### Testes

```powershell
pip install pytest reportlab
pytest
```

Os testes em `tests/test_parsers.py` cobrem os parsers de data, CNPJ, número, emitente e a sanitização de nomes; os de `tests/test_organize.py`, a cópia dos arquivos e o relatório.

### Observações técnicas

- Notas em imagem são lidas com o OCR do Windows 10 ou 11, no próprio computador, sem internet. Saem `OK` quando a chave de acesso é válida e o mês dela combina com a emissão; sem isso, `REVISAR`. Fora do Windows, ou sem o idioma português instalado, saem `ERRO`.
- A extração usa regex e heurísticas; layouts de NF brasileiras variam bastante.
- O script **copia** os PDFs; nunca remove os originais.
- PDFs de entrada, relatórios e arquivos organizados são ignorados pelo Git para evitar publicação acidental de documentos fiscais.
- Contato: `anselmo.janio@gmail.com`.

### Licença

Distribuído sob **MIT**. Veja [`LICENSE`](./LICENSE).

---

## 🇺🇸 English

### Overview

The script reads invoice PDFs, extracts text with `pdfplumber`, identifies the issue date, invoice number, issuer and CNPJ, validates the CNPJ check digits, and copies files into a chronological structure under `Notas/Organizadas/`. It also produces an Excel report and an error log.

### Features

- Batch PDF reading.
- Heuristic extraction of date, number, issuer and CNPJ.
- **CNPJ check digit validation**.
- **MD5-based deduplication** across the whole `Organizadas/` folder: running twice on the same input doesn't duplicate files.
- Issuer name taken from the receipt stub, the labels or the text around the CNPJ; the recipient block is ignored, also when choosing the CNPJ.
- **Nothing is overwritten**: if the target name already belongs to another invoice, the new one gets a suffix (`-2`, `-3`...) and the report says so.
- Invoice number checked against the 44-digit access key when it is present in the text.
- A date without an issue-date label is treated as a guess: the invoice is filed, but flagged `REVISAR`.
- An invoice whose number is not found is also flagged `REVISAR`.
- Year/month folder organization.
- Chronological renaming.
- One `.xlsx` report per run, with previous ones preserved; **automatic fallback** if the file is open in Excel.
- **Appends** to the error log (preserves history across runs).
- `argparse` CLI (`--base`, `--input`, `--output`, `--report`, `--recursive`, `--verbose`).
- PyInstaller packaging.

### Default structure

```text
Notas/
├── Entrada/        # drop your PDFs here
├── Organizadas/    # PDFs organized by year/month (generated)
└── Relatorios/     # relatorio_notas.xlsx + log_erros.txt (generated)
```

The `Notas/` folder is created next to the script (`OrganizeInvoices.py`) or the packaged executable. Use `--base PATH` to point elsewhere.

### Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Run

```powershell
python OrganizeInvoices.py
```

Options:

```powershell
python OrganizeInvoices.py --base "D:\Notas" --verbose
python OrganizeInvoices.py --input "C:\Downloads\NFs" --output "D:\Arquivo\NFs"
```

| Flag | Description |
|---|---|
| `--base PATH` | Base folder containing `Entrada/Organizadas/Relatorios` (default: next to the script). |
| `--input PATH` | Override the input folder. |
| `--output PATH` | Override the output folder. |
| `--report PATH` | Override the report folder. |
| `--recursive` `-r` | Also read the input subfolders. |
| `--verbose` `-v` | Print per-file detail. |

Keep the input folder outside the output folder. Using the same folder for both or placing the input under the output would count the originals as archived copies. The output can be a subfolder of the input, such as `Entrada/Organizadas`.

The exit code is 0 when every invoice was processed, 1 when any ended in `ERRO`, and 2 for invalid arguments.

### Generated outputs

| Path | Content |
|---|---|
| `Notas/Organizadas/YYYY/YYYY-MM/` | Copied and renamed PDFs |
| `Notas/Organizadas/SEM_DATA/` | PDFs without an identified date |
| `Notas/Relatorios/relatorio_notas.xlsx` | Report of the latest run |
| `Notas/Relatorios/relatorio_notas_YYYYMMDD_HHMMSS.xlsx` | Reports of previous runs |
| `Notas/Relatorios/log_erros.txt` | Log appended across runs |

### Packaging

```powershell
pyinstaller OrganizeInvoices.spec
```

The executable is produced in `dist/`.

### Tests

```powershell
pip install pytest reportlab
pytest
```

Tests in `tests/test_parsers.py` cover the date, CNPJ, invoice-number and issuer parsers plus filename sanitization; `tests/test_organize.py` covers file copying and the report.

### Technical notes

- Scanned invoices are read with the OCR built into Windows 10 and 11, on the computer itself, with no internet. They come out as `OK` when the access key is valid and its month matches the issue date, and as `REVISAR` otherwise. Outside Windows, or without the Portuguese language installed, they come out as `ERRO`.
- Extraction uses regex and heuristics; Brazilian invoice layouts vary significantly.
- The script **copies** PDFs; it never deletes originals.
- Input PDFs, reports and organized files are ignored by Git to avoid accidental publication of fiscal documents.
- Contact: `anselmo.janio@gmail.com`.

### License

Distributed under **MIT**. See [`LICENSE`](./LICENSE).
