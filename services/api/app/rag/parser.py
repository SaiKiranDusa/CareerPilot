"""Page-local text extraction. Keep line coordinates before filtering blank lines."""

import shutil
import subprocess
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from zipfile import BadZipFile, ZipFile

import pymupdf

MAX_FILES = 5
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 100
MAX_CHARS = 250_000
SUFFIXES = {".pdf", ".doc", ".docx", ".txt"}
# PyMuPDF does not support concurrent access from different threads.
_pdf_lock = Lock()


class InvalidDocument(ValueError):
    pass


@dataclass(frozen=True)
class Chunk:
    text: str
    page: int
    first: int
    last: int
    line_numbers: tuple[int, ...]


def _word_pdf(data: bytes, suffix: str) -> bytes:
    if suffix == ".docx":
        try:
            with ZipFile(BytesIO(data)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise InvalidDocument("Invalid Word file.")
                if sum(item.file_size for item in archive.infolist()) > 60 * 1024 * 1024:
                    raise InvalidDocument("Word document is too large when expanded.")
        except BadZipFile as exc:
            raise InvalidDocument("Invalid or encrypted Word document.") from exc
    elif not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise InvalidDocument("Invalid Word file. Try saving as DOCX or PDF.")

    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        raise InvalidDocument("Word conversion requires LibreOffice. Upload a PDF instead.")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / ("input" + suffix)
        source.write_bytes(data)
        try:
            subprocess.run(
                [office, "-env:UserInstallation=" + (root / "profile").as_uri(),
                 "--headless", "--norestore", "--convert-to", "pdf",
                 "--outdir", folder, str(source)],
                check=True, timeout=45, capture_output=True,
            )
            return source.with_suffix(".pdf").read_bytes()
        except (OSError, subprocess.SubprocessError) as exc:
            raise InvalidDocument("Cannot render this Word file. Try exporting to PDF.") from exc


def _pages(data: bytes, suffix: str) -> list[str]:
    if suffix == ".txt":
        try:
            encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            text = data.decode(encoding)
        except UnicodeError as exc:
            raise InvalidDocument("Save the text file as UTF-8.") from exc
        if "\x00" in text:
            raise InvalidDocument("Expected a plain text file.")
        return text.split("\f")
    if suffix in {".doc", ".docx"}:
        data = _word_pdf(data, suffix)
    if b"%PDF-" not in data[:1024]:
        raise InvalidDocument("Invalid PDF file.")
    pages = []
    try:
        with _pdf_lock, pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise InvalidDocument("Remove the PDF password before uploading.")
            if len(pdf) > MAX_PAGES:
                raise InvalidDocument(f"Upload at most {MAX_PAGES} pages per file.")
            length = 0
            for page in pdf:
                text = page.get_text("text", sort=True).replace("\x00", "")
                length += len(text)
                if length > MAX_CHARS:
                    raise InvalidDocument("Document exceeds 250,000 characters.")
                pages.append(text)
    except InvalidDocument:
        raise
    except Exception as exc:
        raise InvalidDocument("Cannot read this PDF.") from exc
    return pages


def parse(filename: str, data: bytes) -> list[Chunk]:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUFFIXES:
        raise InvalidDocument("Choose a PDF, DOC, DOCX or TXT file.")
    if not data or len(data) > MAX_BYTES:
        raise InvalidDocument("Each file must be nonempty and at most 10 MB.")
    pages = _pages(data, suffix)
    if len(pages) > MAX_PAGES or sum(map(len, pages)) > MAX_CHARS:
        raise InvalidDocument("Each file can have up to 100 pages and 250,000 characters.")
    chunks = []
    for page, text in enumerate(pages, 1):
        # Split at line boundaries where possible. Long lines keep their original number.
        lines = [(number, line[i:i + 700]) for number, line in enumerate(text.splitlines(), 1)
                 if line.strip() for i in range(0, len(line), 700) if line[i:i + 700].strip()]
        start = 0
        while start < len(lines):
            end, length = start, 0
            while end < len(lines) and length + len(lines[end][1]) <= 850:
                length += len(lines[end][1]) + 1
                end += 1
            body = "\n".join(line for _, line in lines[start:end])
            numbers = tuple(n for n, _ in lines[start:end])
            chunks.append(Chunk(body, page, numbers[0], numbers[-1], numbers))
            overlap = 0
            previous = start
            start = end
            while end < len(lines) and start > previous + 1 and (
                overlap + len(lines[start - 1][1]) + 1 <= 130
            ):
                overlap += len(lines[start - 1][1]) + 1
                start -= 1
    if not chunks:
        raise InvalidDocument("No readable text found. For scanned pages, run OCR first.")
    return chunks
