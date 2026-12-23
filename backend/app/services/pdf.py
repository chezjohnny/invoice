from __future__ import annotations

import io
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from fpdf import FPDF
from fpdf.enums import MethodReturnValue
from PIL import Image

from app.models.invoice import InvoiceStatus
from app.services.customers import full_name
from app.services.invoices import invoice_amounts, invoice_total

if TYPE_CHECKING:
    from datetime import date

    from app.models.customer import Customer
    from app.models.invoice import Invoice, InvoiceLine, InvoiceReminder
    from app.models.tenant import TenantProfile

_M = 15  # left/right margin mm
_W = 210  # A4 width mm
_CW = [85, 18, 31, 31]  # column widths for lines table
_SLIP_Y = 192.0  # QR slip top y mm (297-105)
_PAGE_BOTTOM = 280.0  # where the lines stop on a page without the QR slip
_CONTINUED_Y = 26.0  # where the lines table goes on, on the following pages
# The logo fits this box at the top right, over the title: there it costs the
# lines table of the first page only a few mm.
_LOGO_Y = 10.0
_LOGO_MAX_W = 50.0
_LOGO_MAX_H = 18.0

# Embedded, one of the fonts the QR-bill guidelines allow: the PDF's built-in
# Helvetica only knows Latin-1, neither "Œil-de-Perdrix" nor a typographic "’".
_FONT = "LiberationSans"
_FONT_DIR = Path(__file__).resolve().parents[1] / "fonts"

Lang = Literal["en", "fr"]

# QR slip wording follows the SIX Swiss Payment Standards for each language.
_LABELS: dict[Lang, dict[str, str]] = {
    "en": {
        "invoice": "Invoice",
        "page": "Page {page}/{pages}",
        "phone": "Phone: {phone}",
        "vat_number": "VAT no.: {number}",
        "date": "Date:",
        "due": "Due:",
        "bill_to": "Bill to:",
        "description": "Description",
        "offered": "{description} (free)",
        "qty": "Qty",
        "unit_price": "Unit price",
        "total": "Total",
        "subtotal": "Subtotal",
        "discount": "Discount",
        "vat": "VAT",
        "twint_title": "Pay with TWINT",
        "twint_send": "Send CHF {amount} to {phone}",
        "twint_message": ", message: {number}",
        "paid_on": "Paid on {date}",
        "paid_on_cash": "Paid in cash on {date}",
        "paid_on_twint": "Paid by TWINT on {date}",
        "paid_on_iban": "Paid by bank transfer on {date}",
        "receipt": "Receipt",
        "payment_part": "Payment part",
        "payable_to": "Account / Payable to",
        "payable_by": "Payable by",
        "payable_by_blank": "Payable by (name/address)",
        "acceptance_point": "Acceptance point",
        "additional_info": "Additional information",
        "currency": "Currency",
        "amount": "Amount",
        "reminder_1": "Reminder",
        "reminder_n": "Reminder no. {n}",
        "reminder_date": "Reminder:",
        "reminder_due": "Pay by:",
        "reminder_text": (
            "Unless we are mistaken, the invoice below, due on {due}, has not been paid yet. "
            "Please pay the amount due by {deadline}. If your payment has crossed this "
            "reminder, please disregard it."
        ),
    },
    "fr": {
        "invoice": "Facture",
        "page": "Page {page}/{pages}",
        "phone": "Tél. : {phone}",
        "vat_number": "N° TVA : {number}",
        "date": "Date :",
        "due": "Échéance :",
        "bill_to": "Facturé à :",
        "description": "Désignation",
        "offered": "{description} (offert)",
        "qty": "Qté",
        "unit_price": "Prix unit.",
        "total": "Total",
        "subtotal": "Sous-total",
        "discount": "Rabais",
        "vat": "TVA",
        "twint_title": "Payer avec TWINT",
        "twint_send": "Envoyez CHF {amount} au {phone}",
        "twint_message": ", message : {number}",
        "paid_on": "Acquittée le {date}",
        "paid_on_cash": "Acquittée en espèces le {date}",
        "paid_on_twint": "Acquittée par TWINT le {date}",
        "paid_on_iban": "Acquittée par virement le {date}",
        "receipt": "Récépissé",
        "payment_part": "Section paiement",
        "payable_to": "Compte / Payable à",
        "payable_by": "Payable par",
        "payable_by_blank": "Payable par (nom/adresse)",
        "acceptance_point": "Point de dépôt",
        "additional_info": "Informations supplémentaires",
        "currency": "Monnaie",
        "amount": "Montant",
        "reminder_1": "Rappel",
        "reminder_n": "{n}e rappel",
        "reminder_date": "Rappel :",
        "reminder_due": "À payer d'ici :",
        "reminder_text": (
            "Sauf erreur de notre part, la facture ci-dessous, échue le {due}, n'a pas encore "
            "été réglée. Nous vous remercions de verser le montant dû d'ici le {deadline}. "
            "Si votre paiement a croisé ce rappel, veuillez ne pas en tenir compte."
        ),
    },
}


class _Pdf(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.add_font(_FONT, "", _FONT_DIR / "LiberationSans-Regular.ttf")
        self.add_font(_FONT, "B", _FONT_DIR / "LiberationSans-Bold.ttf")
        self.set_auto_page_break(False)

    def normalize_text(self, text: str) -> str:
        # "é" typed as "e" and an accent (pasted from macOS) as the font draws it: one glyph.
        return super().normalize_text(unicodedata.normalize("NFC", text))


def generate_invoice_pdf(
    invoice: Invoice,
    customer: Customer,
    profile: TenantProfile,
    lang: Lang = "fr",
    reminder: InvoiceReminder | None = None,
) -> bytes:
    """The invoice, or with ``reminder`` the payment reminder for it: same lines and QR-bill.

    The lines run onto as many pages as they need; the totals and the payment
    means come after them, on the last one."""
    t = _LABELS[lang]
    pdf = _Pdf()
    pdf.add_page()

    y = _header(pdf, profile, invoice, reminder, t)
    y = _customer_block(pdf, customer, y, t)
    if reminder is not None and invoice.due_date is not None:
        y = _reminder_text(pdf, invoice.due_date, reminder.due_on, y, t)
    # Payment means only for an amount owed: not on a draft, which has no number to
    # quote, nor a paid (it serves as a receipt), cancelled or free invoice.
    payable = invoice.status == InvoiceStatus.ISSUED and invoice_total(invoice) > 0
    twint_phone = profile.twint_phone if payable else None
    has_slip = payable and bool(profile.iban)

    totals = _totals_rows(invoice, t)
    closing = _TABLE_GAP + len(totals) * 5
    if invoice.paid_at:
        closing += 7
    if twint_phone:
        closing += 5 + 10
    y = _lines_pages(
        pdf, invoice, profile, y, closing, _SLIP_Y - 2 if has_slip else _PAGE_BOTTOM, t
    )
    y = _totals_block(pdf, invoice, totals, y, t)
    if twint_phone:
        _twint_block(pdf, invoice, twint_phone, y, t)
    if has_slip:
        _qr_slip(pdf, invoice, customer, profile, t)

    return bytes(pdf.output())


# ---- sections ---------------------------------------------------------------


def _header(
    pdf: FPDF,
    profile: TenantProfile,
    invoice: Invoice,
    reminder: InvoiceReminder | None,
    t: dict[str, str],
) -> float:
    if reminder is None:
        title = t["invoice"]
    elif reminder.number == 1:
        title = t["reminder_1"]
    else:
        title = t["reminder_n"].format(n=reminder.number)
    pdf.set_xy(_M, 15)
    pdf.set_font(_FONT, "B", 14)
    pdf.cell(80, 7, profile.company_name)
    title_y = _LOGO_Y + _logo(pdf, profile.logo) + 4 if profile.logo else 15.0
    pdf.set_xy(115, title_y)
    pdf.set_font(_FONT, "B", 18)
    pdf.cell(80, 7, title, align="R")

    pdf.set_font(_FONT, "", 9)
    y_left = 24.0
    lines = _creditor_lines(profile)[1:]  # the name is the title above
    if profile.phone:
        lines.append(t["phone"].format(phone=_local_phone(profile.phone)))
    # Only for a VAT-registered business, which must print it.
    if profile.vat_number:
        lines.append(t["vat_number"].format(number=profile.vat_number))
    for text in lines:
        pdf.set_xy(_M, y_left)
        pdf.cell(80, 5, text)
        y_left += 5

    y_right = title_y + 9
    if invoice.invoice_number:
        pdf.set_xy(115, y_right)
        pdf.cell(80, 5, f"N° {invoice.invoice_number}", align="R")
        y_right += 5
    if invoice.issue_date:
        pdf.set_xy(115, y_right)
        pdf.cell(80, 5, f"{t['date']} {invoice.issue_date.strftime('%d.%m.%Y')}", align="R")
        y_right += 5
    # Once paid or cancelled, a due date would read as still owed.
    if invoice.due_date and invoice.status == InvoiceStatus.ISSUED:
        pdf.set_xy(115, y_right)
        pdf.cell(80, 5, f"{t['due']} {invoice.due_date.strftime('%d.%m.%Y')}", align="R")
        y_right += 5
    if reminder is not None:
        pdf.set_font(_FONT, "B", 9)
        for label, day in [
            (t["reminder_date"], reminder.sent_on),
            (t["reminder_due"], reminder.due_on),
        ]:
            pdf.set_xy(115, y_right)
            pdf.cell(80, 5, f"{label} {day.strftime('%d.%m.%Y')}", align="R")
            y_right += 5
        pdf.set_font(_FONT, "", 9)

    return max(y_left, y_right) + 5


def _logo(pdf: FPDF, png: bytes) -> float:
    """Draws the logo right-aligned in its box, its proportions kept; returns its height."""
    with Image.open(io.BytesIO(png)) as image:
        width, height = image.size
    scale = min(_LOGO_MAX_W / width, _LOGO_MAX_H / height)
    w, h = width * scale, height * scale
    pdf.image(io.BytesIO(png), x=_W - _M - w, y=_LOGO_Y, w=w, h=h)
    return h


def _reminder_text(pdf: FPDF, due: date, deadline: date, y: float, t: dict[str, str]) -> float:
    pdf.set_xy(_M, y)
    pdf.set_font(_FONT, "", 9)
    text = t["reminder_text"].format(
        due=due.strftime("%d.%m.%Y"), deadline=deadline.strftime("%d.%m.%Y")
    )
    pdf.multi_cell(_W - 2 * _M, 5, text)
    return pdf.get_y() + 5


def _customer_block(pdf: FPDF, customer: Customer, y: float, t: dict[str, str]) -> float:
    pdf.set_xy(_M, y)
    pdf.set_font(_FONT, "", 9)
    pdf.cell(80, 5, t["bill_to"])
    y += 5
    name, *address = _debtor_lines(customer)
    pdf.set_xy(_M, y)
    pdf.set_font(_FONT, "B", 10)
    pdf.cell(80, 5, name)
    y += 5
    pdf.set_font(_FONT, "", 9)
    for text in address:
        pdf.set_xy(_M, y)
        pdf.cell(80, 5, text)
        y += 5
    return y + 5


_TABLE_GAP = 3  # between the last line and the totals
_ROW_H = 5
_TABLE_HEAD_H = 6


def _lines_pages(
    pdf: FPDF,
    invoice: Invoice,
    profile: TenantProfile,
    y: float,
    closing: float,
    closing_bottom: float,
    t: dict[str, str],
) -> float:
    """The lines table, over as many pages as it takes to leave ``closing`` mm above
    ``closing_bottom`` on the last one; returns the y of the totals there."""
    pdf.set_font(_FONT, "", 9)
    rows = [(line, _wrapped_description(pdf, line, t)) for line in invoice.lines]
    counts = _paginate([len(text) * _ROW_H for _, text in rows], y, closing, closing_bottom)
    pages = len(counts)
    start = 0
    for page, count in enumerate(counts, 1):
        if page > 1:
            pdf.add_page()
            _continued_header(pdf, invoice, profile, page, pages, t)
            y = _CONTINUED_Y
        elif pages > 1:
            pdf.set_font(_FONT, "", 9)
            pdf.set_xy(115, _PAGE_BOTTOM + 3)
            pdf.cell(80, 5, t["page"].format(page=page, pages=pages), align="R")
        if count or pages == 1:
            y = _lines_table(pdf, rows[start : start + count], y, t)
        start += count
    return y + _TABLE_GAP


def _paginate(
    heights: list[int], first_y: float, closing: float, closing_bottom: float
) -> list[int]:
    """How many lines go on each page. The last line stays with the totals, when
    they need a page of their own."""
    counts: list[int] = []
    y = first_y + _TABLE_HEAD_H
    while heights:
        if y + sum(heights) + closing <= closing_bottom:
            return [*counts, len(heights)]
        count, y = 1, y + heights[0]
        while count < len(heights) - 1 and y + heights[count] <= _PAGE_BOTTOM:
            y += heights[count]
            count += 1
        counts.append(count)
        heights = heights[count:]
        y = _CONTINUED_Y + _TABLE_HEAD_H
    return [*counts, 0]


def _continued_header(
    pdf: FPDF, invoice: Invoice, profile: TenantProfile, page: int, pages: int, t: dict[str, str]
) -> None:
    pdf.set_font(_FONT, "B", 9)
    pdf.set_xy(_M, 15)
    pdf.cell(80, 5, profile.company_name)
    pdf.set_font(_FONT, "", 9)
    parts = [t["page"].format(page=page, pages=pages)]
    if invoice.invoice_number:
        parts.insert(0, f"{t['invoice']} N° {invoice.invoice_number}")
    pdf.set_xy(115, 15)
    pdf.cell(80, 5, " - ".join(parts), align="R")


def _wrapped_description(pdf: FPDF, line: InvoiceLine, t: dict[str, str]) -> list[str]:
    text = line.description_snapshot
    if line.offered:
        text = t["offered"].format(description=text)
    wrapped = pdf.multi_cell(_CW[0], _ROW_H, text, dry_run=True, output=MethodReturnValue.LINES)
    return cast(list[str], wrapped) or [""]


def _lines_table(
    pdf: FPDF, rows: list[tuple[InvoiceLine, list[str]]], y: float, t: dict[str, str]
) -> float:
    pdf.set_fill_color(235, 235, 235)
    pdf.set_font(_FONT, "B", 9)
    pdf.set_xy(_M, y)
    headers = [t["description"], t["qty"], t["unit_price"], t["total"]]
    for i, (w, h) in enumerate(zip(_CW, headers, strict=True)):
        pdf.cell(w, _TABLE_HEAD_H, h, border="B", fill=True, align="L" if i == 0 else "R")
    y += _TABLE_HEAD_H

    pdf.set_font(_FONT, "", 9)
    for line, description in rows:
        price = Decimal(line.unit_price_snapshot)
        cells = [description[0], str(line.quantity), _chf(price), _chf(line.quantity * price)]
        pdf.set_xy(_M, y)
        for i, (w, text) in enumerate(zip(_CW, cells, strict=True)):
            pdf.cell(w, _ROW_H, text, align="L" if i == 0 else "R")
        y += _ROW_H
        for text in description[1:]:
            pdf.set_xy(_M, y)
            pdf.cell(_CW[0], _ROW_H, text)
            y += _ROW_H
    return y


def _totals_rows(invoice: Invoice, t: dict[str, str]) -> list[tuple[str, Decimal, bool]]:
    """Label, amount, and whether it is the total, in bold."""
    amounts = invoice_amounts(invoice)
    percent = float(invoice.discount_percent)
    rows: list[tuple[str, Decimal, bool]] = [(t["subtotal"], amounts.subtotal, False)]
    if amounts.discount:
        rows.append((f"{t['discount']} ({percent:.1f} %)", -amounts.discount, False))
    rows.extend((f"{t['vat']} {rate * 100:.1f} %", vat, False) for rate, vat in amounts.vat.items())
    rows.append(("TOTAL CHF", amounts.total, True))
    return rows


def _totals_block(
    pdf: FPDF,
    invoice: Invoice,
    rows: list[tuple[str, Decimal, bool]],
    y: float,
    t: dict[str, str],
) -> float:
    x_lbl = _M + _CW[0] + _CW[1]
    w_lbl, w_amt = _CW[2], _CW[3]

    for label, amount, bold in rows:
        pdf.set_xy(x_lbl, y)
        pdf.set_font(_FONT, "B" if bold else "", 9)
        pdf.cell(w_lbl, 5, label, align="R")
        pdf.cell(w_amt, 5, _chf(amount), align="R")
        if bold:
            pdf.set_draw_color(0, 0, 0)
            pdf.line(x_lbl, y, x_lbl + w_lbl + w_amt, y)
        y += 5

    if invoice.paid_at:
        y += 2
        pdf.set_xy(x_lbl, y)
        pdf.set_font(_FONT, "B", 10)
        method = invoice.payment_method
        paid_on = t[f"paid_on_{method.value}"] if method else t["paid_on"]
        pdf.cell(
            w_lbl + w_amt,
            5,
            paid_on.format(date=invoice.paid_at.strftime("%d.%m.%Y")),
            align="R",
        )
        y += 5
    # Never the notes: they are internal (a paper reference, a reminder to self).
    return y + 5


def _twint_block(
    pdf: FPDF,
    invoice: Invoice,
    phone: str,
    y: float,
    t: dict[str, str],
) -> None:
    local = _local_phone(phone)
    pdf.set_xy(_M, y)
    pdf.set_font(_FONT, "B", 9)
    pdf.cell(80, 5, t["twint_title"])
    pdf.set_xy(_M, y + 5)
    pdf.set_font(_FONT, "", 9)
    text = t["twint_send"].format(amount=_chf(invoice_total(invoice)), phone=local)
    if invoice.invoice_number:
        text += t["twint_message"].format(number=invoice.invoice_number)
    pdf.cell(_W - 2 * _M, 5, text)


def _local_phone(phone: str) -> str:
    """+41791234567 -> 079 123 45 67, the form Swiss customers dial; others stay E.164."""
    if phone.startswith("+41") and len(phone) == 12:
        return f"0{phone[3:5]} {phone[5:8]} {phone[8:10]} {phone[10:]}"
    return phone


# ---- payment ----------------------------------------------------------------


def _chf(amount: Decimal, sep: str = "'") -> str:
    """1234.5 -> 1'234.50, the Swiss convention; the QR slip mandates a space."""
    return f"{amount:,.2f}".replace(",", sep)


# ---- Swiss QR payment slip --------------------------------------------------
# Layout of the Swiss Implementation Guidelines for the QR-bill (v2.3, chapter 3):
# a 62 mm receipt, then the payment part, 5 mm margins; font sizes in points.

_RECEIPT_W = 62.0
_PAYMENT_X = _RECEIPT_W + 5
_INFO_X = _PAYMENT_X + 46 + 5  # right of the QR code
_PT = 25.4 / 72  # one point, in mm


def _qr_slip(
    pdf: FPDF,
    invoice: Invoice,
    customer: Customer,
    profile: TenantProfile,
    t: dict[str, str],
) -> None:
    amount = invoice_total(invoice)
    iban = " ".join(_chunks((profile.iban or "").replace(" ", ""), 4))
    creditor = [
        iban,
        *_slip_party(
            profile.company_name,
            profile.address_line1,
            profile.postal_code,
            profile.city,
            profile.country,
        ),
    ]
    debtor = (
        _slip_party(
            full_name(customer),
            customer.address_line1,
            customer.postal_code,
            customer.city,
            customer.country,
        )
        if _has_address(customer.postal_code, customer.city)
        else None
    )
    _cut_lines(pdf)

    # Receipt: headings 6 pt, values 8 pt; no additional information.
    x, width = 5.0, _RECEIPT_W - 10
    _slip_title(pdf, x, t["receipt"])
    y = _slip_field(pdf, x, _SLIP_Y + 12, width, t["payable_to"], creditor, 6)
    _slip_payer(pdf, x, y, width, t, debtor, 6, box=(52, 20))
    _slip_amount(pdf, x, amount, t, 6)
    pdf.set_xy(x, _SLIP_Y + 82)
    pdf.set_font(_FONT, "B", 6)
    pdf.cell(width, 4, t["acceptance_point"], align="R")

    # Payment part: headings 8 pt, values 10 pt.
    _slip_title(pdf, _PAYMENT_X, t["payment_part"])
    _draw_qr_code(pdf, invoice, profile, customer, amount, _PAYMENT_X, _SLIP_Y + 17)
    _slip_amount(pdf, _PAYMENT_X, amount, t, 8)
    x, width = _INFO_X, _W - 5 - _INFO_X
    y = _slip_field(pdf, x, _SLIP_Y + 5, width, t["payable_to"], creditor, 8)
    if invoice.invoice_number:
        y = _slip_field(pdf, x, y, width, t["additional_info"], [invoice.invoice_number], 8)
    _slip_payer(pdf, x, y, width, t, debtor, 8, box=(65, 25))


def _chunks(text: str, size: int) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


def _has_address(postal_code: str, city: str) -> bool:
    """A structured address needs both; without them the payer is left blank."""
    return bool(postal_code and city)


def _slip_party(name: str, line1: str, postal_code: str, city: str, country: str) -> list[str]:
    """As the QR code carries it: no address complement (c/o, PO box), which
    belongs on the invoice; a country code before the postal code when abroad."""
    prefix = "" if country == "CH" else f"{country}-"
    lines = (_qr_text(text) for text in (name, line1, f"{prefix}{postal_code} {city}"))
    return [text for text in lines if text]


_QR_PUNCTUATION = str.maketrans(
    {"’": "'", "‘": "'", "“": '"', "”": '"', "‑": "-", "–": "-", "—": "-", "…": "..."}
)
# All a QR-bill may hold (guidelines v2.3): Basic Latin, Latin-1 Supplement,
# Latin Extended-A, and Ș ș Ț ț €.
_NOT_IN_QR = re.compile(r"[^ -~\u00a0-\u017f\u0218-\u021b\u20ac]")


def _qr_text(text: str) -> str:
    """The text in the characters a QR-bill accepts: a bank may refuse the others."""
    text = unicodedata.normalize("NFC", " ".join(text.split()))
    return _NOT_IN_QR.sub("?", text.translate(_QR_PUNCTUATION))


def _cut_lines(pdf: FPDF) -> None:
    """Dashed lines around the receipt and payment part, with the scissors a PDF
    slip must show for whoever prints it."""
    pdf.set_draw_color(0, 0, 0)
    pdf.set_dash_pattern(dash=2, gap=2)
    pdf.line(0, _SLIP_Y, _W, _SLIP_Y)
    pdf.line(_RECEIPT_W, _SLIP_Y, _RECEIPT_W, 297)
    pdf.set_dash_pattern()
    pdf.set_font("ZapfDingbats", "", 10)
    scissors = "\x22"
    pdf.text(8, _SLIP_Y + 1.3, scissors)
    with pdf.rotation(-90, _RECEIPT_W, _SLIP_Y + 10):
        pdf.text(_RECEIPT_W - 1.6, _SLIP_Y + 10 + 1.3, scissors)


def _slip_title(pdf: FPDF, x: float, title: str) -> None:
    pdf.set_xy(x, _SLIP_Y + 5)
    pdf.set_font(_FONT, "B", 11)
    pdf.cell(50, 5, title)


def _slip_field(
    pdf: FPDF, x: float, y: float, width: float, heading: str, values: list[str], size: int
) -> float:
    """A heading over its values (2 pt larger), then a blank line; returns the next y."""
    line = (size + 3) * _PT
    pdf.set_xy(x, y)
    pdf.set_font(_FONT, "B", size)
    pdf.cell(width, line, heading)
    y += line
    pdf.set_font(_FONT, "", size + 2)
    for value in values:
        pdf.set_xy(x, y)
        pdf.multi_cell(width, line, value)
        y = pdf.get_y()
    return y + line


def _slip_payer(
    pdf: FPDF,
    x: float,
    y: float,
    width: float,
    t: dict[str, str],
    debtor: list[str] | None,
    size: int,
    box: tuple[float, float],
) -> None:
    if debtor is not None:
        _slip_field(pdf, x, y, width, t["payable_by"], debtor, size)
        return
    # No payer in the QR code: a field to fill in by hand.
    line = (size + 3) * _PT
    pdf.set_xy(x, y)
    pdf.set_font(_FONT, "B", size)
    pdf.cell(width, line, t["payable_by_blank"])
    _corner_marks(pdf, x + pdf.c_margin, y + line + 1, *box)


def _corner_marks(pdf: FPDF, x: float, y: float, width: float, height: float) -> None:
    """The black corners (0.75 pt) of a blank field."""
    previous = pdf.line_width
    pdf.set_line_width(0.75 * _PT)
    for cx, dx in ((x, 3), (x + width, -3)):
        for cy, dy in ((y, 2), (y + height, -2)):
            pdf.line(cx, cy, cx + dx, cy)
            pdf.line(cx, cy, cx, cy + dy)
    pdf.set_line_width(previous)


def _slip_amount(pdf: FPDF, x: float, amount: Decimal, t: dict[str, str], size: int) -> None:
    line = (size + 3) * _PT
    currency = 2 * size  # mm, wide enough for "Currency" / "Monnaie"
    pdf.set_xy(x, _SLIP_Y + 68)
    pdf.set_font(_FONT, "B", size)
    pdf.cell(currency, line, t["currency"])
    pdf.cell(30, line, t["amount"])
    pdf.set_xy(x, _SLIP_Y + 68 + line)
    pdf.set_font(_FONT, "", size + 2)
    pdf.cell(currency, line, "CHF")
    pdf.cell(30, line, _chf(amount, " "))


_PO_BOX = re.compile(r"(case postale|cp|postfach|casella postale|po box)\b", re.IGNORECASE)


def _party_lines(
    name: str, line1: str, line2: str | None, postal_code: str, city: str
) -> list[str]:
    """Name, then the address as Swiss Post orders it, blank lines dropped: a
    contact person or c/o ("Par Mme Dupuis") above the street, a PO box below."""
    street = [line1, line2] if line2 and _PO_BOX.match(line2) else [line2, line1]
    return [text for text in (name, *street, f"{postal_code} {city}".strip()) if text]


def _creditor_lines(profile: TenantProfile) -> list[str]:
    return _party_lines(
        profile.company_name,
        profile.address_line1,
        profile.address_line2,
        profile.postal_code,
        profile.city,
    )


def _debtor_lines(customer: Customer) -> list[str]:
    return _party_lines(
        full_name(customer),
        customer.address_line1,
        customer.address_line2,
        customer.postal_code,
        customer.city,
    )


def _draw_qr_code(
    pdf: FPDF,
    invoice: Invoice,
    profile: TenantProfile,
    customer: Customer,
    amount: Decimal,
    x: float,
    y: float,
) -> None:
    import qrcode
    import qrcode.constants

    data = _build_qr_payload(invoice, profile, customer, amount)

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=0,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    pdf.image(buf, x=x, y=y, w=46, h=46)
    _swiss_cross(pdf, x + 23, y + 23)


def _swiss_cross(pdf: FPDF, cx: float, cy: float) -> None:
    """The 7 mm Swiss cross: a white cross on a black square, in a white frame."""
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(cx - 3.65, cy - 3.65, 7.3, 7.3, "F")
    pdf.set_fill_color(0, 0, 0)
    pdf.rect(cx - 3.4, cy - 3.4, 6.8, 6.8, "F")
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(cx - 2.03, cy - 0.61, 4.06, 1.22, "F")
    pdf.rect(cx - 0.61, cy - 2.03, 1.22, 4.06, "F")


# "Rte de la Forêt 13", "Rue du Lac 2bis", "Chemin 4 A", "Av. 12-14"; or "13, rue du Lac".
_NUMBER_LAST = re.compile(
    r"(?P<street>.*?),?\s+(?P<number>\d+(?:\s?[a-z]{1,3})?(?:\s?[-/]\s?\d+[a-z]?)?)",
    re.IGNORECASE,
)
_NUMBER_FIRST = re.compile(
    r"(?P<number>\d+[a-z]?),?\s+(?P<street>\D.*)",
    re.IGNORECASE,
)


def _street_and_number(line: str) -> tuple[str, str]:
    """A structured address keeps the house number out of the street."""
    line = line.strip()
    match = _NUMBER_LAST.fullmatch(line) or _NUMBER_FIRST.fullmatch(line)
    if match is None or not match["street"]:
        return line, ""
    return match["street"], match["number"]


def _structured_address(
    name: str, line1: str, postal_code: str, city: str, country: str
) -> list[str]:
    """The 7 fields of a structured ("S") address, the only type QR-bills accept
    since November 2025. Without postal code and town, the party is left blank."""
    if not _has_address(postal_code, city):
        return [""] * 7
    name, line1, postal_code, city = map(_qr_text, (name, line1, postal_code, city))
    street, number = _street_and_number(line1)
    return ["S", name[:70], street[:70], number[:16], postal_code[:16], city[:35], country]


def _build_qr_payload(
    invoice: Invoice,
    profile: TenantProfile,
    customer: Customer,
    amount: Decimal,
) -> str:
    fields = [
        "SPC",
        "0200",
        "1",
        profile.iban or "",
        *_structured_address(
            profile.company_name,
            profile.address_line1,
            profile.postal_code,
            profile.city,
            profile.country,
        ),
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        f"{amount:.2f}",
        "CHF",
        *_structured_address(
            full_name(customer),
            customer.address_line1,
            customer.postal_code,
            customer.city,
            customer.country,
        ),
        "NON",
        "",
        invoice.invoice_number or "",
        # The optional billing information and alternative procedures are left out.
        "EPD",
    ]
    return "\r\n".join(fields)
