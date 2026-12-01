"""Standalone generator for Acme Corp's sample 3-page policy PDF."""

from pathlib import Path

import fitz

OUTPUT_PATH = Path(__file__).resolve().parent / "acme_employee_policy.pdf"

PAGE_WIDTH = 612
PAGE_HEIGHT = 792
MARGIN_X = 54
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)


def _render_page(
    doc: fitz.Document,
    page_number: int,
    header_title: str,
    blocks: list[tuple[str, str]],
) -> None:
    """Render a structured policy page with clean typography and footer."""
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    y = 54.0

    if page_number == 1:
        title_rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + 64)
        page.insert_textbox(
            title_rect,
            "ACME CORPORATION\nEmployee Handbook & IT Security Policy",
            fontsize=18,
            fontname="helv",
            color=(0.08, 0.2, 0.42),
            align=fitz.TEXT_ALIGN_LEFT,
        )
        y += 66
        meta_rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + 24)
        page.insert_textbox(
            meta_rect,
            "Document ID: POL-2026-01  |  Effective Date: January 1, 2026  |  Owner: People Ops & InfoSec",
            fontsize=9.5,
            fontname="helv",
            color=(0.35, 0.35, 0.4),
        )
        y += 30
    else:
        sub_rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + 22)
        page.insert_textbox(
            sub_rect,
            header_title,
            fontsize=10,
            fontname="helv",
            color=(0.35, 0.35, 0.4),
        )
        y += 28

    page.draw_line(
        fitz.Point(MARGIN_X, y),
        fitz.Point(PAGE_WIDTH - MARGIN_X, y),
        color=(0.75, 0.78, 0.85),
        width=1,
    )
    y += 18

    for kind, text in blocks:
        if kind == "heading":
            rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + 28)
            page.insert_textbox(
                rect,
                text,
                fontsize=13,
                fontname="helv",
                color=(0.08, 0.2, 0.42),
            )
            y += 28
        elif kind == "subheading":
            rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + 22)
            page.insert_textbox(
                rect,
                text,
                fontsize=11,
                fontname="helv",
                color=(0.15, 0.28, 0.48),
            )
            y += 20
        else:
            approx_lines = max(2, (len(text) // 82) + text.count("\n") + 2)
            box_height = approx_lines * 16
            rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + box_height)
            unused = page.insert_textbox(
                rect,
                text,
                fontsize=10.5,
                fontname="helv",
                color=(0.12, 0.12, 0.14),
                lineheight=1.35,
            )
            if unused < 0:
                rect = fitz.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 56)
                page.insert_textbox(
                    rect,
                    text,
                    fontsize=10.5,
                    fontname="helv",
                    color=(0.12, 0.12, 0.14),
                    lineheight=1.35,
                )
            y += box_height + 6

    footer_rect = fitz.Rect(MARGIN_X, PAGE_HEIGHT - 42, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 22)
    page.insert_textbox(
        footer_rect,
        f"Acme Corporation Confidential — Page {page_number} of 3",
        fontsize=9,
        fontname="helv",
        color=(0.45, 0.45, 0.5),
        align=fitz.TEXT_ALIGN_RIGHT,
    )


def generate_policy_pdf(output_path: Path = OUTPUT_PATH) -> Path:
    """Create the 3-page sample Acme Corp Employee Policy PDF."""
    doc = fitz.open()

    page_1_blocks = [
        ("heading", "Section 1: Remote Work & Home Office Stipends"),
        ("subheading", "1.1 Eligibility & Hybrid Schedule"),
        (
            "body",
            "Full-time salaried employees in good standing may work remotely up to three days "
            "per week with manager approval, or full-time remote if hired under a remote-first "
            "employment agreement. All remote employees must maintain core collaboration hours "
            "from 10:00 AM to 3:00 PM in their team's primary time zone.",
        ),
        ("subheading", "1.2 Home Office Equipment Stipend"),
        (
            "body",
            "New full-time employees receive a one-time $1,200 Home Office Setup Stipend "
            "during their first 90 days of employment to purchase ergonomic furniture, "
            "monitors, keyboards, or lighting. Equipment purchased with this stipend remains "
            "the property of the employee after 12 months of continuous service; employees "
            "departing prior to 12 months may be asked to return company-owned monitors.",
        ),
        ("subheading", "1.3 Monthly Internet & Coworking Allowance"),
        (
            "body",
            "Acme Corp reimburses up to $100 per month for high-speed home internet service "
            "or approved local coworking day passes. Unused monthly allowances do not roll "
            "over to subsequent months and must be submitted via Expensify within 30 days.",
        ),
        ("subheading", "1.4 Working Temporarily From Abroad"),
        (
            "body",
            "Employees may work temporarily from an approved international location for up to "
            "30 calendar days per calendar year with prior written approval from both their "
            "department director and People Operations at least 14 days before travel.",
        ),
    ]

    page_2_blocks = [
        ("heading", "Section 2: Leave & PTO Carryover Policy"),
        ("subheading", "2.1 Paid Time Off (PTO) & Carryover Limits"),
        (
            "body",
            "Full-time employees accrue 20 days (160 hours) of Paid Time Off per calendar year, "
            "accrued evenly per pay period. Up to 5 unused PTO days (40 hours) may carry over "
            "into the next calendar year. Any carried-over PTO days not used by March 31 "
            "expire automatically unless prohibited by local statutory law.",
        ),
        ("subheading", "2.2 Sick, Parental & Bereavement Leave"),
        (
            "body",
            "Employees receive 10 paid sick and wellness days annually (non-carryover), 16 weeks "
            "of 100% paid parental leave for birth, adoption, or foster placement following 6 months "
            "of tenure, and up to 5 paid days of bereavement leave for immediate family members.",
        ),
        ("heading", "Section 3: Expense Reimbursement Limits"),
        ("subheading", "3.1 Travel, Meals & Lodging Caps"),
        (
            "body",
            "Business travel must be booked at least 14 days in advance through the corporate "
            "travel portal. Airfare is limited to Economy class for flights under 6 hours and "
            "Premium Economy for flights of 6 hours or longer. Standard hotel lodging is capped "
            "at $275 per night, or $350 per night in Tier-1 metro areas (New York, San Francisco, "
            "London, and Tokyo). Daily meal allowances are capped at $75 per day for domestic "
            "travel and $100 per day for international travel.",
        ),
        ("subheading", "3.2 Receipts & Approval Thresholds"),
        (
            "body",
            "Itemized receipts are mandatory for any single expense exceeding $25. Expense "
            "reports must be submitted within 30 calendar days of purchase. Expenses over $500 "
            "require direct manager pre-approval, and expenses exceeding $2,500 require written "
            "Vice President and Finance approval prior to commitment.",
        ),
    ]

    page_3_blocks = [
        ("heading", "Section 4: IT Security, Password & VPN Rules"),
        ("subheading", "4.1 Passwords, Password Manager & MFA"),
        (
            "body",
            "All corporate accounts must use unique passphrases of at least 16 characters "
            "generated and stored exclusively in 1Password Enterprise. Hardware-backed "
            "FIDO2/WebAuthn multi-factor authentication (MFA) or Okta Verify push with number "
            "matching is mandatory for SSO, email, source repositories, and cloud consoles. "
            "SMS-based MFA is strictly prohibited for administrative access.",
        ),
        ("subheading", "4.2 Corporate VPN & Device Encryption"),
        (
            "body",
            "Employees must connect through the Acme Zero-Trust WireGuard Corporate VPN whenever "
            "accessing internal engineering environments, production databases, HR systems, "
            "or when operating on any public, hotel, airport, or untrusted Wi-Fi network. "
            "All company laptops must run full-disk encryption (FileVault on macOS or BitLocker "
            "on Windows) and enforce a maximum 5-minute idle screen lock.",
        ),
        ("subheading", "4.3 Confidential Data, External AI Tools & Incident Reporting"),
        (
            "body",
            "Uploading customer PII, source code, credentials, or internal financial records "
            "to unapproved public generative AI services is strictly forbidden; employees must "
            "use Acme's enterprise-approved internal AI Assistant. Any suspected phishing attack, "
            "lost device, or unauthorized data exposure must be reported to InfoSec within "
            "1 hour at security@acmecorp.com or via the #sec-incidents Slack channel.",
        ),
    ]

    _render_page(doc, 1, "Acme Corp Employee Handbook & IT Security Policy", page_1_blocks)
    _render_page(doc, 2, "Acme Corp Employee Handbook & IT Security Policy", page_2_blocks)
    _render_page(doc, 3, "Acme Corp Employee Handbook & IT Security Policy", page_3_blocks)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    page_count = len(doc)
    doc.close()
    print(f"Generated {output_path} ({page_count} pages)")
    return output_path


if __name__ == "__main__":
    generate_policy_pdf()
