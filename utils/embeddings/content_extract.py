from io import BytesIO

from pypdf import PdfReader


def bytes_to_text(data: bytes, content_type: str) -> str:
    ct = (content_type or "").lower()
    if "pdf" in ct or data[:4] == b"%PDF":
        reader = PdfReader(BytesIO(data))
        parts: list[str] = []
        for page in reader.pages:
            parts.append(page.extract_text() or "")
        return "\n".join(parts).strip()
    return data.decode("utf-8", errors="replace")
