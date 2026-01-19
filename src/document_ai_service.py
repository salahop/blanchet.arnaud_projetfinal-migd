#!/usr/bin/env python3
"""
Document AI Service - Extract product data from flyer PDFs using LLM Vision (Mistral/OpenAI)
Combines PaddleOCR (for raw text) and LLM Vision (for layout and price association).
"""

import logging
import os
import re
import json
import sys
import gc
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from dotenv import load_dotenv
from pdf2image import convert_from_path, pdfinfo_from_path

from src.ocr_llm import LLMOCRExtractor
from src.ocr_paddle import PaddleOCRExtractor
from src.ocr_hybrid_vlm_v2 import HybridOCRVLMExtractorV2
from src.validation_service import ProductValidator

# Load environment variables
load_dotenv()

# Set OMP_NUM_THREADS to 1 to reduce memory usage of PaddleOCR/PyTorch
os.environ['OMP_NUM_THREADS'] = '1'

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration - Use absolute path relative to project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
FLYERS_DIR = PROJECT_ROOT / "data" / "flyers"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"

def process_flyer_with_llm(pdf_path: Path, retailer: str, date_str: str) -> List[Dict]:
    """
    Process a PDF flyer using the 2-Step Vision approach (Detection -> Extraction).
    """
    logger.info(f"Starting processing for {pdf_path.name}...")
    
    # Define output file for incremental saving
    output_dir = OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{retailer}_{date_str}.json"
    
    # Load existing progress if any
    all_products = []
    processed_pages = set()
    
    if output_file.exists():
        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
                if isinstance(existing_data, list):
                    all_products = existing_data
                    processed_pages = {p.get('page') for p in all_products if p.get('page')}
                    logger.info(f"Found existing data: {len(all_products)} products from pages {sorted(list(processed_pages))}")
        except Exception as e:
            logger.warning(f"Could not load existing data from {output_file}: {e}")

    # Initialize Hybrid OCR+VLM extractor (V2 - Two-pass approach)
    try:
        hybrid_extractor = HybridOCRVLMExtractorV2(vlm_provider="openai", vlm_model="gpt-4o")
        logger.info("Using Hybrid OCR+VLM V2 (PaddleOCR + GPT-4o two-pass)")
    except Exception as e:
        logger.error(f"Failed to initialize extractor: {e}")
        return all_products

    # Get page count
    try:
        info = pdfinfo_from_path(pdf_path)
        num_pages = info["Pages"]
        logger.info(f"PDF has {num_pages} pages. Processing page by page...")
    except Exception as e:
        logger.error(f"Failed to get PDF info: {e}")
        return all_products

    try:
        for i in range(num_pages):
            page_num = i + 1
            
            if page_num in processed_pages:
                logger.info(f"Skipping page {page_num} (already processed)")
                continue

            logger.info(f"Processing page {page_num}/{num_pages}...")
            
            try:
                # 1. Convert page to image (300 DPI)
                images = convert_from_path(pdf_path, first_page=page_num, last_page=page_num, dpi=300)
                if not images:
                    continue
                page_image = images[0]

                # 2. Hybrid OCR+VLM V2 extraction (two-pass)
                logger.info("  Hybrid extraction: Pass 1 (products) + Pass 2 (regular prices)...")
                page_products = hybrid_extractor.extract_products(page_image, debug=False)

                if not page_products:
                    logger.warning(f"  No products extracted from page {page_num}")
                    continue

                # Add metadata to all products
                for product in page_products:
                    product['retailer'] = retailer
                    product['date'] = date_str
                    product['page'] = page_num

                    # Ensure confidence field
                    if 'confidence' not in product or product['confidence'] is None:
                        product['confidence'] = 0.9

                    # Calculate savings if missing but prices available
                    if product.get('regular_price') and product.get('price'):
                        if not product.get('savings'):
                            product['savings'] = round(product['regular_price'] - product['price'], 2)

                logger.info(f"  > Extracted {len(page_products)} products.")

                # Validate and enhance products
                validator = ProductValidator()
                page_products = validator.validate_batch(page_products)

                # Log validation stats
                with_regular = sum(1 for p in page_products if p.get('regular_price'))
                logger.info(f"  Step 3: Validated products - {with_regular}/{len(page_products)} with regular price")

                # Append to main list
                all_products.extend(page_products)
                
                # Incremental Save
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(all_products, f, ensure_ascii=False, indent=2)
                logger.info(f"  ✓ Saved progress to {output_file}")
                
            except Exception as e:
                logger.error(f"Error processing page {page_num}: {e}")
                import traceback
                traceback.print_exc()
                continue
                
    except KeyboardInterrupt:
        logger.info("Processing stopped by user. Saving current progress...")
    except Exception as e:
        logger.error(f"Global error: {e}")

    return all_products

def save_to_json(products: List[Dict], retailer_name: str, date_str: str) -> bool:
    """Save extracted products to JSON"""
    
    output_dir = OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{retailer_name}_{date_str}.json"
    
    # Convert datetime objects to string for JSON serialization
    json_products = []
    for p in products:
        p_copy = p.copy()
        if 'extracted_at' in p_copy and isinstance(p_copy['extracted_at'], datetime):
             p_copy['extracted_at'] = p_copy['extracted_at'].isoformat()
        json_products.append(p_copy)
        
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(json_products, f, ensure_ascii=False, indent=2)
        logger.info(f"  ✓ Saved to JSON: {output_file}")
        return True
    except Exception as e:
        logger.error(f"Failed to save JSON: {e}")
        return False

def extract_date_from_filename(filename: str) -> str:
    """Extract date from filename like 'maxi_20251217.pdf'"""
    match = re.search(r'_(\d{8})\.pdf$', filename)
    return match.group(1) if match else datetime.now().strftime('%Y%m%d')

def extract_retailer_from_filename(filename: str) -> str:
    """Extract retailer name from filename"""
    return filename.split('_')[0].lower()

def is_file_processed(filename: str) -> bool:
    """Check if file has already been processed by checking if JSON output exists"""
    retailer = extract_retailer_from_filename(filename)
    date_str = extract_date_from_filename(filename)
    output_file = OUTPUT_DIR / f"{retailer}_{date_str}.json"
    return output_file.exists()

def process_all_flyers():
    """Process all PDF flyers in the flyers directory"""
    logger.info("=" * 50)
    logger.info("LLM Flyer Data Extraction Service")
    logger.info("=" * 50)
    
    if not os.getenv("MISTRAL_API_KEY") and not os.getenv("OPENAI_API_KEY"):
        logger.error("No API key found! Set MISTRAL_API_KEY or OPENAI_API_KEY in .env")
        return
    
    pdf_files = sorted(FLYERS_DIR.glob("*.pdf"))
    
    if not pdf_files:
        logger.warning(f"No PDF files found in {FLYERS_DIR}")
        return
    
    logger.info(f"Found {len(pdf_files)} PDF files to process")
    
    total_products = 0
    
    for pdf_path in pdf_files:
        filename = pdf_path.name
        
        if is_file_processed(filename):
            logger.info(f"⏭️  Skipping {filename} (already processed)")
            continue

        logger.info(f"\nProcessing {filename}")
        logger.info("=" * 50)
        
        retailer = extract_retailer_from_filename(filename)
        date_str = extract_date_from_filename(filename)
        
        # Process with LLM
        products = process_flyer_with_llm(pdf_path, retailer, date_str)
        
        # Save results
        if save_to_json(products, retailer, date_str):
            total_products += len(products)
    
    logger.info("\n" + "=" * 50)
    logger.info(f"Extraction complete! Total: {total_products} products")
    logger.info("=" * 50)

if __name__ == '__main__':
    process_all_flyers()
