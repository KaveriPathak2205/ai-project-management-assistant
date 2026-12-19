"""Reads text from PDF files, page by page."""
MIN_TEXT_CHARS = 30   # fewer characters than this usually means a scanned image


def read_pdf(path: str) -> list[dict]:
    """Returns [{'page': 1, 'text': '...'}, ...] with 1-based page numbers."""
    import pymupdf
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("The PDF is password protected")
        return [{"page": i, "text": page.get_text().strip()} for i, page in enumerate(doc, start=1)]


def looks_scanned(text: str) -> bool:
    return len(text) < MIN_TEXT_CHARS
