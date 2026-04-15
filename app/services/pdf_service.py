import base64
import logging
import os
from typing import List, Optional, Tuple

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


def render_pages(pdf_path: str, output_dir: str, zoom: float = 2.0) -> Tuple[List[str], int]:
    """
    Render all pages of a PDF to PNG files.
    Returns (list_of_png_paths, page_count).
    Normalizes page rotation before rendering.
    """
    os.makedirs(output_dir, exist_ok=True)
    doc = fitz.open(pdf_path)
    paths = []
    mat = fitz.Matrix(zoom, zoom)

    for i, page in enumerate(doc):
        # Normalize rotation
        if page.rotation != 0:
            page.set_rotation(0)

        pix = page.get_pixmap(matrix=mat, alpha=False)
        out_path = os.path.join(output_dir, f"page_{i}.png")
        pix.save(out_path)
        paths.append(out_path)

    page_count = len(doc)
    doc.close()
    return paths, page_count


def embed_signatures(
    pdf_path: str,
    fields_with_values: List[dict],
    output_path: str,
) -> None:
    """
    Embed field values into a PDF and save to output_path.

    Each item in fields_with_values must have:
      - field: SignatureField ORM object (page, x, y, width, height, field_type)
      - value: str (base64 data URI for sig/initials, text for others, 'true'/'false' for checkbox)
    """
    doc = fitz.open(pdf_path)

    for item in fields_with_values:
        field = item["field"]
        value = item.get("value", "")
        if not value:
            continue

        try:
            page = doc[field.page]
            pr = page.rect  # page rectangle in PDF points

            # Reconstruct rect from percentage geometry
            x0 = pr.x0 + field.x * pr.width
            y0 = pr.y0 + field.y * pr.height
            x1 = x0 + field.width * pr.width
            y1 = y0 + field.height * pr.height
            rect = fitz.Rect(x0, y0, x1, y1)

            if field.field_type in ("signature", "initials"):
                _embed_image(page, rect, value)
            elif field.field_type in ("text", "date"):
                _embed_text(page, rect, value)
            elif field.field_type == "checkbox":
                _embed_checkbox(page, rect, value)
        except Exception as e:
            logger.error("Failed to embed field %s: %s", field.id, e)

    doc.save(output_path)
    doc.close()


def _embed_image(page: fitz.Page, rect: fitz.Rect, data_uri: str) -> None:
    """Decode a base64 data URI and insert as image."""
    if "," in data_uri:
        _, b64 = data_uri.split(",", 1)
    else:
        b64 = data_uri
    img_bytes = base64.b64decode(b64)
    page.insert_image(rect, stream=img_bytes, keep_proportion=True)


def _embed_text(page: fitz.Page, rect: fitz.Rect, text: str) -> None:
    """Insert text into the field rectangle."""
    font_size = max(8, min(14, int(rect.height * 0.55)))
    page.insert_textbox(
        rect,
        text,
        fontname="helv",
        fontsize=font_size,
        color=(0, 0, 0),
        align=0,
    )


def _embed_checkbox(page: fitz.Page, rect: fitz.Rect, value: str) -> None:
    """Draw a checkmark if the checkbox is checked."""
    if value.lower() == "true":
        page.insert_textbox(
            rect,
            "✓",
            fontname="helv",
            fontsize=int(rect.height * 0.75),
            color=(0, 0.5, 0),
            align=1,
        )
