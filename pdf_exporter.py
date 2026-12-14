import io
import base64
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                  Table, TableStyle, HRFlowable, Image)
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.pdfbase import pdfmetrics

# ── Color Palette ─────────────────────────────────────────────────────────────
INDIGO  = colors.HexColor("#6366f1")
CYAN    = colors.HexColor("#06b6d4")
DARK    = colors.HexColor("#0d1628")
SURFACE = colors.HexColor("#1a2540")
MUTED   = colors.HexColor("#8b99b3")
WHITE   = colors.white
GREEN   = colors.HexColor("#10b981")
RED     = colors.HexColor("#f43f5e")
AMBER   = colors.HexColor("#f59e0b")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", fontSize=26, textColor=WHITE,
                                fontName="Helvetica-Bold", alignment=TA_CENTER,
                                spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", fontSize=12, textColor=MUTED,
                                   fontName="Helvetica", alignment=TA_CENTER,
                                   spaceAfter=20),
        "section": ParagraphStyle("section", fontSize=13, textColor=CYAN,
                                  fontName="Helvetica-Bold", spaceBefore=14, spaceAfter=6),
        "body": ParagraphStyle("body", fontSize=10, textColor=WHITE,
                               fontName="Helvetica", leading=16,
                               alignment=TA_JUSTIFY, spaceAfter=8),
        "label": ParagraphStyle("label", fontSize=9, textColor=MUTED,
                                fontName="Helvetica"),
        "value": ParagraphStyle("value", fontSize=14, textColor=WHITE,
                                fontName="Helvetica-Bold"),
        "footer": ParagraphStyle("footer", fontSize=8, textColor=MUTED,
                                 fontName="Helvetica", alignment=TA_CENTER),
    }


def generate_pdf(
    dataset_label: str,
    kpis: dict,
    scenario_text: str,
    delta_pct: float,
    narrative: str,
    chart_image_b64: str = None,
) -> bytes:
    """
    Generate a branded PDF report.

    Args:
        dataset_label: Human-readable dataset name
        kpis: dict with keys base_value, forecast_value, growth_rate, trend_direction
        scenario_text: The what-if scenario input text
        delta_pct: Scenario delta percentage
        narrative: AI narrative text
        chart_image_b64: Base64 PNG of the Plotly chart (optional)

    Returns:
        PDF as bytes
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
        title=f"Data Time-Machine Report — {dataset_label}",
    )

    S = _styles()
    story = []
    W = A4[0] - 4*cm  # usable width

    # ── Header Banner ─────────────────────────────────────────────────────────
    banner_data = [[Paragraph("⏳ The Data Time-Machine", S["title"])]]
    banner_table = Table(banner_data, colWidths=[W])
    banner_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DARK),
        ("TOPPADDING",    (0, 0), (-1, -1), 16),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
        ("ROUNDEDCORNERS", [8]),
    ]))
    story.append(banner_table)
    story.append(Spacer(1, 6))
    story.append(Paragraph("Augmented Analytics Platform — Temporal Forecast Report", S["subtitle"]))

    # ── Meta Info ─────────────────────────────────────────────────────────────
    meta_data = [
        ["Dataset", dataset_label],
        ["Report Generated", datetime.now().strftime("%B %d, %Y at %I:%M %p")],
    ]
    meta_table = Table(meta_data, colWidths=[W*0.3, W*0.7])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (0, -1), SURFACE),
        ("TEXTCOLOR",    (0, 0), (0, -1), MUTED),
        ("TEXTCOLOR",    (1, 0), (1, -1), WHITE),
        ("FONTNAME",     (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE",     (0, 0), (-1, -1), 10),
        ("FONTNAME",     (0, 0), (0, -1), "Helvetica-Bold"),
        ("INNERGRID",    (0, 0), (-1, -1), 0.3, MUTED),
        ("BOX",          (0, 0), (-1, -1), 0.5, MUTED),
        ("TOPPADDING",   (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 14))

    # ── KPI Cards ─────────────────────────────────────────────────────────────
    story.append(Paragraph("📊 Key Performance Indicators", S["section"]))
    story.append(HRFlowable(width=W, color=INDIGO, thickness=1))
    story.append(Spacer(1, 8))

    trend = kpis.get("trend_direction", "up")
    trend_arrow = "↑ Upward" if trend == "up" else "↓ Downward" if trend == "down" else "→ Flat"
    growth = kpis.get("growth_rate", 0)
    growth_str = f"+{growth:.1f}%" if growth >= 0 else f"{growth:.1f}%"

    kpi_data = [
        [Paragraph("Last Known Value", S["label"]),
         Paragraph("Forecast Peak", S["label"]),
         Paragraph("Trend Direction", S["label"]),
         Paragraph("Projected Growth", S["label"])],
        [Paragraph(f"{kpis.get('base_value', 0):,.1f}", S["value"]),
         Paragraph(f"{kpis.get('forecast_value', 0):,.1f}", S["value"]),
         Paragraph(trend_arrow, S["value"]),
         Paragraph(growth_str, S["value"])],
    ]
    kpi_table = Table(kpi_data, colWidths=[W/4]*4)
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), SURFACE),
        ("TOPPADDING",    (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("INNERGRID",     (0, 0), (-1, -1), 0.3, MUTED),
        ("BOX",           (0, 0), (-1, -1), 0.5, INDIGO),
        ("LINEBELOW",     (0, 0), (-1, 0),  0.5, INDIGO),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 14))

    # ── Chart ─────────────────────────────────────────────────────────────────
    if chart_image_b64:
        try:
            story.append(Paragraph("📈 Temporal Forecast Chart", S["section"]))
            story.append(HRFlowable(width=W, color=INDIGO, thickness=1))
            story.append(Spacer(1, 8))
            img_bytes = base64.b64decode(chart_image_b64)
            img_buf = io.BytesIO(img_bytes)
            img = Image(img_buf, width=W, height=W*0.45)
            story.append(img)
            story.append(Spacer(1, 14))
        except Exception:
            pass  # Skip chart if image fails

    # ── Scenario ──────────────────────────────────────────────────────────────
    if scenario_text:
        story.append(Paragraph("🧪 What-If Scenario", S["section"]))
        story.append(HRFlowable(width=W, color=AMBER, thickness=1))
        story.append(Spacer(1, 8))

        delta_color = GREEN if delta_pct >= 0 else RED
        delta_str = f"+{delta_pct:.1f}%" if delta_pct >= 0 else f"{delta_pct:.1f}%"

        sc_data = [
            ["Scenario Input", scenario_text],
            ["Projected Delta", delta_str],
        ]
        sc_table = Table(sc_data, colWidths=[W*0.28, W*0.72])
        sc_table.setStyle(TableStyle([
            ("BACKGROUND",   (0, 0), (0, -1), SURFACE),
            ("TEXTCOLOR",    (0, 0), (0, -1), MUTED),
            ("TEXTCOLOR",    (1, 0), (1, -1), WHITE),
            ("FONTNAME",     (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME",     (1, 0), (1, -1), "Helvetica"),
            ("FONTSIZE",     (0, 0), (-1, -1), 10),
            ("TEXTCOLOR",    (1, 1), (1, 1), delta_color),
            ("FONTNAME",     (1, 1), (1, 1), "Helvetica-Bold"),
            ("FONTSIZE",     (1, 1), (1, 1), 14),
            ("INNERGRID",    (0, 0), (-1, -1), 0.3, MUTED),
            ("BOX",          (0, 0), (-1, -1), 0.5, AMBER),
            ("TOPPADDING",   (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING",(0, 0), (-1, -1), 8),
            ("LEFTPADDING",  (0, 0), (-1, -1), 10),
        ]))
        story.append(sc_table)
        story.append(Spacer(1, 14))

    # ── AI Narrative ──────────────────────────────────────────────────────────
    if narrative:
        story.append(Paragraph("🤖 AI Business Insight", S["section"]))
        story.append(HRFlowable(width=W, color=CYAN, thickness=1))
        story.append(Spacer(1, 8))
        narr_data = [[Paragraph(xml_escape(narrative), S["body"])]]
        narr_table = Table(narr_data, colWidths=[W])
        narr_table.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, -1), SURFACE),
            ("TOPPADDING",    (0, 0), (-1, -1), 14),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
            ("LEFTPADDING",   (0, 0), (-1, -1), 14),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 14),
            ("BOX",           (0, 0), (-1, -1), 0.5, CYAN),
            ("LINEBEFORE",    (0, 0), (0, -1), 3, CYAN),
        ]))
        story.append(narr_table)
        story.append(Spacer(1, 20))

    # ── Footer ────────────────────────────────────────────────────────────────
    story.append(HRFlowable(width=W, color=MUTED, thickness=0.5))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"Generated by The Data Time-Machine · Augmented Analytics Platform · "
        f"{datetime.now().strftime('%Y')} · Powered by Prophet + LangChain",
        S["footer"]
    ))

    doc.build(story)
    return buf.getvalue()
