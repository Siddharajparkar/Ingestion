"""Writes tiny made-up PDFs for tests (no extra package)."""

from pathlib import Path

HEIGHT = 842


def text(value, top, size=10, bold=False, x=60, rotated=False, italic=False):
    font = "F3" if italic else "F2" if bold else "F1"  # F3 is bold italic
    matrix = "0.7 0.7 -0.7 0.7" if rotated else "1 0 0 1"
    value = value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /{font} {size} Tf {matrix} {x} {HEIGHT - top - size} Tm ({value}) Tj ET"


def table(rows, top, x=60, width=200, height=20):
    """A grid of drawn lines with one text per cell."""
    ops, columns = [], len(rows[0])
    for r in range(len(rows) + 1):
        y = HEIGHT - top - r * height
        ops.append(f"{x} {y} m {x + columns * width} {y} l S")
    for c in range(columns + 1):
        ops.append(f"{x + c * width} {HEIGHT - top} m {x + c * width} "
                   f"{HEIGHT - top - len(rows) * height} l S")
    for r, row in enumerate(rows):
        ops += [text(v, top + r * height + 5, x=x + c * width + 4) for c, v in enumerate(row)]
    return "\n".join(ops)


def write_pdf(path: Path, pages: list[list[str]]) -> Path:
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Times-BoldItalic >>"]
    kids = []
    for ops in pages:
        stream = "\n".join(ops)
        kids.append(f"{len(objects) + 1} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 {HEIGHT}] "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
                       f"/Contents {len(objects) + 2} 0 R >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = "%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF"
    path.write_bytes(out.encode("latin-1"))
    return path
