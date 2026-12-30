from io import BytesIO
import textwrap
from reportlab.pdfgen.canvas import Canvas  # type: ignore[import-untyped]
from .render import Row, charts, tables, introduction


def pdf(data: Row) -> bytes:
    out = BytesIO()
    c = Canvas(out, pagesize=(595, 842), invariant=1)
    c.setTitle("RotaLM | " + data["kind"])
    c.setAuthor("RotaLM")
    y = 0
    green = "#115844"
    ink = "#1b352f"

    def page() -> None:
        nonlocal y
        if y:
            c.showPage()
        c.setFillColor(green)
        c.rect(0, 771, 595, 71, fill=1, stroke=0)
        c.setFillColor("#ffffff")
        c.setFont("Helvetica-Bold", 18)
        c.drawString(40, 798, "RotaLM   /   " + data["kind"])
        c.setFont("Helvetica", 10)
        c.drawRightString(555, 800, data["origin"])
        c.setFillColor(ink)
        c.setFont("Helvetica", 9)
        c.drawString(40, 27, data["id"])
        c.drawRightString(555, 27, "Página " + str(c.getPageNumber()))
        y = 738

    def line(text: str, bold: bool = False) -> None:
        nonlocal y
        for part in textwrap.wrap(text, width=63 if bold else 85):
            if y < 60:
                page()
            c.setFont("Helvetica-Bold" if bold else "Helvetica", 13 if bold else 10)
            c.setFillColor(green if bold else ink)
            c.drawString(40, y, part)
            y -= 21 if bold else 14

    page()
    for v in introduction(data):
        line(v)
    for index, (name, keys, rows) in enumerate(tables(data) + charts(data)):
        if not rows:
            line(name + " · sem registros disponíveis.")
            continue
        if y < (245 if rows and index >= 6 else 130):
            page()
        y -= 11
        line(name, True)
        if index >= 6:
            xs = [float(r[1]) for r in rows]
            ys = (
                [float(r[2]) for r in rows]
                if len(keys) == 3
                else list(range(1, len(rows) + 1))
            )
            xlim = max(xs) or 1
            ylim = max(ys) or 1
            line(
                f"Y: {keys[2] if len(keys) == 3 else 'ordem na tabela'} (0 a {ylim:g})"
            )
            c.setStrokeColor(green)
            c.setFillColor(green)
            y -= 92
            c.line(50, y, 540, y)
            c.line(50, y, 50, y + 90)
            for x, z in zip(xs, ys):
                c.circle(50 + x * 485 / xlim, y + 85 * z / ylim, 2.7, stroke=0, fill=1)
            y -= 14
            line(f"X: {keys[1]} (0 a {xlim:g})")

        widths = {7: [39, 70, 52, 64, 38, 118, 136], 5: [61, 73, 110, 97, 176]}.get(
            len(keys), [517 / len(keys)] * len(keys)
        )

        def cells(row: list[str], heading: bool = False) -> None:
            nonlocal y
            font = "Helvetica-Bold" if heading else "Helvetica"
            lines = []
            for col, width in zip(row, widths):
                segments = [""]
                for ch in col:
                    if c.stringWidth(segments[-1] + ch, font, 9) > width - 6:
                        segments.append("")
                    segments[-1] += ch
                lines.append(segments)
            height = 13 * max(map(len, lines)) + 2
            if y - height < 44:
                page()
                line(name + " (continuação)", True)
                if not heading:
                    cells(keys, True)
            if heading:
                c.setFillColor("#d9eee5")
                c.rect(36, y - height + 10, 521, height, fill=1, stroke=0)
            c.setFillColor(ink)
            c.setFont(font, 9)
            x = 40.0
            for segments, width in zip(lines, widths):
                for i, part in enumerate(segments):
                    c.drawString(x, y - i * 13, part)
                x += width
            y -= height

        cells(keys, True)
        for r in rows:
            cells(r)
    if y < 115:
        page()
    y -= 15
    line("Revisão humana", True)
    line("Avaliador, parecer e data __________________________________________________")
    c.save()
    return out.getvalue()
