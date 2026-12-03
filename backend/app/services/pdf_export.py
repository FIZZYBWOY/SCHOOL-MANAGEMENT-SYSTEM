"""
PDF generation utilities for report cards and payment receipts.
"""
import io
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing


def build_report_card_pdf(
    *,
    school_name: str,
    academic_year: str,
    term: str,
    student_name: str,
    admission_number: str,
    class_name: str,
    stream: str | None,
    date_of_birth: str,
    gender: str,
    subjects: list[dict[str, Any]],
    mean_grade: str | None,
    mean_points: Decimal | float | None,
    class_rank: int | None,
    stream_rank: int | None,
    total_students_in_class: int | None,
    total_students_in_stream: int | None,
    class_teacher_comment: str | None,
    headteacher_comment: str | None,
    next_term_begins: str | None,
    school_reopens: str | None,
    verification_token: str | None,
    generated_at: datetime | None = None,
) -> io.BytesIO:
    """
    Build a report card PDF and return it as a BytesIO stream.

    Args:
        school_name: Name of the school/tenant
        academic_year: Academic year name (e.g., "2026")
        term: Term name (e.g., "Term 3")
        student_name: Student's full name
        admission_number: Student's admission number
        class_name: Class name (e.g., "S.1 North")
        stream: Stream name (optional)
        date_of_birth: Student's date of birth
        gender: Student's gender
        subjects: List of subject dicts with keys:
            - subject: subject name
            - continuous_marks: continuous assessment marks (float or None)
            - exam_marks: exam marks (float or None)
            - total_marks: total marks (float or None)
            - grade: grade letter (str or None)
            - grade_points: grade points (float or None)
            - competency_level: competency level descriptor (str or None)
            - subject_teacher_comment: teacher comment (str or None)
        mean_grade: Overall mean grade
        mean_points: Overall mean points
        class_rank: Class rank (int or None)
        stream_rank: Stream rank (int or None)
        total_students_in_class: Total students in class
        total_students_in_stream: Total students in stream
        class_teacher_comment: Class teacher's comment
        headteacher_comment: Headteacher's comment
        next_term_begins: Next term begins date
        school_reopens: School reopens date
        verification_token: Token for QR code verification
        generated_at: When the report card was generated

    Returns:
        io.BytesIO: PDF bytes stream starting with %PDF-
    """
    buffer = io.BytesIO()

    # Create document
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
    )

    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        fontSize=18,
        leading=22,
        alignment=1,  # Center
        spaceAfter=6,
        textColor=colors.HexColor("#1a1a2e"),
    )

    subtitle_style = ParagraphStyle(
        "CustomSubtitle",
        parent=styles["Normal"],
        fontSize=12,
        leading=16,
        alignment=1,
        spaceAfter=4,
        textColor=colors.HexColor("#333333"),
    )

    header_style = ParagraphStyle(
        "HeaderStyle",
        parent=styles["Normal"],
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#1a1a2e"),
        fontName="Helvetica-Bold",
    )

    body_style = ParagraphStyle(
        "BodyStyle",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#333333"),
    )

    small_style = ParagraphStyle(
        "SmallStyle",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#666666"),
    )

    table_header_style = ParagraphStyle(
        "TableHeader",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        alignment=1,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )

    table_cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        alignment=1,
        textColor=colors.HexColor("#333333"),
    )

    table_cell_left = ParagraphStyle(
        "TableCellLeft",
        parent=table_cell_style,
        alignment=0,  # Left
    )

    elements = []

    # ========== HEADER ==========
    elements.append(Paragraph(school_name.upper(), title_style))
    elements.append(Paragraph(f"{academic_year} - {term} REPORT CARD", subtitle_style))
    elements.append(Spacer(1, 8))

    # School info row
    if generated_at:
        gen_date = generated_at.strftime("%d %b %Y")
        elements.append(Paragraph(f"Generated: {gen_date}", small_style))

    elements.append(Spacer(1, 12))

    # ========== STUDENT INFO ==========
    student_info_data = [
        [
            Paragraph("<b>Student Name:</b>", header_style),
            Paragraph(student_name, body_style),
            Paragraph("<b>Admission No:</b>", header_style),
            Paragraph(admission_number, body_style),
        ],
        [
            Paragraph("<b>Class:</b>", header_style),
            Paragraph(f"{class_name}" + (f" - {stream}" if stream else ""), body_style),
            Paragraph("<b>Date of Birth:</b>", header_style),
            Paragraph(date_of_birth, body_style),
        ],
        [
            Paragraph("<b>Gender:</b>", header_style),
            Paragraph(gender.capitalize(), body_style),
            Paragraph("<b>Academic Year:</b>", header_style),
            Paragraph(academic_year, body_style),
        ],
        [
            Paragraph("<b>Term:</b>", header_style),
            Paragraph(term, body_style),
            Paragraph("", header_style),
            Paragraph("", body_style),
        ],
    ]

    student_table = Table(
        student_info_data,
        colWidths=[3.5 * cm, 6 * cm, 3.5 * cm, 6 * cm],
        hAlign="LEFT",
    )
    student_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.HexColor("#e0e0e0")),
        ])
    )
    elements.append(student_table)
    elements.append(Spacer(1, 16))

    # ========== SUBJECTS TABLE ==========
    # Table header
    subjects_header = [
        Paragraph("Subject", table_header_style),
        Paragraph("Continuous", table_header_style),
        Paragraph("Exam", table_header_style),
        Paragraph("Total", table_header_style),
        Paragraph("Grade", table_header_style),
        Paragraph("Points", table_header_style),
        Paragraph("Competency", table_header_style),
    ]

    subjects_data = [subjects_header]

    for subj in subjects:
        subjects_data.append([
            Paragraph(subj.get("subject", ""), table_cell_left),
            Paragraph(
                f"{subj['continuous_marks']:.1f}" if subj.get("continuous_marks") is not None else "—",
                table_cell_style,
            ),
            Paragraph(
                f"{subj['exam_marks']:.1f}" if subj.get("exam_marks") is not None else "—",
                table_cell_style,
            ),
            Paragraph(
                f"{subj['total_marks']:.1f}" if subj.get("total_marks") is not None else "—",
                table_cell_style,
            ),
            Paragraph(subj.get("grade", "—"), table_cell_style),
            Paragraph(
                f"{subj['grade_points']:.2f}" if subj.get("grade_points") is not None else "—",
                table_cell_style,
            ),
            Paragraph(subj.get("competency_level") or "—", table_cell_style),
        ])

    # Calculate column widths for A4 landscape-like layout within portrait
    col_widths = [5.5 * cm, 2.2 * cm, 2.2 * cm, 2.2 * cm, 1.8 * cm, 1.8 * cm, 3.5 * cm]

    subjects_table = Table(subjects_data, colWidths=col_widths, repeatRows=1)
    subjects_table.setStyle(
        TableStyle([
            # Header row
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
            ("TOPPADDING", (0, 0), (-1, 0), 6),
            # Body rows
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("TOPPADDING", (0, 1), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            # Grid
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
            # Alternating row colors
            *[("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f9f9f9")) for i in range(1, len(subjects_data), 2)],
        ])
    )
    elements.append(subjects_table)
    elements.append(Spacer(1, 16))

    # ========== SUMMARY METRICS ==========
    summary_data = [
        [
            Paragraph("<b>Mean Grade:</b>", header_style),
            Paragraph(mean_grade or "—", body_style),
            Paragraph("<b>Mean Points:</b>", header_style),
            Paragraph(f"{float(mean_points):.2f}" if mean_points is not None else "—", body_style),
            Paragraph("<b>Class Rank:</b>", header_style),
            Paragraph(
                f"{class_rank} / {total_students_in_class}"
                if class_rank and total_students_in_class
                else "—",
                body_style,
            ),
        ],
        [
            Paragraph("<b>Stream Rank:</b>", header_style),
            Paragraph(
                f"{stream_rank} / {total_students_in_stream}"
                if stream_rank and total_students_in_stream
                else "—",
                body_style,
            ),
            Paragraph("", header_style),
            Paragraph("", body_style),
            Paragraph("", header_style),
            Paragraph("", body_style),
        ],
    ]

    summary_table = Table(
        summary_data,
        colWidths=[3 * cm, 3 * cm, 3 * cm, 3 * cm, 3 * cm, 4.2 * cm],
        hAlign="LEFT",
    )
    summary_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 16))

    # ========== COMMENTS ==========
    if class_teacher_comment:
        elements.append(Paragraph("<b>Class Teacher's Comment:</b>", header_style))
        elements.append(Paragraph(class_teacher_comment, body_style))
        elements.append(Spacer(1, 8))

    if headteacher_comment:
        elements.append(Paragraph("<b>Headteacher's Comment:</b>", header_style))
        elements.append(Paragraph(headteacher_comment, body_style))
        elements.append(Spacer(1, 8))

    # ========== TERM DATES ==========
    if next_term_begins or school_reopens:
        dates_data = []
        if next_term_begins:
            dates_data.append(
                [Paragraph("<b>Next Term Begins:</b>", header_style), Paragraph(next_term_begins, body_style)]
            )
        if school_reopens:
            dates_data.append(
                [Paragraph("<b>School Reopens:</b>", header_style), Paragraph(school_reopens, body_style)]
            )

        dates_table = Table(dates_data, colWidths=[5 * cm, 8 * cm], hAlign="LEFT")
        dates_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ])
        )
        elements.append(dates_table)
        elements.append(Spacer(1, 16))

    # ========== VERIFICATION / QR CODE ==========
    if verification_token:
        elements.append(Spacer(1, 10))
        # Generate QR code
        qr_code = qr.QrCodeWidget(f"verify:{verification_token}")
        qr_bounds = qr_code.getBounds()
        qr_width = qr_bounds[2] - qr_bounds[0]
        qr_height = qr_bounds[3] - qr_bounds[1]
        d = Drawing(3 * cm, 3 * cm, transform=[3 * cm / qr_width, 0, 0, 3 * cm / qr_height, 0, 0])
        d.add(qr_code)

        verification_data = [
            [d, Paragraph("Scan to verify this report card online", small_style)],
            [
                Paragraph("", small_style),
                Paragraph(f"Verification Token: {verification_token[:16]}...", small_style),
            ],
        ]

        verification_table = Table(
            verification_data,
            colWidths=[3.5 * cm, 11.5 * cm],
            hAlign="CENTER",
        )
        verification_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (0, 0), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        elements.append(verification_table)

    # Build PDF
    doc.build(elements)

    # Reset buffer position
    buffer.seek(0)
    return buffer


def build_payment_receipt_pdf(
    *,
    school_name: str,
    receipt_number: str,
    receipt_date: datetime,
    student_name: str,
    admission_number: str,
    class_name: str,
    stream: str | None,
    amount: Decimal | float,
    currency: str = "UGX",
    payment_source: str = "Mobile Money",
    payment_channel: str = "MTN MoMo",
    transaction_reference: str | None = None,
    invoice_number: str | None = None,
    balance_before: Decimal | float | None = None,
    balance_after: Decimal | float | None = None,
    paid_by: str | None = None,
    phone_number: str | None = None,
    notes: str | None = None,
) -> io.BytesIO:
    """
    Build a payment receipt PDF and return it as a BytesIO stream.

    Args:
        school_name: Name of the school/tenant
        receipt_number: Unique receipt number
        receipt_date: Date/time of payment
        student_name: Student's full name
        admission_number: Student's admission number
        class_name: Class name
        stream: Stream name (optional)
        amount: Payment amount
        currency: Currency code (default UGX)
        payment_source: Payment source (e.g., "Mobile Money", "Bank", "Cash")
        payment_channel: Specific channel (e.g., "MTN MoMo", "Airtel Money")
        transaction_reference: External transaction reference
        invoice_number: Related invoice number
        balance_before: Balance before payment
        balance_after: Balance after payment
        paid_by: Name of person who paid
        phone_number: Phone number used for payment
        notes: Additional notes

    Returns:
        io.BytesIO: PDF bytes stream starting with %PDF-
    """
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
    )

    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "ReceiptTitle",
        parent=styles["Title"],
        fontSize=20,
        leading=24,
        alignment=1,
        spaceAfter=4,
        textColor=colors.HexColor("#1a1a2e"),
    )

    subtitle_style = ParagraphStyle(
        "ReceiptSubtitle",
        parent=styles["Normal"],
        fontSize=13,
        leading=16,
        alignment=1,
        spaceAfter=8,
        textColor=colors.HexColor("#333333"),
    )

    label_style = ParagraphStyle(
        "LabelStyle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#1a1a2e"),
        fontName="Helvetica-Bold",
    )

    value_style = ParagraphStyle(
        "ValueStyle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#333333"),
    )

    amount_style = ParagraphStyle(
        "AmountStyle",
        parent=styles["Normal"],
        fontSize=24,
        leading=28,
        alignment=1,
        textColor=colors.HexColor("#1a1a2e"),
        fontName="Helvetica-Bold",
    )

    small_style = ParagraphStyle(
        "SmallStyle",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#666666"),
        alignment=1,
    )

    elements = []

    # ========== HEADER ==========
    elements.append(Paragraph(school_name.upper(), title_style))
    elements.append(Paragraph("OFFICIAL PAYMENT RECEIPT", subtitle_style))
    elements.append(Spacer(1, 12))

    # Receipt info
    receipt_info = [
        [
            Paragraph("<b>Receipt No:</b>", label_style),
            Paragraph(receipt_number, value_style),
            Paragraph("<b>Date:</b>", label_style),
            Paragraph(receipt_date.strftime("%d %b %Y, %H:%M"), value_style),
        ],
    ]

    receipt_table = Table(receipt_info, colWidths=[3 * cm, 6 * cm, 3 * cm, 6 * cm])
    receipt_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    elements.append(receipt_table)
    elements.append(Spacer(1, 16))

    # ========== AMOUNT ==========
    # Amount box
    amount_text = f"{currency} {amount:,.2f}"
    amount_box_data = [[Paragraph(amount_text, amount_style)]]
    amount_box = Table(amount_box_data, colWidths=[18 * cm], hAlign="CENTER")
    amount_box.setStyle(
        TableStyle([
            ("BOX", (0, 0), (-1, -1), 2, colors.HexColor("#1a1a2e")),
            ("TOPPADDING", (0, 0), (-1, -1), 16),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f5f5")),
        ])
    )
    elements.append(amount_box)
    elements.append(Spacer(1, 20))

    # ========== STUDENT INFO ==========
    elements.append(Paragraph("<b>Student Details</b>", ParagraphStyle("SectionHeader", parent=label_style, fontSize=11, spaceAfter=8)))

    student_data = [
        [
            Paragraph("<b>Student Name:</b>", label_style),
            Paragraph(student_name, value_style),
            Paragraph("<b>Admission No:</b>", label_style),
            Paragraph(admission_number, value_style),
        ],
        [
            Paragraph("<b>Class:</b>", label_style),
            Paragraph(f"{class_name}" + (f" - {stream}" if stream else ""), value_style),
            Paragraph("", label_style),
            Paragraph("", value_style),
        ],
    ]

    student_table = Table(student_data, colWidths=[3.5 * cm, 6 * cm, 3.5 * cm, 6 * cm])
    student_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#e0e0e0")),
        ])
    )
    elements.append(student_table)
    elements.append(Spacer(1, 16))

    # ========== PAYMENT DETAILS ==========
    elements.append(Paragraph("<b>Payment Details</b>", ParagraphStyle("SectionHeader2", parent=label_style, fontSize=11, spaceAfter=8)))

    payment_data = [
        [
            Paragraph("<b>Payment Source:</b>", label_style),
            Paragraph(payment_source, value_style),
            Paragraph("<b>Channel:</b>", label_style),
            Paragraph(payment_channel, value_style),
        ],
    ]

    if transaction_reference:
        payment_data.append([
            Paragraph("<b>Transaction Ref:</b>", label_style),
            Paragraph(transaction_reference, value_style),
            Paragraph("", label_style),
            Paragraph("", value_style),
        ])

    if invoice_number:
        payment_data.append([
            Paragraph("<b>Invoice No:</b>", label_style),
            Paragraph(invoice_number, value_style),
            Paragraph("", label_style),
            Paragraph("", value_style),
        ])

    if paid_by:
        payment_data.append([
            Paragraph("<b>Paid By:</b>", label_style),
            Paragraph(paid_by, value_style),
            Paragraph("", label_style),
            Paragraph("", value_style),
        ])

    if phone_number:
        payment_data.append([
            Paragraph("<b>Phone Number:</b>", label_style),
            Paragraph(phone_number, value_style),
            Paragraph("", label_style),
            Paragraph("", value_style),
        ])

    payment_table = Table(payment_data, colWidths=[3.5 * cm, 6 * cm, 3.5 * cm, 6 * cm])
    payment_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.HexColor("#e0e0e0")),
        ])
    )
    elements.append(payment_table)
    elements.append(Spacer(1, 16))

    # ========== BALANCE SUMMARY ==========
    if balance_before is not None or balance_after is not None:
        elements.append(Paragraph("<b>Balance Summary</b>", ParagraphStyle("SectionHeader3", parent=label_style, fontSize=11, spaceAfter=8)))

        balance_data = []
        if balance_before is not None:
            balance_data.append([
                Paragraph("<b>Balance Before:</b>", label_style),
                Paragraph(f"{currency} {balance_before:,.2f}", value_style),
            ])
        if balance_after is not None:
            balance_data.append([
                Paragraph("<b>Balance After:</b>", label_style),
                Paragraph(f"{currency} {balance_after:,.2f}", value_style),
            ])

        balance_table = Table(balance_data, colWidths=[5 * cm, 13 * cm])
        balance_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.HexColor("#e0e0e0")),
            ])
        )
        elements.append(balance_table)
        elements.append(Spacer(1, 16))

    # ========== NOTES ==========
    if notes:
        elements.append(Paragraph("<b>Notes:</b>", label_style))
        elements.append(Paragraph(notes, value_style))
        elements.append(Spacer(1, 16))

    # ========== FOOTER ==========
    elements.append(Spacer(1, 20))
    elements.append(Paragraph("Thank you for your payment.", small_style))
    elements.append(Paragraph("This is a computer-generated receipt. No signature required.", small_style))
    elements.append(Spacer(1, 8))
    elements.append(Paragraph(f"Generated on {datetime.now().strftime('%d %b %Y at %H:%M')}", small_style))

    # Build PDF
    doc.build(elements)

    buffer.seek(0)
    return buffer