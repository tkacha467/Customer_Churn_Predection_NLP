"""VAJRA Techworks — Minimalist Commercial A4 PDF Payment Receipt Generator (V2)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from typing import Iterable

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from backend.app.core.brand_assets import get_vajra_logo_png

INK = colors.HexColor("#181A18")
BODY = colors.HexColor("#4A4F4A")
MUTED = colors.HexColor("#737873")
RULE = colors.HexColor("#E2E3DE")
EMERALD = colors.HexColor("#174D3A")
GOLD = colors.HexColor("#B89758")
TEST_INK = colors.HexColor("#8A5A14")
TEST_BG = colors.HexColor("#FDF8EE")
TEST_BORDER = colors.HexColor("#EFE0BE")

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
    Generate a clean, print-friendly A4 PDF payment receipt from an immutable snapshot.

    Refuses to generate confirmed receipts for pending, failed, or unconfirmed payments.
    """
    norm_status = (payment_status or "").strip().lower()
    if norm_status not in ("paid", "manual_confirmed"):
        raise ValueError(f"Cannot generate confirmed payment receipt for status '{payment_status}'.")
    if not receipt_number or not str(receipt_number).strip():
        raise ValueError("Receipt number is required to generate a payment receipt PDF.")

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    mx = 22 * mm
    cw = width - 2 * mx

    y = height - 22 * mm

    # Optional subtle test banner (staging / QA only)
    if is_test:
        c.setFillColor(TEST_BG)
        c.setStrokeColor(TEST_BORDER)
        c.setLineWidth(0.6)
        c.rect(mx, y - 7 * mm, cw, 8 * mm, stroke=1, fill=1)
        c.setFillColor(TEST_INK)
        c.setFont("Helvetica-Bold", 7.8)
        c.drawCentredString(width / 2, y - 4.3 * mm, "TEST DOCUMENT  —  NOT A REAL PAYMENT  (STAGING / QA)")
        y -= 16 * mm

    # Minimal white header row: Brand left, Receipt title right
    logo_bytes = get_vajra_logo_png(128)
    c.drawImage(
        ImageReader(BytesIO(logo_bytes)),
        mx,
        y - 10 * mm,
        width=11 * mm,
        height=11 * mm,
        mask="auto",
    )
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 14.5)
    c.drawString(mx + 14.5 * mm, y - 4.8 * mm, "VAJRA Techworks")
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.5)
    c.drawString(mx + 14.5 * mm, y - 9.2 * mm, "vajra-tech.in")

    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(width - mx, y - 4.2 * mm, "Payment Receipt")
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.8)
    c.drawRightString(width - mx, y - 9.2 * mm, receipt_number)

    y -= 18 * mm
    # Crisp emerald primary rule + delicate gold accent
    c.setStrokeColor(EMERALD)
    c.setLineWidth(1.2)
    c.line(mx, y, width - mx, y)
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.5)
    c.line(mx, y - 1.2 * mm, mx + 26 * mm, y - 1.2 * mm)

    y -= 13 * mm

    # Clean borderless 2-column metadata grid
    col2_x = mx + cw * 0.54
    c.setFillColor(MUTED)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(mx, y, "BILLED TO")
    c.drawString(col2_x, y, "PAYMENT SUMMARY")

    y -= 6.5 * mm
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(mx, y, (business_name or "Customer")[:42])
    c.setFont("Helvetica", 9.2)
    c.drawString(col2_x, y, f"Payment Date:  {payment_date}")

    y -= 5.8 * mm
    c.setFillColor(BODY)
    c.setFont("Helvetica", 9.2)
    c.drawString(mx, y, (customer_name or "")[:44])
    c.drawString(col2_x, y, f"Reference:  {(payment_reference or 'Confirmed via Admin')[:34]}")

    y -= 5.4 * mm
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.8)
    c.drawString(mx, y, (customer_email or "")[:48])
    c.setFillColor(EMERALD)
    c.setFont("Helvetica-Bold", 8.8)
    status_label = "Paid & Confirmed" if norm_status == "paid" else "Manually Confirmed"
    c.drawString(col2_x, y, f"Status:  {status_label}")

    y -= 16 * mm

    # Itemized financial table (hairline rules only)
    c.setStrokeColor(INK)
    c.setLineWidth(0.9)
    c.line(mx, y, width - mx, y)
    y -= 5.5 * mm
    c.setFillColor(MUTED)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(mx, y, "DESCRIPTION")
    c.drawString(mx + cw * 0.46, y, "SERVICE PERIOD")
    c.drawRightString(width - mx, y, "AMOUNT")
    y -= 3.5 * mm
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.line(mx, y, width - mx, y)

    y -= 8 * mm
    products_str = ", ".join(purchased_products) or "VAJRA Subscription"
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(mx, y, plan_name)
    c.setFillColor(INK)
    c.setFont("Helvetica", 9.2)
    c.drawString(mx + cw * 0.46, y, duration_label)
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(width - mx, y, format_indian_amount(base_price, currency))

    y -= 5.5 * mm
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.2)
    c.drawString(mx, y, products_str)
    c.drawString(mx + cw * 0.46, y, f"{start_date} – {expiry_date}")

    y -= 8 * mm
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.line(mx, y, width - mx, y)

    # Right-aligned totals ledger
    totals_label_x = mx + cw * 0.56
    y -= 8 * mm
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 9.2)
    c.drawString(totals_label_x, y, "Subtotal")
    c.setFillColor(INK)
    c.drawRightString(width - mx, y, format_indian_amount(base_price, currency))

    if discount_amount and float(discount_amount) > 0:
        y -= 6.5 * mm
        c.setFillColor(MUTED)
        c.drawString(totals_label_x, y, "Discount")
        c.setFillColor(EMERALD)
        c.drawRightString(width - mx, y, f"- {format_indian_amount(discount_amount, currency)}")

    y -= 5.5 * mm
    c.setStrokeColor(INK)
    c.setLineWidth(0.9)
    c.line(totals_label_x, y, width - mx, y)

    y -= 7.5 * mm
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(totals_label_x, y, "Total paid")
    c.setFillColor(EMERALD)
    c.setFont("Helvetica-Bold", 11.5)
    c.drawRightString(width - mx, y, format_indian_amount(final_amount, currency))

    # Subtle legal disclaimer
    y -= 24 * mm
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.3)
    c.drawString(mx, y, "This is a payment receipt, not a GST tax invoice.")
    y -= 4.5 * mm
    c.drawString(mx, y, "Retain this receipt for your records. It confirms receipt of the subscription payment stated above.")

    # Minimal footer
    fy = 20 * mm
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.line(mx, fy + 6 * mm, width - mx, fy + 6 * mm)

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawString(mx, fy, f"Support: {SUPPORT_EMAIL}   ·   Website: {OFFICIAL_WEBSITE}")
    c.drawRightString(width - mx, fy, f"© {datetime.now().year} VAJRA Techworks")

    c.showPage()
    c.save()
    return buf.getvalue()
