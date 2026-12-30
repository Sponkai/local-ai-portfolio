#!/usr/bin/env python3
"""Demo B — pull invoice fields with a local vision model (Ollama).

This is the same approach I use in my own tools: resize the image to at most
1280 px wide as JPEG at quality 65, keep the prompt short, ask for strict JSON,
turn thinking off, give an 8192-token context and retry when the GPU runner
stumbles. Nothing leaves your PC (or, under Docker Compose, the bundled
local Ollama container): requests ignore the system proxy and follow no redirects.

It reads the invoice images listed in verdade.json and writes faturas.csv.
If any invoice cannot be read, the failure is reported, the existing CSV is left
untouched and the script exits with code 1: it never writes empty rows or a
partial file.

Usage:
    python extrair_faturas.py
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PIL import Image

BASE = Path(__file__).resolve().parent
FATURAS = BASE / "faturas"
VERDADE = BASE / "verdade.json"
OUT_RAW = BASE / ".tmp" / "raw"  # raw model replies; ignored by git
CSV_OUT = BASE / "faturas.csv"

# Inside Docker Compose, OLLAMA_URL points to the bundled "ollama" service.
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").strip() or "http://127.0.0.1:11434"
MODEL = "gemma4:12b"

# Loopback addresses, plus the two names that only resolve to your own PC inside
# Docker Compose ("ollama" is the bundled service, "host.docker.internal" is the host).
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "ollama", "host.docker.internal"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects: the image must be answered by the local Ollama itself."""

    def redirect_request(self, *args, **kwargs):  # noqa: D102
        return None


# An opener WITHOUT the system proxy: on office PCs with a proxy configured,
# urllib would otherwise send 127.0.0.1 requests (the invoice images!) through
# that proxy instead of talking directly to Ollama on this PC.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _check_local_url(url: str) -> str:
    """Refuse any Ollama URL that is not on this PC, so invoices never leave it."""
    cleaned = (url or "").strip()
    if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise RuntimeError("URL inválido para o Ollama local.")
    try:
        parsed = urllib.parse.urlparse(cleaned)
        port = parsed.port  # raises ValueError for a non-numeric or out-of-range port
    except ValueError as exc:
        raise RuntimeError("URL inválido para o Ollama local.") from exc
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() not in _LOCAL_HOSTS:
        raise RuntimeError(
            "Por privacidade, o endereço do Ollama tem de ser local "
            "(127.0.0.1, localhost, ::1, host.docker.internal, ou o serviço 'ollama' dentro do Docker)."
        )
    if port is not None and not 1 <= port <= 65535:
        raise RuntimeError("URL inválido para o Ollama local.")
    return cleaned


# CSV columns. Names are in Portuguese to match the invoices themselves.
COLUMNS = ["ficheiro", "fornecedor", "numero_fatura", "data", "nipc", "base", "iva", "total", "moeda"]

# JSON Schema for Ollama's structured output: the model can only return these keys.
SCHEMA: dict = {
    "type": "object",
    "properties": {
        "fornecedor": {"type": "string"},
        "numero_fatura": {"type": "string"},
        "data": {"type": "string"},
        "nipc": {"type": "string"},
        "base": {"type": "string"},
        "iva": {"type": "string"},
        "total": {"type": "string"},
        "moeda": {"type": "string"},
    },
    "required": ["fornecedor", "numero_fatura", "data", "nipc", "base", "iva", "total", "moeda"],
}

# Short prompt: local vision models do better with small, specific instructions.
SYSTEM = (
    "Extrai dados de faturas portuguesas. Responde só em JSON. "
    "Campos: fornecedor, numero_fatura, data (AAAA-MM-DD), nipc (9 dígitos), "
    "base, iva, total (só números com ponto decimal, ex.: 147.60), moeda (EUR). "
    "Usa os valores da caixa «TOTAL A PAGAR» e da «Base tributável»."
)

# Errors that usually mean the GPU runner stumbled; a retry often works.
TRANSIENT = ("cuda error", "shared object initialization failed", "0xc0000409", "llama-server")


def _image_b64(path: Path) -> str:
    """Resize the invoice to at most 1280 px wide and return it as base64 JPEG."""
    with Image.open(path) as im:
        im = im.convert("RGB")
        if im.width > 1280:
            ratio = 1280 / im.width
            im = im.resize((1280, round(im.height * ratio)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=65)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def _extract_json(text: str) -> dict:
    """Pull a dict out of the model's reply, even if it is wrapped in code fences."""
    cleaned = re.sub(r"^```(?:json)?\s*", "", (text or "").strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(cleaned[start : end + 1])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    return {}


def _normalize_number(raw: object) -> str:
    """Turn '1.234,56', '€1234.56' and similar into '1234.56' ('' if unusable).

    Understands Portuguese grouping ('1.234,56', '12.345') and English grouping
    ('1,234.56'), with or without a currency symbol. A single separator followed
    by exactly three digits after a one-to-three digit group is treated as a
    thousands separator, which is how Portuguese invoices write '12.345'.
    Anything ambiguous or malformed returns '' rather than a guessed amount.
    """
    if raw is None:
        return ""
    s = str(raw).strip().replace(" ", "").replace("\u00a0", "")
    s = re.sub(r"(?i)eur", "", s).replace("€", "")
    if "e" in s.lower():
        return ""  # scientific notation ('1e20') is not an amount we can trust
    s = re.sub(r"[^0-9.,-]", "", s)
    if not s or not any(ch.isdigit() for ch in s):
        return ""
    if s.count("-") > 1 or ("-" in s and not s.startswith("-")):
        return ""
    negative = s.startswith("-")
    s = s.lstrip("-")
    # A lone trailing separator ('147.' or '147,') is just noise.
    if s.endswith((".", ",")) and s.count(".") + s.count(",") == 1:
        s = s[:-1]
    if not s or not any(ch.isdigit() for ch in s):
        return ""

    def _is_grouped(part: str, sep: str) -> bool:
        groups = part.split(sep)
        return 1 <= len(groups[0]) <= 3 and all(len(g) == 3 for g in groups[1:])

    if "." in s and "," in s:
        # Both separators present: the right-most one is the decimal mark.
        decimal_sep = "." if s.rfind(".") > s.rfind(",") else ","
        thousands_sep = "," if decimal_sep == "." else "."
        integer_part, decimal_part = s.rsplit(decimal_sep, 1)
        if (
            decimal_sep in integer_part
            or not decimal_part.isdigit()
            or not _is_grouped(integer_part, thousands_sep)
        ):
            return ""
        number = integer_part.replace(thousands_sep, "") + "." + decimal_part
    elif s.count(",") == 1 and "." not in s:
        integer_part, decimal_part = s.split(",")
        if not integer_part.isdigit() or not decimal_part.isdigit():
            return ""
        if len(decimal_part) == 3 and len(integer_part) <= 3 and integer_part != "0":
            number = integer_part + decimal_part  # '1,234' -> 1234 (English grouping)
        else:
            number = integer_part + "." + decimal_part
    elif s.count(".") == 1 and "," not in s:
        integer_part, decimal_part = s.split(".")
        if not integer_part.isdigit() or not decimal_part.isdigit():
            return ""
        if len(decimal_part) == 3 and len(integer_part) <= 3 and integer_part != "0":
            number = integer_part + decimal_part  # '12.345' -> 12345 (Portuguese grouping)
        else:
            number = integer_part + "." + decimal_part
    elif "," in s:
        # Only commas (two or more): English thousands, e.g. '1,234,567'.
        if not _is_grouped(s, ","):
            return ""
        number = s.replace(",", "")
    elif "." in s:
        # Only dots (two or more): Portuguese thousands, e.g. '1.234.567'.
        if not _is_grouped(s, "."):
            return ""
        number = s.replace(".", "")
    else:
        number = s

    if not number or number.count(".") > 1 or len(number.split(".", 1)[0]) > 15:
        return ""
    try:
        value = Decimal(("-" if negative else "") + number).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return ""
    if not value.is_finite():
        return ""
    if value == 0:
        value = abs(value)  # avoid '-0.00'
    return f"{value:.2f}"


def _normalize_date(raw: object) -> str:
    """Accept dd/mm/yyyy, dd-mm-yyyy or yyyy-mm-dd and return yyyy-mm-dd ('' if not a real date)."""
    s = str(raw or "").strip()
    m = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s)
    if m:
        d, mo, y = m.groups()
        try:
            return datetime(int(y), int(mo), int(d)).strftime("%Y-%m-%d")
        except ValueError:
            return ""  # e.g. 31/02/2026: not a date we can trust
    m = re.search(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", s)
    if m:
        y, mo, d = m.groups()
        try:
            return datetime(int(y), int(mo), int(d)).strftime("%Y-%m-%d")
        except ValueError:
            return ""
    return ""


def _chat_once(image_b64: str, timeout: float = 300.0) -> str:
    """One call to Ollama's chat endpoint, asking for the invoice fields as JSON."""
    url = _check_local_url(OLLAMA_URL)
    # Temperature 0: we want the same fields every time, not creative wording.
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "Lê os campos desta fatura.", "images": [image_b64]},
        ],
        "format": SCHEMA,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.0, "num_ctx": 8192, "num_predict": 320},
    }
    req = urllib.request.Request(
        f"{url}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with OPENER.open(req, timeout=timeout) as resp:
        raw_body = resp.read().decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Resposta inválida do Ollama (não é JSON): {raw_body[:120]!r}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("Resposta inválida do Ollama (formato inesperado).")
    if "error" in payload:
        raise RuntimeError(str(payload["error"]))
    message = payload.get("message")
    return str(message.get("content") or "") if isinstance(message, dict) else ""


def extract(path: Path) -> tuple[dict, str, int, float, bool]:
    """Read one invoice image and return (row, raw_reply, attempts, seconds, ok).

    ``attempts`` is the number of model calls actually made. When every attempt
    fails, ``row`` has the same columns as a good row but every field is empty
    and ``ok`` is False, so the caller can report it instead of guessing.
    """
    last_err = ""
    attempts = 0
    start = time.perf_counter()
    try:
        image_b64 = _image_b64(path)
    except (OSError, ValueError) as exc:
        # Missing or broken image: report it as a failure instead of crashing.
        empty = {column: "" for column in COLUMNS}
        empty["ficheiro"] = path.name
        return empty, f"não consegui ler a imagem: {exc}", 0, 0.0, False
    # Up to three attempts, in case the GPU runner hiccups or a call times out.
    for attempt in range(1, 4):
        attempts = attempt
        can_retry = attempt < 3
        try:
            raw = _chat_once(image_b64)
            parsed = _extract_json(raw)
            if parsed:
                # Clean up every field before it goes into the CSV.
                row = {
                    "ficheiro": path.name,
                    "fornecedor": str(parsed.get("fornecedor") or "").strip(),
                    "numero_fatura": str(parsed.get("numero_fatura") or "").strip(),
                    "data": _normalize_date(parsed.get("data")),
                    "nipc": re.sub(r"\D", "", str(parsed.get("nipc") or ""))[:9],
                    "base": _normalize_number(parsed.get("base")),
                    "iva": _normalize_number(parsed.get("iva")),
                    "total": _normalize_number(parsed.get("total")),
                    "moeda": str(parsed.get("moeda") or "EUR").strip().upper(),
                }
                if row["fornecedor"] and row["data"] and row["total"]:
                    return row, raw, attempt, round(time.perf_counter() - start, 1), True
                # A JSON object without the essential fields is not an invoice.
                last_err = "resposta incompleta"
            else:
                last_err = "resposta sem JSON"
        except urllib.error.HTTPError as exc:
            last_err = f"HTTP {exc.code}"
            # A client error (unknown model, bad request) will not fix itself on retry.
            if can_retry and exc.code >= 500:
                print(f"  tentativa {attempt} falhou ({last_err}); a repetir em 2 s…")
                time.sleep(2.0)
                continue
            break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = str(exc)[:220]
            # Network and timeout problems are worth another try.
            if can_retry:
                print(f"  tentativa {attempt} falhou ({last_err[:90]}); a repetir em 2 s…")
                time.sleep(2.0)
                continue
            break
        except (RuntimeError, ValueError) as exc:
            last_err = str(exc)[:220] or exc.__class__.__name__
            # Only retry on GPU glitches; invalid JSON or a model error is not transient.
            if can_retry and any(m in last_err.lower() for m in TRANSIENT):
                print(f"  tentativa {attempt} falhou ({last_err[:90]}); a repetir em 2 s…")
                time.sleep(2.0)
                continue
            break
        if can_retry:
            # The model replied, but there was no JSON object in the reply: ask again.
            print(f"  tentativa {attempt} falhou ({last_err}); a repetir em 2 s…")
            time.sleep(2.0)
            continue
        break
    empty = {column: "" for column in COLUMNS}
    empty["ficheiro"] = path.name
    return empty, last_err or "sem resposta", attempts or 1, round(time.perf_counter() - start, 1), False


def main() -> int:
    OUT_RAW.mkdir(parents=True, exist_ok=True)
    # The truth file lists the invoices to process and the values we expect.
    truth = json.loads(VERDADE.read_text(encoding="utf-8"))["faturas"]
    rows = []
    failures = []
    for item in truth:
        path = FATURAS / item["ficheiro"]
        print(f"a ler {path.name} com {MODEL}…")
        row, raw, attempt, elapsed, ok = extract(path)
        (OUT_RAW / (path.stem + ".json")).write_text(raw, encoding="utf-8")
        if ok:
            print(f"  tentativas={attempt} tempo={elapsed} s | {row.get('fornecedor')!r} | {row.get('numero_fatura')!r} | total={row.get('total')!r}")
            rows.append(row)
        else:
            failures.append(path.name)
            print(f"  FALHOU após {attempt} tentativa(s), {elapsed} s: {raw[:120]}")

    if failures:
        # Never replace a good CSV with a partial one: fail loudly instead.
        print(f"ATENÇÃO: {len(failures)} fatura(s) sem dados: {', '.join(failures)}")
        print("O CSV existente não foi alterado. Corre o script outra vez quando o Ollama estiver disponível.")
        return 1

    # utf-8-sig adds a BOM so Excel opens the CSV with the accents in the right place.
    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    # Keep a copy of the cleaned rows as JSON too (handy when debugging).
    (OUT_RAW / "extracao_modelo.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CSV bruto:", CSV_OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
