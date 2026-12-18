"""Clean and chunk baseline NCERT Biology passages while preserving official Page IDs."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


REPRINT_RE = re.compile(
    r"^(?:reprint\s+\d{4}(?:[-\u2013]\d{2,4})?|rationalised\s+\d{4}(?:[-\u2013]\d{2,4})?|not\s+to\s+be\s+republished)$",
    re.IGNORECASE,
)
PAGE_NUM_RE = re.compile(r"^\d{1,3}$")
UPPER_HEADER_RE = re.compile(r"^[A-Z][A-Z0-9\s:,\-\u2013\(\)&\u2019'\.]{3,}$")
SECTION_HEADING_RE = re.compile(
    r"^(?:\d+\.\d+(?:\.\d+)?\s+[A-Z]|SUMMARY$|EXERCISES$)"
)
STRUCTURAL_LINE_RE = re.compile(
    r"^(?:\d+\.\d+(?:\.\d+)?\s+[A-Z]|SUMMARY$|EXERCISES$|CHAPTER\s+\d+|UNIT\s+\d+|"
    r"Figure\s+\d+|Table\s+\d+|\d+\.\s|\([a-z0-9]+\)\s|[\u2022\-\u2013]\s)"
)
STANDALONE_MARKER_RE = re.compile(r"^(?:\d+\.|\([a-z0-9]+\))$")
COMPOUND_PREFIXES = {
    "non", "self", "well", "co", "pre", "post", "sub", "semi", "anti",
    "inter", "intra", "multi", "micro", "macro", "single", "double",
    "cross", "re", "ex", "pro", "mid", "over", "under", "short", "long",
    "high", "low", "all", "half", "two", "three", "four", "five",
}


def strip_reprint_footers(lines: list[str], stats: Counter) -> list[str]:
    """Remove trailing NCERT reprint/watermark lines."""
    out = list(lines)
    removed = False
    while out and REPRINT_RE.match(out[-1].strip()):
        out.pop()
        removed = True
    if removed:
        stats["reprint_footers_removed"] += 1
    return out


def strip_running_headers(lines: list[str], stats: Counter) -> list[str]:
    """Remove top-of-page running header + printed page number pairs (including duplicated layers)."""
    if len(lines) < 2:
        return lines
    first = lines[0].strip()
    second = lines[1].strip()

    # Even pages: "<page_num>" (possibly repeated) followed by "BIOLOGY"
    if PAGE_NUM_RE.match(first):
        idx = 1
        while idx < len(lines) and lines[idx].strip() == first:
            idx += 1
        if idx < len(lines) and lines[idx].strip() == "BIOLOGY":
            idx += 1
            while idx < len(lines) and lines[idx].strip() == "BIOLOGY":
                idx += 1
            stats["running_headers_removed"] += 1
            return lines[idx:]

    # Odd pages: "<UPPERCASE CHAPTER TITLE>" followed by "<page_num>" (possibly repeated)
    if UPPER_HEADER_RE.match(first) and PAGE_NUM_RE.match(second):
        idx = 2
        while idx < len(lines) and lines[idx].strip() == second:
            idx += 1
        stats["running_headers_removed"] += 1
        return lines[idx:]

    return lines


def deduplicate_shadow_lines(lines: list[str], stats: Counter) -> list[str]:
    """Collapse consecutive duplicate lines caused by layered faux-bold/shadow PDF text."""
    deduped: list[str] = []
    removed = False
    for raw in lines:
        cur = raw.strip()
        if not cur:
            continue
        if deduped:
            prev = deduped[-1]
            # Exact consecutive duplicate (e.g. repeated table title or bold phrase)
            if cur == prev:
                removed = True
                continue
            # Consecutive suffix echo from a faux-bold phrase at the end of the prior line
            if len(cur) >= 8 and prev.endswith(cur):
                removed = True
                continue
        deduped.append(cur)
    if removed:
        stats["duplicate_layer_pages_fixed"] += 1
    return deduped


def dehyphenate_and_refold(lines: list[str], stats: Counter) -> str:
    """Rejoin hyphenated wraps, attach standalone list markers, and refold broken lines."""
    # Step 1: Join standalone list markers like "1." or "(a)" onto the following line.
    joined_markers: list[str] = []
    i = 0
    while i < len(lines):
        cur = lines[i].strip()
        if STANDALONE_MARKER_RE.match(cur) and i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            if nxt and not SECTION_HEADING_RE.match(nxt):
                joined_markers.append(f"{cur} {nxt}")
                i += 2
                continue
        joined_markers.append(cur)
        i += 1

    # Step 2: Rejoin hyphenated line wraps while preserving compound prefixes like "non-living".
    merged: list[str] = []
    i = 0
    page_had_hyphen = False
    while i < len(joined_markers):
        cur = joined_markers[i]
        while i + 1 < len(joined_markers):
            nxt = joined_markers[i + 1]
            m_end = re.search(r"([A-Za-z]{2,})-$", cur)
            m_start = re.match(r"^([a-z]{2,})(.*)$", nxt)
            if m_end and m_start and not STRUCTURAL_LINE_RE.match(nxt):
                prefix = m_end.group(1)
                if prefix.lower() in COMPOUND_PREFIXES:
                    cur = cur + nxt
                else:
                    cur = cur[:-1] + nxt
                page_had_hyphen = True
                i += 1
            else:
                break
        merged.append(cur)
        i += 1
    if page_had_hyphen:
        stats["hyphen_pages_fixed"] += 1

    # Step 3: Refold wrapped prose lines into paragraphs while preserving headings and list items.
    paragraphs: list[str] = []
    buf: list[str] = []
    page_refolded = False

    def flush() -> None:
        if buf:
            text = re.sub(r"[ \t]{2,}", " ", " ".join(buf)).strip()
            if text:
                paragraphs.append(text)
            buf.clear()

    for line in merged:
        if not line:
            flush()
            continue
        if STRUCTURAL_LINE_RE.match(line):
            flush()
            buf.append(line)
            if SECTION_HEADING_RE.match(line) and len(line) < 90:
                flush()
            continue
        if buf:
            prev = buf[-1]
            if prev.endswith((".", "?", "!", ":")) and len(prev) < 60:
                flush()
                buf.append(line)
            else:
                buf.append(line)
                page_refolded = True
        else:
            buf.append(line)
    flush()

    if page_refolded:
        stats["line_wrap_pages_refolded"] += 1
    return "\n\n".join(paragraphs)


def split_long_section(section: str, max_chars: int) -> list[str]:
    """Split a section exceeding max_chars along paragraph or sentence boundaries without orphan headings."""
    if len(section) <= max_chars:
        return [section]

    paragraphs = [p.strip() for p in section.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            # Carry a short heading prefix into the first sentence chunk instead of emitting an orphan heading.
            prefix = ""
            if current:
                if len(current) <= 120 or SECTION_HEADING_RE.match(current):
                    prefix = current + "\n\n"
                else:
                    chunks.append(current)
                current = ""

            sentences = re.split(r"(?<=[.!?])\s+", para)
            sent_buf = prefix
            for sent in sentences:
                candidate = f"{sent_buf}{sent}" if sent_buf.endswith("\n\n") else (f"{sent_buf} {sent}".strip() if sent_buf else sent)
                if sent_buf and not sent_buf.endswith("\n\n") and len(candidate) > max_chars:
                    chunks.append(sent_buf.strip())
                    sent_buf = sent
                else:
                    sent_buf = candidate
            if sent_buf.strip():
                chunks.append(sent_buf.strip())
            continue

        if current and len(current) + 2 + len(para) > max_chars:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para

    if current:
        chunks.append(current)
    return chunks


def split_into_chunks(cleaned_text: str, max_chars: int, stats: Counter) -> list[str]:
    """Split a cleaned page on major section headings and max_chars limits."""
    paragraphs = [p.strip() for p in cleaned_text.split("\n\n") if p.strip()]
    sections: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for para in paragraphs:
        is_major_heading = bool(SECTION_HEADING_RE.match(para))
        if is_major_heading and current_parts and current_len >= 200:
            sections.append("\n\n".join(current_parts))
            current_parts = [para]
            current_len = len(para)
        else:
            current_parts.append(para)
            current_len += len(para)

    if current_parts:
        sections.append("\n\n".join(current_parts))

    chunks: list[str] = []
    for sec in sections:
        chunks.extend(split_long_section(sec, max_chars))

    if len(chunks) > 1:
        stats["pages_split_into_multiple_chunks"] += 1
    return chunks


def process_baseline(input_path: Path, output_path: Path, max_chars: int) -> Counter:
    """Transform baseline page passages into cleaned, section-aware chunks."""
    stats: Counter = Counter()
    improved: list[dict] = []

    raw_lines = input_path.read_text(encoding="utf-8").splitlines()
    for raw in raw_lines:
        if not raw.strip():
            continue
        record = json.loads(raw)
        stats["baseline_passages"] += 1

        page_id = record["source_page_ids"][0]
        non_empty = [line.strip() for line in record["text"].splitlines() if line.strip()]

        cleaned_lines = strip_reprint_footers(non_empty, stats)
        cleaned_lines = strip_running_headers(cleaned_lines, stats)
        cleaned_lines = deduplicate_shadow_lines(cleaned_lines, stats)
        cleaned_text = dehyphenate_and_refold(cleaned_lines, stats)

        if not cleaned_text.strip():
            cleaned_text = re.sub(r"\s+", " ", record["text"]).strip()
            stats["fallback_unchanged_pages"] += 1

        chunks = split_into_chunks(cleaned_text, max_chars, stats)
        for idx, chunk_text in enumerate(chunks, start=1):
            improved.append({
                "passage_id": f"passage-{page_id}-{idx:03d}",
                "document_id": record["document_id"],
                "physical_page_number": record["physical_page_number"],
                "text": chunk_text,
                "source_page_ids": list(record["source_page_ids"]),
            })
            stats["improved_passages"] += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for item in improved:
            stream.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clean and chunk NCERT Biology baseline passages while preserving official Page IDs."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("generated/task03-baseline.jsonl"),
        help="Path to baseline JSONL generated by scripts/extract_pages.py",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("generated/task03-improved.jsonl"),
        help="Path to write improved JSONL passages",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=1200,
        help="Maximum character target per passage chunk (default: 1200)",
    )
    args = parser.parse_args()

    stats = process_baseline(args.input, args.output, args.max_chars)
    print(f"Baseline passages read:             {stats['baseline_passages']}")
    print(f"Reprint footers removed (pages):    {stats['reprint_footers_removed']}")
    print(f"Running headers removed (pages):    {stats['running_headers_removed']}")
    print(f"Duplicate text layers fixed (pages):{stats['duplicate_layer_pages_fixed']}")
    print(f"Hyphen wraps fixed (pages):         {stats['hyphen_pages_fixed']}")
    print(f"Line wraps refolded (pages):        {stats['line_wrap_pages_refolded']}")
    print(f"Pages split into >1 chunk:          {stats['pages_split_into_multiple_chunks']}")
    print(f"Improved passages written:          {stats['improved_passages']}")
    print(f"Output: {args.output.resolve()}")


if __name__ == "__main__":
    main()
