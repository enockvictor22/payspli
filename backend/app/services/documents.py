"""Receipt/statement rendering: CSV and a minimal self-contained PDF.

PDF generation is intentionally dependency-free (simple text layout) to keep
the free-tier footprint small; swap for a richer engine later if designs demand.
"""

import csv
import io


def transactions_to_csv(rows: list[dict]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "created_at", "type", "description", "amount_minor", "currency", "status"])
    for row in rows:
        writer.writerow([
            row["id"], row["created_at"], row["type"], row["description"],
            row["amount_minor"], row["currency"], row["status"],
        ])
    return buffer.getvalue().encode()


def _escape(text: str) -> str:
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def lines_to_pdf(lines: list[str]) -> bytes:
    text_lines = []
    y = 800
    for line in lines:
        text_lines.append(f"BT /F1 11 Tf 50 {y} Td ({_escape(line)}) Tj ET")
        y -= 18
        if y < 50:
            y = 800
    stream = "\n".join(text_lines).encode("latin-1", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)
