#!/usr/bin/env python3
"""
OCR Service basé sur PaddleOCR - Meilleure lecture des prix graphiques
PaddleOCR utilise le deep learning et lit beaucoup mieux les textes stylisés
"""

import os
import re
import json
import gc
import warnings
import numpy as np
from pdf2image import convert_from_path, pdfinfo_from_path
from PIL import Image, ImageEnhance
from paddleocr import PaddleOCR
from datetime import datetime
from collections import defaultdict
try:
    import pytesseract
except Exception:
    pytesseract = None
try:
    import cv2
except Exception:
    cv2 = None
warnings.filterwarnings('ignore')

# Dictionnaire de produits valides - FRANÇAIS UNIQUEMENT
PRODUITS_FRANCAIS = {
    # Viandes
    'poulet': 'Poulet', 'poitrine': 'Poulet', 'cuisse': 'Poulet', 'aile': 'Poulet',
    'pilon': 'Poulet', 'hauts de cuisse': 'Poulet', 'haut de cuisse': 'Poulet',
    'boeuf': 'Boeuf', 'steak': 'Boeuf', 'bifteck': 'Boeuf', 'filet mignon': 'Boeuf',
    'côte de boeuf': 'Boeuf', 'rôti': 'Boeuf', 'bourguignon': 'Boeuf',
    'porc': 'Porc', 'longe': 'Porc', 'côtelette': 'Porc', 'épaule': 'Porc',
    'bacon': 'Porc', 'jambon': 'Porc', 'côtes levées': 'Porc',
    'saucisse': 'Charcuterie', 'saucisses': 'Charcuterie',
    'agneau': 'Agneau', 'gigot': 'Agneau',
    'veau': 'Veau', 'escalope': 'Veau',
    'dinde': 'Dinde', 'dindon': 'Dinde',
    'canard': 'Canard', 'lapin': 'Lapin',
    'viande fumée': 'Charcuterie', 'effiloché': 'Charcuterie',
    
    # Poisson et fruits de mer
    'poisson': 'Poisson', 'saumon': 'Saumon', 'truite': 'Poisson',
    'tilapia': 'Poisson', 'morue': 'Poisson', 'sole': 'Poisson',
    'doré': 'Poisson', 'flétan': 'Poisson', 'thon': 'Poisson',
    'crevette': 'Fruits de mer', 'crevettes': 'Fruits de mer',
    'homard': 'Fruits de mer', 'crabe': 'Fruits de mer',
    'pétoncle': 'Fruits de mer', 'pétoncles': 'Fruits de mer',
    
    # Fruits
    'pomme': 'Pomme', 'pommes': 'Pomme',
    'banane': 'Banane', 'bananes': 'Banane',
    'orange': 'Orange', 'oranges': 'Orange',
    'clémentine': 'Clémentine', 'clémentines': 'Clémentine',
    'mandarine': 'Mandarine', 'mandarines': 'Mandarine',
    'raisin': 'Raisin', 'raisins': 'Raisin',
    'fraise': 'Fraise', 'fraises': 'Fraise',
    'framboise': 'Framboise', 'framboises': 'Framboise',
    'bleuet': 'Bleuet', 'bleuets': 'Bleuet',
    'mûre': 'Mûre', 'mûres': 'Mûre',
    'cerise': 'Cerise', 'cerises': 'Cerise',
    'poire': 'Poire', 'poires': 'Poire',
    'pêche': 'Pêche', 'pêches': 'Pêche',
    'nectarine': 'Nectarine', 'prune': 'Prune',
    'abricot': 'Abricot', 'melon': 'Melon',
    'cantaloupe': 'Melon', 'pastèque': 'Pastèque',
    'ananas': 'Ananas', 'mangue': 'Mangue', 'kiwi': 'Kiwi',
    'avocat': 'Avocat', 'avocats': 'Avocat',
    'citron': 'Citron', 'lime': 'Lime',
    'pamplemousse': 'Pamplemousse', 'grenade': 'Grenade',
    'canneberge': 'Canneberge', 'canneberges': 'Canneberge',
    
    # Légumes
    'tomate': 'Tomate', 'tomates': 'Tomate',
    'concombre': 'Concombre', 'concombres': 'Concombre',
    'laitue': 'Laitue', 'salade': 'Salade',
    'épinard': 'Épinard', 'épinards': 'Épinard',
    'carotte': 'Carotte', 'carottes': 'Carotte',
    'pomme de terre': 'Pomme de terre', 'pommes de terre': 'Pomme de terre',
    'patate': 'Pomme de terre', 'patates': 'Pomme de terre',
    'patates douces': 'Patate douce', 'patate douce': 'Patate douce',
    'oignon': 'Oignon', 'oignons': 'Oignon',
    'ail': 'Ail', 'poivron': 'Poivron', 'poivrons': 'Poivron',
    'brocoli': 'Brocoli', 'chou-fleur': 'Chou-fleur',
    'chou': 'Chou', 'céleri': 'Céleri',
    'courgette': 'Courgette', 'aubergine': 'Aubergine',
    'champignon': 'Champignon', 'champignons': 'Champignon',
    'asperge': 'Asperge', 'asperges': 'Asperge',
    'haricot': 'Haricot', 'haricots': 'Haricot',
    'maïs': 'Maïs', 'betterave': 'Betterave',
    'navet': 'Navet', 'radis': 'Radis', 'poireau': 'Poireau',
    'coriandre': 'Fines herbes', 'persil': 'Fines herbes',
    'basilic': 'Fines herbes', 'menthe': 'Fines herbes',
    'roquette': 'Salade',
    
    # Produits laitiers
    'lait': 'Lait', 'crème': 'Crème', 'beurre': 'Beurre',
    'yogourt': 'Yogourt', 'fromage': 'Fromage',
    'cheddar': 'Fromage', 'mozzarella': 'Fromage',
    'parmesan': 'Fromage', 'feta': 'Fromage',
    'ricotta': 'Fromage', 'cottage': 'Fromage',
    'oeuf': 'Oeufs', 'oeufs': 'Oeufs',
    
    # Boulangerie
    'pain': 'Pain', 'baguette': 'Pain',
    'croissant': 'Viennoiserie', 'brioche': 'Viennoiserie',
    'muffin': 'Viennoiserie', 'gâteau': 'Pâtisserie',
    'tarte': 'Pâtisserie', 'bûche': 'Pâtisserie',
    
    # Épicerie
    'riz': 'Riz', 'pâtes': 'Pâtes', 'nouilles': 'Pâtes',
    'huile': 'Huile', 'vinaigre': 'Vinaigre',
    'sauce': 'Sauce', 'conserve': 'Conserve',
    'soupe': 'Soupe', 'céréales': 'Céréales',
    'farine': 'Farine', 'sucre': 'Sucre',
    'miel': 'Miel', 'confiture': 'Confiture',
    'érable': 'Érable', 'sirop': 'Sirop',
    
    # Surgelés
    'surgelé': 'Surgelé', 'glacé': 'Glacé',
    'crème glacée': 'Crème glacée', 'pizza': 'Pizza',
    'frite': 'Frites', 'frites': 'Frites',
    'pâté impérial': 'Surgelé', 'pâtés impériaux': 'Surgelé',
    
    # Produits préparés
    'houmous': 'Houmous', 'hummus': 'Houmous',
    'taboulé': 'Taboulé', 'falafel': 'Falafel',
    'halloumi': 'Fromage', 'labneh': 'Labneh',
    'pita': 'Pain', 'naan': 'Pain', 'tortilla': 'Pain',
    'olive': 'Olive', 'olives': 'Olive',
}

# Mots anglais à ignorer
MOTS_ANGLAIS = {
    'chicken', 'beef', 'pork', 'fish', 'salmon', 'shrimp', 'turkey',
    'apple', 'banana', 'orange', 'grape', 'strawberry', 'blueberry',
    'tomato', 'cucumber', 'lettuce', 'carrot', 'onion', 'potato',
    'milk', 'cheese', 'butter', 'egg', 'eggs', 'bread', 'cake',
    'fresh', 'frozen', 'boneless', 'skinless', 'organic',
    'save', 'sale', 'off', 'buy', 'get', 'free', 'deal',
    'product', 'selected', 'assorted', 'various', 'choice',
    'pack', 'package', 'format', 'economic', 'value',
    'roast', 'steak', 'chop', 'loin', 'breast', 'thigh', 'wing',
}


class PaddleOCRExtractor:
    def __init__(self, dpi=125, max_size=3200, use_double_variant=True):
        self.ocr = None
        self.dpi = dpi
        self.max_size = max_size
        self.use_double_variant = use_double_variant
        self.debug_prices = bool(os.getenv('DEBUG_PRICES'))
        self._use_predict_api = True  # Force new API for PaddleOCR v3
        
    def _ensure_model_loaded(self):
        if self.ocr is None:
            print("Initialisation de PaddleOCR (mode rapide)...")
            # Removed show_log and use_gpu as they caused errors
            self.ocr = PaddleOCR(lang='french', use_angle_cls=False)
            # Force predict API for v3
            self._use_predict_api = True
            print("PaddleOCR prêt!")
    
    def _run_ocr(self, image_path):
        """Run OCR with compatible API (supports both old and new PaddleOCR versions)"""
        try:
            if self._use_predict_api:
                # New API (PaddleOCR 3.x+)
                result = self.ocr.predict(image_path)
                return result
            else:
                # Old API (PaddleOCR 2.x)
                result = self.ocr.ocr(image_path, cls=False)
                return result
        except TypeError as e:
            if 'cls' in str(e):
                # Fallback: try new API
                self._use_predict_api = True
                result = self.ocr.predict(image_path)
                return result
            raise

    def close(self):
        """Libère la mémoire"""
        if self.ocr:
            del self.ocr
            self.ocr = None
            gc.collect()

    def get_raw_text(self, image):
        """Retourne tout le texte détecté sur l'image"""
        self._ensure_model_loaded()
        
        # Préparation simple de l'image
        base = image.convert('RGB')
        max_size = self.max_size
        max_dim = max(base.width, base.height)
        if max_dim > max_size:
            ratio = max_size / max_dim
            new_size = (int(base.width * ratio), int(base.height * ratio))
            base = base.resize(new_size, Image.LANCZOS)
        
        # Sauvegarde temporaire
        temp_path = '/tmp/ocr_raw_text.png'
        base.save(temp_path)
        
        # Extraction - utilise l'API compatible
        result = self._run_ocr(temp_path)
        if not result:
            return ""
        
        texts = []
        
        # New PaddleOCR 3.x API: result is a list containing OCRResult objects
        if isinstance(result, list) and len(result) > 0:
            first_item = result[0]
            # Check if it's the new API format (OCRResult with rec_texts)
            if hasattr(first_item, 'rec_texts') or (isinstance(first_item, dict) and 'rec_texts' in first_item):
                # New API format
                rec_texts = first_item.get('rec_texts', []) if isinstance(first_item, dict) else first_item['rec_texts']
                texts = [str(t) for t in rec_texts if t]
            elif first_item is not None:
                # Old API format: list of [bbox, (text, confidence)]
                for line in first_item if isinstance(first_item, list) else []:
                    if line and len(line) >= 2:
                        texts.append(str(line[1][0]))
        
        # Nettoyage et jointure
        return "\n".join([t for t in texts if t and t.strip()])

    def get_structured_ocr(self, image):
        """
        Retourne l'OCR structuré avec coordonnées et regroupement en blocs.
        Chaque bloc représente potentiellement un produit.
        """
        self._ensure_model_loaded()
        
        # Préparation de l'image
        base = image.convert('RGB')
        img_width, img_height = base.size
        max_size = self.max_size
        max_dim = max(img_width, img_height)
        scale = 1.0
        if max_dim > max_size:
            scale = max_size / max_dim
            new_size = (int(img_width * scale), int(img_height * scale))
            base = base.resize(new_size, Image.LANCZOS)
        
        temp_path = '/tmp/ocr_structured.png'
        base.save(temp_path)
        
        result = self._run_ocr(temp_path)
        if not result:
            return [], ""
        
        # Extraire tous les éléments avec leurs coordonnées
        elements = []
        
        # Handle new PaddleOCR 3.x API format
        if isinstance(result, list) and len(result) > 0:
            first_item = result[0]
            
            # Check if it's the new API format (OCRResult with rec_texts and rec_boxes)
            if hasattr(first_item, 'rec_texts') or (isinstance(first_item, dict) and 'rec_texts' in first_item):
                # New API format
                rec_texts = first_item.get('rec_texts', []) if isinstance(first_item, dict) else first_item['rec_texts']
                rec_scores = first_item.get('rec_scores', []) if isinstance(first_item, dict) else first_item.get('rec_scores', [])
                rec_boxes = first_item.get('rec_boxes', []) if isinstance(first_item, dict) else first_item.get('rec_boxes', [])
                
                # Convert numpy array to list if needed
                if hasattr(rec_boxes, 'tolist'):
                    rec_boxes = rec_boxes.tolist()
                
                for i, text in enumerate(rec_texts):
                    if not text or not str(text).strip():
                        continue
                    
                    confidence = rec_scores[i] if i < len(rec_scores) else 0.9
                    
                    # Get bounding box (format: [x1, y1, x2, y2])
                    if i < len(rec_boxes):
                        bbox = rec_boxes[i]
                        if len(bbox) >= 4:
                            x1, y1, x2, y2 = bbox[0], bbox[1], bbox[2], bbox[3]
                            center_x = (x1 + x2) / 2
                            center_y = (y1 + y2) / 2
                            width = x2 - x1
                            height = y2 - y1
                        else:
                            center_x, center_y, width, height = 0, 0, 100, 20
                    else:
                        center_x, center_y, width, height = 0, 0, 100, 20
                    
                    # Remettre à l'échelle originale si nécessaire
                    if scale != 1.0:
                        center_x /= scale
                        center_y /= scale
                        width /= scale
                        height /= scale
                    
                    elements.append({
                        'text': str(text),
                        'confidence': float(confidence) if confidence else 0.9,
                        'center_x': center_x,
                        'center_y': center_y,
                        'width': width,
                        'height': height,
                        'is_price': bool(re.search(r'^\d+[.,]?\d*\$?$|^\$?\d+[.,]\d{2}$', str(text).strip()))
                    })
            
            elif first_item is not None and isinstance(first_item, list):
                # Old API format: list of [bbox, (text, confidence)]
                for line in first_item:
                    if line and len(line) >= 2:
                        bbox = line[0]  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
                        text = line[1][0]
                        confidence = line[1][1]
                        
                        # Calculer le centre et les dimensions du bbox
                        x_coords = [p[0] for p in bbox]
                        y_coords = [p[1] for p in bbox]
                        center_x = sum(x_coords) / 4
                        center_y = sum(y_coords) / 4
                        width = max(x_coords) - min(x_coords)
                        height = max(y_coords) - min(y_coords)
                        
                        # Remettre à l'échelle originale si nécessaire
                        if scale != 1.0:
                            center_x /= scale
                            center_y /= scale
                            width /= scale
                            height /= scale
                        
                        elements.append({
                            'text': text,
                            'confidence': confidence,
                            'center_x': center_x,
                            'center_y': center_y,
                            'width': width,
                            'height': height,
                            'is_price': bool(re.search(r'^\d+[.,]?\d*\$?$|^\$?\d+[.,]\d{2}$', text.strip()))
                        })
        
        if not elements:
            return [], ""
        
        # Regrouper les éléments en blocs par proximité spatiale
        blocks = self._cluster_into_blocks(elements, img_width, img_height)
        
        # Formater pour le VLM
        formatted_text = self._format_blocks_for_vlm(blocks)
        
        return blocks, formatted_text

    def _cluster_into_blocks(self, elements, img_width, img_height):
        """
        Regroupe les éléments OCR en blocs basés sur leur proximité spatiale.
        Utilise une grille pour diviser l'image en sections.
        """
        if not elements:
            return []
        
        # Diviser l'image en une grille (environ 3x4 pour une page de circulaire typique)
        grid_cols = 3
        grid_rows = 4
        cell_width = img_width / grid_cols
        cell_height = img_height / grid_rows
        
        # Assigner chaque élément à une cellule de la grille
        grid = defaultdict(list)
        for elem in elements:
            col = min(int(elem['center_x'] / cell_width), grid_cols - 1)
            row = min(int(elem['center_y'] / cell_height), grid_rows - 1)
            grid[(row, col)].append(elem)
        
        # Créer des blocs à partir de la grille
        blocks = []
        for (row, col), cell_elements in sorted(grid.items()):
            if not cell_elements:
                continue
            
            # Trier les éléments du bloc par position Y puis X
            cell_elements.sort(key=lambda e: (e['center_y'], e['center_x']))
            
            # Chercher les prix dans ce bloc
            prices = [e for e in cell_elements if e['is_price']]
            texts = [e for e in cell_elements if not e['is_price']]
            
            # Identifier le prix principal (souvent le plus gros ou avec .XX)
            main_price = None
            if prices:
                # Priorité aux prix avec décimales
                decimal_prices = [p for p in prices if '.' in p['text'] or ',' in p['text']]
                if decimal_prices:
                    # Prendre celui avec la plus grande hauteur (plus gros texte)
                    main_price = max(decimal_prices, key=lambda p: p['height'])
                else:
                    main_price = max(prices, key=lambda p: p['height'])
            
            block = {
                'row': row,
                'col': col,
                'texts': [e['text'] for e in texts],
                'prices': [e['text'] for e in prices],
                'main_price': main_price['text'] if main_price else None,
                'all_text': ' '.join([e['text'] for e in cell_elements])
            }
            blocks.append(block)
        
        return blocks

    def _format_blocks_for_vlm(self, blocks):
        """
        Formate les blocs OCR en texte structuré pour le VLM.
        """
        if not blocks:
            return "Aucun texte détecté."
        
        lines = ["=== BLOCS DÉTECTÉS PAR OCR (organisés par position sur la page) ===\n"]
        
        for i, block in enumerate(blocks, 1):
            position = f"[Ligne {block['row']+1}, Colonne {block['col']+1}]"
            
            # Filtrer les textes non pertinents
            relevant_texts = [t for t in block['texts'] if len(t) > 1 and not t.isdigit()]
            
            if block['main_price'] or relevant_texts:
                lines.append(f"BLOC {i} {position}:")
                if relevant_texts:
                    lines.append(f"  Textes: {', '.join(relevant_texts[:5])}")  # Max 5 textes
                if block['main_price']:
                    lines.append(f"  Prix principal: {block['main_price']}")
                if block['prices'] and len(block['prices']) > 1:
                    other_prices = [p for p in block['prices'] if p != block['main_price']]
                    if other_prices:
                        lines.append(f"  Autres prix: {', '.join(other_prices[:3])}")
                lines.append("")
        
        lines.append("=== FIN DES BLOCS ===")
        return "\n".join(lines)

    def _page_has_price_fast(self, image) -> bool:
        """Détection rapide de présence de prix pour skipper les pages vides."""
        if pytesseract is None:
            return True  # sans tesseract, on ne filtre pas
        try:
            # Downscale pour vitesse
            w, h = image.size
            scale = min(800 / max(w, h), 1.0)
            if scale < 1.0:
                new_size = (int(w * scale), int(h * scale))
                img = image.resize(new_size, Image.LANCZOS)
            else:
                img = image
            gray = img.convert('L')
            gray = ImageEnhance.Contrast(gray).enhance(1.4)
            txt = pytesseract.image_to_string(gray, config='--psm 11 -c tessedit_char_whitelist=0123456789,.$lbkg')
            if re.search(r'\d+[.,]\d{2}', txt):
                return True
            return False
        except Exception:
            return True

    def _opencv_preprocess(self, image):
        """Prétraitement OpenCV optionnel pour renforcer le contraste des prix."""
        if cv2 is None:
            return None
        try:
            arr = np.array(image.convert('RGB'))
            bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            gray = clahe.apply(gray)
            blur = cv2.bilateralFilter(gray, 7, 50, 50)
            thresh = cv2.adaptiveThreshold(
                blur,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                35,
                7,
            )
            rgb = cv2.cvtColor(thresh, cv2.COLOR_GRAY2RGB)
            return Image.fromarray(rgb)
        except Exception:
            return None

    def _tesseract_scan_prices(self, image):
        """Ajoute une passe Tesseract focalisée sur les chiffres pour repêcher des prix manqués."""
        if pytesseract is None:
            return []
        try:
            gray = image.convert('L')
            gray = ImageEnhance.Contrast(gray).enhance(1.9)
            data = pytesseract.image_to_data(
                gray,
                config='--psm 6 -c tessedit_char_whitelist=0123456789$lbkg.,/',
                output_type=pytesseract.Output.DICT
            )
            elements = []
            n = len(data['text'])
            for i in range(n):
                text = str(data['text'][i]).strip()
                if not text:
                    continue
                conf = float(data['conf'][i])
                if conf < 60:
                    continue
                x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
                elements.append({
                    'text': text,
                    'score': conf / 100.0,
                    'x': x + w / 2,
                    'y': y + h / 2,
                    'width': w,
                    'height': h,
                    'x_min': x,
                    'x_max': x + w,
                    'y_min': y,
                    'y_max': y + h,
                    'source': 'tesseract'
                })
            return elements
        except Exception:
            return []

    def _is_valid_product_name(self, name: str) -> bool:
        """Filtre les produits invalides (trop courts, trop numériques, anglais)."""
        name_l = name.lower()
        if len(name_l) < 3:
            return False
        # Rejeter si >40% de chiffres
        digits = sum(ch.isdigit() for ch in name_l)
        if digits > len(name_l) * 0.4:
            return False
        # Rejeter s'il contient des mots anglais courants
        if any(mot in name_l for mot in MOTS_ANGLAIS):
            return False
        return True
    
    def extract_from_page(self, image, page_num):
        """Extrait les produits et prix d'une page"""
        # Préparer une seule variante (plus rapide) avec léger upscale/contraste
        base = image.convert('RGB')
        max_size = self.max_size
        max_dim = max(base.width, base.height)
        if max_dim < 2400:
            scale = min(1.35, max_size / max_dim)
            new_size = (int(base.width * scale), int(base.height * scale))
            base = base.resize(new_size, Image.LANCZOS)
        elif max_dim > max_size:
            ratio = max_size / max_dim
            new_size = (int(base.width * ratio), int(base.height * ratio))
            base = base.resize(new_size, Image.LANCZOS)

        base = ImageEnhance.Contrast(base).enhance(1.35)
        variants = [('base', base)]
        if self.use_double_variant:
            enh = ImageEnhance.Contrast(base).enhance(1.15)
            enh = ImageEnhance.Sharpness(enh).enhance(1.1)
            variants.append(('enh', enh))
            added_cv = False
            if cv2 is not None:
                cv_var = self._opencv_preprocess(base)
                if cv_var is not None:
                    variants.append(('cv', cv_var))
                    added_cv = True
            # Variante zoom seulement si aucune variante cv n'a été ajoutée (pour limiter le coût)
            if not added_cv:
                zoom_factor = 1.25 if max_dim * 1.25 <= self.max_size * 1.05 else 1.12
                zoom = base.resize((int(base.width * zoom_factor), int(base.height * zoom_factor)), Image.LANCZOS)
                zoom = ImageEnhance.Contrast(zoom).enhance(1.45)
                variants.append(('zoom', zoom))

        elements_best = {}
        for tag, img in variants:
            temp_path = f'/tmp/ocr_page_{page_num}_{tag}.png'
            img.save(temp_path)

            result = self._run_ocr(temp_path)
            if not result:
                continue
            
            # Handle result format
            ocr_data = result[0] if isinstance(result, list) else []
            if not ocr_data:
                continue
            
            # Extraction depuis le nouveau format de résultat PaddleOCR
            texts = []
            scores = []
            polys = []
            for line in ocr_data:
                if line and len(line) >= 2:
                    polys.append(line[0])  # Coordonnées du polygone
                    texts.append(line[1][0])  # Texte
                    scores.append(line[1][1])  # Score de confiance

            if self.debug_prices:
                print(f"--- Variant {tag} raw texts ---")
                for t, s in zip(texts, scores):
                    print(f"  '{t}' ({s:.2f})")

            for i, (text, score) in enumerate(zip(texts, scores)):
                if score <= 0.5 or not str(text).strip():
                    continue
                if i < len(polys):
                    poly = polys[i]
                    y_pos = sum(p[1] for p in poly) / len(poly)
                    x_pos = sum(p[0] for p in poly) / len(poly)
                    y_min = min(p[1] for p in poly)
                    y_max = max(p[1] for p in poly)
                    x_min = min(p[0] for p in poly)
                    x_max = max(p[0] for p in poly)
                    h = y_max - y_min
                    w = x_max - x_min
                else:
                    y_pos = i * 10
                    x_pos = 0
                    y_min = y_pos - 5
                    y_max = y_pos + 5
                    x_min = 0
                    x_max = 10
                    h = 10
                    w = 10
                key = (str(text).strip().lower(), round(x_pos/5), round(y_pos/5))
                if key not in elements_best or score > elements_best[key]['score']:
                    elements_best[key] = {
                        'text': str(text).strip(),
                        'score': float(score),
                        'y': y_pos,
                        'x': x_pos,
                        'height': h,
                        'width': w,
                        'y_min': y_min,
                        'y_max': y_max,
                        'x_min': x_min,
                        'x_max': x_max
                    }

        tess_elements = self._tesseract_scan_prices(base)
        elements = list(elements_best.values()) + tess_elements

        # Extraire les produits avec prix
        products = self._match_products_with_prices(elements, page_num)
        
        return products
    
    def _match_products_with_prices(self, elements, page_num):
        """Associe les produits FR aux prix vente (ignore prix réguliers)"""
        products = []
        
        # Patterns de prix
        price_patterns = [
            r'^\$?\s*(\d+)\s*[.,]\s*(\d{2})(?:\s*/\s*(lb|kg|k))?$',  # 4.99 ou 4,99/lb
            r'^\$?\s*(\d+)\s*[.,]\s*(\d{2})/(\w+)$',  # 11,00/kg
            r'^\$?\s*(\d+)\s+(\d{2})(?:\s*/\s*(lb|kg|k))?$',  # 4 99 ou 4 99/lb (prix graphiques espacés)
            r'^\$?\s*(\d+)\s*[.,]\s*(\d{2})\s*(lb|kg|k)$',  # 4,99 lb (sans /)
            r'^\$?\s*(\d+)\s+(\d{2})\s*(lb|kg|k)$',  # 4 99 lb (sans /)
        ]
        
        # Identifier les prix
        price_elements = []
        for elem in elements:
            text = elem['text']
            for pattern in price_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    try:
                        dollars = match.group(1)
                        cents = match.group(2)
                        price = float(f"{dollars}.{cents}")
                        if 0.50 <= price <= 60:  # Prix raisonnable (cap pour éviter textes descriptifs)
                            unit = match.group(3) if match.lastindex >= 3 else None
                            price_elements.append({
                                **elem,
                                'price': price,
                                'unit': unit
                            })
                    except:
                        pass
                    break
            
            # Chercher aussi les prix séparés (ex: "4" suivi de "99")
            # Capturer les prix éclatés (ex: "4" puis "66")
            if re.match(r'^\d{1,2}$', text):
                price_elements.append({**elem, 'partial_price': int(text), 'is_dollars': True})
            
            if re.match(r'^\d{2}$', text):
                val = int(text)
                if val < 100:
                    price_elements.append({**elem, 'partial_price': val, 'is_cents': True})
        
        # Identifier les produits français
        product_elements = []
        for elem in elements:
            text = elem['text'].lower()
            
            # Ignorer les textes anglais
            if any(mot in text for mot in MOTS_ANGLAIS):
                continue
            
            # Chercher des mots-clés français
            for keyword, category in PRODUITS_FRANCAIS.items():
                if keyword in text:
                    product_elements.append({
                        **elem,
                        'keyword': keyword,
                        'category': category,
                        'product_name': self._clean_product_name(elem['text'])
                    })
                    break
        
        # Associer produits et prix par proximité verticale
        used_prices = set()

        # Fusionner dollars+cents séparés
        merged_prices = []
        partial_dollars = [p for p in price_elements if p.get('is_dollars')]
        partial_cents = [p for p in price_elements if p.get('is_cents')]
        for d in partial_dollars:
            best = None
            best_dist = float('inf')
            for c in partial_cents:
                # Avoid merging with self (same coordinates)
                if abs(d['x'] - c['x']) < 1 and abs(d['y'] - c['y']) < 1:
                    continue

                dy = abs(d['y'] - c['y'])
                dx = abs(d['x'] - c['x'])
                dist = dy + dx * 0.3
                if dy < 180 and dist < best_dist:
                    best_dist = dist
                    best = c
            if best:
                price = float(f"{d['partial_price']}.{best['partial_price']:02d}")
                merged_prices.append({
                    'text': f"{d['partial_price']}.{best['partial_price']:02d}",
                    'price': price,
                    'unit': None,
                    'y': (d['y'] + best['y']) / 2,
                    'x': (d['x'] + best['x']) / 2,
                    'height': (d.get('height',10) + best.get('height',10)) / 2,
                    'score': min(d['score'], best['score'])
                })

        price_elements = [p for p in price_elements if 'price' in p] + merged_prices

        if self.debug_prices:
            print(f"  Prix candidats: {len(price_elements)}")
            for p in price_elements[:30]:
                unit = f"/{p.get('unit')}" if p.get('unit') else ''
                print(f"    {p['price']}{unit} @ ({int(p['x'])},{int(p['y'])}) h={int(p.get('height',0))} s={p.get('score',0):.2f}")
        
        for prod in product_elements:
            best_price = None
            best_score = float('inf')
            
            for i, price in enumerate(price_elements):
                if i in used_prices:
                    continue
                
                if 'price' not in price:
                    continue
                
                y_dist = abs(prod['y'] - price['y'])
                x_dist = abs(prod['x'] - price['x'])
                if y_dist > 260:
                    continue

                height = price.get('height', 12)
                width = price.get('width', 12)

                # Bonus si les boîtes se chevauchent verticalement (souvent prix à côté du nom)
                overlap_bonus = 0
                if 'y_min' in price and 'y_min' in prod:
                    overlap = min(prod['y_max'], price['y_max']) - max(prod['y_min'], price['y_min'])
                    if overlap > 0:
                        overlap_bonus = -6 * (overlap / max(price.get('height', 1), 1))

                # Pénalité si le prix est nettement au-dessus du nom (cas rares dans un flyer)
                vertical_penalty = 0
                if prod['y'] + 0.2 * prod.get('height', 12) < price.get('y_min', price['y']) - height * 0.2:
                    vertical_penalty = 6

                unit_penalty = 4 if price.get('unit') == 'kg' else 0
                price_bias = price['price'] * 0.35  # favorise un prix plus bas quand la proximité est proche

                score = (
                    y_dist * 0.85
                    + x_dist * 0.28
                    - min(height, 80) * 0.6
                    + overlap_bonus
                    + vertical_penalty
                    + unit_penalty
                    + price_bias
                )

                if score < best_score - 3:
                    best_score = score
                    best_price = (i, price)
                elif abs(score - best_score) <= 3 and best_price:
                    # En cas d'égalité, privilégier le prix le plus bas puis le plus proche en y
                    current_best_price = best_price[1]['price']
                    if price['price'] < current_best_price - 0.01:
                        best_score = score
                        best_price = (i, price)
                    elif y_dist < abs(prod['y'] - best_price[1]['y']) and price['price'] <= current_best_price + 0.2:
                        best_score = score
                        best_price = (i, price)
            
            if best_price:
                i, price = best_price
                used_prices.add(i)
                
                clean_name = prod['product_name']
                if self._is_valid_product_name(clean_name):
                    products.append({
                        'name': clean_name,
                        'category': prod['category'],
                        'price': price['price'],
                        'unit': price.get('unit'),
                        'page': page_num,
                        'confidence': min(prod['score'], price['score'])
                    })
        
        return products
    
    def _clean_product_name(self, text):
        """Nettoie un nom de produit"""
        # Enlever les caractères spéciaux
        clean = re.sub(r'[^\w\sàâäéèêëïîôùûüçœæ\'-]', ' ', text)
        clean = re.sub(r'\s+', ' ', clean).strip()
        
        # Capitaliser
        clean = clean.title()
        
        # Limiter la longueur
        if len(clean) > 60:
            clean = clean[:57] + '...'
        
        return clean
    
    def extract_from_pdf(self, pdf_path):
        """Extrait tous les produits d'un PDF"""
        print(f"\n{'='*60}")
        print(f"Traitement: {os.path.basename(pdf_path)}")
        print(f"{'='*60}")
        
        # Lecture page par page pour limiter la mémoire
        try:
            info = pdfinfo_from_path(pdf_path)
            page_count = info.get('Pages', 0) or info.get('pages', 0) or 0
        except Exception as e:
            print(f"Erreur pdfinfo: {e}")
            page_count = 0

        if page_count == 0:
            print("Impossible de déterminer le nombre de pages")
            return []

        all_products = []

        for page_num in range(1, page_count + 1):
            print(f"  Page {page_num}/{page_count}...", end=" ", flush=True)
            try:
                images = convert_from_path(pdf_path, dpi=self.dpi, first_page=page_num, last_page=page_num)
                if not images:
                    print("pas d'image")
                    continue
                image = images[0]

                # Pré-filtrage rapide : si pas de prix visibles, on skip
                if not self._page_has_price_fast(image):
                    print("skip (aucun prix détecté en précheck)")
                    continue
                products = self.extract_from_page(image, page_num)
                all_products.extend(products)
                print(f"{len(products)} produits")
            except Exception as e:
                print(f"Erreur: {e}")
        
        # Dédupliquer par nom
        unique = {}
        for prod in all_products:
            key = prod['name'].lower()
            if key not in unique or prod['confidence'] > unique[key]['confidence']:
                unique[key] = prod
        
        final_products = list(unique.values())
        print(f"\nTotal: {len(final_products)} produits uniques")
        
        return final_products


def process_all_flyers(flyers_dir, output_dir):
    """Traite tous les flyers"""
    os.makedirs(output_dir, exist_ok=True)
    
    extractor = PaddleOCRExtractor()
    results = {}
    
    for filename in sorted(os.listdir(flyers_dir)):
        if not filename.endswith('.pdf'):
            continue
        
        retailer = filename.split('_')[0]
        pdf_path = os.path.join(flyers_dir, filename)
        
        products = extractor.extract_from_pdf(pdf_path)
        
        result = {
            'retailer': retailer,
            'source_file': filename,
            'extraction_date': datetime.now().isoformat(),
            'method': 'paddleocr_french',
            'total_products': len(products),
            'products': products
        }
        
        output_file = os.path.join(output_dir, filename.replace('.pdf', '_paddle.json'))
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        
        results[retailer] = {
            'products': len(products),
            'output_file': output_file
        }
        
        print(f"✓ Sauvegardé: {output_file}")
    
    return results


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    flyers_dir = os.path.join(base_dir, 'data', 'flyers')
    output_dir = os.path.join(base_dir, 'data', 'output')
    
    print("="*60)
    print("OCR PaddleOCR - Extraction produits français avec prix")
    print("="*60)
    
    results = process_all_flyers(flyers_dir, output_dir)
    
    print("\n" + "="*60)
    print("RÉSUMÉ FINAL")
    print("="*60)
    
    total = 0
    for retailer, info in sorted(results.items()):
        print(f"  {retailer}: {info['products']} produits")
        total += info['products']
    
    print(f"\n  TOTAL: {total} produits")
    print("="*60)


if __name__ == '__main__':
    main()
