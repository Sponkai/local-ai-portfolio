#!/usr/bin/env python3
"""Launcher used inside the Docker image: ``portfolio {a|b|c|d} [args...]``.

It is plain Python on purpose: it works the same on Windows and Linux, and
does not depend on shell line endings.
"""
from __future__ import annotations

import os
import sys

ROOT = "/app"

DEMOS = {
    "a": ("A", "assistente_privado.py"),
    "b": ("B", "extrair_faturas.py"),
    "c": ("C", "organizador.py"),
    "d": ("D", "gerar_capas.py"),
}

HELP = """Usage inside the container:  portfolio {a|b|c|d} [script arguments...]

  a  Demo A - private document assistant (needs the Ollama container)
       e.g.  a --cli "Qual e o prazo maximo de pagamento a fornecedores?"
  b  Demo B - invoice extraction to CSV (needs the Ollama container, no arguments)
  c  Demo C - private folder organiser
       e.g.  c --json        c --aplicar --json
  d  Demo D - offline cover generator (no arguments)

With Docker Compose, from the project folder:
  docker compose run --rm tools a --cli "Qual e o prazo maximo de pagamento a fornecedores?"
  docker compose run --rm tools b
  docker compose run --rm tools c --json
  docker compose run --rm tools d
"""


def main(argv: list[str]) -> int:
    if not argv or argv[0].lower() in ("help", "-h", "--help"):
        print(HELP)
        return 0
    key = argv[0].lower()
    if key not in DEMOS:
        print(f"unknown demo {argv[0]!r}\n")
        print(HELP)
        return 2
    folder, script = DEMOS[key]
    path = os.path.join(ROOT, "demos", folder, script)
    # Replace this process with the demo so exit codes and Ctrl+C go straight to it.
    os.execv(sys.executable, [sys.executable, "-u", path, *argv[1:]])
    return 0  # not reached


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
