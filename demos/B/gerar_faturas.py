#!/usr/bin/env python3
"""Demo B — creates five fake invoices (PNG + PDF) and the expected answers.

Every company, tax number, address and IBAN here is invented. The point is to
have realistic-looking Portuguese invoices to test the extraction script
against, plus a "ground truth" file so we can check the model's output field
by field. Needs Pillow and nothing else.

Usage:
    python gerar_faturas.py
    python gerar_faturas.py --pasta faturas --verdade verdade.json
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
W, H = 1000, 1414  # A4 proportions at roughly 120 dpi

# Windows fonts. If one is missing, _font() falls back to Pillow's default.
FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
FONT_REG = str(FONT_DIR / "segoeui.ttf")
FONT_BOLD = str(FONT_DIR / "segoeuib.ttf")
FONT_DISPLAY = str(FONT_DIR / "bahnschrift.ttf")
FONT_MONO = str(FONT_DIR / "consola.ttf")

# The imaginary client. Its tax number and address are made up like everything else.
CLIENTE = {
    "nome": "Escritório Atlântico, Lda.",
    "nif": "509876543",
    "nif_fmt": "509 876 543",
    "morada": "Rua do Farol 24, 2.º Dto · 4050-000 Porto",
}


def money(value: Decimal) -> str:
    """European number format: 1095,32 (no thousands separator)."""
    return f"{value:.2f}".replace(".", ",")


def cents(value: str | float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# One invoice line: quantity x unit price, with its own VAT rate.
@dataclass
class Line:
    descricao: str
    qtd: Decimal
    preco: Decimal
    iva_pct: int

    @property
    def base(self) -> Decimal:
        return cents(self.qtd * self.preco)

    @property
    def iva(self) -> Decimal:
        return cents(self.base * Decimal(self.iva_pct) / Decimal(100))


# A whole invoice. Totals are always calculated here, never typed by hand.
@dataclass
class Invoice:
    slug: str
    fornecedor: str
    morada: str
    nif: str
    email: str
    telefone: str
    numero: str
    data: str  # AAAA-MM-DD
    lines: list[Line]
    iban: str
    accent: tuple[int, int, int]
    nota: str = ""
    moeda: str = "EUR"
    _totais: dict = field(default_factory=dict, init=False)

    def compute(self) -> dict:
        base = cents(sum((l.base for l in self.lines), Decimal("0")))
        iva = cents(sum((l.iva for l in self.lines), Decimal("0")))
        total = cents(base + iva)
        rates = sorted({l.iva_pct for l in self.lines})
        self._totais = {"base": base, "iva": iva, "total": total, "rates": rates}
        return self._totais


# Five made-up suppliers, mixing the 6%, 13% and 23% VAT rates used in Portugal.
INVOICES: list[Invoice] = [
    Invoice(
        slug="fatura_01_atlantico_papelaria",
        fornecedor="Atlântico Papelaria, Lda.",
        morada="Rua das Flores 18 · 4000-123 Porto",
        nif="501234567",
        email="faturacao@atlanticopapelaria.example",
        telefone="+351 220 000 101",
        numero="FT 2026/0042",
        data="2026-11-03",
        lines=[
            Line("Papel A4 80 g (caixa 5 resmas)", Decimal("4"), Decimal("22.50"), 23),
            Line("Tinteiro preto 60 ml", Decimal("3"), Decimal("10.00"), 23),
        ],
        iban="PT50 0000 0001 2345 6789 0123 4",
        accent=(13, 110, 128),
    ),
    Invoice(
        slug="fatura_02_douro_informatica",
        fornecedor="Douro Informática, S.A.",
        morada="Av. da Boavista 1200 · 4100-130 Porto",
        nif="503456789",
        email="faturacao@douroinformatica.example",
        telefone="+351 226 000 202",
        numero="2026-1187",
        data="2026-11-14",
        lines=[
            Line("Licença software de gestão (anual)", Decimal("1"), Decimal("640.50"), 23),
            Line("Disco SSD 1 TB", Decimal("1"), Decimal("250.00"), 23),
        ],
        iban="PT50 0000 0002 3456 7890 1234 5",
        accent=(36, 70, 160),
    ),
    Invoice(
        slug="fatura_03_lisboa_energia_verde",
        fornecedor="Lisboa Energia Verde, Lda.",
        morada="Rua do Sol 5 · 1100-001 Lisboa",
        nif="509111222",
        email="clientes@lisboaenergiaverde.example",
        telefone="+351 210 000 303",
        numero="EL-99231",
        data="2026-10-28",
        lines=[
            Line("Eletricidade escritório — 2 450 kWh", Decimal("1"), Decimal("210.40"), 6),
        ],
        iban="PT50 0000 0003 4567 8901 2345 6",
        accent=(24, 128, 84),
        nota="Consumo de outubro de 2026, contador 0042. Potência contratada: 10,35 kVA.",
    ),
    Invoice(
        slug="fatura_04_sintra_limpeza",
        fornecedor="Sintra Serviços de Limpeza, Unipessoal Lda.",
        morada="Rua das Padarias 7 · 2710-520 Sintra",
        nif="515777333",
        email="geral@sintralimpeza.example",
        telefone="+351 219 000 404",
        numero="2026/310",
        data="2026-12-01",
        lines=[
            Line("Limpeza mensal — novembro 2026", Decimal("22"), Decimal("18.00"), 23),
            Line("Consumíveis de limpeza", Decimal("1"), Decimal("64.00"), 23),
        ],
        iban="PT50 0000 0004 5678 9012 3456 7",
        accent=(176, 102, 24),
    ),
    Invoice(
        slug="fatura_05_cafe_central",
        fornecedor="Café Central do Porto, Lda.",
        morada="Praça da República 30 · 4000-195 Porto",
        nif="502888444",
        email="eventos@cafecentralporto.example",
        telefone="+351 222 000 505",
        numero="FC 8812",
        data="2026-12-05",
        lines=[
            Line("Catering reunião de sócios (25 pax)", Decimal("25"), Decimal("3.00"), 13),
        ],
        iban="PT50 0000 0005 6789 0123 4567 8",
        accent=(140, 32, 52),
        nota="Serviço de coffee-break da manhã (10:30–11:00).",
    ),
]


# ---------------------------------------------------------------------------
# Drawing the invoice page with Pillow
# ---------------------------------------------------------------------------
def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    """Load a TrueType font, falling back to Pillow's built-in one if the file is missing."""
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _fmt_date_pt(iso: str) -> str:
    """2026-11-03 -> 03/11/2026, the way Portuguese invoices write dates."""
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def draw_invoice(inv: Invoice) -> Image.Image:
    """Draw one A4 invoice as an image."""
    totals = inv.compute()
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    accent = inv.accent
    ink = (24, 32, 44)
    muted = (96, 108, 122)
    soft = (244, 246, 249)
    line = (214, 220, 228)

    # Supplier name in the header: shrink it until it fits next to "FATURA".
    f_vendor = _font(FONT_BOLD, 40)
    for size in (40, 36, 32, 30, 28, 26):
        f_vendor = _font(FONT_BOLD, size)
        if d.textlength(inv.fornecedor, font=f_vendor) <= 690:
            break
    f_tag = _font(FONT_DISPLAY, 26)
    f_doc = _font(FONT_DISPLAY, 30)
    f_h = _font(FONT_BOLD, 22)
    f_body = _font(FONT_REG, 21)
    f_small = _font(FONT_REG, 18)
    f_mono = _font(FONT_MONO, 20)
    f_total = _font(FONT_BOLD, 32)
    f_total_lbl = _font(FONT_BOLD, 22)

    # Coloured header band
    d.rectangle([0, 0, W, 172], fill=accent)
    d.rectangle([0, 172, W, 180], fill=(255, 255, 255))
    d.rectangle([0, 180, W, 186], fill=accent)
    d.text((64, 46), inv.fornecedor, font=f_vendor, fill=(255, 255, 255))
    d.text((66, 104), "CONTABILIDADE E SERVIÇOS · DESDE 1998", font=f_tag, fill=(255, 255, 255))
    d.text((W - 64, 44), "FATURA", font=f_doc, fill=(255, 255, 255), anchor="ra")
    d.text((W - 64, 88), f"N.º {inv.numero}", font=f_h, fill=(255, 255, 255), anchor="ra")
    d.text((W - 64, 122), f"Data: {_fmt_date_pt(inv.data)}", font=f_body, fill=(255, 255, 255), anchor="ra")

    # Supplier details on the left, document box on the right
    y = 224
    d.text((64, y), "EMITENTE", font=f_tag, fill=accent)
    d.text((64, y + 38), inv.fornecedor, font=f_h, fill=ink)
    d.text((64, y + 70), inv.morada, font=f_body, fill=ink)
    d.text((64, y + 102), f"NIF: {inv.nif[0:3]} {inv.nif[3:6]} {inv.nif[6:9]}", font=f_body, fill=ink)
    d.text((64, y + 134), inv.email, font=f_small, fill=muted)
    d.text((64, y + 160), inv.telefone, font=f_small, fill=muted)

    box_x, box_y, box_w = 620, 220, 316
    d.rounded_rectangle([box_x, box_y, box_x + box_w, box_y + 186], radius=10, fill=soft, outline=line, width=2)
    d.text((box_x + 20, box_y + 18), "DADOS DO DOCUMENTO", font=f_tag, fill=accent)
    rows = [("Número", inv.numero), ("Data", _fmt_date_pt(inv.data)), ("Moeda", "EUR (euro)")]
    for i, (label, value) in enumerate(rows):
        ry = box_y + 62 + i * 38
        d.text((box_x + 20, ry), label, font=f_small, fill=muted)
        d.text((box_x + box_w - 20, ry), value, font=f_h, fill=ink, anchor="ra")

    # Customer block
    cy = 440
    d.text((64, cy), "CLIENTE", font=f_tag, fill=accent)
    d.text((64, cy + 36), CLIENTE["nome"], font=f_h, fill=ink)
    d.text((64, cy + 68), CLIENTE["morada"], font=f_body, fill=ink)
    d.text((64, cy + 100), f"NIF: {CLIENTE['nif_fmt']}", font=f_body, fill=ink)

    # Line items table
    ty = 606
    col_desc, col_qtd, col_pu, col_iva, col_tot = 64, 550, 740, 840, 944
    d.rectangle([42, ty - 12, W - 42, ty + 34], fill=accent)
    d.text((col_desc, ty), "DESCRIÇÃO", font=f_tag, fill=(255, 255, 255))
    d.text((col_qtd, ty), "QTD.", font=f_tag, fill=(255, 255, 255), anchor="ra")
    d.text((col_pu, ty), "PREÇO UNIT.", font=f_tag, fill=(255, 255, 255), anchor="ra")
    d.text((col_iva, ty), "IVA", font=f_tag, fill=(255, 255, 255), anchor="ra")
    d.text((col_tot, ty), "TOTAL", font=f_tag, fill=(255, 255, 255), anchor="ra")

    ry = ty + 56
    for idx, ln in enumerate(inv.lines):
        if idx % 2 == 1:
            d.rectangle([42, ry - 8, W - 42, ry + 34], fill=soft)
        f_line = f_body
        if d.textlength(ln.descricao, font=f_line) > 425:
            f_line = _font(FONT_REG, 18)
        assert d.textlength(ln.descricao, font=f_line) <= 425, f"descrição longa: {ln.descricao}"
        d.text((col_desc, ry), ln.descricao, font=f_line, fill=ink)
        qtd_txt = f"{ln.qtd:.0f}" if ln.qtd == ln.qtd.to_integral_value() else f"{ln.qtd}"
        d.text((col_qtd, ry), qtd_txt, font=f_body, fill=ink, anchor="ra")
        d.text((col_pu, ry), money(ln.preco), font=f_body, fill=ink, anchor="ra")
        d.text((col_iva, ry), f"{ln.iva_pct}%", font=f_body, fill=ink, anchor="ra")
        d.text((col_tot, ry), money(ln.base), font=f_body, fill=ink, anchor="ra")
        d.line([42, ry + 42, W - 42, ry + 42], fill=line, width=1)
        ry += 58

    if inv.nota:
        d.text((64, ry + 10), inv.nota, font=f_small, fill=muted)
        ry += 40

    # Totals box
    tot_x, tot_w = 560, 376
    tot_y = ry + 40
    d.rounded_rectangle([tot_x, tot_y, tot_x + tot_w, tot_y + 214], radius=10, fill=soft, outline=line, width=2)
    d.text((tot_x + 22, tot_y + 16), "Base tributável", font=f_body, fill=ink)
    d.text((tot_x + tot_w - 22, tot_y + 16), money(totals["base"]) + " EUR", font=f_body, fill=ink, anchor="ra")
    rates_txt = " / ".join(f"{r}%" for r in totals["rates"])
    d.text((tot_x + 22, tot_y + 50), f"IVA ({rates_txt})", font=f_body, fill=ink)
    d.text((tot_x + tot_w - 22, tot_y + 50), money(totals["iva"]) + " EUR", font=f_body, fill=ink, anchor="ra")
    d.line([tot_x + 22, tot_y + 90, tot_x + tot_w - 22, tot_y + 90], fill=line, width=2)
    d.text((tot_x + 22, tot_y + 102), "TOTAL A PAGAR", font=f_total_lbl, fill=accent)
    d.text((tot_x + tot_w - 22, tot_y + 130), money(totals["total"]) + " EUR", font=f_total, fill=ink, anchor="ra")
    d.text((tot_x + 22, tot_y + 180), "Valores em euros (EUR)", font=f_small, fill=muted)

    # Payment terms, to the left of the totals
    due = (date.fromisoformat(inv.data) + timedelta(days=30)).isoformat()
    py = tot_y + 8
    d.text((64, py), "CONDIÇÕES DE PAGAMENTO", font=f_tag, fill=accent)
    d.text((64, py + 38), "Transferência bancária · prazo: 30 dias", font=f_body, fill=ink)
    d.text((64, py + 70), "IBAN: " + inv.iban, font=f_mono, fill=ink)
    d.text((64, py + 102), "Vencimento: " + _fmt_date_pt(due), font=f_small, fill=muted)

    # Footer (with a clear "demo document" note so nobody mistakes it for a real invoice)
    fy = H - 92
    d.line([64, fy - 16, W - 64, fy - 16], fill=line, width=2)
    d.text((64, fy), inv.fornecedor + " · NIF " + f"{inv.nif[0:3]} {inv.nif[3:6]} {inv.nif[6:9]}", font=f_small, fill=muted)
    d.text((64, fy + 28), "Documento de demonstração — empresa, NIF e IBAN fictícios; sem valor legal.", font=f_small, fill=(150, 158, 168))
    d.text((W - 64, fy + 28), "Página 1 de 1", font=f_small, fill=(150, 158, 168), anchor="ra")

    return img


def build_truth(inv: Invoice) -> dict:
    """Return the values we expect the extraction model to find on this invoice."""
    totals = inv.compute()
    return {
        "ficheiro": inv.slug + ".png",
        "fornecedor": inv.fornecedor,
        "numero_fatura": inv.numero,
        "data": inv.data,
        "nipc": inv.nif,
        "base": float(totals["base"]),
        "iva": float(totals["iva"]),
        "total": float(totals["total"]),
        "moeda": inv.moeda,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the five fake Demo B invoices (PNG + PDF) and the ground-truth file.")
    parser.add_argument("--pasta", default=str(BASE / "faturas"))
    parser.add_argument("--verdade", default=str(BASE / "verdade.json"))
    args = parser.parse_args(argv)

    out_dir = Path(args.pasta)
    out_dir.mkdir(parents=True, exist_ok=True)
    truth = []
    # Draw each invoice, save it as PNG and PDF, and collect its expected values.
    for inv in INVOICES:
        totals = inv.compute()
        # Sanity check: line totals must add up to the base, and base + VAT to the total.
        assert cents(sum((l.base for l in inv.lines), Decimal("0"))) == totals["base"]
        assert totals["base"] + totals["iva"] == totals["total"]
        img = draw_invoice(inv)
        png = out_dir / f"{inv.slug}.png"
        pdf = out_dir / f"{inv.slug}.pdf"
        img.save(png, "PNG", optimize=True)
        img.save(pdf, "PDF", resolution=150.0)
        truth.append(build_truth(inv))
        print(f"{png.name} | {inv.fornecedor} | {inv.numero} | base {money(totals['base'])} | IVA {money(totals['iva'])} | total {money(totals['total'])} EUR")

    Path(args.verdade).write_text(json.dumps({"cliente": CLIENTE, "faturas": truth}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(truth)} faturas geradas em {out_dir}")
    print(f"verdade guardada em {args.verdade}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
