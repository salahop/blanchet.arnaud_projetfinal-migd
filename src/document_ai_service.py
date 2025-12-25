#!/usr/bin/env python3
"""
Document AI Service - Extract product data from flyer PDFs using LLM Vision (Mistral/OpenAI)
Combines PaddleOCR (for raw text) and LLM Vision (for layout and price association).
"""

import logging
import os
import re
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
from pdf2image import convert_from_path

from src.ocr_llm import LLMOCRExtractor
from src.ocr_paddle import PaddleOCRExtractor

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration
FLYERS_DIR = Path("data/flyers")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://root:rootpassword@mongodb:27017/")
MONGO_DB = "flyers_db"
MONGO_COLLECTION = "products"

def get_mongo_connection():
    """Establish MongoDB connection"""
    try:
        client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)
        client.admin.command('ping')
        logger.info("✓ Connected to MongoDB")
        return client
    except ConnectionFailure as e:
        logger.error(f"✗ Failed to connect to MongoDB: {e}")
        return None

def process_flyer_with_llm(pdf_path: Path, retailer: str, date_str: str) -> List[Dict]:
    """
    Process a PDF flyer using the Hybrid PaddleOCR + LLM Vision approach
    """
    logger.info(f"Starting processing for {pdf_path.name}...")
    
    # Initialize extractors
    try:
        # Paddle for raw text (fast mode is fine for context)
        paddle_extractor = PaddleOCRExtractor(dpi=150) 
        # LLM for vision (uses env vars for keys)
        llm_extractor = LLMOCRExtractor(provider="mistral") # Default to Mistral as requested
    except Exception as e:
        logger.error(f"Failed to initialize extractors: {e}")
        return []

    # Convert PDF to images
    # Using 300 DPI for high quality vision analysis as validated
    try:
        logger.info("Converting PDF to images (300 DPI)...")
        images = convert_from_path(pdf_path, dpi=300)
    except Exception as e:
        logger.error(f"Failed to convert PDF: {e}")
        return []

    if not images:
        logger.warning("No images extracted from PDF")
        return []

    all_products = []

    for i, image in enumerate(images):
        page_num = i + 1
        logger.info(f"Processing page {page_num}/{len(images)}...")
        
        try:
            # Step 1: Get raw text context with Paddle
            raw_text = paddle_extractor.get_raw_text(image)
            
            # Step 2: Extract structured data with LLM
            page_products = llm_extractor.extract_from_page(image, page_num, ocr_text=raw_text)
            
            # Add metadata to products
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
                    'extracted_at': datetime.utcnow()
                }
                all_products.append(product_doc)
                
            logger.info(f"  Found {len(page_products)} products on page {page_num}")
            
        except Exception as e:
            logger.error(f"Error processing page {page_num}: {e}")
            continue

    return all_products

def save_to_mongodb(products: List[Dict], retailer_name: str, date_str: str) -> bool:
    """Save extracted products to MongoDB"""
    client = get_mongo_connection()
    if not client:
        # Fallback to JSON file if Mongo fails
        output_dir = Path("data/output")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / f"{retailer_name}_{date_str}_llm.json"
        
        # Convert datetime objects to string for JSON serialization
        json_products = []
        for p in products:
            p_copy = p.copy()
            if 'extracted_at' in p_copy:
                p_copy['extracted_at'] = p_copy['extracted_at'].isoformat()
            json_products.append(p_copy)
            
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(json_products, f, ensure_ascii=False, indent=2)
        logger.info(f"  ✓ Saved to JSON: {output_file}")
        return True
    
    try:
        db = client[MONGO_DB]
        collection = db[MONGO_COLLECTION]
        
        # Check if data already exists (optional: overwrite or skip)
        # For now, we'll just insert new records
        
        if products:
            collection.insert_many(products)
            logger.info(f"  ✓ Saved {len(products)} products to MongoDB for {retailer_name} {date_str}")
        else:
            logger.warning(f"  ⚠ No products to save for {retailer_name} {date_str}")
        
        return True
    except Exception as e:
        logger.error(f"MongoDB error: {e}")
        return False
    finally:
        client.close()

def extract_date_from_filename(filename: str) -> str:
    """Extract date from filename like 'maxi_20251217.pdf'"""
    match = re.search(r'_(\d{8})\.pdf$', filename)
    return match.group(1) if match else datetime.now().strftime('%Y%m%d')

def extract_retailer_from_filename(filename: str) -> str:
    """Extract retailer name from filename"""
    return filename.split('_')[0].lower()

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
        logger.info(f"\nProcessing {pdf_path.name}")
        logger.info("=" * 50)
        
        retailer = extract_retailer_from_filename(pdf_path.name)
        date_str = extract_date_from_filename(pdf_path.name)
        
        # Process with LLM
        products = process_flyer_with_llm(pdf_path, retailer, date_str)
        
        # Save results
        save_to_mongodb(products, retailer, date_str)
        total_products += len(products)
    
    logger.info("\n" + "=" * 50)
    logger.info(f"Extraction complete! Total: {total_products} products")
    logger.info("=" * 50)

if __name__ == '__main__':
    process_all_flyers()
