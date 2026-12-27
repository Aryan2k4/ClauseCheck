"""A bounded subprocess. Only validated bytes cross stdin, never filesystem names."""

import json
import shutil
import subprocess
import sys
from io import BytesIO

from pypdf import PdfReader


def ocr(data: bytes, number: int) -> str:
    if not shutil.which("tesseract"):
        raise ValueError("This page needs OCR. Use the Docker image with English Tesseract.")
    import numpy as np
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(data) as doc:
        page = doc[number]
        dim = max(page.get_size())
        if dim <= 0:
            raise ValueError("Invalid PDF page size.")
        bitmap = page.render(scale=min(3, 2400 / dim), grayscale=True)
        image = np.asarray(bitmap.to_numpy(), dtype="uint8")
        pgm = f"P5\n{bitmap.width} {bitmap.height}\n255\n".encode() + image.tobytes()
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng"],
        input=pgm,
        capture_output=True,
        timeout=15,
        check=True,
    )
    return result.stdout.decode("utf8").strip()


def parse(data: bytes, ext: str) -> str:
    if ext != ".pdf":
        return data.decode("utf-8-sig")
    pdf = PdfReader(BytesIO(data))
    if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 30:
        raise ValueError("Provide an unlocked PDF of 1 to 30 pages.")
    pages = []
    for i, page in enumerate(pdf.pages):
        try:
            value = page.extract_text(extraction_mode="layout").strip()
        except (ValueError, IndexError, KeyError):
            value = ""
        value = value or (page.extract_text() or "").strip() or ocr(data, i)
        if not value or "\x00" in value:
            raise ValueError("A page has no readable text. Check the scan or supply a transcript.")
        pages.append(value.replace("\f", " "))
        if sum(map(len, pages)) > 80000:
            raise ValueError("Extracted text exceeds 80,000 characters.")
    return "\f".join(pages)


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1400 * 1024**2, 1400 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (65, 75))
    try:
        print(json.dumps({"text": parse(sys.stdin.buffer.read(3000001), sys.argv[1])}))
    except ValueError as e:
        print(json.dumps({"error": str(e)[:230]}))
