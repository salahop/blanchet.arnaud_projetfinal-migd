#!/usr/bin/env python3
"""
Phase 1: Convert PDF flyers to images for Claude Code OCR.

Crop-first extraction strategy:
  - Primary: 24 targeted crops (4x6 grid, quarter-width, 4x zoom) for accurate OCR
  - Context: 4 horizontal sections (layout overview only)

The crops solve the display compression bottleneck: full-width sections
(13195px) are displayed at ~2000px (6.6x compression), making small "reg." text
unreadable. Quarter-width crops (3300px) display at ~2000px (1.65x compression),
making all text clearly readable.

Extraction methodology: docs/OCR_CROPFIRST_METHODOLOGY.md

Usage:
    python3 src/ocr_pipeline/prepare_sections.py data/flyers/adonis_20260305.pdf
    python3 src/ocr_pipeline/prepare_sections.py data/flyers/adonis_20260305.pdf --page 1
    python3 src/ocr_pipeline/prepare_sections.py data/flyers/adonis_20260305.pdf --cleanup 1
    python3 src/ocr_pipeline/prepare_sections.py data/flyers/adonis_20260305.pdf --cleanup-all
"""

import argparse
import json
import sys
import time
from pathlib import Path

from pdf2image import convert_from_path
from PIL import Image

# 500 DPI flyer pages can exceed 300M pixels — raise the limit
Image.MAX_IMAGE_PIXELS = 500_000_000

# Targeted crops: quarter-width, covering the product + description area
CROP_WIDTH_FRACTION = 0.25  # 1/4 of page width
CROP_HEIGHT_PX = 3500       # ~3500px covers product image + price + description

METHODOLOGY_PATH = "docs/OCR_CROPFIRST_METHODOLOGY.md"

EXTRACTION_PROTOCOL = """
╔══════════════════════════════════════════════════════════════╗
║           EXTRACTION PROTOCOL (2-Pass Crop-First)           ║
║        See: docs/OCR_CROPFIRST_METHODOLOGY.md               ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  PASS 1 — Names + Locations (crops only)                     ║
║    Read crops r1c1→r6c4. Extract product names only.         ║
║    Build complete product checklist.                          ║
║                                                              ║
║  COUNT VERIFICATION (sections)                               ║
║    Read s01-s04. Count products. Compare with Pass 1.        ║
║                                                              ║
║  PASS 2 — Attributes (crops + sections for gaps)             ║
║    For each product: price, unit, badge, reg price,          ║
║    quantity, origin (FRESH PRODUCE ONLY).                    ║
║    Use sections to fill crop boundary gaps.                  ║
║                                                              ║
║  OVERLAP VERIFICATION                                        ║
║    Cross-check products in multiple crops.                   ║
║                                                              ║
║  BADGE MATH VALIDATION                                       ║
║    Validate: price/(1-badge%) ≈ reg_price                   ║
║    Flag mismatches for re-read.                              ║
║                                                              ║
║  OUTPUT → data/output_raw/{retailer}_{date}_pageN_cropfirst_2pass.json
║  CLEANUP → --cleanup N (after extraction)                    ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
""".strip()


def parse_pdf_name(pdf_path: Path) -> tuple[str, str]:
    """Extract retailer and date from PDF filename (e.g., 'adonis_20260305.pdf')."""
    stem = pdf_path.stem
    parts = stem.split("_")
    if len(parts) != 2:
        raise ValueError(f"Invalid PDF name format: {pdf_path.name}. Expected {{retailer}}_{{YYYYMMDD}}.pdf")
    return parts[0], parts[1]


def split_page_into_sections(
    page_image: Image.Image,
    num_sections: int = 4,
    overlap_pct: float = 0.15,
) -> list[tuple[Image.Image, dict]]:
    """
    Split a page image into overlapping horizontal sections.
    Used for layout context only (not primary OCR).

    Returns list of (section_image, bounds_dict) tuples.
    """
    width, height = page_image.size
    section_height = height / (1 + (num_sections - 1) * (1 - overlap_pct))
    stride = section_height * (1 - overlap_pct)

    sections = []
    for i in range(num_sections):
        top = int(i * stride)
        bottom = min(int(top + section_height), height)
        if i == num_sections - 1:
            bottom = height

        crop = page_image.crop((0, top, width, bottom))
        bounds = {
            "top": top,
            "bottom": bottom,
            "section_index": i + 1,
            "total_sections": num_sections,
        }
        sections.append((crop, bounds))

    return sections


def generate_targeted_crops(
    page_image: Image.Image,
    page_num: int,
    flyer_dir: Path,
    num_cols: int = 4,
    num_rows: int = 6,
    jpeg_quality: int = 95,
) -> list[dict]:
    """
    Generate a grid of targeted crops (primary extraction source).

    Divides the page into a grid (default 4 cols x 6 rows) of overlapping crops.
    Each crop is ~1/4 page width x ~3500px height, providing ~4x better
    effective resolution than full-width sections.

    Returns list of crop metadata dicts.
    """
    width, height = page_image.size
    crop_w = int(width * CROP_WIDTH_FRACTION)
    crop_h = min(CROP_HEIGHT_PX, height // num_rows)

    # Calculate strides with ~20% overlap
    x_stride = (width - crop_w) / max(num_cols - 1, 1)
    y_stride = (height - crop_h) / max(num_rows - 1, 1)

    crops_dir = flyer_dir / "crops"
    crops_dir.mkdir(exist_ok=True)

    crops_meta = []
    for row in range(num_rows):
        for col in range(num_cols):
            x1 = int(col * x_stride)
            y1 = int(row * y_stride)
            x2 = min(x1 + crop_w, width)
            y2 = min(y1 + crop_h, height)

            # Ensure last row/col reaches the edge
            if col == num_cols - 1:
                x2 = width
                x1 = max(width - crop_w, 0)
            if row == num_rows - 1:
                y2 = height
                y1 = max(height - crop_h, 0)

            crop = page_image.crop((x1, y1, x2, y2))
            filename = f"page{page_num}_r{row+1}c{col+1}.jpg"
            crop.save(str(crops_dir / filename), "JPEG", quality=jpeg_quality)

            crops_meta.append({
                "file": f"crops/{filename}",
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "width": x2 - x1, "height": y2 - y1,
                "row": row + 1, "col": col + 1,
            })

    return crops_meta


def cleanup_page(flyer_dir: Path, page_num: int) -> int:
    """Delete all section and crop images for a specific page. Returns count of deleted files."""
    deleted = 0
    # Delete sections: page{N}_s*.jpg
    for f in flyer_dir.glob(f"page{page_num}_s*.jpg"):
        f.unlink()
        deleted += 1
    # Delete crops: crops/page{N}_*.jpg
    crops_dir = flyer_dir / "crops"
    for f in crops_dir.glob(f"page{page_num}_*.jpg"):
        f.unlink()
        deleted += 1
    # Remove crops dir if empty
    if crops_dir.exists() and not any(crops_dir.iterdir()):
        crops_dir.rmdir()
    return deleted


def cleanup_all(flyer_dir: Path) -> int:
    """Delete all section and crop images. Keep manifest.json."""
    deleted = 0
    for f in flyer_dir.glob("page*_s*.jpg"):
        f.unlink()
        deleted += 1
    crops_dir = flyer_dir / "crops"
    if crops_dir.exists():
        for f in crops_dir.glob("*.jpg"):
            f.unlink()
            deleted += 1
        if not any(crops_dir.iterdir()):
            crops_dir.rmdir()
    return deleted


def get_pending_pages(
    retailer: str,
    date: str,
    raw_dir: Path = Path("data/output_raw"),
    sections_dir: Path = Path("data/ocr_sections"),
) -> list[int]:
    """Return page numbers that have crops generated but no raw extraction yet."""
    manifest_path = sections_dir / f"{retailer}_{date}" / "manifest.json"
    if not manifest_path.exists():
        return []
    with open(manifest_path) as f:
        manifest = json.load(f)
    pending = []
    for page_str in sorted(manifest.get("pages", {}).keys(), key=int):
        page_num = int(page_str)
        # Check if raw extraction file exists (any cropfirst variant)
        raw_files = list(raw_dir.glob(f"{retailer}_{date}_page{page_num}_cropfirst*.json"))
        if not raw_files:
            pending.append(page_num)
    return pending


def prepare_all_pending(
    flyers_dir: Path = Path("data/flyers"),
    output_dir: Path = Path("data/ocr_sections"),
    raw_dir: Path = Path("data/output_raw"),
    final_dir: Path = Path("data/output"),
    retailer_filter: str = None,
    dpi: int = 500,
    force: bool = False,
) -> list[dict]:
    """Generate crops for all flyers that don't have a final output file yet.

    Returns list of {retailer, date, pdf_path, total_pages} for processed flyers.
    """
    processed = []
    for pdf in sorted(flyers_dir.glob("*.pdf")):
        try:
            retailer, date = parse_pdf_name(pdf)
        except ValueError:
            continue
        if retailer_filter and retailer != retailer_filter:
            continue
        # Skip if final output already exists
        final_file = final_dir / f"{retailer}_{date}.json"
        if final_file.exists() and not force:
            continue
        manifest = prepare_flyer(pdf, output_dir=output_dir, dpi=dpi, force=force)
        processed.append({
            "retailer": retailer,
            "date": date,
            "pdf_path": str(pdf),
            "total_pages": manifest.get("total_pages", 0),
        })
    return processed


def prepare_flyer(
    pdf_path: Path,
    output_dir: Path = Path("data/ocr_sections"),
    dpi: int = 500,
    num_sections: int = 4,
    overlap_pct: float = 0.15,
    jpeg_quality: int = 95,
    force: bool = False,
    crop_cols: int = 4,
    crop_rows: int = 6,
    page_filter: int = None,
) -> dict:
    """
    Convert a flyer PDF into images for Claude Code OCR.

    Primary: Targeted quarter-width crops in a grid (4x6 = 24 crops per page)
    Context: Horizontal layout sections (4 sections, 15% overlap)

    Args:
        page_filter: If set, only generate images for this page number.

    Returns manifest dict with metadata about created files.
    """
    retailer, date = parse_pdf_name(pdf_path)
    flyer_dir = output_dir / f"{retailer}_{date}"
    manifest_path = flyer_dir / "manifest.json"

    # Load existing manifest if doing single-page generation
    existing_manifest = None
    if page_filter and manifest_path.exists():
        with open(manifest_path) as f:
            existing_manifest = json.load(f)

    # Check if already processed (only for full flyer, not single page)
    if not page_filter and manifest_path.exists() and not force:
        print(f"Already processed: {flyer_dir} (use --force to regenerate)")
        with open(manifest_path) as f:
            return json.load(f)

    flyer_dir.mkdir(parents=True, exist_ok=True)

    print(f"Converting {pdf_path.name} at {dpi} DPI...")
    t0 = time.time()

    if page_filter:
        # Convert only the requested page
        pages = convert_from_path(str(pdf_path), dpi=dpi,
                                  first_page=page_filter, last_page=page_filter)
        page_numbers = [page_filter]
        # Get total page count for manifest
        from pdf2image import pdfinfo_from_path
        total_pages = pdfinfo_from_path(str(pdf_path))["Pages"]
    else:
        pages = convert_from_path(str(pdf_path), dpi=dpi)
        page_numbers = list(range(1, len(pages) + 1))
        total_pages = len(pages)

    print(f"  Converted {len(pages)} page(s) in {time.time() - t0:.1f}s")

    # Build or update manifest
    if existing_manifest:
        manifest = existing_manifest
        manifest["num_sections"] = num_sections
    else:
        manifest = {
            "retailer": retailer,
            "date": date,
            "total_pages": total_pages,
            "dpi": dpi,
            "num_sections": num_sections,
            "overlap_pct": overlap_pct,
            "crop_grid": f"{crop_cols}x{crop_rows}",
            "pages": {},
        }

    total_files = 0
    for page_img, page_num in zip(pages, page_numbers):
        width, height = page_img.size

        page_info = {
            "width": width,
            "height": height,
            "sections": [],
            "crops": [],
        }

        # Layout context sections (4 sections for overview)
        sections = split_page_into_sections(page_img, num_sections, overlap_pct)
        for section_img, bounds in sections:
            filename = f"page{page_num}_s{bounds['section_index']:02d}.jpg"
            filepath = flyer_dir / filename
            section_img.save(str(filepath), "JPEG", quality=jpeg_quality)
            page_info["sections"].append({
                "file": filename,
                "top": bounds["top"],
                "bottom": bounds["bottom"],
                "width": section_img.size[0],
                "height": section_img.size[1],
            })
            total_files += 1

        # Primary extraction crops (4x6 grid)
        crops_meta = generate_targeted_crops(
            page_img, page_num, flyer_dir,
            num_cols=crop_cols, num_rows=crop_rows,
            jpeg_quality=jpeg_quality,
        )
        page_info["crops"] = crops_meta
        total_files += len(crops_meta)

        manifest["pages"][str(page_num)] = page_info
        print(f"  Page {page_num}: {width}x{height} -> {num_sections} sections + {len(crops_meta)} crops")

    # Save manifest
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"\nDone! {total_files} images saved to {flyer_dir}/")
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Prepare flyer PDF for Claude Code OCR")
    parser.add_argument("pdf_path", type=Path, help="Path to PDF flyer")
    parser.add_argument("--dpi", type=int, default=500, help="DPI for conversion (default: 500)")
    parser.add_argument("--sections", type=int, default=4, help="Layout sections per page (default: 4)")
    parser.add_argument("--overlap", type=float, default=0.15, help="Overlap between sections (default: 0.15)")
    parser.add_argument("--crop-cols", type=int, default=4, help="Number of crop columns (default: 4)")
    parser.add_argument("--crop-rows", type=int, default=6, help="Number of crop rows (default: 6)")
    parser.add_argument("--page", type=int, help="Generate images for a single page only")
    parser.add_argument("--force", action="store_true", help="Regenerate even if images exist")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")
    parser.add_argument("--cleanup", type=int, metavar="PAGE", help="Delete images for a specific page")
    parser.add_argument("--cleanup-all", action="store_true", help="Delete all images (keep manifest)")
    args = parser.parse_args()

    if not args.pdf_path.exists():
        print(f"Error: PDF not found: {args.pdf_path}")
        sys.exit(1)

    retailer, date = parse_pdf_name(args.pdf_path)
    flyer_dir = Path("data/ocr_sections") / f"{retailer}_{date}"

    # Handle cleanup commands
    if args.cleanup:
        deleted = cleanup_page(flyer_dir, args.cleanup)
        print(f"Cleaned up page {args.cleanup}: {deleted} files deleted")
        return

    if args.cleanup_all:
        deleted = cleanup_all(flyer_dir)
        print(f"Cleaned up all images: {deleted} files deleted")
        return

    if args.dry_run:
        from pdf2image import pdfinfo_from_path
        info = pdfinfo_from_path(str(args.pdf_path))
        num_pages = info["Pages"]
        pages_to_process = 1 if args.page else num_pages
        total_sections = pages_to_process * args.sections
        total_crops = pages_to_process * args.crop_cols * args.crop_rows
        print(f"Flyer: {retailer} {date}")
        print(f"Pages: {num_pages} ({'page ' + str(args.page) + ' only' if args.page else 'all'})")
        print(f"DPI: {args.dpi}")
        print(f"Layout sections: {args.sections}/page = {total_sections} images")
        print(f"Primary crops: {args.crop_cols}x{args.crop_rows}/page = {total_crops} images")
        print(f"Total images: {total_sections + total_crops}")
        print(f"Output dir: {flyer_dir}/")
        return

    manifest = prepare_flyer(
        args.pdf_path,
        dpi=args.dpi,
        num_sections=args.sections,
        overlap_pct=args.overlap,
        force=args.force,
        crop_cols=args.crop_cols,
        crop_rows=args.crop_rows,
        page_filter=args.page,
    )

    pages_processed = 1 if args.page else manifest["total_pages"]
    total_sections = pages_processed * args.sections
    total_crops = sum(len(p.get("crops", [])) for p in manifest["pages"].values())
    print(f"\nManifest: {flyer_dir}/manifest.json")
    print(f"Layout sections: {total_sections} (for context)")
    print(f"Primary crops: {total_crops} (for extraction)")
    print()
    print(EXTRACTION_PROTOCOL)


if __name__ == "__main__":
    main()
