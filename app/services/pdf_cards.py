from __future__ import annotations

from io import BytesIO

import qrcode
from qrcode.image.svg import SvgPathImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.config import THEMES


def generate_qr_svg(url: str) -> str:
    qr = qrcode.QRCode(version=None, box_size=10, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(image_factory=SvgPathImage)
    buf = BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def _qr_png_reader(url: str, fill_color: str = "#1A1A1A", back_color: str = "#FFFFFF") -> ImageReader:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=12,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill_color, back_color=back_color).convert("RGB")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _draw_table_card(c: canvas.Canvas, x: float, y: float, w: float, h: float, event: dict, join_url: str, brand_domain: str, token_budget: int = 18) -> None:
    theme = THEMES.get(event.get("theme_key") or "terracotta", THEMES["terracotta"])
    bg = colors.HexColor(theme["paper"] if theme["key"] != "midnight" else "#FAF7F2")
    accent = colors.HexColor(theme["accent"])
    ink = colors.HexColor(theme["ink"] if theme["key"] != "midnight" else "#1B263D")

    # Background & border
    c.setFillColor(bg)
    c.setStrokeColor(accent)
    c.setLineWidth(1.5)
    c.roundRect(x, y, w, h, 6 * mm, fill=1, stroke=1)

    cx = x + w / 2

    # Header eyebrow
    c.setFillColor(accent)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(cx, y + h - 14 * mm, "ESKUVOI TIPPJATEK  /  WEDDING GAME")

    # Couple title
    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 20)
    c.drawCentredString(cx, y + h - 24 * mm, event["title"][:28])

    # QR Code
    qr_size = 54 * mm
    qr_reader = _qr_png_reader(join_url, fill_color=theme["ink"] if theme["key"] != "midnight" else "#121A2B")
    c.setFillColor(colors.white)
    c.roundRect(cx - qr_size / 2 - 3 * mm, y + h - 84 * mm - 3 * mm, qr_size + 6 * mm, qr_size + 6 * mm, 4 * mm, fill=1, stroke=0)
    c.drawImage(qr_reader, cx - qr_size / 2, y + h - 84 * mm, width=qr_size, height=qr_size)

    # Instructions HU + EN (ASCII-safe fallback with standard Helvetica for guaranteed portability)
    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(cx, y + 48 * mm, "1. Olvasd be a QR-kodot   2. Ird be a neved   3. Tippelj!")
    c.setFont("Helvetica", 9.5)
    c.drawCentredString(cx, y + 40 * mm, "Scan the QR · Enter your name · Play with free tokens!")

    c.setFillColor(accent)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawCentredString(cx, y + 29 * mm, f"{token_budget} ingyen zseton · 1-3 zseton/kerdes · letoltes nelkul")

    # URL + viral footer
    c.setFillColor(ink)
    c.setFont("Helvetica", 8.5)
    c.drawCentredString(cx, y + 18 * mm, join_url.replace("https://", "").replace("http://", ""))
    c.setFillColor(accent)
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(cx, y + 9 * mm, f"Powered by {brand_domain}")


def build_a6_table_cards_pdf(event: dict, join_url: str, brand_domain: str = "guessido.com", token_budget: int = 18) -> bytes:
    """Two A6 table cards per A4 page with subtle crop marks for easy cutting."""
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    page_w, page_h = A4

    card_w = 105 * mm
    card_h = 132 * mm
    margin_x = (page_w - card_w) / 2
    gap_y = 12 * mm
    start_y = (page_h - (2 * card_h + gap_y)) / 2

    # Draw 2 cards vertically centered
    _draw_table_card(c, margin_x, start_y, card_w, card_h, event, join_url, brand_domain, token_budget=token_budget)
    _draw_table_card(c, margin_x, start_y + card_h + gap_y, card_w, card_h, event, join_url, brand_domain, token_budget=token_budget)

    # Dashed cut line between cards
    c.setStrokeColor(colors.Color(0.5, 0.5, 0.5, alpha=0.4))
    c.setDash(3, 3)
    mid_y = start_y + card_h + gap_y / 2
    c.line(15 * mm, mid_y, page_w - 15 * mm, mid_y)

    c.showPage()
    c.save()
    return buf.getvalue()


def build_a4_poster_pdf(event: dict, join_url: str, brand_domain: str = "guessido.com", token_budget: int = 18) -> bytes:
    """Full-page A4 welcome poster for reception entrance or bar counter."""
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    page_w, page_h = A4
    theme = THEMES.get(event.get("theme_key") or "terracotta", THEMES["terracotta"])
    bg = colors.HexColor(theme["paper"] if theme["key"] != "midnight" else "#FAF7F2")
    accent = colors.HexColor(theme["accent"])
    ink = colors.HexColor(theme["ink"] if theme["key"] != "midnight" else "#1B263D")

    c.setFillColor(bg)
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)

    c.setStrokeColor(accent)
    c.setLineWidth(2.5)
    c.roundRect(14 * mm, 14 * mm, page_w - 28 * mm, page_h - 28 * mm, 10 * mm, fill=0, stroke=1)

    cx = page_w / 2
    c.setFillColor(accent)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(cx, page_h - 38 * mm, "ESKUVOI TIPPJATEK  /  WEDDING PREDICTION GAME")

    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 38)
    c.drawCentredString(cx, page_h - 58 * mm, event["title"][:28])

    qr_size = 105 * mm
    qr_reader = _qr_png_reader(join_url, fill_color=theme["ink"] if theme["key"] != "midnight" else "#121A2B")
    c.setFillColor(colors.white)
    c.roundRect(cx - qr_size / 2 - 6 * mm, page_h - 178 * mm - 6 * mm, qr_size + 12 * mm, qr_size + 12 * mm, 6 * mm, fill=1, stroke=0)
    c.drawImage(qr_reader, cx - qr_size / 2, page_h - 178 * mm, width=qr_size, height=qr_size)

    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(cx, 88 * mm, "1. Olvasd be   ·   2. Add meg a neved   ·   3. Tippelj!")
    c.setFont("Helvetica", 14)
    c.drawCentredString(cx, 75 * mm, "Scan QR · Enter your name · Play with free tokens (no app needed)")

    c.setFillColor(accent)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(cx, 56 * mm, f"{token_budget} ingyenes jatekzseton · 1-3 zseton kerdesenkent")

    c.setFillColor(ink)
    c.setFont("Helvetica", 12)
    c.drawCentredString(cx, 38 * mm, join_url.replace("https://", "").replace("http://", ""))

    c.setFillColor(accent)
    c.setFont("Helvetica", 10)
    c.drawCentredString(cx, 24 * mm, f"Ti is ilyet szeretnetek? -> {brand_domain}")

    c.showPage()
    c.save()
    return buf.getvalue()
