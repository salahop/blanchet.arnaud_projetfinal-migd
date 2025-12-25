"""
Product Dictionary and Name Matching
Helps identify product names from OCR text using fuzzy matching and common product patterns
"""

from difflib import SequenceMatcher
import re

# Common Quebec/Canadian grocery products organized by category
COMMON_PRODUCTS = {
    # Dairy
    'lait': ['lait', 'milk'],
    'fromage': ['fromage', 'cheese', 'cheddar', 'mozzarella', 'feta', 'brie'],
    'yogourt': ['yogourt', 'yogurt', 'yoplait'],
    'beurre': ['beurre', 'butter'],
    'crème': ['crème', 'cream', 'crème sure'],
    'œufs': ['œufs', 'eggs'],
    
    # Fruits & Vegetables
    'pomme': ['pomme', 'apple', 'gala', 'fuji', 'honeycrisp'],
    'banane': ['banane', 'banana'],
    'orange': ['orange', 'navel'],
    'raisin': ['raisin', 'grape', 'raisins'],
    'fraise': ['fraise', 'strawberry'],
    'tomate': ['tomate', 'tomato', 'tomates'],
    'laitue': ['laitue', 'lettuce', 'salade'],
    'brocoli': ['brocoli', 'broccoli', 'broccolini'],
    'carotte': ['carotte', 'carrot', 'carottes'],
    'poivron': ['poivron', 'pepper', 'bell pepper'],
    'oignon': ['oignon', 'onion'],
    'ail': ['ail', 'garlic'],
    'patate': ['patate', 'potato', 'pomme de terre'],
    'maïs': ['maïs', 'corn', 'épis'],
    'pois': ['pois', 'peas'],
    'haricot': ['haricot', 'bean', 'beans'],
    'concombre': ['concombre', 'cucumber'],
    'courge': ['courge', 'squash', 'zucchini'],
    'épinard': ['épinard', 'spinach'],
    'chou': ['chou', 'cabbage'],
    
    # Meat & Poultry
    'poulet': ['poulet', 'chicken', 'poitrine', 'breast'],
    'boeuf': ['boeuf', 'beef', 'steak', 'ground beef'],
    'porc': ['porc', 'pork', 'côtelette'],
    'jambon': ['jambon', 'ham'],
    'bacon': ['bacon', 'lard'],
    'saucisse': ['saucisse', 'sausage', 'hot dog'],
    'dinde': ['dinde', 'turkey'],
    'agneau': ['agneau', 'lamb'],
    'poisson': ['poisson', 'fish', 'saumon', 'morue', 'truite'],
    'fruits de mer': ['fruits de mer', 'seafood', 'crevette', 'shrimp'],
    
    # Bread & Grains
    'pain': ['pain', 'bread', 'baguette', 'multigrain'],
    'pâtes': ['pâtes', 'pasta', 'spaghetti', 'fusilli'],
    'riz': ['riz', 'rice'],
    'céréales': ['céréales', 'cereal', 'granola'],
    'farine': ['farine', 'flour'],
    'sucre': ['sucre', 'sugar'],
    'miel': ['miel', 'honey'],
    
    # Beverages
    'lait': ['lait', 'milk'],
    'jus': ['jus', 'juice', 'orange juice'],
    'café': ['café', 'coffee'],
    'thé': ['thé', 'tea'],
    'eau': ['eau', 'water'],
    'vin': ['vin', 'wine'],
    'bière': ['bière', 'beer'],
    'boisson': ['boisson', 'drink', 'soda', 'pop'],
    
    # Pantry Staples
    'huile': ['huile', 'oil', 'olive oil'],
    'vinaigre': ['vinaigre', 'vinegar'],
    'sauce': ['sauce', 'ketchup', 'mayonnaise', 'mayo'],
    'sel': ['sel', 'salt'],
    'poivre': ['poivre', 'pepper'],
    'épices': ['épices', 'spice'],
    'pâte tomate': ['pâte tomate', 'tomato sauce', 'sauce'],
    'bouillon': ['bouillon', 'broth', 'stock'],
    'conserve': ['conserve', 'canned', 'tin'],
    
    # Snacks
    'chips': ['chips', 'potato chips', 'frito'],
    'biscuit': ['biscuit', 'cookie', 'crackers'],
    'chocolat': ['chocolat', 'chocolate'],
    'bonbon': ['bonbon', 'candy', 'smarties'],
    'noix': ['noix', 'nuts', 'almonds', 'peanuts'],
    'arachide': ['arachide', 'peanut'],
    
    # Frozen Foods
    'surgelé': ['surgelé', 'frozen', 'pizza', 'frites'],
    'glace': ['glace', 'ice cream', 'crème glacée'],
    
    # Personal Care (sometimes in grocery)
    'savon': ['savon', 'soap'],
    'shampoing': ['shampoing', 'shampoo'],
    'détergent': ['détergent', 'detergent', 'lessive'],
    'papier hygiénique': ['papier hygiénique', 'toilet paper'],
}

def similarity_ratio(a, b):
    """Calculate similarity between two strings (0-1)"""
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

def find_product_name(text, min_similarity=0.65):
    """
    Find matching product name in text using fuzzy matching
    Returns the best matching product name or None
    """
    if not text or len(text.strip()) < 2:
        return None
    
    text_lower = text.lower()
    best_match = None
    best_score = 0
    
    # Try exact substring matches first (fastest)
    for canonical_name, aliases in COMMON_PRODUCTS.items():
        for alias in aliases:
            if alias in text_lower:
                # Found an exact match
                return canonical_name.capitalize()
    
    # Fall back to fuzzy matching if no exact match
    words = text_lower.split()
    for word in words:
        if len(word) < 3:
            continue
        
        for canonical_name, aliases in COMMON_PRODUCTS.items():
            for alias in aliases:
                score = similarity_ratio(word, alias)
                if score > best_score:
                    best_score = score
                    best_match = canonical_name.capitalize()
    
    # Return match only if similarity is above threshold
    if best_score >= min_similarity:
        return best_match
    
    return None

def extract_product_features(text):
    """
    Extract product features from OCR text
    Returns dict with detected features (brand, size, quantity, etc.)
    """
    features = {
        'product_name': None,
        'brand': None,
        'size': None,
        'quantity': None,
        'unit': None,
    }
    
    # Try to extract product name
    features['product_name'] = find_product_name(text)
    
    # Extract size/quantity patterns like "1L", "500g", "2kg", "12 pack"
    size_pattern = r'(\d+(?:\.\d+)?)\s*(L|ml|g|kg|oz|lb|lbs|pack|packs)'
    size_match = re.search(size_pattern, text, re.IGNORECASE)
    if size_match:
        features['quantity'] = float(size_match.group(1))
        features['unit'] = size_match.group(2).lower()
        features['size'] = f"{size_match.group(1)}{size_match.group(2)}"
    
    # Try to extract brand (words before or after product name)
    # Common brand patterns
    brand_keywords = ['natrel', 'loblaws', 'no frills', 'pc', 'president\'s choice',
                      'heinz', 'campbells', 'knorr', 'tropicana', 'minute maid',
                      'frito-lay', 'lay\'s', 'doritos', 'tostitos', 'cheetos']
    
    for brand in brand_keywords:
        if brand in text.lower():
            features['brand'] = brand.title()
            break
    
    return features

def clean_product_name(raw_name):
    """Clean up a product name by removing common OCR artifacts
    Returns cleaned text suitable for use as product name
    IMPROVED: Keep more descriptive text instead of over-simplifying
    """
    if not raw_name:
        return None
    
    # Remove leading/trailing common noise
    noise_patterns = [
        r'^(reg\.?|de|rabais|promo|special|prix|jusqu|économisez|save|limite|offre)\s*',  # Starting noise
        r'\s*(reg\.?|rabais|promo|special|prix)$',  # Ending noise
        r'^(\$|€|¢)\s*',  # Currency at start
        r'\s*(\$|€|¢)$',  # Currency at end
        r'\s*\d+[.,]\d{2}\s*$',  # Prices at end
        r'^\s*\d+[.,]\d{2}\s*',  # Prices at start
        r'\s*/\s*(lb|kg|ch|unité|l)\s*$',  # Units at end
        r'^\s*\d+\s*%\s*',  # Percentage at start
    ]
    
    cleaned = raw_name
    for pattern in noise_patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE).strip()
    
    # Remove excessive punctuation but keep accents and hyphens
    cleaned = re.sub(r'[^\w\s\-\'àâäéèêëîïôöûüçÀÂÄÉÈÊËÎÏÔÖÛÜÇ]', ' ', cleaned, flags=re.IGNORECASE)
    
    # Normalize spaces
    cleaned = ' '.join(cleaned.split())
    
    # Convert to title case if all caps
    if cleaned.isupper() and len(cleaned) > 3:
        cleaned = cleaned.title()
    
    # Minimum length check
    if len(cleaned) < 3:
        return None
    
    # Truncate if too long (likely OCR noise)
    if len(cleaned) > 60:
        # Try to find a natural break point
        words = cleaned.split()
        result = []
        length = 0
        for word in words:
            if length + len(word) > 50:
                break
            result.append(word)
            length += len(word) + 1
        cleaned = ' '.join(result) if result else cleaned[:50]
    
    return cleaned


def get_best_product_name(text, min_similarity=0.45):
    """
    Get the best product name from text.
    IMPROVED: Prefer cleaned raw text over dictionary match for more descriptive names.
    Returns (name, category) tuple where category is the dictionary match (if any)
    """
    if not text or len(text.strip()) < 2:
        return None, None
    
    text_lower = text.lower()
    category = None
    
    # First find dictionary category for classification
    for canonical_name, aliases in COMMON_PRODUCTS.items():
        for alias in aliases:
            if alias in text_lower:
                category = canonical_name.capitalize()
                break
        if category:
            break
    
    # Clean the raw text for use as the actual name
    cleaned = clean_product_name(text)
    
    # If cleaned text is good (3+ words or 10+ chars), use it instead of generic category
    if cleaned:
        word_count = len(cleaned.split())
        if word_count >= 2 or len(cleaned) >= 12:
            return cleaned, category
    
    # Fall back to category name if cleaned text is too short
    if category:
        return category, category
    
    # Last resort: return cleaned text even if short
    return cleaned, None

if __name__ == '__main__':
    # Test the dictionary
    test_texts = [
        "Lait Natrel 2% 1L",
        "Fromage Cheddar blc 200g",
        "Poulet fermier Ib 12.99",
        "Tomate Roma Ib 2.99",
        "Brocoli frais 1 Ib 3.49",
        "Jus Orange Tropicana 64oz",
        "Pâtes Panzani Spaghetti 500g",
        "Chips Lay's Barbecue 200g",
        "Pain multigrain 680g",
        "Beurre President 454g",
    ]
    
    print("Product Dictionary Test")
    print("=" * 50)
    for text in test_texts:
        name = find_product_name(text)
        features = extract_product_features(text)
        print(f"Text: {text}")
        print(f"  Product: {name}")
        print(f"  Features: {features}")
        print()
