import base64
import os
import json
import requests
from io import BytesIO

class LLMOCRExtractor:
    def __init__(self, provider="mistral", api_key=None, model=None):
        self.provider = provider
        self.api_key = api_key or os.getenv(f"{provider.upper()}_API_KEY")
        
        if not self.api_key:
            print(f"⚠️  Attention: Aucune clé API trouvée pour {provider.upper()}.")
            print(f"Veuillez définir {provider.upper()}_API_KEY dans votre fichier .env")
        
        # Définition des modèles par défaut
        if not model:
            if provider == "openai":
                self.model = "gpt-4o"
            elif provider == "mistral":
                self.model = "pixtral-large-latest" # Modèle vision le plus performant de Mistral
            elif provider == "anthropic":
                self.model = "claude-3-5-sonnet-20241022"
        else:
            self.model = model

    def encode_image(self, image):
        """Convertit une image PIL en base64"""
        if image.mode != 'RGB':
            image = image.convert('RGB')
        buffered = BytesIO()
        image.save(buffered, format="JPEG", quality=85)
        return base64.b64encode(buffered.getvalue()).decode('utf-8')

    def extract_from_page(self, image, page_num=1, ocr_text=None):
        """Envoie l'image au LLM pour extraction"""
        base64_image = self.encode_image(image)
        
        ocr_context = ""
        if ocr_text:
            ocr_context = f"\n\nVoici le texte brut détecté par un moteur OCR sur cette page. Utilise-le pour corriger l'orthographe des noms de produits, mais fie-toi à l'image pour les prix et les associations :\n{ocr_text}\n"

        system_prompt = f"""Tu es un assistant expert en extraction de données de circulaires d'épicerie.
        Ta tâche est d'extraire la liste des produits en promotion sur cette page.
        {ocr_context}
        RÈGLES IMPORTANTES:
        1. PRIX: Cherche le PRIX PROMOTIONNEL principal. C'est souvent le plus gros chiffre (ex: 4.94$).
        2. UNITÉS: C'est CRITIQUE. Regarde attentivement les petits caractères à côté du prix.
           - "lb" ou "livre" -> unit: "lb"
           - "kg" ou "kilo" -> unit: "kg"
           - "/100g" -> unit: "100g"
           - "ch", "ea", "un", "emb" ou rien -> unit: null (prix à l'unité)
        3. PRIORITÉ D'AFFICHAGE: Au Québec, pour la viande et les fruits/légumes, le prix en gros caractères est souvent à la LIVRE (lb). Le prix au kg est souvent en plus petit.
           - Exemple: Si tu vois "9.99" en gros et "22.02/kg" en petit, le prix est 9.99 et l'unité est "lb".
        4. OFFRES MULTIPLES: Pour "2 pour X$", calcule le prix unitaire si possible.
        5. NOM DU PRODUIT: Extrais le nom complet. Utilise le texte OCR fourni pour corriger l'orthographe (ex: "Boeuf" au lieu de "Boef").
        6. CATÉGORIE: (Viande, Fruits, Légumes, Épicerie, Produits Laitiers, Surgelés, Poisson, Alcool).
        
        FORMAT DE SORTIE:
        Retourne UNIQUEMENT un JSON valide (pas de markdown ```json ... ```).
        Une liste d'objets avec ces clés:
        - "name": str (Nom du produit en français)
        - "price": float (Le prix numérique, ex: 4.99)
        - "unit": str or null (L'unité si applicable: "lb", "kg", "ch" pour chaque, ou null)
        - "category": str (La catégorie)
        - "confidence": float (Ta certitude entre 0 et 1)
        """

        if self.provider == "openai":
            return self._call_openai(base64_image, system_prompt)
        elif self.provider == "mistral":
            return self._call_mistral(base64_image, system_prompt)
        elif self.provider == "anthropic":
            return self._call_anthropic(base64_image, system_prompt)
        else:
            raise ValueError(f"Provider {self.provider} non supporté")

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
            "temperature": 0.1,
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

    def _call_openai(self, base64_image, system_prompt):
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
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_image}"
                            }
                        }
                    ]
                }
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"}
        }

        try:
            response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
            content = result['choices'][0]['message']['content']
            return self._parse_json(content)
        except Exception as e:
            print(f"Erreur OpenAI: {e}")
            if 'response' in locals():
                print(response.text)
            return []

    def _parse_json(self, content):
        try:
            # Nettoyage basique si le modèle renvoie du markdown
            content = content.replace("```json", "").replace("```", "").strip()
            data = json.loads(content)
            
            # Gérer si le modèle retourne un objet {"products": [...]} ou juste la liste [...]
            if isinstance(data, dict):
                for key in data:
                    if isinstance(data[key], list):
                        return data[key]
                return [] # Fallback si structure inconnue
            elif isinstance(data, list):
                return data
            return []
        except json.JSONDecodeError:
            print("Erreur de décodage JSON du LLM")
            print(content)
            return []
