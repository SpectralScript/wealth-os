from __future__ import annotations

import json
import sys
from pathlib import Path

from pypdf import PdfReader


def normalize_page_text(value: str) -> str:
    return "\n".join(line.strip() for line in value.splitlines() if line.strip())


def main() -> int:
    if len(sys.argv) != 5:
        return 2
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    max_pages = int(sys.argv[3])
    max_chars = int(sys.argv[4])
    reader = PdfReader(input_path, strict=True)
    if reader.is_encrypted:
        raise ValueError("加密 PDF 不支持自动文本提取。")
    if len(reader.pages) > max_pages:
        raise ValueError(f"PDF 页数超过 {max_pages} 页上限。")
    pages: list[str] = []
    char_count = 0
    truncated = False
    for page in reader.pages:
        text = normalize_page_text(page.extract_text() or "")
        remaining = max_chars - char_count
        if remaining <= 0:
            truncated = True
            break
        if len(text) > remaining:
            text = text[:remaining]
            truncated = True
        pages.append(text)
        char_count += len(text)
    content = "\n\n".join(page for page in pages if page)
    output_path.write_text(
        json.dumps(
            {
                "text": content,
                "page_count": len(reader.pages),
                "truncated": truncated,
                "requires_ocr": not bool(content.strip()),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
