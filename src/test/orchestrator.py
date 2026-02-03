#!/usr/bin/env python3
"""
Orchestrateur d'extraction par workflow modulaire

Architecture:
- Chaque étape = un script indépendant qui lit/écrit JSON
- L'orchestrateur exécute les étapes séquentiellement
- Permet d'optimiser chaque attribut indépendamment
"""

import json
import sys
from pathlib import Path
from PIL import Image
from pdf2image import convert_from_path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.test.step1_extract_names import extract_names


def run_workflow(pdf_path: Path, page_number: int, retailer: str, date: str, output_dir: Path, debug: bool = False):
    """
    Exécute le workflow complet d'extraction

    Args:
        pdf_path: Chemin vers le PDF
        page_number: Numéro de page à extraire (1-indexed)
        retailer: Nom du détaillant (ex: "adonis")
        date: Date de la circulaire (format: YYYYMMDD)
        output_dir: Dossier de sortie pour les JSONs
        debug: Mode debug
    """
    print("=" * 80)
    print("ORCHESTRATEUR D'EXTRACTION - WORKFLOW MODULAIRE")
    print("=" * 80)
    print()

    # Convert PDF to image
    print(f"📄 Conversion du PDF: {pdf_path.name}")
    print(f"   Page: {page_number}")
    images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')

    if page_number > len(images):
        print(f"❌ Erreur: page {page_number} n'existe pas (total: {len(images)} pages)")
        return None

    page_image = images[page_number - 1]
    print(f"   Taille: {page_image.size}")
    print()

    # Output filename
    output_filename = f"{retailer}_{date}.json"
    output_path = output_dir / output_filename

    print(f"📁 Fichier de sortie: {output_filename}")
    print()

    # Initialize data structure with metadata (for passing to steps)
    data = {
        "retailer": retailer,
        "date": date,
        "page": page_number,
        "products": []
    }

    # Step 1: Extract names
    print("=" * 80)
    print("ÉTAPE 1: EXTRACTION DES NOMS DE PRODUITS")
    print("=" * 80)
    print()

    data = extract_names(page_image, data, debug=debug)

    # Save intermediate result (only products array)
    output_data = {"products": data['products']}
    output_path.write_text(json.dumps(output_data, indent=2, ensure_ascii=False))
    print(f"✅ Données sauvegardées: {output_path}")
    print()

    # Future steps will be added here:
    # Step 2: Extract origins
    # Step 3: Extract prices
    # Step 4: Extract regular prices
    # Step 5: Extract units

    print("=" * 80)
    print("WORKFLOW TERMINÉ")
    print("=" * 80)
    print()
    print(f"📊 Produits extraits: {len(data['products'])}")
    print(f"📁 Fichier final: {output_path}")
    print()

    return data


if __name__ == "__main__":
    # Configuration
    pdf_path = Path("data/flyers/adonis_20260122.pdf")
    page_number = 7
    retailer = "adonis"
    date = "20260122"
    output_dir = Path("src/test")

    # Create output dir
    output_dir.mkdir(exist_ok=True)

    # Run workflow
    result = run_workflow(
        pdf_path=pdf_path,
        page_number=page_number,
        retailer=retailer,
        date=date,
        output_dir=output_dir,
        debug=True
    )
