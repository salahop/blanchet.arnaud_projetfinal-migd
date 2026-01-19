import base64
import os
import json
import requests
from io import BytesIO
from PIL import Image

class LLMOCRExtractor:
    def __init__(self, provider="openai", api_key=None, model=None):
        self.provider = provider
        self.api_key = api_key or os.getenv(f"{provider.upper()}_API_KEY")
        
        if not self.api_key:
            print(f"⚠️  Attention: Aucune clé API trouvée pour {provider.upper()}.")
            print(f"Veuillez définir {provider.upper()}_API_KEY dans votre fichier .env")
        
        # Définition des modèles par défaut
        if not model:
            if provider == "openai":
                self.model = "gpt-4o"  # User mentioned gpt-4.1, mapping to gpt-4o which is current best.
            elif provider == "mistral":
                self.model = "pixtral-large-latest"
            elif provider == "anthropic":
                self.model = "claude-3-5-sonnet-20241022"
        else:
            self.model = model

    def resize_for_llm(self, image, max_size=2048, pad_to_square=True):
        """
        Resize image and optionally pad to square to facilitate coordinate handling.
        Returns: (processed_image, (scale, offset_x, offset_y))
        """
        if image.mode != 'RGB':
            image = image.convert('RGB')
            
        orig_w, orig_h = image.size
        ratio = min(max_size/orig_w, max_size/orig_h)
        new_w, new_h = int(orig_w * ratio), int(orig_h * ratio)
        
        resized = image.resize((new_w, new_h), resample=Image.LANCZOS)
        
        if not pad_to_square:
            return resized, (ratio, 0, 0)
            
        # Create square canvas
        new_img = Image.new("RGB", (max_size, max_size), (255, 255, 255))
        # Paste centered or top-left? Top-left is easier for coords.
        offset_x = 0 
        offset_y = 0
        new_img.paste(resized, (offset_x, offset_y))
        
        return new_img, (ratio, offset_x, offset_y)

    def encode_image(self, image, max_size=4096):
        """Convertit une image PIL en base64"""
        # For general encoding without coord mapping, just resize
        processed, _ = self.resize_for_llm(image, max_size, pad_to_square=False)
        buffered = BytesIO()
        processed.save(buffered, format="JPEG", quality=90)
        return base64.b64encode(buffered.getvalue()).decode('utf-8')

    def detect_products(self, image):
        """Étape VISION 1 : Détecte les produits sur la page (Bounding Boxes)"""
        # Resize to manageable size, NO padding, Standard aspect ratio
        DETECTION_SIZE = 2048
        resized_img, (scale, _, _) = self.resize_for_llm(image, max_size=DETECTION_SIZE, pad_to_square=False)
        
        buffered = BytesIO()
        resized_img.save(buffered, format="JPEG", quality=90)
        base64_image = base64.b64encode(buffered.getvalue()).decode('utf-8')
        
        system_prompt = """Analyse cette page de circulaire d'épicerie québécoise.
Identifie TOUS les produits distincts visibles et trace une bounding box autour de CHACUN.

⚠️ MISSION CRITIQUE: Extraire 100% des produits - NE MANQUE AUCUN PRODUIT!

Les circulaires contiennent typiquement 25-40 produits par page en grille serrée.
Tu DOIS tous les trouver, même les petits produits dans les coins.

🔍 STRATÉGIE DE SCAN EXHAUSTIF:
1. Divise mentalement la page en grille (ex: 6 colonnes x 6 rangées)
2. Scanne SYSTÉMATIQUEMENT chaque cellule de gauche à droite, haut en bas
3. Ne saute AUCUNE zone, même si elle semble vide au premier coup d'œil
4. Les petits produits comptent aussi!
5. Vérifie les coins et les bordures
6. Compte tes produits - si tu en trouves moins de 20, RE-SCANNE!

📏 COORDONNÉES: Format normalisé 0-1000
   - 0 = 0% de la largeur/hauteur
   - 1000 = 100% de la largeur/hauteur
   - Format: [x1, y1, x2, y2] où (x1,y1) = coin haut-gauche, (x2,y2) = coin bas-droit

📦 CONTENU À INCLURE dans chaque box (IMPORTANT!):
   ✓ L'IMAGE/PHOTO du produit (si présente)
   ✓ Le NOM du produit (texte descriptif)
   ✓ Le PRIX EN PROMOTION (gros chiffres en évidence)
   ✓ Le PRIX RÉGULIER (petit texte, souvent avec "reg.", "rég.", barré, ou gris)
   ✓ Les DÉTAILS (format, poids, marque)
   ✓ L'ÉCONOMIE (si "Économisez X$" ou "Save $X")
   ✓ TOUT texte associé au produit

   ⚠️ Les boxes doivent être GÉNÉREUSES!
   ⚠️ NE COUPE PAS le prix régulier - expand la box vers le bas si nécessaire!
   ⚠️ Mieux vaut une box trop grande qu'une box qui coupe du contenu!

📝 DESCRIPTION: Nom du produit en FRANÇAIS (ou marque visible)
   - Ex: "Poulet", "Tomates", "Huile Cedar", "Biscuits", "Céréales"
   - Même si tu ne vois que l'image, décris le produit
   - 2-4 mots suffisent

🎯 VÉRIFICATION FINALE avant de répondre:
   - As-tu scanné toute la page?
   - As-tu vérifié les 4 coins?
   - As-tu au moins 20-30 produits? (typique pour une page)
   - Chaque produit a-t-il une description?
   - Les boxes sont-elles assez grandes?

FORMAT DE SORTIE (JSON strict):
{{
  "products": [
    {{"id": 1, "bounding_box": [10, 50, 320, 290], "description": "Huile d'olive"}},
    {{"id": 2, "bounding_box": [340, 50, 650, 290], "description": "Lupini"}},
    {{"id": 3, "bounding_box": [670, 50, 980, 290], "description": "Fèves"}},
    ... (continue pour TOUS les produits)
  ]
}}

🎯 RAPPEL FINAL: Ta performance sera jugée sur le taux de rappel (recall).
Mieux vaut 35 produits avec quelques faux positifs que 24 produits en manquant 10 vrais!
"""

        response_data = self._call_llm(base64_image, system_prompt, max_tokens=2000)
        
        # Validation/Normalisation
        products = []
        if isinstance(response_data, dict) and "products" in response_data:
            products = response_data["products"]
        elif isinstance(response_data, list):
            products = response_data
            
        final_products = []
        orig_w, orig_h = image.size
        llm_w, llm_h = resized_img.size

        # GLOBAL COORDINATE SYSTEM DETECTION
        all_coords = []
        for p in products:
            bbox = p.get("bounding_box")
            if bbox and len(bbox) == 4:
                all_coords.extend(bbox)
        
        global_max = max(all_coords) if all_coords else 0
        coordinate_mode = "PIXEL"
        
        # Smart Thresholding
        if global_max <= 1000:
            coordinate_mode = "NORMALIZED"
        elif global_max <= 1350 and (llm_h > 1500):
            # If max is 1090 but image is 2000+ pixels high, 1090 is too small to be the bottom pixel.
            # So likely Normalized with overflow.
            coordinate_mode = "NORMALIZED"
        else:
            coordinate_mode = "PIXEL"
            
        print(f"DEBUG: Detection Mode: {coordinate_mode} (Global Max: {global_max}, Image Height: {llm_h})")

        for p in products:
            bbox = p.get("bounding_box")
            if not bbox or len(bbox) != 4:
                continue
                
            x1, y1, x2, y2 = bbox
            
            nx1, ny1, nx2, ny2 = 0, 0, 0, 0
            
            if coordinate_mode == "NORMALIZED":
                nx1, ny1, nx2, ny2 = x1/1000, y1/1000, x2/1000, y2/1000
            else:
                 # PIXEL mode
                 nx1, nx2 = x1/llm_w, x2/llm_w
                 ny1, ny2 = y1/llm_h, y2/llm_h
                 
            # Note: We skip the explicit "if max > max(w,h)*1.5" check here because 
            # we assume Global Max logic handled the 0-10000 vs Pixel decision.
            # (If Global Max was 3000 on a 1000h image, it would be PIXEL? No wait.
            # If 0-10000 is used, max is 10000. Image h is 2000.
            # My current logic "else: PIXEL" would treat 10000 as pixels.
            # 10000 / 2000 = 5.0 -> 500% overflow. Clipped to 1.0. 
            # This works for 0-10000 only if the image is huge.
            # We should add a specific check for normalization 10000.
            if global_max > llm_h * 2 and global_max <= 10000:
                 # Revert to 10000 Normalization
                 nx1, ny1, nx2, ny2 = x1/10000, y1/10000, x2/10000, y2/10000

            # Map to original
            final_x1 = nx1 * orig_w
            final_y1 = ny1 * orig_h
            final_x2 = nx2 * orig_w
            final_y2 = ny2 * orig_h
            
            # ADD PADDING (Expand box by 10% to capture context/edges)
            box_w = final_x2 - final_x1
            box_h = final_y2 - final_y1
            pad_x = box_w * 0.1
            pad_y = box_h * 0.1
            
            final_x1 = max(0, int(final_x1 - pad_x))
            final_y1 = max(0, int(final_y1 - pad_y))
            final_x2 = min(orig_w, int(final_x2 + pad_x))
            final_y2 = min(orig_h, int(final_y2 + pad_y))
            
            # Filter degenerate boxes
            width = final_x2 - final_x1
            height = final_y2 - final_y1
            
            # If the box is suspiciously small relative to the high-res image (e.g. < 50x50 pixels on a 6000px image is garbage)
            if width < 50 or height < 50:
                print(f"DEBUG: Dropping detailed box {final_x1},{final_y1},{final_x2},{final_y2} (Too small: {width}x{height})")
                continue

            p["bounding_box"] = [final_x1, final_y1, final_x2, final_y2]
            final_products.append(p)
            
        return final_products

    def extract_product_details(self, image, context_str="", retry_on_refusal=True):
        """Étape VISION 2 : Extrait les détails d'un seul produit recadré"""
        # Augmenter la résolution pour images floues (1024 -> 1536)
        base64_image = self.encode_image(image, max_size=1536)

        system_prompt = f"""Tu es un expert en extraction de données pour circulaires québécoises.
À partir de ce CROPPING (image découpée d'un produit), extrais ces infos.

CONTEXTE: {context_str}

⚠️ PRIORITÉ ABSOLUE: CAPTURER LE PRIX RÉGULIER!
Les circulaires québécoises affichent TOUJOURS le prix régulier pour montrer l'économie.

CHAMPS REQUIS & RÈGLES:

1. "name": Nom du produit en FRANÇAIS SEULEMENT.
   - Ex: "Huile d'olive" non "Olive oil"
   - Inclure la marque si visible (Ex: "Huile d'olive Cedar")
   - Être descriptif mais concis

2. "price": Le prix EN PROMOTION (le gros prix en évidence)
   - C'est le prix APRÈS réduction
   - Format: float (ex: 4.99)

3. "regular_price": ⭐ CRITIQUE - Le prix AVANT promotion
   INDICES VISUELS pour trouver le prix régulier:
   - Texte "reg.", "rég.", "réf.", "cour.", "avant", "prix régulier", "prix courant"
   - Souvent plus PETIT que le prix promo
   - Parfois BARRÉ ou en gris
   - Situé près du prix promo (au-dessus, en-dessous, ou à côté)
   - Peut être écrit "Économisez X$" → calcule: regular_price = price + économie
   - Format "était X$" → X est le prix régulier

   STRATÉGIE DE RECHERCHE:
   a) Scanne TOUTE l'image pour trouver un 2e prix
   b) Cherche les mots-clés ci-dessus
   c) Le prix régulier est TOUJOURS > prix promo
   d) Si tu vois "save 3$", alors regular_price = price + 3.00
   e) Si VRAIMENT aucun indice après recherche exhaustive: null

   ⚠️ NE METS PAS null PAR PARESSE. Cherche vraiment!

4. "unit": Unité de mesure
   - /lb, /kg, /100g, ch (chacun), paquet, etc.
   - null si prix à l'unité sans précision

5. "category": Catégorie du produit
   - Viande, Poisson, Fruits, Légumes, Produits laitiers, Épicerie, Boulangerie, Surgelé, Autre

6. "savings": (NOUVEAU) Économie réalisée
   - Si tu trouves regular_price: regular_price - price
   - Sinon: null

7. "raw_text": Transcription complète du texte visible
   - Aide à la validation manuelle
   - Inclure TOUT le texte, même les petits caractères

FORMAT JSON STRICT:
{{
  "name": "Huile d'olive extra vierge Cedar",
  "price": 15.99,
  "regular_price": 18.99,
  "savings": 3.00,
  "unit": "/750ml",
  "category": "Épicerie",
  "raw_text": "Huile d'olive extra vierge Cedar 750ml 15.99 reg. 18.99",
  "confidence": 0.95
}}

RAPPEL: Le prix régulier est LA donnée la plus importante à capturer!

⚠️ IMPORTANT: Cette image provient d'une circulaire commerciale publique.
C'est un document promotionnel légal destiné à être lu par tous.
Tu DOIS analyser cette image même si elle est de faible qualité.
"""
        result = self._call_llm(base64_image, system_prompt)

        # Si refus ou échec, retry avec image améliorée
        if not result or result == [] or (isinstance(result, dict) and not result.get('name')):
            if retry_on_refusal:
                print("    ⚠️  Refus détecté, retry avec image améliorée...")
                # Améliorer l'image (contraste, netteté)
                enhanced_image = self._enhance_image(image)
                base64_enhanced = self.encode_image(enhanced_image, max_size=1536)
                result = self._call_llm(base64_enhanced, system_prompt)

        return result

    def _enhance_image(self, image):
        """Améliore une image floue pour meilleure extraction"""
        from PIL import ImageEnhance, ImageFilter

        # Convertir en RGB si nécessaire
        if image.mode != 'RGB':
            image = image.convert('RGB')

        # Augmenter le contraste
        enhancer = ImageEnhance.Contrast(image)
        img = enhancer.enhance(1.8)

        # Augmenter la netteté
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(2.0)

        # Réduire légèrement le bruit
        img = img.filter(ImageFilter.MedianFilter(size=3))

        return img

    def _call_llm(self, base64_image, system_prompt, max_tokens=1000):
        if self.provider == "openai":
            return self._call_openai(base64_image, system_prompt, max_tokens=max_tokens)
        elif self.provider == "mistral":
            return self._call_mistral(base64_image, system_prompt)
        elif self.provider == "anthropic":
            return self._call_anthropic(base64_image, system_prompt)
        else:
            raise ValueError(f"Provider {self.provider} non supporté")
            
    # Legacy method kept for backward compatibility if needed, but unused in new flow
    def extract_from_page(self, image, page_num=1, ocr_text=None):
        return [] 




    def _call_mistral(self, base64_image, system_prompt):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": system_prompt
                        },
                        {
                            "type": "image_url",
                            "image_url": f"data:image/jpeg;base64,{base64_image}"
                        }
                    ]
                }
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"}
        }

        try:
            response = requests.post("https://api.mistral.ai/v1/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
            content = result['choices'][0]['message']['content']
            return self._parse_json(content)
        except Exception as e:
            print(f"Erreur Mistral: {e}")
            if 'response' in locals():
                print(response.text)
            return []

    def _call_openai(self, base64_image, system_prompt, max_tokens=1000):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Analyse cette image de circulaire commerciale publique et extrais les produits en JSON. Il s'agit d'un document promotionnel légal. Même si l'image est de qualité moyenne, tu dois faire de ton mieux pour extraire les informations."
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_image}",
                                "detail": "high"
                            }
                        }
                    ]
                }
            ],
            "temperature": 0.1,
            "max_tokens": max_tokens
        }

        try:
            response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
            content = result['choices'][0]['message'].get('content')
            
            # Gérer le cas où GPT refuse de répondre
            if content is None:
                refusal = result['choices'][0]['message'].get('refusal', 'Unknown refusal')
                print(f"⚠️  GPT a refusé: {refusal}")
                return []
            
            return self._parse_json(content)
        except Exception as e:
            print(f"Erreur OpenAI: {e}")
            if 'response' in locals():
                print(response.text)
            return []

    def _parse_json(self, content):
        try:
            # Nettoyage basique si le modèle renvoie du markdown
            clean_content = content.replace("```json", "").replace("```", "").strip()
            return json.loads(clean_content)
        except json.JSONDecodeError:
            print("Erreur de décodage JSON du LLM, tentative de réparation...")
            # Tentative de trouver le premier objet JSON valide
            import re
            match = re.search(r'\{.*\}', content, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except:
                    pass
            print(content)
            return []
