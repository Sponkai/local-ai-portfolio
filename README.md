# Local AI Portfolio — private, offline tools for small offices

I build small Windows tools that put AI to work inside an office **without sending a single
document to the cloud**. Everything runs on the office PC, talks only to a local
[Ollama](https://ollama.com) model, and keeps a person in control of what gets moved,
changed or kept.

This repository holds four working demos, their source code (commented in plain English),
screenshots taken from the apps themselves and one rendered summary card for Demo B.
You can run them natively on Windows or **all at once with Docker Compose**
(see [Run everything with Docker](#run-everything-with-docker)).
**Every file is synthetic** — see [About the data](#about-the-data).

## The four demos

| Demo | What it does | AI model | Needs |
|---|---|---|---|
| **A — Private document assistant** | Answers questions about an office manual and cites the section it used | `qwen3:8b` (local, via Ollama) | Python + Tkinter |
| **B — Invoice extraction** | Reads invoice images and turns them into a clean CSV | `gemma4:12b` (local vision model, via Ollama) | Pillow, Ollama |
| **C — Private folder organiser** | Sorts and renames files by type and date; dry-run by default | none | Python + Tkinter |
| **D — Offline cover generator** | Draws clean 1280×769 graphics with Pillow; no image AI involved | none | Pillow, Windows fonts |

Tested on Windows 11 with Python 3.15 and Pillow 13.0. The interfaces and the demo documents
are in Portuguese (they were made for Portuguese offices); the code and its comments are in
English.

**Guided setup on Windows:** each demo folder (A, B and C) includes `INSTALL.bat` and its
helper `install_app.py`. Double-click `INSTALL.bat` and follow the messages: it checks
Python (and, for Demos A and B, Ollama), opens the official download page if something is
missing, installs Pillow in a local `.venv` (Demo B only), downloads the model once (Demos A
and B; Ollama keeps it in its own models folder, `%USERPROFILE%\.ollama`) and starts the app.
It needs no administrator rights, changes no Windows settings and asks for no passwords.

### Scope of these demos

These are working portfolio demos on synthetic data, not a full client product. In short:

- **Demo A** reads one Markdown manual (10 sections), picks the two sections that share the most
  words with the question and cites the section number and title — not a page. It has no PDF
  ingestion, no vector database and no multi-user server.
- **Demo B** reads the five invoice images (PNG) listed in `verdade.json` and writes `faturas.csv`.
  PDF copies of the same invoices are included as input samples, but this script does not read
  PDFs directly, does not write `.xlsx` files and does not deduplicate rows. The table image
  below is a summary card rendered from the CSV, not a screenshot of the app.
- **Demo C** sorts and renames files when you click the button (or pass `--aplicar`); it is not
  a background watcher. It logs only real moves, and a simulation changes nothing on disk.
- **Demo D** draws three covers offline with Pillow from the synthetic data and the Demo C
  screenshot.

---

## Run everything with Docker

Docker Compose is the fastest way to try the four demos: one folder, one command, no Python
or Ollama install on the PC. You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
on Windows 10/11 (WSL 2 backend).

```powershell
# 1. Build the demos image, start the private Ollama container and download the two models.
#    This first step needs internet and takes a while (two models: several GB);
#    later runs reuse the image and the models and work offline.
docker compose --profile tools build
docker compose up -d

# 2. Run any demo (the arguments replace the container's default command).
docker compose run --rm tools a --cli "Qual é o prazo máximo de pagamento a fornecedores?"
docker compose run --rm tools b           # 5 invoices -> demos/B/faturas.csv
docker compose run --rm tools c --json    # plan only; add --aplicar to move the files
docker compose run --rm tools d           # 3 covers -> ./output/demo-d/

# 3. Optional: the Tkinter windows of demos A and C (Windows 11 + WSLg only).
docker compose run --rm gui a
docker compose run --rm gui c

# Stop everything (add -v if you also want to delete the downloaded models).
docker compose down
```

What happens where:

| Path on your PC | Written by | Notes |
|---|---|---|
| `demos/B/faturas.csv`, `demos/B/.tmp/raw/` | `tools b` | Same files the native script writes; the CSV is only replaced when all 5 invoices were read. |
| `demos/C/teste/` | `tools c --aplicar` | Demo C only ever touches this folder, also inside Docker. |
| `output/demo-d/` | `tools d` | Ignored by git. Inside Docker the covers use DejaVu fonts (fallback), so they look slightly different from the shipped Windows-font covers. |

- **Private by design.** The `ollama` service has **no published ports**: it is only reachable
  by the other containers on the Compose network (`http://ollama:11434`), not from your LAN
  or the internet. Internet is only needed once: to build the demos image (Python base
  image, Tkinter, Pillow) and for `docker compose up -d` (the Ollama image and the two
  models from Ollama's registry). After that, all four demos run offline.
- **What `docker compose run` starts.** The `tools` and `gui` services depend on `ollama`, so
  running any demo (even C or D, which do not use AI) starts the `ollama` container; the first
  `run` also creates the (empty until then) `output/demo-d/` folder on your PC.
- **Models.** `pull-models` downloads `qwen3:8b` (Demo A) and `gemma4:12b` (Demo B) into the
  `ollama-models` volume. If that step was interrupted, run
  `docker compose run --rm pull-models` again. Without a GPU, Ollama falls back to the CPU:
  it works, just slower.
- **Windowed demos in Docker.** The Tkinter windows need an X server. On Windows 11 with WSLg the
  `gui` service shares it automatically (mount `/tmp/.X11-unix` and `/mnt/wslg`); on other PCs
  run demos A and C natively with Python (see [Requirements](#requirements)).
- **Help.** `docker compose run --rm tools help` lists the shortcuts; if something looks stuck,
  `docker compose logs ollama` shows the model server log, and `docker compose down -v` resets
  the downloaded models.

---

## Demo A — private document assistant

<img src="demos/A/capturas/demo_a_2_ia_publica.png" width="660" alt="Demo A window: a question about public AI tools, the answer and the manual section it came from">

**The idea.** An office has a 10-section internal manual. Instead of scrolling through it,
you type a question in plain language and get a short answer with the section it came from,
so anyone can check it against the original.

**How it works**

1. The app reads `manual_escritorio.md` and splits it into its 10 sections.
2. It removes stopwords and accents, then scores every section by how many words it shares
   with the question. A word in the section title is worth three points; a word repeated in
   the body adds up to three more. The best two sections are kept.
3. Those two excerpts go into a short prompt for `qwen3:8b` on the local Ollama, with
   instructions to answer only from them and to end with the section number. Temperature is
   0.1 so the answer stays close to the manual.
4. The window shows the answer, the source section (and the second section it checked), and
   how long it took. The model call runs in a background thread, so the window never freezes.

No external libraries and no cloud services: just Python's standard library, Tkinter and an
HTTP call to `127.0.0.1:11434` (or, under Docker Compose, to the private `ollama` container).
The HTTP client ignores the system proxy settings and refuses redirects, so the question and
the manual excerpts go straight to the local server.

**Run it**

On Windows, double-click `demos/A/INSTALL.bat` for the guided setup. By hand:

```powershell
# Windowed app
python demos/A/assistente_privado.py

# Text mode (handy for quick checks); exits with code 1 if a question fails
python demos/A/assistente_privado.py --cli "Qual é o prazo máximo de pagamento a fornecedores?"
```

`--url` changes the Ollama address (default `http://127.0.0.1:11434`, or the `OLLAMA_URL`
environment variable); only loopback addresses and the Docker names `ollama` /
`host.docker.internal` are accepted.

**Test run** — 3 questions, 3 correct answers, each citing the right section:

| Question | Answer given | Cited section |
|---|---|---|
| Maximum payment term to suppliers, and who approves invoices above €1,500? | 30 days after the invoice date; the Director must approve anything above €1,500 | 3 — Receção e registo de faturas |
| Can we use a public AI tool to summarise client documents? | No, it is not allowed | 7 — Segurança da informação e privacidade |
| By which day of the following month are the monthly VAT return and the DMR due? | VAT by day 20, DMR by day 10 | 4 — Prazos fiscais |

The first question took about 9 s because the model was loading; the next two took 0.9 s
and 1.3 s. The other two screenshots are in [`demos/A/capturas/`](demos/A/capturas/).

---

## Demo B — invoice extraction

<img src="demos/B/capturas/demo_b_tabela_csv.png" width="760" alt="Demo B: a rendered summary card showing the five invoices extracted to a CSV file">

**The idea.** Invoices arrive as PDFs or photos. This demo reads five synthetic Portuguese
invoice images with a local vision model and writes the same fields for each one into a CSV you
can open in Excel: supplier, invoice number, date, tax number, net amount, VAT, total and
currency. The image above is a summary card rendered from `faturas.csv`, not a screenshot of
the app.

**How it works**

- [`gerar_faturas.py`](demos/B/gerar_faturas.py) creates five made-up invoices as PNG and PDF,
  with 6%, 13% and 23% VAT rates. Totals are always calculated in code, never typed by hand,
  and stored in [`verdade.json`](demos/B/verdade.json) — the "ground truth" we check against.
- [`extrair_faturas.py`](demos/B/extrair_faturas.py) reads the PNG invoices listed in
  `verdade.json`. It resizes each image to at most 1280 px wide, encodes it as JPEG at quality
  65 and sends it to `gemma4:12b` through Ollama, asking for strict JSON (a JSON Schema tells
  the model exactly which keys it may return, thinking is turned off, temperature is 0). Dates
  and numbers are normalised afterwards (Portuguese and English formats are both understood),
  and the model call is tried up to three times in total when the GPU runner stumbles or the
  connection fails.
- The result is written to [`faturas.csv`](demos/B/faturas.csv) in UTF-8 with a BOM, so Excel
  shows the accents correctly. Column names are in Portuguese to match the invoices. If an
  invoice still cannot be read, the script names it, leaves the existing CSV untouched and
  exits with code 1 — it never writes an empty row as if it were a real invoice, nor replaces
  a good file with a partial one.

**Run it**

On Windows, double-click `demos/B/INSTALL.bat` for the guided setup (it installs Pillow in
`demos/B/.venv` and starts the extractor). By hand:

```powershell
python demos/B/gerar_faturas.py     # recreate the 5 fake invoices + verdade.json
python demos/B/extrair_faturas.py   # read them with the local model, write faturas.csv
```

**Test run** — 5/5 invoices read on the first attempt, **40/40 fields match** the ground
truth, **0 manual corrections**. About 42 s in total: roughly 20 s for the first invoice
(model loading) and 5 s for each one after that. Re-running the script here produced a
byte-identical CSV.

Raw model replies are kept in `demos/B/.tmp/raw/` (ignored by git) to make debugging easy.

---

## Demo C — private folder organiser

<img src="demos/C/capturas/demo_c_organizador.png" width="660" alt="Demo C window: six files were moved into contratos, faturas and outros with dated names">

**The idea.** A folder full of loose files gets sorted into `faturas/`, `contratos/` and
`outros/`, and every file is renamed `YYYY-MM-DD_type_original-name.ext` using its
modification date. The app is a Tkinter window in the same dark "HUD" style used across my
tools.

**Safety comes first**

- **Dry-run is on by default.** The window shows the full plan without touching anything —
  a simulation writes nothing at all, not even a log. Moving files for real requires unticking
  the box and confirming.
- **Confined to one folder.** The tool only accepts folders inside `demos/C/teste/`. Any
  other path is refused before anything happens.
- **It never deletes or overwrites.** If a destination name already exists, it adds `_2`,
  `_3`, and so on. Before every rename it checks that the destination does not exist.
- **Every real move is logged** to `organizador.log` in the working folder, with the old and
  new name side by side. If a move fails part-way, the moves that already happened are still
  written to the log.

How a file is classified:

| Folder | Extensions | Keywords in the name also count |
|---|---|---|
| `faturas` | `.pdf` | `fatura`, `recibo`, `invoice`, `ft_` |
| `contratos` | `.docx`, `.doc` | `contrato`, `acordo`, `contract` |
| `outros` | `.txt`, `.md`, `.csv`, `.xlsx`, `.png`, `.jpg`, `.jpeg`, and the rest | — |

**Run it**

On Windows, double-click `demos/C/INSTALL.bat` for the guided setup (no model, no downloads).
By hand:

```powershell
# Windowed app (starts in dry-run mode)
python demos/C/organizador.py

# Command line: show the plan only, or apply it inside demos/C/teste
python demos/C/organizador.py --json
python demos/C/organizador.py --aplicar --json
```

`--simular` and `--aplicar` cannot be combined. With `--json`, `--simular` (or no flag) only
prints the plan and writes nothing; `--aplicar` moves the files and writes the log. In the
window, `--aplicar` starts with simulation off but still asks for confirmation before moving
anything. The tool is a one-click organiser, not a background watcher. Two helpers exist only
for the portfolio screenshots: `--marker FILE` (window mode only, ignored with `--json`) saves
the result as JSON — the one file a simulation may write; it includes the folder's absolute
path, so do not commit or share that file — and `--auto-demo` skips the confirmation to run
once on `demos/C/teste/`.

The `demos/C/teste/` folder in this repository is shipped **after** the demo run (that is the
state in the screenshot): six synthetic files, six moves, none lost. To try it yourself, put
a few loose files at the top level of `demos/C/teste/` — subfolders are left alone. The six
shipped files are plain-text placeholders that only use the `.pdf`/`.docx` extensions to show
how files are classified; Demo C never opens a file's contents.

No dependencies beyond Python and Tkinter.

---

## Demo D — offline graphics with Pillow

**The idea.** Good project covers usually need a design tool or an image-generation service.
These three 1280×769 covers are drawn entirely in code with Pillow, on the same PC, with no
downloads and no AI image service. Each is drawn at 2× and scaled down with LANCZOS so the
text stays crisp.

<table>
<tr>
<td><img src="demos/D/cover1_private_ai.png" width="390" alt="Cover: PRIVATE AI FOR YOUR OFFICE"></td>
<td><img src="demos/D/cover2_images_to_csv.png" width="390" alt="Cover: INVOICE IMAGES to CLEAN CSV"></td>
</tr>
<tr>
<td><img src="demos/D/cover3_windows_tools.png" width="390" alt="Cover: PRIVATE WINDOWS TOOLS, with a screenshot of the Demo C app"></td>
<td valign="top">

**What is in each cover**

- `cover1_private_ai.png` — a glowing sci-fi reactor, the headline
  *PRIVATE AI FOR YOUR OFFICE*, and the promise that documents never leave the PC.
- `cover2_images_to_csv.png` — the headline *INVOICE IMAGES → CLEAN CSV*, a stylised invoice
  image marked `IMG` next to a CSV table filled with the synthetic data from Demo B, and the
  footer `CSV · UTF-8 · OPENS IN EXCEL`.
- `cover3_windows_tools.png` — the real Demo C screenshot (with a re-drawn frame and glow)
  next to a short list of what these tools do.

</td>
</tr>
</table>

**Run it**

```powershell
python demos/D/gerar_capas.py
```

It rewrites the three PNGs next to the script (or into the folder named by the `COVER_OUT`
environment variable, which is how the Docker service sends them to `output/demo-d/`). It
uses the fonts that ship with Windows (Bahnschrift, Segoe UI, Consolas) and the Demo C
screenshot (`demos/C/capturas/demo_c_organizador.png`), so run Demo C first if you change
that image. If a Windows font is missing it falls back to Segoe UI, Arial, DejaVu (Linux /
Docker) or Pillow's built-in font; if the screenshot is missing it stops with a clear
message instead of a traceback.

---

## Project layout

```
.
├── demos/
│   ├── A/   INSTALL.bat, install_app.py, assistente_privado.py, manual_escritorio.md, capturas/, README.md
│   ├── B/   INSTALL.bat, install_app.py, gerar_faturas.py, extrair_faturas.py, faturas/, faturas.csv, verdade.json, capturas/, README.md
│   ├── C/   INSTALL.bat, install_app.py, organizador.py, teste/, capturas/, README.md
│   └── D/   gerar_capas.py, cover1_private_ai.png, cover2_images_to_csv.png, cover3_windows_tools.png
├── docker/
│   └── portfolio.py          launcher used inside the container (a | b | c | d)
├── Dockerfile                Python 3.12 + Tkinter + Pillow + DejaVu fonts, non-root user
├── docker-compose.yml        ollama, pull-models, tools (CLI demos) and gui (optional)
├── .dockerignore
├── .gitignore
├── LICENSE
├── README.md
└── requirements.txt
```

`output/` (Demo D covers made in Docker) is created on first use and ignored by git.

## Requirements

**Option A — Docker Desktop (easiest):** nothing else to install; see
[Run everything with Docker](#run-everything-with-docker).

**Option B — native on Windows:**

The simplest path is the guided setup in each demo folder (`INSTALL.bat`), which checks the
items below and starts the app. If you prefer to install everything by hand, this is what the
demos need:

- **Windows 10 or 11.** The window style, fonts and file paths assume Windows.
- **Python 3.12 or newer** from [python.org](https://www.python.org/downloads/) (the installer
  includes Tkinter). Tested on Python 3.15.
- **Pillow** for demos B and D: `pip install -r requirements.txt` (tested with 13.0; needs
  10.1 or newer).
- **Ollama** from [ollama.com](https://ollama.com) for demos A and B, running in the
  background on `127.0.0.1:11434`, with the two models used here:

  ```powershell
  ollama pull qwen3:8b
  ollama pull gemma4:12b
  ```

  These are the model names the scripts were tested with. Demo A accepts `--model` to try
  another one; in Demo B, change the `MODEL` constant at the top of `extrair_faturas.py`.

## Privacy — what actually leaves your PC

- Demos A and B make HTTP requests **only** to the local Ollama server
  (`http://127.0.0.1:11434` natively; `http://ollama:11434` under Docker Compose, where the
  `ollama` container publishes no ports at all). Nothing is sent to any external server.
  Demo A's `--url` option and Demo B's `OLLAMA_URL` variable only accept loopback addresses
  (`127.0.0.1`, `localhost`, `::1`) or the Docker-local names `ollama` and
  `host.docker.internal`; anything else is refused.
- Both scripts use their own HTTP client that **ignores the system proxy** and refuses
  redirects, so a proxy configured on an office PC can never receive the manual excerpts,
  the questions or the invoice images.
- Demos C and D do not use the network at all. Docker only downloads the base images and the
  two models once, on the first `docker compose --profile tools build` and `docker compose up -d`;
  after that everything runs offline.
- There are no accounts, no API keys, no telemetry and no hidden uploads. You can pull the
  network cable and demos C and D still work; A and B keep working too, as long as Ollama is
  running locally.

## About the data

Everything in this repository is invented for demonstration:

- **Demo A:** the company "Escritório Atlântico, Lda.", its staff, addresses, phone numbers,
  emails (all at `.example`) and tax number are fictional. So is the manual.
- **Demo B:** the five suppliers, customer, tax numbers, addresses, IBANs and amounts are
  fictional. Each invoice carries a small "demo document" note in its footer.
- **Demo C:** the six files in `demos/C/teste/` are plain-text placeholders with one line of
  text, including the ones that use `.pdf` and `.docx` extensions.
- **Demo D:** the covers reuse only the synthetic data above.

Any resemblance to real companies or people is coincidental.

## License

[MIT](LICENSE) — free to use, change and share, with no warranty.
