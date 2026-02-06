#!/usr/bin/env python3
"""
Script CLI pour exécuter l'orchestrateur d'extraction

Usage:
    # Traiter une page spécifique
    python3 run_extraction.py --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --page 1

    # Traiter plusieurs pages
    python3 run_extraction.py --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --pages 1 2 3

    # Traiter toutes les pages
    python3 run_extraction.py --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --all

    # Mode debug
    python3 run_extraction.py --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --all --debug
"""

import argparse
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from src.extraction.orchestrator import OrchestratorConfig, ExtractionOrchestrator


def main():
    parser = argparse.ArgumentParser(
        description='Orchestrateur d\'extraction de circulaires',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples:
  # Traiter la page 7
  %(prog)s --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --page 7

  # Traiter les pages 1, 3, 5
  %(prog)s --pdf data/flyers/metro_20260115.pdf --retailer metro --date 20260115 --pages 1 3 5

  # Traiter toutes les pages
  %(prog)s --pdf data/flyers/iga_20260115.pdf --retailer iga --date 20260115 --all

  # Mode debug
  %(prog)s --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --page 1 --debug
        """
    )

    # Required arguments
    parser.add_argument(
        '--pdf',
        type=str,
        required=True,
        help='Chemin vers le fichier PDF de la circulaire'
    )

    parser.add_argument(
        '--retailer',
        type=str,
        required=True,
        help='Nom du détaillant (ex: adonis, metro, iga, maxi, provigo, superc)'
    )

    parser.add_argument(
        '--date',
        type=str,
        required=True,
        help='Date de la circulaire au format YYYYMMDD (ex: 20260122)'
    )

    # Page selection (mutually exclusive)
    page_group = parser.add_mutually_exclusive_group(required=True)

    page_group.add_argument(
        '--page',
        type=int,
        help='Numéro de page unique à traiter'
    )

    page_group.add_argument(
        '--pages',
        type=int,
        nargs='+',
        help='Liste de numéros de pages à traiter (ex: --pages 1 2 3)'
    )

    page_group.add_argument(
        '--all',
        action='store_true',
        help='Traiter toutes les pages du PDF'
    )

    # Optional arguments
    parser.add_argument(
        '--output',
        type=str,
        default='data/output',
        help='Dossier de sortie (défaut: data/output)'
    )

    parser.add_argument(
        '--max-retries',
        type=int,
        default=3,
        help='Nombre maximum de tentatives par étape (défaut: 3)'
    )

    parser.add_argument(
        '--retry-delay',
        type=int,
        default=5,
        help='Délai en secondes entre les tentatives (défaut: 5)'
    )

    parser.add_argument(
        '--debug',
        action='store_true',
        help='Active le mode debug (logs détaillés)'
    )

    args = parser.parse_args()

    # Validate PDF path
    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(f"❌ Erreur: Le fichier PDF n'existe pas: {pdf_path}")
        sys.exit(1)

    # Validate date format
    if len(args.date) != 8 or not args.date.isdigit():
        print(f"❌ Erreur: Format de date invalide: {args.date}")
        print("   Format attendu: YYYYMMDD (ex: 20260122)")
        sys.exit(1)

    # Determine pages to process
    if args.all:
        pages = None  # Process all pages
    elif args.page:
        pages = [args.page]
    else:
        pages = args.pages

    # Create output directory
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Create configuration
    config = OrchestratorConfig(
        pdf_path=pdf_path,
        retailer=args.retailer,
        date=args.date,
        pages=pages,
        output_dir=output_dir,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
        debug=args.debug
    )

    # Run orchestrator
    try:
        orchestrator = ExtractionOrchestrator(config)
        results = orchestrator.run()

        # Success summary
        print()
        print("=" * 80)
        print("✅ TRAITEMENT TERMINÉ AVEC SUCCÈS")
        print("=" * 80)
        print()

        total_products = sum(len(data.get('products', [])) for data in results.values())
        print(f"📊 {len(results)} page(s) traitée(s)")
        print(f"📦 {total_products} produit(s) extrait(s)")
        print(f"📁 Fichiers de sortie: {output_dir}")
        print()

        sys.exit(0)

    except KeyboardInterrupt:
        print()
        print("⚠️  Traitement interrompu par l'utilisateur")
        print("   Relancer le script pour reprendre depuis la dernière étape sauvegardée")
        sys.exit(1)

    except Exception as e:
        print()
        print("=" * 80)
        print("❌ ERREUR LORS DU TRAITEMENT")
        print("=" * 80)
        print()
        print(f"Erreur: {e}")
        print()
        print("💡 Conseils:")
        print("   - Vérifier les clés API dans .env")
        print("   - Relancer le script pour reprendre depuis la dernière étape")
        print("   - Utiliser --debug pour plus de détails")
        print()

        if args.debug:
            import traceback
            print("Traceback complet:")
            traceback.print_exc()

        sys.exit(1)


if __name__ == "__main__":
    main()
