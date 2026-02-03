#!/usr/bin/env python3
"""
Test Steps 3 & 4 (Quantities and Prices) Performance

Measures extraction success rate AGAINST what was extracted in Step 1.
If Step 1 extracts 28 products and Step 3 extracts quantities for all 28, Step 3 is 100%.
"""

import sys
from pathlib import Path
from PIL import Image
from pdf2image import convert_from_path
from dotenv import load_dotenv

load_dotenv()
Image.MAX_IMAGE_PIXELS = None

sys.path.insert(0, str(Path(__file__).parent))

from src.test.step1_extract_names import extract_names
from src.test.step2_extract_origins import extract_origins
from src.test.step3_extract_quantities import extract_quantities
from src.test.step4_extract_prices import extract_prices
from src.test.step5_extract_regular_prices import extract_regular_prices


def is_valid_quantity(qty: str) -> bool:
    """Check if a quantity value is valid (not empty/None)."""
    if not qty or not qty.strip():
        return False
    qty = qty.strip().lower()
    # Valid formats: 1lb, 2lb, 3lb, unité, 200g, 500ml, 1L, 24x500ml, 30 unité, etc.
    if qty in ['unité', 'unite', 'unit']:
        return True
    if 'lb' in qty or 'kg' in qty or 'g' in qty:
        return True
    if 'ml' in qty or 'l' in qty.split()[0] if qty else False:
        return True
    if 'x' in qty:  # e.g., 24x500ml
        return True
    if qty.replace(' ', '').replace('unité', '').isdigit():  # e.g., "30 unité"
        return True
    return False


def is_valid_price(price) -> bool:
    """Check if a price value is valid (positive number)."""
    if price is None:
        return False
    try:
        return float(price) > 0
    except (ValueError, TypeError):
        return False


def test_page(page_num: int, image: Image.Image, provider: str = "openai"):
    """Test steps 1, 3, 4 on a single page."""
    print("=" * 80)
    print(f"TESTING PAGE {page_num}")
    print("=" * 80)
    print()

    # Step 1: Extract names
    print("--- STEP 1: Extract Names ---")
    data = {
        "retailer": "adonis",
        "date": "20260122",
        "page": page_num,
        "products": []
    }
    data = extract_names(image, data, debug=False, provider=provider)
    num_products = len(data['products'])
    print(f"✅ {num_products} products extracted")

    # Show extracted names
    for i, p in enumerate(data['products'], 1):
        print(f"   {i}. {p['name']}")
    print()

    # Step 2: Extract origins
    print("--- STEP 2: Extract Origins ---")
    data = extract_origins(image, data, debug=False, provider=provider)

    # Count valid origins
    origin_count = sum(1 for p in data['products'] if p.get('origin') and p.get('origin') != 'N/A')
    print(f"✅ {origin_count}/{num_products} origins extracted")
    print()

    # Step 3: Extract quantities
    print("--- STEP 3: Extract Quantities ---")
    data = extract_quantities(image, data, debug=False, provider=provider)

    # Count valid quantities
    qty_success = 0
    qty_details = []
    for i, p in enumerate(data['products']):
        name = p.get('name', '')[:35]
        qty = p.get('quantity', '')
        valid = is_valid_quantity(qty)
        if valid:
            qty_success += 1
            qty_details.append(f"   ✅ {i+1}. {name}: {qty}")
        else:
            qty_details.append(f"   ❌ {i+1}. {name}: '{qty}' (invalid)")

    qty_rate = qty_success / num_products if num_products > 0 else 0
    print(f"📊 Quantities: {qty_success}/{num_products} valid ({qty_rate:.1%})")
    for d in qty_details:
        print(d)
    print()

    # Step 4: Extract prices
    print("--- STEP 4: Extract Prices ---")
    data = extract_prices(image, data, debug=False, provider=provider)

    # Count valid prices
    price_success = 0
    price_details = []
    for i, p in enumerate(data['products']):
        name = p.get('name', '')[:35]
        price = p.get('price')
        valid = is_valid_price(price)
        if valid:
            price_success += 1
            price_details.append(f"   ✅ {i+1}. {name}: ${price:.2f}")
        else:
            price_details.append(f"   ❌ {i+1}. {name}: '{price}' (invalid)")

    price_rate = price_success / num_products if num_products > 0 else 0
    print(f"📊 Prices: {price_success}/{num_products} valid ({price_rate:.1%})")
    for d in price_details:
        print(d)
    print()

    # Step 5: Extract regular prices
    print("--- STEP 5: Extract Regular Prices ---")
    data = extract_regular_prices(image, data, debug=False, provider=provider)

    # Count valid regular prices
    reg_price_count = 0
    reg_price_details = []
    for i, p in enumerate(data['products']):
        name = p.get('name', '')[:35]
        reg_price = p.get('regular_price')
        sale_price = p.get('price', 0)
        if reg_price and reg_price > sale_price:
            reg_price_count += 1
            reg_price_details.append(f"   ✅ {i+1}. {name}: rég. ${reg_price:.2f} (vente: ${sale_price:.2f})")
        else:
            reg_price_details.append(f"   - {i+1}. {name}: (pas de prix régulier)")

    print(f"📊 Regular Prices: {reg_price_count}/{num_products} found")
    for d in reg_price_details:
        print(d)
    print()

    # Summary
    print("-" * 80)
    print(f"PAGE {page_num} SUMMARY")
    print("-" * 80)
    print(f"📦 Products extracted: {num_products}")
    print(f"📈 QUANTITY SUCCESS RATE: {qty_rate:.1%} ({qty_success}/{num_products})")
    print(f"📈 PRICE SUCCESS RATE: {price_rate:.1%} ({price_success}/{num_products})")
    print(f"📈 REGULAR PRICES FOUND: {reg_price_count}/{num_products}")
    print()

    return {
        "num_products": num_products,
        "qty_success": qty_success,
        "qty_rate": qty_rate,
        "price_success": price_success,
        "price_rate": price_rate,
        "reg_price_count": reg_price_count,
        "products": data['products']
    }


def main():
    print("=" * 80)
    print("STEPS 3 & 4 PERFORMANCE TEST")
    print("Measuring success rate against Step 1 extraction")
    print("=" * 80)
    print()

    # Load PDF
    pdf_path = Path("data/flyers/adonis_20260122.pdf")
    print(f"📄 Loading PDF: {pdf_path}")
    images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')
    print(f"   {len(images)} pages loaded")
    print()

    # Test page 7 (citrus page)
    perf_page7 = test_page(7, images[6], provider="openai")

    print()
    print()

    # Test page 1 (main page)
    perf_page1 = test_page(1, images[0], provider="openai")

    # Overall summary
    print()
    print("=" * 80)
    print("OVERALL SUMMARY")
    print("=" * 80)
    print()

    total_products = perf_page1['num_products'] + perf_page7['num_products']
    total_qty_success = perf_page1['qty_success'] + perf_page7['qty_success']
    total_price_success = perf_page1['price_success'] + perf_page7['price_success']
    total_reg_price = perf_page1.get('reg_price_count', 0) + perf_page7.get('reg_price_count', 0)

    overall_qty_rate = total_qty_success / total_products if total_products > 0 else 0
    overall_price_rate = total_price_success / total_products if total_products > 0 else 0

    print(f"Page 7: {perf_page7['num_products']} products, Qty={perf_page7['qty_rate']:.1%}, Price={perf_page7['price_rate']:.1%}, RegPrice={perf_page7.get('reg_price_count', 0)}")
    print(f"Page 1: {perf_page1['num_products']} products, Qty={perf_page1['qty_rate']:.1%}, Price={perf_page1['price_rate']:.1%}, RegPrice={perf_page1.get('reg_price_count', 0)}")
    print()
    print(f"OVERALL QUANTITY SUCCESS: {overall_qty_rate:.1%} ({total_qty_success}/{total_products})")
    print(f"OVERALL PRICE SUCCESS: {overall_price_rate:.1%} ({total_price_success}/{total_products})")
    print(f"OVERALL REGULAR PRICES FOUND: {total_reg_price}/{total_products}")
    print()

    # Target: should be close to 100%
    if overall_qty_rate >= 0.95 and overall_price_rate >= 0.95:
        print("✅ EXCELLENT - Steps 3, 4 & 5 are performing at target level (≥95%)")
    elif overall_qty_rate >= 0.90 and overall_price_rate >= 0.90:
        print("⚠️  GOOD - Steps 3, 4 & 5 need minor improvements (≥90%)")
    else:
        print("❌ NEEDS WORK - Steps 3, 4 & 5 performance below target (<90%)")

    # Save results for verification
    import json
    output_dir = Path("data/output")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Save page 7 results
    output_page7 = output_dir / "test_page7_results.json"
    with open(output_page7, 'w', encoding='utf-8') as f:
        json.dump(perf_page7['products'], f, indent=2, ensure_ascii=False)
    print(f"\n📁 Page 7 results saved to: {output_page7}")

    # Save page 1 results
    output_page1 = output_dir / "test_page1_results.json"
    with open(output_page1, 'w', encoding='utf-8') as f:
        json.dump(perf_page1['products'], f, indent=2, ensure_ascii=False)
    print(f"📁 Page 1 results saved to: {output_page1}")


if __name__ == "__main__":
    main()
