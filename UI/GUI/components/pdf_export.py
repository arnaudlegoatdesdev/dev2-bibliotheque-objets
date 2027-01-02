from __future__ import annotations

import html
import io
from pathlib import Path
from typing import Any, Sequence


def find_ttf_font() -> Path | None:
    candidates = (
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/calibri.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def escape_pdf_text(text: str) -> str:
    replacements = {
        "—": "-",
        "–": "-",
        "→": "->",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "\u00a0": " ",
    }
    cleaned = text
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    encoded = cleaned.encode("latin-1", errors="replace").decode("latin-1")
    return (
        encoded.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def write_table_pdf_with_reportlab(
    target_path: str,
    title: str,
    footer_label: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    filter_summary: str,
    generated_at: str,
    colors_cfg: dict[str, str],
    ratios: Sequence[float] | None = None,
    status_column: str | None = None,
    landscape_mode: bool = True,
) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape, portrait
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_reg = "Helvetica"
    font_bold = "Helvetica-Bold"
    ttf_path = find_ttf_font()
    if ttf_path is not None:
        try:
            pdfmetrics.registerFont(TTFont("AppSans", str(ttf_path)))
            font_reg = "AppSans"
            font_bold = "AppSans"
            bold_candidates = (
                ttf_path.with_name(ttf_path.name.replace("Regular", "Bold")),
                ttf_path.with_name("arialbd.ttf"),
                ttf_path.with_name("calibrib.ttf"),
                ttf_path.with_name("segoeuib.ttf"),
                ttf_path.with_name("DejaVuSans-Bold.ttf"),
                ttf_path.with_name("LiberationSans-Bold.ttf"),
            )
            for cand in bold_candidates:
                if cand.is_file():
                    pdfmetrics.registerFont(TTFont("AppSansBold", str(cand)))
                    font_bold = "AppSansBold"
                    break
        except Exception:
            font_reg = "Helvetica"
            font_bold = "Helvetica-Bold"

    base_page = landscape(A4) if landscape_mode else portrait(A4)
    margin_x = 12 * mm
    margin_y = 14 * mm
    usable_w = base_page[0] - 2 * margin_x

    doc = SimpleDocTemplate(
        target_path,
        pagesize=base_page,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=margin_y,
        bottomMargin=margin_y,
        title=title,
    )

    accent_hex = colors_cfg.get("accent", "#1D4ED8")
    surface_alt_hex = colors_cfg.get("surface_alt", "#F1F5F9")
    border_hex = colors_cfg.get("border", "#CBD5E1")
    text_hex = colors_cfg.get("text", "#0F172A")
    muted_hex = colors_cfg.get("muted", "#475569")

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ExportTitle",
        parent=styles["Heading1"],
        fontName=font_bold,
        fontSize=14,
        leading=18,
        textColor=colors.HexColor(accent_hex),
        spaceAfter=2,
    )
    meta_style = ParagraphStyle(
        "ExportMeta",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor(muted_hex),
    )
    cell_style = ParagraphStyle(
        "ExportCell",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=7.2,
        leading=9,
        textColor=colors.HexColor(text_hex),
    )
    cell_center = ParagraphStyle("ExportCellCenter", parent=cell_style, alignment=1)
    header_style = ParagraphStyle(
        "ExportHeader",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=7.4,
        leading=9.2,
        textColor=colors.white,
    )
    header_center = ParagraphStyle("ExportHeaderCenter", parent=header_style, alignment=1)

    col_count = max(1, len(headers))
    if ratios and len(ratios) == col_count:
        total_r = sum(ratios) or 1.0
        col_widths = [usable_w * (r / total_r) for r in ratios]
    else:
        col_widths = [usable_w / col_count] * col_count

    table_data: list[list[Any]] = [
        [
            Paragraph(html.escape(h), header_center if i == 0 else header_style)
            for i, h in enumerate(headers)
        ]
    ]
    status_idx = headers.index(status_column) if status_column in headers else -1

    row_styles: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(accent_hex)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(border_hex)),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, colors.HexColor(accent_hex)),
    ]

    for row_idx, row in enumerate(rows, start=1):
        bg = colors.white if row_idx % 2 == 1 else colors.HexColor(surface_alt_hex)
        row_styles.append(("BACKGROUND", (0, row_idx), (-1, row_idx), bg))
        table_data.append(
            [
                Paragraph(html.escape(val), cell_center if col_i == 0 else cell_style)
                for col_i, val in enumerate(row)
            ]
        )
        if status_idx >= 0 and status_idx < len(row):
            val_up = row[status_idx].upper()
            if any(k in val_up for k in ("ACTIF", "DISPO", "OK", "RENDU")):
                row_styles.append(
                    ("TEXTCOLOR", (status_idx, row_idx), (status_idx, row_idx), colors.HexColor("#15803D"))
                )
            elif any(k in val_up for k in ("RETARD", "EXPIR", "SUSPEND", "ANNUL")):
                row_styles.append(
                    ("TEXTCOLOR", (status_idx, row_idx), (status_idx, row_idx), colors.HexColor("#B91C1C"))
                )

    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle(row_styles))

    banner = Table(
        [
            [
                Paragraph(html.escape(title), title_style),
                Paragraph(
                    f"Généré le {html.escape(generated_at)}<br/>"
                    f"Total affiché : {len(rows)} ligne(s)<br/>"
                    f"{html.escape(filter_summary)}",
                    meta_style,
                ),
            ]
        ],
        colWidths=[usable_w * 0.52, usable_w * 0.48],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(surface_alt_hex)),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(accent_hex)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    def _draw_footer(canvas_obj: Any, doc_obj: Any) -> None:
        canvas_obj.saveState()
        canvas_obj.setFont(font_reg, 8)
        canvas_obj.setFillColor(colors.HexColor(muted_hex))
        canvas_obj.drawString(margin_x, 8 * mm, footer_label)
        canvas_obj.drawRightString(base_page[0] - margin_x, 8 * mm, f"Page {doc_obj.page}")
        canvas_obj.restoreState()

    doc.build([banner, Spacer(1, 6 * mm), table], onFirstPage=_draw_footer, onLaterPages=_draw_footer)


def write_basic_table_pdf(
    target_path: str,
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    filter_summary: str,
    generated_at: str,
) -> None:
    page_w, page_h = 841.89, 595.28
    margin_x = 28.0
    usable_w = page_w - 2 * margin_x
    col_count = max(1, len(headers))
    col_widths = [usable_w / col_count] * col_count
    row_h = 16.0
    rows_per_page = 27
    chunks = [rows[i : i + rows_per_page] for i in range(0, len(rows), rows_per_page)] or [[]]
    total_pages = len(chunks)

    def _trunc(val: str, width_pt: float) -> str:
        max_chars = max(3, int(width_pt / 4.4))
        clean = " ".join(val.split())
        return clean if len(clean) <= max_chars else clean[: max_chars - 1] + "."

    pages_streams: list[str] = []
    for p_idx, chunk in enumerate(chunks, start=1):
        cmds = [
            f"0.94 0.96 0.99 rg {margin_x} {page_h - 68} {usable_w} 40 re f",
            f"0.11 0.31 0.85 RG 1 w {margin_x} {page_h - 68} {usable_w} 40 re S",
            f"BT /F2 13 Tf 0.11 0.31 0.85 rg {margin_x + 10} {page_h - 46} Td ({escape_pdf_text(title)}) Tj ET",
            f"BT /F1 8 Tf 0.30 0.36 0.45 rg {margin_x + 10} {page_h - 60} Td "
            f"({escape_pdf_text(f'{generated_at}  |  {len(rows)} ligne(s)  |  {filter_summary}')}) Tj ET",
        ]
        y_top = page_h - 84
        cmds.append(f"0.11 0.31 0.85 rg {margin_x} {y_top - row_h} {usable_w} {row_h} re f")
        x_cur = margin_x
        for h_txt, cw in zip(headers, col_widths):
            cmds.append(f"BT /F2 7 Tf 1 1 1 rg {x_cur + 3} {y_top - 11} Td ({escape_pdf_text(_trunc(h_txt, cw))}) Tj ET")
            x_cur += cw

        for r_i, row in enumerate(chunk):
            y_row = y_top - (r_i + 2) * row_h
            if r_i % 2 == 1:
                cmds.append(f"0.96 0.97 0.99 rg {margin_x} {y_row} {usable_w} {row_h} re f")
            cmds.append(f"0.80 0.84 0.90 RG 0.4 w {margin_x} {y_row} {usable_w} {row_h} re S")
            x_cur = margin_x
            for val, cw in zip(row, col_widths):
                cmds.append(f"BT /F1 7 Tf 0.06 0.09 0.16 rg {x_cur + 3} {y_row + 5} Td ({escape_pdf_text(_trunc(val, cw))}) Tj ET")
                x_cur += cw

        cmds.append(f"BT /F1 8 Tf 0.35 0.40 0.48 rg {margin_x} 16 Td ({escape_pdf_text(f'Page {p_idx} / {total_pages}')}) Tj ET")
        pages_streams.append("\n".join(cmds))

    catalog_id, pages_id, font_reg_id, font_bold_id = 1, 2, 3, 4
    next_id = 5
    page_ids: list[int] = []
    content_objs: list[tuple[int, bytes]] = []
    for stream_txt in pages_streams:
        cid, pid = next_id, next_id + 1
        next_id += 2
        raw = stream_txt.encode("latin-1", errors="replace")
        content_objs.append((cid, f"<< /Length {len(raw)} >>\nstream\n".encode("ascii") + raw + b"\nendstream"))
        page_ids.append(pid)

    obj_map: dict[int, bytes] = {
        catalog_id: f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"),
        pages_id: f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {len(page_ids)} >>".encode("ascii"),
        font_reg_id: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        font_bold_id: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    }
    for cid, cbytes in content_objs:
        obj_map[cid] = cbytes
    for pid, (cid, _) in zip(page_ids, content_objs):
        obj_map[pid] = (
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> /Contents {cid} 0 R >>"
        ).encode("ascii")

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for oid in range(1, next_id):
        offsets[oid] = buf.tell()
        buf.write(f"{oid} 0 obj\n".encode("ascii") + obj_map[oid] + b"\nendobj\n")
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {next_id}\n0000000000 65535 f \n".encode("ascii"))
    for oid in range(1, next_id):
        buf.write(f"{offsets[oid]:010d} 00000 n \n".encode("ascii"))
    buf.write(f"trailer\n<< /Size {next_id} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    Path(target_path).write_bytes(buf.getvalue())


def export_table_pdf(
    target_path: str,
    title: str,
    footer_label: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    filter_summary: str,
    generated_at: str,
    colors_cfg: dict[str, str],
    ratios: Sequence[float] | None = None,
    status_column: str | None = None,
    landscape_mode: bool = True,
) -> str:
    try:
        write_table_pdf_with_reportlab(
            target_path=target_path,
            title=title,
            footer_label=footer_label,
            headers=headers,
            rows=rows,
            filter_summary=filter_summary,
            generated_at=generated_at,
            colors_cfg=colors_cfg,
            ratios=ratios,
            status_column=status_column,
            landscape_mode=landscape_mode,
        )
        return "reportlab"
    except ImportError:
        write_basic_table_pdf(
            target_path=target_path,
            title=title,
            headers=headers,
            rows=rows,
            filter_summary=filter_summary,
            generated_at=generated_at,
        )
        return "fallback"