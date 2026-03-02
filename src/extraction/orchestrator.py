#!/usr/bin/env python3
"""
Orchestrateur d'extraction complet - 6 étapes modulaires

Features:
- Exécute les 6 étapes d'extraction séquentiellement
- Retry logic avec gestion des erreurs de modération OpenAI
- Traitement configurable: toutes les pages ou pages spécifiques
- Évite le retraitement des fichiers déjà complétés
- Sortie dans data/output/
- Sauvegarde incrémentale après chaque étape
"""

import json
import sys
import time
from pathlib import Path
from typing import List, Optional, Dict
from PIL import Image
from pdf2image import convert_from_path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Disable PIL image size limit
Image.MAX_IMAGE_PIXELS = None

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.extraction.step1_extract_names import extract_names
from src.extraction.step2_extract_origins import extract_origins
from src.extraction.step3_extract_quantities import extract_quantities
from src.extraction.step4_extract_prices import extract_prices
from src.extraction.step5_extract_regular_prices import extract_regular_prices
from src.extraction.step6_validate import validate_extraction
from src.ocr_llm import ModerationError


class OrchestratorConfig:
    """Configuration for the orchestrator"""
    def __init__(
        self,
        pdf_path: Path,
        retailer: str,
        date: str,
        pages: Optional[List[int]] = None,
        output_dir: Path = Path("data/output"),
        max_retries: int = 3,
        retry_delay: int = 5,
        debug: bool = False,
        provider: str = "anthropic"  # Default to Claude (no moderation issues)
    ):
        self.pdf_path = pdf_path
        self.retailer = retailer
        self.date = date
        self.pages = pages  # None = process all pages
        self.output_dir = output_dir
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.debug = debug
        self.provider = provider


class ExtractionOrchestrator:
    """Orchestrates the complete 6-step extraction workflow"""

    def __init__(self, config: OrchestratorConfig):
        self.config = config
        # Primary: Mistral Large 3 (mistral-large-2512), Step 6 uses Anthropic internally for cross-verification
        self.steps = [
            ("ÉTAPE 1: NOMS", extract_names, "mistral"),
            ("ÉTAPE 2: ORIGINES", extract_origins, "mistral"),
            ("ÉTAPE 3: QUANTITÉS", extract_quantities, "mistral"),
            ("ÉTAPE 4: PRIX EN VENTE", extract_prices, "mistral"),
            ("ÉTAPE 5: PRIX RÉGULIERS", extract_regular_prices, "mistral"),
            ("ÉTAPE 6: VALIDATION", validate_extraction, "mistral")
        ]

    def get_output_path(self, page_number: int) -> Path:
        """Generate output file path for a given page"""
        filename = f"{self.config.retailer}_{self.config.date}_page{page_number}.json"
        return self.config.output_dir / filename

    def is_page_completed(self, page_number: int) -> bool:
        """Check if a page has already been fully processed (all 6 steps)"""
        output_path = self.get_output_path(page_number)

        if not output_path.exists():
            return False

        try:
            data = json.loads(output_path.read_text())
            products = data.get('products', [])

            if not products:
                return False

            # Check if all 6 steps have been completed
            # Steps 1-5: Check essential fields are present
            for product in products:
                # regular_price can be missing (some products don't have it)
                # But name, origin, quantity, price must be present
                essential_fields = ['name', 'origin', 'quantity', 'price']
                if not all(field in product for field in essential_fields):
                    return False

            # Step 6: Check if validation has been completed
            if not data.get('_validation_completed'):
                return False

            return True

        except Exception as e:
            if self.config.debug:
                print(f"⚠️  Erreur lors de la vérification du fichier: {e}")
            return False

    def load_partial_data(self, page_number: int) -> Optional[Dict]:
        """Load partially processed data if it exists"""
        output_path = self.get_output_path(page_number)

        if not output_path.exists():
            return None

        try:
            data = json.loads(output_path.read_text())
            return data
        except Exception as e:
            if self.config.debug:
                print(f"⚠️  Impossible de charger les données partielles: {e}")
            return None

    def save_data(self, page_number: int, data: Dict):
        """Save data to output file"""
        output_path = self.get_output_path(page_number)

        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Save products array and validation marker if present
        output_data = {"products": data['products']}
        if data.get('_validation_completed'):
            output_data['_validation_completed'] = True
        output_path.write_text(json.dumps(output_data, indent=2, ensure_ascii=False))

        if self.config.debug:
            print(f"💾 Sauvegardé: {output_path}")

    def execute_step_with_retry(
        self,
        step_name: str,
        step_func,
        image: Image.Image,
        data: Dict,
        provider: str
    ) -> Dict:
        """
        Execute a step with INFINITE retry on API errors

        Retry indéfiniment SEULEMENT si une exception est levée (erreur API).
        Si l'étape s'exécute sans erreur, on accepte le résultat (même vide).

        Args:
            step_name: Name of the step for logging
            step_func: Step function to execute
            image: Page image
            data: Current data dictionary
            provider: VLM provider to use ("openai" or "anthropic")

        Returns:
            Updated data dictionary
        """
        attempt = 0

        while True:  # Retry infini sur exceptions
            attempt += 1

            try:
                if attempt > 1:
                    print(f"🔄 Tentative #{attempt}...")
                    print()

                # Exécuter l'étape avec le provider spécifié
                result = step_func(image, data, debug=self.config.debug, provider=provider)

                # Pas d'exception levée = SUCCÈS
                # On accepte le résultat même s'il est vide (peut être normal)
                if attempt > 1:
                    print(f"✅ Succès après {attempt} tentative(s)!")
                    print()
                return result

            except ModerationError as e:
                # MODERATION ERROR = RETRY INFINI
                print(f"⚠️  ERREUR DE MODÉRATION lors de {step_name} (tentative #{attempt})")
                print(f"   → Message: {e}")
                print(f"   → RETRY dans {self.config.retry_delay}s...")
                print()

                time.sleep(self.config.retry_delay)
                continue  # Retry indéfiniment jusqu'à ce que ça passe

            except Exception as e:
                # AUTRE ERREUR = AFFICHER ET ACCEPTER (pas de retry infini)
                print(f"⚠️  ERREUR lors de {step_name}: {type(e).__name__}: {e}")
                print(f"   → L'étape continue avec des données partielles/vides")
                print()
                # Retourner les données actuelles (potentiellement incomplètes)
                return data

    def _is_result_valid(self, result: Dict, step_name: str) -> bool:
        """
        Vérifie si le résultat d'une étape est valide

        IMPORTANT: Différencie entre:
        - Échec d'exécution (erreur modération) → False = RETRY
        - Succès sans données (ex: pas d'origine) → True = ACCEPTER

        Args:
            result: Résultat retourné par l'étape
            step_name: Nom de l'étape

        Returns:
            True si l'étape s'est exécutée correctement (même si résultat vide)
            False si erreur d'exécution (modération, etc.) → nécessite retry
        """
        # Vérifications de base
        if not result or 'products' not in result:
            return False

        products = result['products']

        # Pas de produits du tout = échec
        if not products:
            return False

        # ÉTAPE 1: NOMS - Critiques, tous doivent avoir un nom
        if "ÉTAPE 1" in step_name or "NOMS" in step_name:
            has_names = all('name' in p and p['name'] for p in products)
            if not has_names:
                print("   ⚠️  Validation: Produits sans nom détectés → RETRY")
            return has_names

        # ÉTAPE 2: ORIGINES - Peuvent être absentes pour certains produits
        elif "ÉTAPE 2" in step_name or "ORIGINES" in step_name:
            # Critère de succès:
            # - Si AUCUN champ 'origin' n'existe → échec (erreur modération)
            # - Si AU MOINS UN champ existe (même vide) → succès
            products_with_field = sum(1 for p in products if 'origin' in p)

            if products_with_field == 0:
                # Aucun produit n'a le champ = probablement erreur de modération
                print("   ⚠️  Validation: Aucun champ 'origin' trouvé → RETRY")
                return False

            # Au moins un produit a le champ (même si vide) = succès
            origins_count = sum(1 for p in products if p.get('origin'))
            print(f"   ℹ️  Validation: {origins_count}/{len(products)} produits avec origine (OK)")
            return True

        # ÉTAPE 3: QUANTITÉS - Critiques, tous doivent avoir une quantité
        elif "ÉTAPE 3" in step_name or "QUANTITÉS" in step_name:
            has_quantities = all('quantity' in p and p['quantity'] for p in products)
            if not has_quantities:
                print("   ⚠️  Validation: Produits sans quantité détectés → RETRY")
            return has_quantities

        # ÉTAPE 4: PRIX - Critiques, tous doivent avoir un prix
        elif "ÉTAPE 4" in step_name or "PRIX EN VENTE" in step_name:
            has_prices = all('price' in p and p['price'] is not None for p in products)
            if not has_prices:
                print("   ⚠️  Validation: Produits sans prix détectés → RETRY")
            return has_prices

        # ÉTAPE 5: PRIX RÉGULIERS - Peuvent être absents pour certains produits
        elif "ÉTAPE 5" in step_name or "PRIX RÉGULIERS" in step_name:
            # Critère de succès:
            # - Si AUCUN champ 'regular_price' n'existe → échec (erreur modération)
            # - Si AU MOINS UN champ existe (même null) → succès
            products_with_field = sum(1 for p in products if 'regular_price' in p)

            if products_with_field == 0:
                # Aucun produit n'a le champ = probablement erreur de modération
                print("   ⚠️  Validation: Aucun champ 'regular_price' trouvé → RETRY")
                return False

            # Au moins un produit a le champ (même si null) = succès
            regular_count = sum(1 for p in products if p.get('regular_price') is not None)
            print(f"   ℹ️  Validation: {regular_count}/{len(products)} produits avec prix régulier (OK)")
            return True

        return True

    def process_page(self, page_number: int, page_image: Image.Image) -> Dict:
        """
        Process a single page through all 5 steps

        Args:
            page_number: Page number (1-indexed)
            page_image: PIL Image of the page

        Returns:
            Extracted data dictionary
        """
        print("=" * 80)
        print(f"TRAITEMENT PAGE {page_number}")
        print("=" * 80)
        print()

        # Check if page already completed
        if self.is_page_completed(page_number):
            print(f"✅ Page {page_number} déjà traitée complètement - SKIP")
            print()
            return json.loads(self.get_output_path(page_number).read_text())

        # Page-type classification (before any extraction)
        from src.extraction.page_classifier import classify_page
        classification = classify_page(page_image, provider="mistral")
        print(f"   Classification: {classification['page_type']} "
              f"(confiance: {classification['confidence']:.0%}) - {classification['reason']}")

        if classification["page_type"] != "product_listing" and classification["confidence"] >= 0.8:
            print(f"   Page classifiée comme non-produit — SKIP extraction")
            print()
            data = {
                "retailer": self.config.retailer,
                "date": self.config.date,
                "page": page_number,
                "products": [],
                "_page_type": classification["page_type"],
                "_classification_confidence": classification["confidence"],
                "_validation_completed": True,
            }
            self.save_data(page_number, data)
            return data

        # Try to load partial data
        partial_data = self.load_partial_data(page_number)

        if partial_data:
            print(f"📂 Données partielles trouvées - reprise depuis la dernière étape")
            data = {
                "retailer": self.config.retailer,
                "date": self.config.date,
                "page": page_number,
                "products": partial_data.get('products', [])
            }

            # Determine which step to start from based on missing fields
            if data['products']:
                # Check which fields are complete
                has_names = all('name' in p for p in data['products'])
                has_origins = all('origin' in p for p in data['products'])
                has_quantities = all('quantity' in p for p in data['products'])
                has_prices = all('price' in p for p in data['products'])
                has_regular_prices = all('regular_price' in p for p in data['products'])
                has_validation = partial_data.get('_validation_completed', False)

                # Determine starting step
                if not has_names:
                    start_step = 1
                elif not has_origins:
                    start_step = 2
                elif not has_quantities:
                    start_step = 3
                elif not has_prices:
                    start_step = 4
                elif not has_regular_prices:
                    start_step = 5
                elif not has_validation:
                    start_step = 6
                else:
                    # All steps complete
                    start_step = 7  # Will skip all steps
            else:
                start_step = 1

            print(f"   Reprise à partir de l'étape {start_step}")
            print()
        else:
            # Initialize fresh data
            data = {
                "retailer": self.config.retailer,
                "date": self.config.date,
                "page": page_number,
                "products": []
            }
            start_step = 1

        # Execute steps sequentially
        for step_idx, (step_name, step_func, provider) in enumerate(self.steps, start=1):
            if step_idx < start_step:
                print(f"⏭️  {step_name} - SKIP (déjà complété)")
                print()
                continue

            print("=" * 80)
            print(f"{step_name} ({provider.upper()})")
            print("=" * 80)
            print()

            # Execute step with retry using the specified provider
            data = self.execute_step_with_retry(
                step_name=step_name,
                step_func=step_func,
                image=page_image,
                data=data,
                provider=provider
            )

            # Anomaly detection after Step 1 (product names)
            if step_idx == 1 and data.get('products'):
                from src.extraction.page_classifier import detect_anomalies
                anomaly = detect_anomalies(
                    data['products'], self.config.retailer, page_number
                )
                if anomaly['is_anomalous']:
                    data['_anomaly_flags'] = anomaly['anomaly_flags']
                    print(f"   ⚠️  ANOMALIE: {anomaly['product_count']} produits "
                          f"(médiane {anomaly['retailer_median']} pour {self.config.retailer})")

            # Save after each step (incremental save)
            self.save_data(page_number, data)
            print()

        print("=" * 80)
        print(f"✅ PAGE {page_number} TERMINÉE")
        print("=" * 80)
        print()

        return data

    def run(self) -> Dict[int, Dict]:
        """
        Run the complete extraction workflow

        Returns:
            Dictionary mapping page numbers to extracted data
        """
        print("=" * 80)
        print("ORCHESTRATEUR D'EXTRACTION - WORKFLOW COMPLET (6 ÉTAPES)")
        print("=" * 80)
        print()
        print(f"📄 PDF: {self.config.pdf_path.name}")
        print(f"🏪 Détaillant: {self.config.retailer}")
        print(f"📅 Date: {self.config.date}")
        print(f"📁 Sortie: {self.config.output_dir}")
        print(f"🔄 Max retries: {self.config.max_retries}")
        print()

        # Convert PDF to images
        print("🖼️  Conversion du PDF en images...")
        images = convert_from_path(self.config.pdf_path, dpi=300, fmt='jpeg')
        print(f"   Total pages: {len(images)}")
        print()

        # Determine which pages to process
        if self.config.pages:
            pages_to_process = self.config.pages
            print(f"📋 Pages à traiter: {pages_to_process}")
        else:
            pages_to_process = list(range(1, len(images) + 1))
            print(f"📋 Traitement de TOUTES les pages (1-{len(images)})")

        print()

        # Process each page
        results = {}

        for page_num in pages_to_process:
            if page_num < 1 or page_num > len(images):
                print(f"⚠️  Page {page_num} ignorée (hors limites)")
                continue

            page_image = images[page_num - 1]

            try:
                result = self.process_page(page_num, page_image)
                results[page_num] = result

            except Exception as e:
                print(f"❌ Échec du traitement de la page {page_num}: {e}")
                import traceback
                traceback.print_exc()
                continue

        # Summary
        print("=" * 80)
        print("RÉSUMÉ FINAL")
        print("=" * 80)
        print()
        print(f"📊 Pages traitées: {len(results)}/{len(pages_to_process)}")

        for page_num, data in results.items():
            product_count = len(data.get('products', []))
            output_path = self.get_output_path(page_num)
            print(f"   Page {page_num}: {product_count} produits → {output_path}")

        print()

        return results


def main():
    """Main entry point with example configuration"""

    # Example 1: Process page 1
    config = OrchestratorConfig(
        pdf_path=Path("data/flyers/adonis_20260122.pdf"),
        retailer="adonis",
        date="20260122",
        pages=[1],  # Process page 1
        output_dir=Path("data/output"),
        max_retries=3,
        retry_delay=5,
        debug=True
    )

    orchestrator = ExtractionOrchestrator(config)
    results = orchestrator.run()

    # Example 2: Process all pages (commented out)
    # config_all = OrchestratorConfig(
    #     pdf_path=Path("data/flyers/adonis_20260122.pdf"),
    #     retailer="adonis",
    #     date="20260122",
    #     pages=None,  # Process ALL pages
    #     output_dir=Path("data/output"),
    #     max_retries=3,
    #     retry_delay=5,
    #     debug=False
    # )
    # orchestrator_all = ExtractionOrchestrator(config_all)
    # results_all = orchestrator_all.run()

    # Example 3: Process specific pages (commented out)
    # config_specific = OrchestratorConfig(
    #     pdf_path=Path("data/flyers/metro_20260115.pdf"),
    #     retailer="metro",
    #     date="20260115",
    #     pages=[1, 3, 5, 7],  # Process pages 1, 3, 5, 7
    #     output_dir=Path("data/output"),
    #     max_retries=3,
    #     retry_delay=5,
    #     debug=True
    # )
    # orchestrator_specific = ExtractionOrchestrator(config_specific)
    # results_specific = orchestrator_specific.run()


if __name__ == "__main__":
    main()
