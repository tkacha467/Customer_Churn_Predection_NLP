"""Server-side A4 PDF payment receipt generator for VAJRA Techworks (ReportLab)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from typing import Iterable, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from backend.app.core.brand_assets import get_vajra_logo_png

DEEP_EMERALD = colors.HexColor("#174D3A")
MUTED_GOLD = colors.HexColor("#C6A66B")
VAJRA_PURPLE = colors.HexColor("#7E14FF")
FOREST_CHARCOAL = colors.HexColor("#26352D")
MUTED_GREY_GREEN = colors.HexColor("#718078")
WARM_IVORY = colors.HexColor("#F5F3EC")
SUBTLE_BORDER = colors.HexColor("#E3E8E3")
SUCCESS_BG = colors.HexColor("#E8F5EE")
SUCCESS_TEXT = colors.HexColor("#1D7A4D")
TEST_BG = colors.HexColor("#FEF7E6")
TEST_BORDER = colors.HexColor("#F9DF9C")
TEST_TEXT = colors.HexColor("#945B09")

SUPPORT_EMAIL = "vajra.techworks@gmail.com"
OFFICIAL_WEBSITE = "https://vajra-tech.in"


def format_indian_amount(amount: float | Decimal, currency: str = "INR") -> str:
    """Accurate decimal formatting with Indian grouping for INR (e.g. INR 1,23,456.00)."""
    dec = Decimal(str(amount or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if dec < 0 else ""
    abs_dec = abs(dec)
    int_part, frac_part = f"{abs_dec:.2f}".split(".")
    cur = (currency or "INR").strip().upper()
    if cur == "INR" and len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        grouped = ",".join(reversed(groups)) + "," + last3
    else:
        grouped = f"{int(int_part):,}"
    return f"{sign}{cur} {grouped}.{frac_part}"


def generate_payment_receipt_pdf(
    *,
    receipt_number: str,
    customer_name: str,
    business_name: str,
    customer_email: str,
    payment_date: str,
    payment_reference: str,
    payment_status: str,
    purchased_products: Iterable[str],
    plan_name: str,
    duration_label: str,
    start_date: str,
    expiry_date: str,
    base_price: float,
    discount_amount: float,
    final_amount: float,
    currency: str = "INR",
    is_test: bool = False,
) -> bytes:
    """
    Generate an A4 PDF payment receipt from an immutable payment snapshot.

    Refuses to generate a receipt for pending, failed, or unconfirmed payments.
    """
    norm_status = (payment_status or "").strip().lower()
    if norm_status not in ("paid", "manual_confirmed"):
        raise ValueError(f"Cannot generate confirmed payment receipt for status '{payment_status}'.")
    if not receipt_number or not str(receipt_number).strip():
        raise ValueError("Receipt number is required to generate a payment receipt PDF.")

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    margin_x = 18 * mm
    content_w = width - 2 * margin_x

    # Top branded emerald band
    header_h = 34 * mm
    c.setFillColor(DEEP_EMERALD)
    c.rect(0, height - header_h, width, header_h, stroke=0, fill=1)

    # Gold hairline below header
    c.setFillColor(MUTED_GOLD)
    c.rect(0, height - header_h - 1.6 * mm, width, 1.6 * mm, stroke=0, fill=1)

    # Official VAJRA PNG logo
    logo_bytes = get_vajra_logo_png(128)
    c.drawImage(
        ImageReader(BytesIO(logo_bytes)),
        margin_x,
        height - 25 * mm,
        width=16 * mm,
        height=16 * mm,
        mask="auto",
    )

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 17)
    c.drawString(margin_x + 20 * mm, height - 15.5 * mm, "VAJRA Techworks")
    c.setFillColor(colors.HexColor("#DCE5DD"))
    c.setFont("Helvetica", 9.5)
    c.drawString(margin_x + 20 * mm, height - 21 * mm, "Enterprise Customer Experience & Digital Presence")

    # Right header title
    c.setFillColor(MUTED_GOLD)
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(width - margin_x, height - 15.5 * mm, "PAYMENT RECEIPT")
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 9.5)
    c.drawRightString(width - margin_x, height - 21 * mm, receipt_number)

    y = height - header_h - 12 * mm

    # Optional test watermark banner
    if is_test:
        c.setFillColor(TEST_BG)
        c.setStrokeColor(TEST_BORDER)
        c.roundRect(margin_x, y - 9 * mm, content_w, 10 * mm, 2 * mm, stroke=1, fill=1)
        c.setFillColor(TEST_TEXT)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawCentredString(width / 2, y - 5.5 * mm, "TEST — NOT A REAL PAYMENT (STAGING / QA DOCUMENT)")
        y -= 16 * mm

    # Status pill + Receipt summary row
    c.setFillColor(SUCCESS_BG)
    c.setStrokeColor(colors.HexColor("#BFE4CE"))
    c.roundRect(margin_x, y - 7 * mm, 44 * mm, 8 * mm, 4 * mm, stroke=1, fill=1)
    c.setFillColor(SUCCESS_TEXT)
    c.setFont("Helvetica-Bold", 8.5)
    status_label = "PAID & CONFIRMED" if norm_status == "paid" else "MANUALLY CONFIRMED"
    c.drawCentredString(margin_x + 22 * mm, y - 4.2 * mm, status_label)

    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica", 9)
    c.drawRightString(width - margin_x, y - 4 * mm, f"Issued: {payment_date}")
    y -= 15 * mm

    # Two-column Customer / Payment info card
    card_h = 34 * mm
    c.setFillColor(WARM_IVORY)
    c.setStrokeColor(SUBTLE_BORDER)
    c.roundRect(margin_x, y - card_h, content_w, card_h, 2.5 * mm, stroke=1, fill=1)

    col_mid = margin_x + content_w / 2 + 4 * mm
    # Left column: Billed To
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin_x + 5 * mm, y - 7 * mm, "RECEIVED FROM")
    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(margin_x + 5 * mm, y - 13 * mm, (business_name or "Customer")[:42])
    c.setFont("Helvetica", 9.5)
    c.drawString(margin_x + 5 * mm, y - 19 * mm, (customer_name or "")[:45])
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica", 9)
    c.drawString(margin_x + 5 * mm, y - 24.5 * mm, (customer_email or "")[:50])

    # Right column: Payment Info
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(col_mid, y - 7 * mm, "PAYMENT DETAILS")
    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica", 9.5)
    c.drawString(col_mid, y - 13 * mm, f"Receipt No: {receipt_number}")
    c.drawString(col_mid, y - 19 * mm, f"Payment Date: {payment_date}")
    c.drawString(col_mid, y - 24.5 * mm, f"Reference: {(payment_reference or 'Confirmed via Platform Admin')[:36]}")

    y -= card_h + 10 * mm

    # Subscription Details Table Header
    c.setFillColor(DEEP_EMERALD)
    c.rect(margin_x, y - 9 * mm, content_w, 9 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(margin_x + 4 * mm, y - 6 * mm, "SUBSCRIPTION ITEM")
    c.drawString(margin_x + 92 * mm, y - 6 * mm, "PERIOD & DURATION")
    c.drawRightString(width - margin_x - 4 * mm, y - 6 * mm, "AMOUNT")
    y -= 9 * mm

    # Line item row
    products_str = ", ".join(purchased_products) or "VAJRA Subscription"
    row_h = 22 * mm
    c.setFillColor(colors.white)
    c.setStrokeColor(SUBTLE_BORDER)
    c.rect(margin_x, y - row_h, content_w, row_h, stroke=1, fill=1)

    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(margin_x + 4 * mm, y - 7.5 * mm, plan_name)
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica", 8.5)
    c.drawString(margin_x + 4 * mm, y - 13 * mm, products_str[:52])

    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica", 9)
    c.drawString(margin_x + 92 * mm, y - 7.5 * mm, duration_label)
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica", 8.5)
    c.drawString(margin_x + 92 * mm, y - 13 * mm, f"{start_date}  to  {expiry_date}")

    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(width - margin_x - 4 * mm, y - 9 * mm, format_indian_amount(base_price, currency))
    y -= row_h + 6 * mm

    # Totals block (right-aligned)
    totals_x = width - margin_x - 78 * mm
    totals_w = 78 * mm

    c.setFont("Helvetica", 9.5)
    c.setFillColor(MUTED_GREY_GREEN)
    c.drawString(totals_x, y - 4 * mm, "Original Plan Price")
    c.setFillColor(FOREST_CHARCOAL)
    c.drawRightString(width - margin_x - 4 * mm, y - 4 * mm, format_indian_amount(base_price, currency))
    y -= 7 * mm

    if discount_amount and float(discount_amount) > 0:
        c.setFillColor(MUTED_GREY_GREEN)
        c.drawString(totals_x, y - 4 * mm, "Discount")
        c.setFillColor(SUCCESS_TEXT)
        c.drawRightString(width - margin_x - 4 * mm, y - 4 * mm, f"- {format_indian_amount(discount_amount, currency)}")
        y -= 7 * mm

    # Highlighted Final Paid box
    c.setFillColor(DEEP_EMERALD)
    c.roundRect(totals_x - 3 * mm, y - 12 * mm, totals_w + 3 * mm, 12 * mm, 2 * mm, stroke=0, fill=1)
    c.setFillColor(MUTED_GOLD)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(totals_x, y - 7.5 * mm, "TOTAL PAID")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(width - margin_x - 4 * mm, y - 7.5 * mm, format_indian_amount(final_amount, currency))
    y -= 24 * mm

    # Accent notice line
    c.setStrokeColor(MUTED_GOLD)
    c.setLineWidth(0.8)
    c.line(margin_x, y, margin_x + content_w, y)
    y -= 8 * mm

    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(margin_x, y, "Important Notice")
    y -= 5.5 * mm
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica", 8.5)
    c.drawString(margin_x, y, "This is a payment receipt, not a GST tax invoice.")
    y -= 4.5 * mm
    c.drawString(margin_x, y, "Please retain this document for your accounting records. It confirms receipt of the subscription payment stated above.")

    # Footer
    footer_y = 18 * mm
    c.setStrokeColor(SUBTLE_BORDER)
    c.setLineWidth(0.6)
    c.line(margin_x, footer_y + 7 * mm, width - margin_x, footer_y + 7 * mm)

    c.setFillColor(FOREST_CHARCOAL)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(margin_x, footer_y + 1.5 * mm, "VAJRA Techworks")
    c.setFillColor(MUTED_GREY_GREEN)
    c.setFont("Helvetica", 8)
    c.drawString(margin_x, footer_y - 3.5 * mm, f"Support: {SUPPORT_EMAIL}  |  Website: {OFFICIAL_WEBSITE}")

    year = datetime.now().year
    c.drawRightString(width - margin_x, footer_y - 3.5 * mm, f"© {year} VAJRA Techworks")

    # Purple subtle corner accent bar
    c.setFillColor(VAJRA_PURPLE)
    c.rect(0, 0, width, 2.2 * mm, stroke=0, fill=1)

    c.showPage()
    c.save()
    return buf.getvalue()
