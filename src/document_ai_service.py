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
    Process a PDF flyer using the Hybrid PaddleOCR + LLM Vision approach
    With incremental saving and resume capability.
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

    # Initialize extractors
    try:
        # Paddle for raw text (fast mode is fine for context)
        # Reduced max_size to 1280 to prevent OOM on local machine
        paddle_extractor = PaddleOCRExtractor(dpi=150, max_size=1280) 
        # LLM for vision (uses env vars for keys)
        llm_extractor = LLMOCRExtractor(provider="mistral") # Default to Mistral as requested
    except Exception as e:
        logger.error(f"Failed to initialize extractors: {e}")
        return all_products

    # Get page count first to process one by one (memory efficient)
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
                # Convert single page
                # Using 300 DPI for high quality vision analysis as validated
                images = convert_from_path(pdf_path, first_page=page_num, last_page=page_num, dpi=300)
                if not images:
                    continue
                image = images[0]

                # Step 1: Get raw text context with Paddle
                raw_text = paddle_extractor.get_raw_text(image)
                
                # Step 2: Extract structured data with LLM
                page_products = llm_extractor.extract_from_page(image, page_num, ocr_text=raw_text)
                
                # Add metadata to products
                new_products = []
                for p in page_products:
                    # Normalize product structure
                    product_doc = {
                        'retailer': retailer,
                        'date': date_str,
                        'page': page_num,
                        'name': p.get('name', 'Unknown'),
                        'price': p.get('price', 0.0),
                        'unit': p.get('unit'),
                        'category': p.get('category', 'Uncategorized'),
                        'confidence': p.get('confidence', 0.0),
                        'raw_text': raw_text[:500], # Store some context
                        'extracted_at': datetime.utcnow().isoformat()
                    }
                    new_products.append(product_doc)
                    
                # Append to main list
                all_products.extend(new_products)
                logger.info(f"  Found {len(new_products)} products on page {page_num}")
                
                # Incremental Save
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(all_products, f, ensure_ascii=False, indent=2)
                logger.info(f"  ✓ Saved progress to {output_file}")
                
                # Explicitly delete image to free memory
                del image
                del images
                
                # Free PaddleOCR memory after each page to prevent OOM
                paddle_extractor.close()
                
                gc.collect()
                
            except Exception as e:
                logger.error(f"Error processing page {page_num}: {e}")
                # Ensure cleanup even on error
                paddle_extractor.close()
                continue
    finally:
        if 'paddle_extractor' in locals():
            paddle_extractor.close()
            logger.info("Cleaned up PaddleOCR resources")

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
