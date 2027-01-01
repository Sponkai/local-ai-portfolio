# Invoice extraction to CSV (Demo B)

A small Windows script that reads invoice images with a local vision model and writes the
same fields for every invoice into a CSV you can open in Excel. It runs on your PC, asks a
local Ollama model, and sends nothing to the cloud.

## What you received

| File | What it is |
|---|---|
| `INSTALL.bat` | Double-click this for the guided Windows setup: checks Python and Ollama, installs Pillow in a local `.venv`, downloads the model once and starts the extractor |
| `install_app.py` | Helper used by `INSTALL.bat` (`--check` reports what is installed without changing anything) |
| `extrair_faturas.py` | The extractor: reads the images listed in `verdade.json`, writes `faturas.csv` |
| `gerar_faturas.py` | Regenerates the five synthetic invoices (PNG + PDF) and `verdade.json` |
| `faturas/` | Five synthetic invoices as PNG (used by the extractor) and PDF (input samples only) |
| `verdade.json` | The list of invoices to process plus the expected values ("ground truth") |
| `faturas.csv` | The CSV produced from the five demo invoices |
| `capturas/` | `demo_b_tabela_csv.png`, a summary card rendered from `faturas.csv` (not a screenshot) |
| `README.md` | This tutorial |

## Easy setup (Windows)

1. Double-click `INSTALL.bat` in this folder.
2. Follow the messages in the black window. If Ollama is missing it opens ollama.com and
   waits for you; if Python is missing or older than 3.12 it opens python.org and asks you to
   run `INSTALL.bat` again afterwards.
3. It creates a private `.venv` folder here and installs Pillow into it (one-time download
   from PyPI), starts Ollama if needed, downloads the vision model once (several GB) and
   starts the extractor.

The setup needs no administrator rights, changes no Windows settings and asks for no
passwords. Everything it adds stays in this folder (delete `.venv` to remove Pillow), except
the AI model, which Ollama stores in its own models folder (`%USERPROFILE%\.ollama`). To run
the extractor again later, double-click `INSTALL.bat` again. The manual steps below do the
same thing by hand.

## Before you start

- Windows 10 or 11.
- Python 3.12 or newer from [python.org](https://www.python.org/downloads/).
- Pillow (10.1 or newer; tested with 13.0). From this folder: `pip install pillow`. If you
  have the full repository, `pip install -r requirements.txt` from its root.
- Ollama from [ollama.com](https://ollama.com), running on `127.0.0.1:11434`.
- The vision model:

  ```powershell
  ollama pull gemma4:12b
  ```

**Docker alternative** — only if you have the full repository. From the repository root,
with Docker Desktop running:

```powershell
docker compose --profile tools build
docker compose up -d
docker compose run --rm tools b
```

The container writes `faturas.csv` and `.tmp/raw/` into the repository's `demos/B` folder.

## Quick start

The easiest way on Windows is `INSTALL.bat` (see above). By hand, from this folder:

```powershell
pip install pillow
ollama pull gemma4:12b
python gerar_faturas.py      # optional: recreate the five demo invoices and verdade.json
python extrair_faturas.py    # read them and write faturas.csv
```

`extrair_faturas.py` takes no arguments in this demo. Paths are resolved from the script's
folder, so you can run it from any directory.

## Step-by-step tutorial

1. **Regenerate the demo inputs (optional)**: `python gerar_faturas.py`. It prints one line
   per invoice (file name, supplier, number, base, VAT, total) and ends with
   `5 faturas geradas em ...` and `verdade guardada em ...`. It rewrites the five PNG and
   PDF files in `faturas/` and `verdade.json` in this folder. `--pasta DIR` and
   `--verdade FILE` change the output locations, but the extractor always reads `faturas/`
   and `verdade.json` next to itself, so keep the defaults when you plan to extract.
2. **Run the extractor**: `python extrair_faturas.py` (with Ollama running and the model
   pulled). It reads five invoices in the order listed in `verdade.json`, printing:

   ```text
   a ler fatura_01_atlantico_papelaria.png com gemma4:12b…
     tentativas=1 tempo=... s | 'Atlântico Papelaria, Lda.' | 'FT 2026/0042' | total='147.60'
   ...
   CSV bruto: ...\faturas.csv
   ```

   The first invoice is usually slower (the model is loading); the others are faster.
3. **Check the result**: `faturas.csv` has one header row and five data rows, comma
   separated, UTF-8 **with BOM** (`utf-8-sig`) so Excel shows accents correctly. Columns:

   `ficheiro, fornecedor, numero_fatura, data, nipc, base, iva, total, moeda`

   Dates are `YYYY-MM-DD`, amounts use a dot decimal with two places (`147.60`), `nipc`
   has 9 digits, `moeda` is upper case (`EUR`). Expected values:

   | ficheiro | fornecedor | numero_fatura | data | total |
   |---|---|---|---|---|
   | `fatura_01_atlantico_papelaria.png` | Atlântico Papelaria, Lda. | FT 2026/0042 | 2026-11-03 | 147.60 |
   | `fatura_02_douro_informatica.png` | Douro Informática, S.A. | 2026-1187 | 2026-11-14 | 1095.32 |
   | `fatura_03_lisboa_energia_verde.png` | Lisboa Energia Verde, Lda. | EL-99231 | 2026-10-28 | 223.02 |
   | `fatura_04_sintra_limpeza.png` | Sintra Serviços de Limpeza, Unipessoal Lda. | 2026/310 | 2026-12-01 | 565.80 |
   | `fatura_05_cafe_central.png` | Café Central do Porto, Lda. | FC 8812 | 2026-12-05 | 84.75 |

   Full precision (`base`, `iva`, `nipc`) is in `faturas.csv` and `verdade.json`.
4. **Debug files**: for every processed invoice the raw model reply is saved in
   `.tmp/raw/<image name without extension>.json`. After a fully successful run,
   `.tmp/raw/extracao_modelo.json` also holds the cleaned rows. In a test run on Windows,
   all five invoices were read on the first attempt in about 41 s in total (about 22 s for
   the first invoice while the model loaded), the 40 data fields matched `verdade.json`,
   and the generated `faturas.csv` was byte-identical to the shipped one.
5. **Failure behaviour**: if any invoice cannot be read, the script prints
   `ATENÇÃO: N fatura(s) sem dados: <names>` and
   `O CSV existente não foi alterado. Corre o script outra vez quando o Ollama estiver disponível.`
   and exits with code 1. The old `faturas.csv` is kept byte for byte; no partial or empty
   row is written.

## Using it with your own invoices

- **Which files are processed**: `extrair_faturas.py` opens `verdade.json` next to itself
  and reads the list under `"faturas"`. For each entry it uses the `"ficheiro"` field,
  joined to the `faturas/` folder next to the script. That is the only field the extractor
  needs. The other fields in each entry and the top-level `"cliente"` object are reference
  values for you to compare against (and `gerar_faturas.py` writes them); the extractor
  never reads them.
- **Minimal example**: put `my_invoice.png` in `faturas/` and add
  `{"ficheiro": "my_invoice.png"}` to the `"faturas"` array. Keep `verdade.json` valid
  JSON and keep the top-level `"faturas"` list.
- **Image format**: the extractor opens the named file with Pillow (any image Pillow can
  decode; the demo uses PNG), converts it to RGB, resizes it to at most 1280 px wide,
  encodes it as JPEG at quality 65 and sends it to the model. PDF files in `faturas/` are
  never read.
- **What counts as a good row**: the reply must contain JSON with a non-empty
  `fornecedor`, a valid `data` and a parseable `total`. Otherwise the invoice is retried,
  up to 3 attempts in total with a 2 s pause. When all attempts fail the reason is kept in
  `.tmp/raw/<stem>.json` (`não consegui ler a imagem: ...`, `resposta sem JSON`,
  `resposta incompleta`, `HTTP 404`, ...), the old CSV is left alone and the script exits 1.
- **Normalisation**: dates accept `dd/mm/yyyy`, `dd-mm-yyyy` and `yyyy-mm-dd` (invalid
  dates become empty); amounts accept Portuguese and English formats (`1.234,56`,
  `1234.56`) and are written with a dot and two decimals; `nipc` keeps digits only, first
  9; `moeda` is upper case and defaults to `EUR` if empty.
- **Output**: always `faturas.csv` next to the script, encoding `utf-8-sig`, columns in
  the order shown above. Column names are Portuguese to match the invoices. No `.xlsx`,
  no de-duplication.
- **Model and Ollama address**: edit `MODEL = "gemma4:12b"` at the top of
  `extrair_faturas.py` to use another vision model (there is no command-line option for
  it). The address comes from the `OLLAMA_URL` environment variable, default
  `http://127.0.0.1:11434`; accepted hosts are `127.0.0.1`, `localhost`, `::1`,
  `host.docker.internal` and `ollama`. Each model call times out after 300 s.

## Privacy & safety

- The only network call is an HTTP POST to the local Ollama `/api/chat` endpoint, carrying
  the invoice image and a short prompt.
- The HTTP client ignores the system proxy and refuses redirects, so a proxy configured
  on the PC cannot receive any invoice image.
- `OLLAMA_URL` only accepts loopback hosts and the Docker-local names `ollama` /
  `host.docker.internal`. Any other address makes every invoice fail; nothing is sent
  there.
- Nothing is uploaded to a cloud service. There are no accounts, API keys or telemetry.
- In Docker, the `ollama` service publishes no ports; the `tools` container reaches it as
  `http://ollama:11434` on the private Compose network.

## Troubleshooting

| What you see | What to do |
|---|---|
| Every invoice ends with `FALHOU após 3 tentativa(s) ... <urlopen error ...>` (after two `tentativa N falhou ...; a repetir em 2 s…` lines), then `ATENÇÃO: 5 fatura(s) sem dados: ...` and exit 1 | Ollama is not running or not reachable at `127.0.0.1:11434`. Connection errors are retried twice, 2 s apart; start Ollama and run again. The old CSV is untouched. |
| Reason `HTTP 404` (or `HTTP 400`) in `.tmp/raw/` | Usually the model is not downloaded (`ollama pull gemma4:12b`) or the name in `MODEL` is wrong. HTTP 4xx errors are not retried. |
| `resposta incompleta` after 3 attempts | The model returned JSON without `fornecedor`, `data` or `total`. Look at the raw reply in `.tmp/raw/`, check the image is legible, then run again. |
| `resposta sem JSON` after 3 attempts | The model did not return a JSON object. Check the raw reply; run again. |
| `não consegui ler a imagem: ...` with `0 tentativa(s)` | The file named in `verdade.json` is missing from `faturas/` or is not a readable image. Fix the file name or the image. |
| A traceback about `verdade.json` or `faturas` | The JSON file is invalid or missing, or its structure changed. Keep a top-level `"faturas"` list of objects with `"ficheiro"`. |

## Good to know

- Vision models can misread an invoice. Check the CSV against the original images; the
  script validates only that the three essential fields are present, not that the values
  are correct.
- Everything in the demo is synthetic: the five suppliers, the customer, tax numbers,
  IBANs, dates and amounts are invented. PDF copies of the five invoices are included as
  samples only.
- Limits of this demo: it reads only the images listed in `verdade.json`, only from
  `faturas/`, with one fixed model and one CSV layout. It does not read PDFs, does not
  write `.xlsx`, does not check VAT arithmetic and has no window.
- A customized version can be adapted to your own invoice layouts and fields, your
  export format and your folder workflow.
