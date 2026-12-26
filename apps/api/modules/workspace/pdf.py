"""A small text-only PDF writer (Helvetica, A4, automatic pages). No third-party dependency."""
import textwrap

PAGE_W, PAGE_H, MARGIN = 595, 842, 54
LEADING = {"h1": 22, "h2": 17, "body": 13}
SIZE = {"h1": 17, "h2": 12, "body": 10}
FONT = {"h1": "F2", "h2": "F2", "body": "F1"}
WIDTH = {"h1": 56, "h2": 78, "body": 96}  # characters per line at each size


def _escape(text):
    safe = text.encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build(blocks):
    """blocks: list of (style, text) with style in h1, h2, body. Returns the PDF bytes."""
    pages, current, y = [], [], PAGE_H - MARGIN
    for style, text in blocks:
        gap = 6 if style != "body" else 0
        for raw in (text or " ").split("\n"):
            for line in textwrap.wrap(raw, WIDTH[style]) or [" "]:
                if y - LEADING[style] < MARGIN:
                    pages.append(current)
                    current, y = [], PAGE_H - MARGIN
                y -= LEADING[style]
                current.append(f"BT /{FONT[style]} {SIZE[style]} Tf {MARGIN} {y} Td ({_escape(line)}) Tj ET")
        y -= gap
    pages.append(current)
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    page_ids = []
    objects += [b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    for lines in pages:
        stream = "\n".join(lines).encode("latin-1")
        content_id = len(objects) + 2
        page_ids.append(len(objects) + 1)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] /Contents {content_id} 0 R "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects[1] = ("<< /Type /Pages /Kids [" + " ".join(f"{i} 0 R" for i in page_ids)
                  + f"] /Count {len(page_ids)} >>").encode()
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
