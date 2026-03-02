import base64
import os
import json
import requests
from io import BytesIO
from PIL import Image


class ModerationError(Exception):
    """Exception levée quand OpenAI refuse une requête pour des raisons de modération"""
    pass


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
                self.model = "gpt-5.2"
            elif provider == "mistral":
                self.model = "mistral-large-2512"
            elif provider == "anthropic":
                self.model = "claude-sonnet-4-5-20250929"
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
        base64_image = self.encode_image(image, max_size=1536)

        system_prompt = f"""Tu es un assistant expert en inventaire d'épicerie.
Ta tâche est d'extraire les données produit de cette image pour une base de données structurée.

CONTEXTE: {context_str}

RÈGLES D'EXTRACTION STRICTES:

1. "name": Nom du produit en FRANÇAIS (Marque + Type).
   - ⚠️ EXCLURE L'ORIGINE/PROVENANCE (Ne pas mettre "États-Unis", "Mexique", "Canada", etc.).
   - Ex: "Raisins verts sans pépins" (ET NON "Raisins verts d'Afrique du Sud").
   - Ex: "Oranges Cara Cara" (ET NON "Oranges Cara Cara USA").

2. "price": Le PRIX PROMO (le plus gros prix affiché). Float.
   - Pour la viande/fruits au poids (ex: /lb): Prends le prix unitaire ($/lb) affiché en gros, PAS le prix total sur l'étiquette autocollante.

3. "regular_price": Le PRIX RÉGULIER (plus petit).
   - Cherche "reg", "cour", "ref" ou "save X$" (calculer prix + save).
   - Si '2 pour 5$', et reg price unitaire est 3.99, mettre 3.99.

4. "unit": Quantité/Unité (ex: /lb, /kg, 227g, 2L, sac 3lb).
   - Capturer la quantité précise si affichée.

5. "category": Catégorie (Fruits, Légumes, Viande, Épicerie, etc).

Réponds UNIQUEMENT en JSON. Si un champ est introuvable, mets null.
"""

        try:
            result = self._call_llm(base64_image, system_prompt)
        except ModerationError:
            print("    ⚠️  ModerationError/Refusal détecté. Tentative avec prompt simplifié...")
            minimal_prompt = "Transcribe the grocery product info (name in French, price, regular price) from this image into JSON."
            try:
                result = self._call_llm(base64_image, minimal_prompt)
            except ModerationError:
                print("    ❌  Échec définitif sur ce produit (Refus persistant).")
                return None

        # Si échec (vide ou dict incomplet), retry avec image améliorée
        if not result or result == [] or (isinstance(result, dict) and not result.get('name')):
            if retry_on_refusal:
                # print("    ⚠️  Extraction incomplète, retry avec image améliorée...")
                enhanced_image = self._enhance_image(image)
                base64_enhanced = self.encode_image(enhanced_image, max_size=1536)
                try:
                    result = self._call_llm(base64_enhanced, system_prompt)
                except ModerationError:
                    return None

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

    def _call_llm(self, base64_image, system_prompt, max_tokens=1000, temperature=0.1):
        if self.provider == "openai":
            return self._call_openai(base64_image, system_prompt, max_tokens=max_tokens, temperature=temperature)
        elif self.provider == "mistral":
            return self._call_mistral(base64_image, system_prompt, max_tokens=max_tokens, temperature=temperature)
        elif self.provider == "anthropic":
            return self._call_anthropic(base64_image, system_prompt, temperature=temperature)
        else:
            raise ValueError(f"Provider {self.provider} non supporté")
            
    # Legacy method kept for backward compatibility if needed, but unused in new flow
    def extract_from_page(self, image, page_num=1, ocr_text=None):
        return [] 




    def _call_anthropic(self, base64_image, system_prompt, max_tokens=2000, temperature=0.1):
        """
        Appel API Anthropic (Claude) pour analyse d'image

        Note: Claude n'a PAS de restrictions de modération sur les images de nourriture,
        contrairement à OpenAI. Idéal pour circulaires avec viandes/poissons.
        """
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": base64_image
                            }
                        },
                        {
                            "type": "text",
                            "text": system_prompt
                        }
                    ]
                }
            ]
        }

        import time as _time
        max_retries = 15
        attempt = 0
        while True:
            attempt += 1
            try:
                response = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload)
                if response.status_code in (429, 529):
                    if attempt >= max_retries:
                        label = "429 rate limit" if response.status_code == 429 else "529 overloaded"
                        print(f"❌ Anthropic {label} après {attempt} tentatives — abandon.")
                        return {}
                    wait = min(2 ** (attempt - 1) * 5, 120)
                    label = "429 rate limit" if response.status_code == 429 else "529 overloaded"
                    print(f"⏳ Anthropic {label} — attente {wait}s (tentative {attempt}/{max_retries})")
                    _time.sleep(wait)
                    continue
                response.raise_for_status()
                result = response.json()
                content = result['content'][0]['text']
                return self._parse_json(content)
            except requests.exceptions.RequestException as e:
                if 'response' in locals() and hasattr(response, 'status_code') and response.status_code in (429, 529):
                    continue
                print(f"❌ Erreur réseau Anthropic: {e}")
                if 'response' in locals():
                    print(f"   Détails: {response.text}")
                return {}
            except Exception as e:
                print(f"❌ Erreur Anthropic: {e}")
                return {}

    def _call_mistral(self, base64_image, system_prompt, max_tokens=1000, temperature=0.1):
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
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"}
        }

        import time as _time
        max_retries = 15
        attempt = 0
        while True:
            attempt += 1
            try:
                response = requests.post("https://api.mistral.ai/v1/chat/completions", headers=headers, json=payload)
                if response.status_code == 429:
                    if attempt >= max_retries:
                        body = response.text[:300] if response.text else "(empty)"
                        print(f"❌ Mistral 429 après {attempt} tentatives — abandon. Réponse: {body}")
                        return []
                    wait = min(2 ** (attempt - 1) * 5, 120)
                    body = response.text[:200] if response.text else "(empty)"
                    print(f"⏳ Mistral 429 rate limit — attente {wait}s (tentative {attempt}/{max_retries}) — {body}")
                    _time.sleep(wait)
                    continue
                response.raise_for_status()
                result = response.json()
                content = result['choices'][0]['message']['content']
                return self._parse_json(content)
            except requests.exceptions.RequestException as e:
                if 'response' in locals() and hasattr(response, 'status_code') and response.status_code == 429:
                    continue
                print(f"❌ Erreur réseau Mistral: {e}")
                if 'response' in locals():
                    print(f"   Détails: {response.text}")
                return []
            except Exception as e:
                print(f"❌ Erreur Mistral: {e}")
                return []

    def _call_openai(self, base64_image, system_prompt, max_tokens=1000, temperature=0.1):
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
            "temperature": temperature,
            "max_completion_tokens": max_tokens
        }

        import time as _time
        max_retries = 15
        attempt = 0
        while True:
            attempt += 1
            try:
                response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
                if response.status_code == 429:
                    if attempt >= max_retries:
                        print(f"❌ OpenAI 429 après {attempt} tentatives — abandon.")
                        return []
                    wait = min(2 ** (attempt - 1) * 5, 120)
                    print(f"⏳ OpenAI 429 rate limit — attente {wait}s (tentative {attempt}/{max_retries})")
                    _time.sleep(wait)
                    continue
                response.raise_for_status()
                result = response.json()
                content = result['choices'][0]['message'].get('content')

                # Gérer le cas où GPT refuse de répondre - LEVER ModerationError
                if content is None:
                    refusal = result['choices'][0]['message'].get('refusal', 'Unknown refusal')
                    raise ModerationError(f"OpenAI refused: {refusal}")

                return self._parse_json(content)
            except ModerationError:
                # ModerationError - lever pour retry infini
                raise
            except requests.exceptions.RequestException as e:
                if 'response' in locals() and hasattr(response, 'status_code') and response.status_code == 429:
                    continue
                # Erreur réseau - afficher et retourner vide (pas de retry infini)
                print(f"❌ Erreur réseau OpenAI: {e}")
                return {}
            except Exception as e:
                # Autre erreur - afficher et retourner vide (pas de retry infini)
                print(f"❌ Erreur OpenAI: {e}")
                return {}

    def _parse_json(self, content):
        # Détecter les messages de refus AVANT de parser le JSON
        refusal_keywords = [
            "i'm sorry",
            "i cannot",
            "i'm unable",
            "i am unable",
            "can't assist",
            "cannot assist",
            "i apologize",
            "je suis désolé",
            "je ne peux pas",
            "unable to extract",
            "unable to analyze"
        ]

        content_lower = content.lower()
        for keyword in refusal_keywords:
            if keyword in content_lower:
                # REFUS = ModerationError → RETRY INFINI
                raise ModerationError(f"OpenAI refused: {content[:200]}")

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

            # Si le parsing échoue complètement, afficher le contenu
            print(content)

            # Retourner un objet vide plutôt que lever une exception
            # L'étape gérera ce cas en remplissant avec N/A
            return {}
