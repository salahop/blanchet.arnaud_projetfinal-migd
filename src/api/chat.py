#!/usr/bin/env python3
"""
Chat API — Natural language chatbot using OpenAI function calling.

Provides /api/chat endpoint that:
1. Receives user message + conversation history
2. Sends to OpenAI GPT-4.1-mini with tool definitions
3. Executes tool calls server-side (DB queries)
4. Returns natural language response + optional frontend actions
"""

from flask import Blueprint, jsonify, request
from psycopg2.extras import RealDictCursor
import requests as http_requests
import json
import os
import re
import unicodedata
import logging

from src.helpers import (
    get_db_connection, enrich_with_unit_prices, check_unit_price_plausibility
)

logger = logging.getLogger(__name__)

chat_bp = Blueprint('chat', __name__)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
CHAT_MODEL = "gpt-4.1-mini"

# Map unaccented category names to DB names
CATEGORY_MAP = {
    "fruits et legumes": "Fruits et légumes",
    "viandes et volailles": "Viandes et volailles",
    "produits laitiers et oeufs": "Produits laitiers et oeufs",
    "boissons": "Boissons",
    "boulangerie et patisserie": "Boulangerie et pâtisserie",
    "conserves et produits en bocaux": "Conserves et produits en bocaux",
    "collations et confiseries": "Collations et confiseries",
    "poissons et fruits de mer": "Poissons et fruits de mer",
    "produits surgeles": "Produits surgelés",
    "pates et cereales": "Pâtes et céréales",
    "condiments et sauces": "Condiments et sauces",
    "entretien et hygiene": "Entretien et hygiène",
    "plats prepares et charcuteries": "Plats préparés et charcuteries",
    "epicerie generale": "Épicerie générale",
    "animaux": "Animaux",
}


def _strip_accents(s):
    """Remove accents from a string for comparison."""
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def _normalize_name(s):
    """Normalize a product name for DB matching: lowercase, strip accents, hyphens→spaces, basic singularize."""
    s = s.lower().strip()
    s = s.replace('-', ' ').replace('_', ' ')
    # Collapse multiple spaces
    s = re.sub(r'\s+', ' ', s).strip()
    s = _strip_accents(s)
    return s


def _simple_singularize(s):
    """Basic French singularization for product matching."""
    words = s.split()
    result = []
    INVARIABLE = {'bras', 'cas', 'bas', 'mas', 'ananas', 'mois', 'fois', 'bois',
                  'riz', 'noix', 'voix', 'croix', 'prix', 'radis', 'souris', 'brebis',
                  'maïs', 'mais', 'jus', 'plus', 'pois'}
    for w in words:
        if w in INVARIABLE or len(w) <= 2:
            result.append(w)
        elif w.endswith('eaux'):
            result.append(w[:-4] + 'eau')
        elif w.endswith('aux') and not w.endswith('taux'):
            result.append(w[:-3] + 'al')
        elif w.endswith('es') and len(w) > 3:
            result.append(w[:-1])
        elif w.endswith('s') and not w.endswith('ss'):
            result.append(w[:-1])
        else:
            result.append(w)
    return ' '.join(result)


def _resolve_category(cat):
    """Resolve a category name (possibly unaccented) to the DB name."""
    if not cat:
        return cat
    return CATEGORY_MAP.get(cat.lower().strip(), cat)


SYSTEM_PROMPT = """Tu es l'assistant NutriPrix, un chatbot integre au site web NutriPrix qui analyse les circulaires d'epicerie du Quebec.

Tu aides les utilisateurs a:
- Trouver les meilleurs prix pour des produits d'epicerie
- Comparer les prix entre les 6 detaillants: Adonis, IGA, Maxi, Metro, Provigo, Super C
- Construire une liste d'epicerie au meilleur prix
- Comprendre les tendances de prix et les meilleures periodes d'achat
- Naviguer dans le site

Regles:
- Reponds toujours en francais quebecois.
- Sois concis et utile. Pas de paragraphes inutiles.
- Formate les prix en style quebecois: 3,99$.
- Quand tu ajoutes des produits au panier, confirme chaque produit avec son prix et detaillant.
- IMPORTANT: Quand l'utilisateur demande d'ajouter des aubaines/deals au panier, utilise DIRECTEMENT le champ "_add_all_to_basket" retourne par get_deals comme parametre "items" de add_to_basket. Passe le tableau TEL QUEL sans modifier les champs. NE CHERCHE PAS les produits a nouveau avec search_products.
- Chaque item de _add_all_to_basket contient {name, comparable_name, retailer}. Passe-les TOUS a add_to_basket sans rien changer.
- Pour les recherches manuelles (search_products), utilise le champ "name" du resultat pour add_to_basket.
- Dans tes reponses textuelles, utilise le champ "name" qui est plus lisible pour l'utilisateur.
- IMPORTANT: Ne substitue JAMAIS un produit automatiquement. Si search_products retourne des resultats avec match_quality "partial" ou "approximate", presente-les comme suggestions et demande a l'utilisateur de confirmer son choix AVANT de continuer.
- Si aucun resultat n'est trouve, dis-le clairement: "Je n'ai pas trouve de produit correspondant a X dans notre base de donnees."
- Ne dis pas "je vais chercher" — fais-le directement avec les outils.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "Rechercher des produits dans la base de donnees par nom. Utilise pour trouver le nom exact d'un produit avant de l'ajouter au panier ou d'obtenir son prix.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Terme de recherche (ex: 'poulet', 'lait', 'banane')"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_price",
            "description": "Obtenir les prix actuels d'un produit chez tous les detaillants. Utilise le comparable_name exact obtenu via search_products.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "Nom comparable exact du produit (ex: 'beurre d'arachide')"}
                },
                "required": ["product_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_basket",
            "description": "Ajouter un ou plusieurs produits au panier de l'utilisateur. Utilise EXACTEMENT les champs retournes par _add_all_to_basket de get_deals.",
            "parameters": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "description": "Le nom specifique du produit (normalized_name) tel que retourne par get_deals ou search_products"},
                                "comparable_name": {"type": "string", "description": "Le comparable_name du produit (categorie generique)"},
                                "retailer": {"type": "string", "description": "Detaillant specifique"}
                            },
                            "required": ["name"]
                        },
                        "description": "Liste des produits a ajouter"
                    }
                },
                "required": ["items"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_deals",
            "description": "Obtenir les meilleures aubaines (produits en solde) de la semaine.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "Categorie: Fruits et legumes, Viandes et volailles, Produits laitiers et oeufs, Boissons, Boulangerie et patisserie, Conserves et produits en bocaux, Collations et confiseries, Poissons et fruits de mer, Produits surgeles, Pates et cereales, Condiments et sauces, Entretien et hygiene, Plats prepares et charcuteries, Epicerie generale, Animaux"},
                    "retailer": {"type": "string", "description": "Detaillant specifique"},
                    "limit": {"type": "integer", "description": "Nombre de resultats (defaut 10, max 15)"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_price_history",
            "description": "Obtenir l'historique de prix d'un produit et savoir si c'est un bon moment pour acheter.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "comparable_name exact du produit"}
                },
                "required": ["product_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_promotion_calendar",
            "description": "Voir quand un produit est habituellement en promotion et si c'est le bon moment pour acheter.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "comparable_name exact du produit"}
                },
                "required": ["product_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "compare_basket",
            "description": "Comparer le cout total d'une liste d'articles chez tous les detaillants, avec optimisation split-shopping.",
            "parameters": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Liste de comparable_name de produits"
                    }
                },
                "required": ["items"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_trends",
            "description": "Obtenir les tendances et insights du marche cette semaine.",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_retailer_ranking",
            "description": "Classement des detaillants par prix moyen, global ou par categorie.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "Categorie optionnelle pour filtrer le classement"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "navigate_to",
            "description": "Naviguer l'utilisateur vers une page specifique du site.",
            "parameters": {
                "type": "object",
                "properties": {
                    "page": {
                        "type": "string",
                        "enum": ["deals", "compare", "basket", "trends", "historique", "calendrier", "admin"],
                        "description": "Page de destination"
                    },
                    "params": {
                        "type": "object",
                        "description": "Parametres URL optionnels (ex: {q: 'lait'} pour pre-remplir une recherche)"
                    }
                },
                "required": ["page"]
            }
        }
    }
]


def _resolve_comparable_name(cur, raw_name):
    """Resolve a product name to a comparable_name using safe strategies.
    Tries: raw exact → normalized exact → reverse ILIKE → normalized_name match.
    Returns comparable_name or None. Never falls back to unrelated products."""
    # Step 0: Try raw name as-is (preserves hyphens like "essuie-tout")
    raw_lower = raw_name.lower().strip()
    cur.execute("SELECT comparable_name FROM dim_product WHERE comparable_name = %s LIMIT 1", (raw_lower,))
    row = cur.fetchone()
    if row:
        return row['comparable_name']

    normalized = _normalize_name(raw_name)
    singular = _simple_singularize(normalized)

    # 1. Exact match (normalized: hyphens→spaces, accent-stripped)
    for attempt in [normalized, singular]:
        cur.execute("SELECT comparable_name FROM dim_product WHERE comparable_name = %s LIMIT 1", (attempt,))
        row = cur.fetchone()
        if row:
            return row['comparable_name']

    # 1b. Flexible hyphen match: try replacing spaces with hyphens
    # "essuie tout" → "essuie-tout" (DB stores hyphens)
    cur.execute("""
        SELECT comparable_name FROM dim_product
        WHERE REPLACE(comparable_name, '-', ' ') = %s LIMIT 1
    """, (normalized,))
    row = cur.fetchone()
    if row:
        return row['comparable_name']

    # 2. Reverse ILIKE: query contains the comparable_name
    # "pain tranché" → finds "pain" because "pain tranche" contains "pain"
    # Try both with hyphens (raw_lower) and without (normalized)
    for attempt in [raw_lower, normalized, singular]:
        cur.execute("""
            SELECT comparable_name FROM dim_product
            WHERE %s ILIKE '%%' || comparable_name || '%%'
              AND LENGTH(comparable_name) >= 3
              AND comparable_name NOT LIKE '%% ou %%'
            ORDER BY LENGTH(comparable_name) DESC LIMIT 1
        """, (attempt,))
        row = cur.fetchone()
        if row:
            return row['comparable_name']

    # 3. Match via normalized_name (display name)
    for attempt in [raw_lower, normalized, singular]:
        cur.execute("""
            SELECT p.comparable_name FROM dim_product p
            JOIN fact_price fp ON fp.product_id = p.product_id
            WHERE fp.normalized_name ILIKE %s
              AND p.comparable_name NOT LIKE '%% ou %%'
            ORDER BY fp.date_id DESC LIMIT 1
        """, (f'%{attempt}%',))
        row = cur.fetchone()
        if row:
            return row['comparable_name']

    return None


# ===== TOOL EXECUTION =====

def _execute_tool(tool_name, arguments):
    """Execute a tool call. Returns (result_dict, actions_list)."""
    actions = []
    try:
        if tool_name == "search_products":
            return _tool_search(arguments), actions
        elif tool_name == "get_price":
            return _tool_get_price(arguments), actions
        elif tool_name == "add_to_basket":
            result, actions = _tool_add_to_basket(arguments)
            return result, actions
        elif tool_name == "get_deals":
            return _tool_get_deals(arguments), actions
        elif tool_name == "get_price_history":
            return _tool_get_price_history(arguments), actions
        elif tool_name == "get_promotion_calendar":
            return _tool_get_promotion_calendar(arguments), actions
        elif tool_name == "compare_basket":
            return _tool_compare_basket(arguments), actions
        elif tool_name == "get_trends":
            return _tool_get_trends(arguments), actions
        elif tool_name == "get_retailer_ranking":
            return _tool_get_retailer_ranking(arguments), actions
        elif tool_name == "navigate_to":
            result, actions = _tool_navigate(arguments)
            return result, actions
    except Exception as e:
        logger.error(f"Tool {tool_name} error: {e}")
        return {"error": str(e)}, actions

    return {"error": f"Outil inconnu: {tool_name}"}, actions


def _tool_search(args):
    query = args.get("query", "")
    if len(query) < 2:
        return {"products": [], "message": "Recherche trop courte"}
    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            raw_lower = query.lower().strip()
            normalized = _normalize_name(query)
            singular = _simple_singularize(normalized)

            results = []
            match_quality = "exact"  # exact, partial, approximate

            # 1. Exact match on comparable_name (try raw first to preserve hyphens)
            for attempt in [raw_lower, normalized, singular]:
                cur.execute("""
                    SELECT DISTINCT ON (p.comparable_name)
                        p.comparable_name, p.category, fp.normalized_name as name
                    FROM dim_product p
                    JOIN fact_price fp ON fp.product_id = p.product_id
                    WHERE p.comparable_name = %s
                      AND p.comparable_name NOT LIKE '%% ou %%'
                    ORDER BY p.comparable_name, fp.date_id DESC
                    LIMIT 15
                """, (attempt,))
                results = [dict(r) for r in cur.fetchall()]
                if results:
                    break

            # 2a. ILIKE substring: DB comparable_name contains query
            if not results:
                match_quality = "partial"
                for attempt in [normalized, singular]:
                    cur.execute("""
                        SELECT DISTINCT ON (p.comparable_name)
                            p.comparable_name, p.category, fp.normalized_name as name
                        FROM dim_product p
                        JOIN fact_price fp ON fp.product_id = p.product_id
                        WHERE p.comparable_name ILIKE %s
                          AND p.comparable_name NOT LIKE '%% ou %%'
                        ORDER BY p.comparable_name, fp.date_id DESC
                        LIMIT 15
                    """, (f'%{attempt}%',))
                    results = [dict(r) for r in cur.fetchall()]
                    if results:
                        break

            # 2b. Reverse ILIKE: query contains the comparable_name
            # e.g. "pain tranché" matches comparable_name "pain"
            if not results:
                match_quality = "partial"
                for attempt in [normalized, singular]:
                    cur.execute("""
                        SELECT DISTINCT ON (p.comparable_name)
                            p.comparable_name, p.category, fp.normalized_name as name
                        FROM dim_product p
                        JOIN fact_price fp ON fp.product_id = p.product_id
                        WHERE %s ILIKE '%%' || p.comparable_name || '%%'
                          AND LENGTH(p.comparable_name) >= 3
                          AND p.comparable_name NOT LIKE '%% ou %%'
                        ORDER BY p.comparable_name, fp.date_id DESC
                        LIMIT 15
                    """, (attempt,))
                    results = [dict(r) for r in cur.fetchall()]
                    if results:
                        break

            # 3. Multi-word AND (handles queries with extra words not in DB)
            if not results:
                match_quality = "approximate"
                words = [w for w in singular.split() if len(w) > 2]
                if len(words) >= 2:
                    for drop in range(min(len(words), 3)):
                        if results:
                            break
                        combos = [words] if drop == 0 else [words[:i] + words[i+1:] for i in range(len(words))]
                        for combo in combos:
                            if len(combo) < 2:
                                continue
                            where_clauses = " AND ".join(["p.comparable_name ILIKE %s"] * len(combo))
                            params = [f'%{w}%' for w in combo]
                            cur.execute(f"""
                                SELECT DISTINCT ON (p.comparable_name)
                                    p.comparable_name, p.category, fp.normalized_name as name
                                FROM dim_product p
                                JOIN fact_price fp ON fp.product_id = p.product_id
                                WHERE {where_clauses}
                                  AND p.comparable_name NOT LIKE '%% ou %%'
                                ORDER BY p.comparable_name, fp.date_id DESC
                                LIMIT 15
                            """, params)
                            results = [dict(r) for r in cur.fetchall()]
                            if results:
                                break

            # 4. Search on normalized_name (display name) — the LLM often sends these
            if not results:
                match_quality = "partial"
                for attempt in [normalized, singular]:
                    cur.execute("""
                        SELECT DISTINCT ON (p.comparable_name)
                            p.comparable_name, p.category, fp.normalized_name as name
                        FROM dim_product p
                        JOIN fact_price fp ON fp.product_id = p.product_id
                        WHERE fp.normalized_name ILIKE %s
                          AND p.comparable_name NOT LIKE '%% ou %%'
                        ORDER BY p.comparable_name, fp.date_id DESC
                        LIMIT 15
                    """, (f'%{attempt}%',))
                    results = [dict(r) for r in cur.fetchall()]
                    if results:
                        break

            # 5. Last resort: individual words on comparable_name
            if not results:
                match_quality = "approximate"
                words = sorted([w for w in singular.split() if len(w) > 2], key=len, reverse=True)
                for w in words[:2]:
                    cur.execute("""
                        SELECT DISTINCT ON (p.comparable_name)
                            p.comparable_name, p.category, fp.normalized_name as name
                        FROM dim_product p
                        JOIN fact_price fp ON fp.product_id = p.product_id
                        WHERE p.comparable_name ILIKE %s
                          AND p.comparable_name NOT LIKE '%% ou %%'
                        ORDER BY p.comparable_name, fp.date_id DESC
                        LIMIT 15
                    """, (f'%{w}%',))
                    results = [dict(r) for r in cur.fetchall()]
                    if results:
                        break

        response = {
            "products": results,
            "count": len(results),
            "match_quality": match_quality,
            "query": query,
            "_hint": "Pour add_to_basket, utilise le champ 'name' de chaque produit (nom specifique)."
        }
        if match_quality != "exact":
            response["_warning"] = f"Aucun produit ne correspond exactement a '{query}'. Les resultats ci-dessous sont des suggestions approximatives. DEMANDE CONFIRMATION a l'utilisateur avant d'utiliser ces produits."
        if not results:
            response["_warning"] = f"Aucun produit trouve pour '{query}'. Informe l'utilisateur."
        return response
    finally:
        conn.close()


def _tool_get_price(args):
    product_name = args.get("product_name", "")
    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            resolved = _resolve_comparable_name(cur, product_name)
            if resolved:
                product_name = resolved
            else:
                return {"product": product_name, "prices": [],
                        "message": f"Produit '{product_name}' non trouve. Utilise search_products pour trouver le bon nom."}

            cur.execute("""
                WITH latest_per_retailer AS (
                    SELECT fp.retailer_id, MAX(d.date) as max_date
                    FROM fact_price fp
                    JOIN dim_date d ON fp.date_id = d.date_id
                    GROUP BY fp.retailer_id
                )
                SELECT r.name as retailer, fp.price, fp.regular_price,
                       fp.quantity, p.category, d.date,
                       CASE WHEN fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                            THEN ROUND((1 - fp.price / fp.regular_price) * 100)
                            ELSE NULL END as discount_pct
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                JOIN latest_per_retailer lpr ON fp.retailer_id = lpr.retailer_id AND d.date = lpr.max_date
                WHERE p.comparable_name = %s AND fp.price IS NOT NULL
                ORDER BY fp.price ASC
            """, (product_name,))
            rows = cur.fetchall()

            if not rows:
                return {"product": product_name, "prices": [], "message": "Produit non trouve"}

            prices = []
            for r in rows:
                p = {
                    "retailer": r["retailer"],
                    "price": float(r["price"]),
                    "quantity": r["quantity"],
                    "category": r["category"],
                }
                if r["regular_price"]:
                    p["regular_price"] = float(r["regular_price"])
                if r["discount_pct"]:
                    p["discount_pct"] = int(r["discount_pct"])
                prices.append(p)

            enrich_with_unit_prices(prices)
            for p in prices:
                check_unit_price_plausibility(p)
                # Compact: remove internal fields
                for k in ("unit_count", "unit_mismatch", "unit_type", "anomaly_warning"):
                    p.pop(k, None)

            return {"product": product_name, "prices": prices}
    finally:
        conn.close()


def _tool_add_to_basket(args):
    items = args.get("items", [])
    actions = []
    results = []
    not_found = []
    conn = get_db_connection()

    try:
        for item in items:
            specific_name = item.get("name", "").strip()  # Specific product (normalized_name)
            comparable = item.get("comparable_name", "").strip()  # Generic category
            retailer = item.get("retailer")

            if conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    # If we have a specific product name (from deals), use it directly
                    # The basket will call /api/compare/{name} which resolves normalized_names
                    if specific_name:
                        # Verify the product exists in DB
                        cur.execute("""
                            SELECT fp.normalized_name FROM fact_price fp
                            WHERE fp.normalized_name = %s LIMIT 1
                        """, (specific_name,))
                        row = cur.fetchone()
                        if row:
                            basket_name = row['normalized_name']
                            actions.append({"action": "add_to_basket", "name": basket_name, "displayName": basket_name, "retailer": retailer})
                            results.append({"name": basket_name, "comparable_name": comparable or basket_name, "retailer": retailer, "added": True})
                            continue
                        # Try case-insensitive match
                        cur.execute("""
                            SELECT fp.normalized_name FROM fact_price fp
                            WHERE fp.normalized_name ILIKE %s LIMIT 1
                        """, (specific_name,))
                        row = cur.fetchone()
                        if row:
                            basket_name = row['normalized_name']
                            actions.append({"action": "add_to_basket", "name": basket_name, "displayName": basket_name, "retailer": retailer})
                            results.append({"name": basket_name, "comparable_name": comparable or basket_name, "retailer": retailer, "added": True})
                            continue

                    # Fallback: resolve via comparable_name
                    resolve_input = comparable or specific_name
                    if resolve_input:
                        resolved_name = _resolve_comparable_name(cur, resolve_input)
                        if resolved_name:
                            cur.execute("""
                                SELECT fp.normalized_name FROM fact_price fp
                                JOIN dim_product p ON fp.product_id = p.product_id
                                WHERE p.comparable_name = %s
                                ORDER BY fp.date_id DESC LIMIT 1
                            """, (resolved_name,))
                            row = cur.fetchone()
                            display_name = row['normalized_name'] if row else resolved_name

                            actions.append({"action": "add_to_basket", "name": display_name, "displayName": display_name, "retailer": retailer})
                            results.append({"name": display_name, "comparable_name": resolved_name, "retailer": retailer, "added": True})
                            continue

                    not_found.append(specific_name or comparable)
                    results.append({"name": specific_name or comparable, "retailer": retailer, "added": False,
                                    "error": f"Produit '{specific_name or comparable}' non trouve."})
            else:
                not_found.append(specific_name or comparable)
    finally:
        if conn:
            conn.close()

    response = {"items_added": results}
    if not_found:
        response["_warning"] = f"Produits non trouves: {', '.join(not_found)}. Utilise search_products pour trouver les bons noms et demande confirmation a l'utilisateur."
    return response, actions


def _tool_get_deals(args):
    category = _resolve_category(args.get("category", ""))
    retailer = args.get("retailer", "")
    limit = min(args.get("limit", 10), 15)

    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = """
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT fp.normalized_name as name, p.comparable_name,
                       p.category, fp.price, fp.regular_price, r.name as retailer,
                       ROUND((1 - fp.price / fp.regular_price) * 100) as discount_pct
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date
                  AND fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                  AND fp.price IS NOT NULL AND p.category != 'Autre'
            """
            params = []
            if category:
                query += " AND p.category = %s"
                params.append(category)
            if retailer:
                query += " AND r.name = %s"
                params.append(retailer)
            query += " ORDER BY discount_pct DESC LIMIT %s"
            params.append(limit)

            cur.execute(query, params)
            rows = cur.fetchall()

            deals = []
            for r in rows:
                deals.append({
                    "name": r["name"],
                    "comparable_name": r["comparable_name"],
                    "retailer": r["retailer"],
                    "price": float(r["price"]),
                    "regular_price": float(r["regular_price"]),
                    "discount_pct": int(r["discount_pct"]),
                    "category": r["category"],
                })

        # Pre-format basket items so the LLM can pass them directly to add_to_basket
        # Include BOTH name (specific product) and comparable_name (generic category)
        basket_items = [{"name": d["name"], "comparable_name": d["comparable_name"], "retailer": d["retailer"]} for d in deals]

        return {
            "deals": deals,
            "count": len(deals),
            "_add_all_to_basket": basket_items,
            "_hint": "IMPORTANT: Si l'utilisateur demande d'ajouter ces deals au panier, appelle add_to_basket({items: _add_all_to_basket}) avec le tableau TEL QUEL. Chaque item a deja name, comparable_name et retailer. N'appelle PAS search_products."
        }
    finally:
        conn.close()


def _tool_get_price_history(args):
    product_name = args.get("product_name", "")
    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            resolved = _resolve_comparable_name(cur, product_name)
            if resolved:
                product_name = resolved
            else:
                return {"product": product_name, "message": f"Produit '{product_name}' non trouve. Utilise search_products pour trouver le bon nom."}
            # Average across all weeks
            cur.execute("""
                SELECT AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                WHERE p.comparable_name = %s AND fp.price IS NOT NULL
            """, (product_name,))
            avg_row = cur.fetchone()
            avg_all = round(float(avg_row['avg_price']), 2) if avg_row and avg_row['avg_price'] else None

            # Current cheapest
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT fp.price, r.name as retailer
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE p.comparable_name = %s AND d.date = ld.max_date AND fp.price IS NOT NULL
                ORDER BY fp.price ASC LIMIT 1
            """, (product_name,))
            current = cur.fetchone()

            if not current or not avg_all:
                return {"product": product_name, "message": "Historique non disponible"}

            current_price = float(current['price'])
            pct_vs_avg = round((1 - current_price / avg_all) * 100, 1)
            if pct_vs_avg >= 15:
                verdict = "excellent"
            elif pct_vs_avg >= 5:
                verdict = "bon"
            elif pct_vs_avg >= -5:
                verdict = "moyen"
            else:
                verdict = "mauvais"

            return {
                "product": product_name,
                "avg_price": avg_all,
                "current_price": current_price,
                "current_retailer": current['retailer'],
                "pct_vs_avg": pct_vs_avg,
                "verdict": verdict
            }
    finally:
        conn.close()


def _tool_get_promotion_calendar(args):
    product_name = args.get("product_name", "")
    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            resolved = _resolve_comparable_name(cur, product_name)
            if resolved:
                product_name = resolved
            else:
                return {"product": product_name, "message": f"Produit '{product_name}' non trouve. Utilise search_products pour trouver le bon nom."}
            cur.execute("""
                SELECT r.name as retailer, d.date, fp.price,
                       CASE WHEN fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                            THEN true ELSE false END as on_promo,
                       CASE WHEN fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                            THEN ROUND((1 - fp.price / fp.regular_price) * 100)::int
                            ELSE NULL END as discount_pct
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE p.comparable_name = %s AND fp.price IS NOT NULL
                ORDER BY d.date DESC
            """, (product_name,))
            rows = cur.fetchall()

            if not rows:
                return {"product": product_name, "message": "Aucune donnee"}

            promo_count = sum(1 for r in rows if r['on_promo'])
            total = len(rows)
            promo_pct = round(promo_count / total * 100) if total > 0 else 0

            # Current status
            latest_date = str(rows[0]['date'])
            currently_on_sale = any(r['on_promo'] and str(r['date']) == latest_date for r in rows)
            best_price = min(float(r['price']) for r in rows)

            return {
                "product": product_name,
                "promo_pct": promo_pct,
                "promo_count": promo_count,
                "total_observations": total,
                "currently_on_sale": currently_on_sale,
                "best_price_ever": best_price,
                "recommendation": "acheter" if currently_on_sale else ("attendre" if promo_pct > 30 else "neutre")
            }
    finally:
        conn.close()


def _tool_compare_basket(args):
    items = args.get("items", [])
    if not items:
        return {"error": "Liste vide"}

    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            retailer_totals = {}
            item_best = {}

            not_found = []
            for item_name in items:
                resolved = _resolve_comparable_name(cur, item_name)
                if resolved:
                    item_name = resolved
                else:
                    not_found.append(item_name)
                    continue
                cur.execute("""
                    WITH latest_per_retailer AS (
                        SELECT fp.retailer_id, MAX(d.date) as max_date
                        FROM fact_price fp JOIN dim_date d ON fp.date_id = d.date_id
                        GROUP BY fp.retailer_id
                    )
                    SELECT r.name as retailer, fp.price
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    JOIN latest_per_retailer lpr ON fp.retailer_id = lpr.retailer_id AND d.date = lpr.max_date
                    WHERE p.comparable_name = %s AND fp.price IS NOT NULL
                    ORDER BY fp.price
                """, (item_name,))
                rows = cur.fetchall()

                if rows:
                    # Best price for split shopping
                    item_best[item_name] = {"retailer": rows[0]["retailer"], "price": float(rows[0]["price"])}
                    # Per-retailer totals
                    for r in rows:
                        ret = r["retailer"]
                        if ret not in retailer_totals:
                            retailer_totals[ret] = {"total": 0, "items_found": 0}
                        retailer_totals[ret]["total"] += float(r["price"])
                        retailer_totals[ret]["items_found"] += 1

            # Format
            retailers = []
            for ret, data in sorted(retailer_totals.items(), key=lambda x: x[1]["total"]):
                retailers.append({
                    "retailer": ret,
                    "total": round(data["total"], 2),
                    "items_found": data["items_found"],
                    "items_total": len(items)
                })

            split_total = round(sum(v["price"] for v in item_best.values()), 2)

        response = {
            "retailers": retailers,
            "split_shopping": {"total": split_total, "items": item_best},
            "items_requested": len(items)
        }
        if not_found:
            response["_warning"] = f"Produits non trouves et exclus du calcul: {', '.join(not_found)}. Utilise search_products pour trouver les bons noms."
        return response
    finally:
        conn.close()


def _tool_get_trends(args):
    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        insights = []
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Cheapest retailer
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT r.name as retailer, ROUND(AVG(fp.price)::numeric, 2) as avg_price
                FROM fact_price fp
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date AND fp.price IS NOT NULL
                GROUP BY r.name ORDER BY avg_price LIMIT 1
            """)
            r = cur.fetchone()
            if r:
                insights.append(f"Le detaillant le moins cher cette semaine est {r['retailer']} (prix moyen: {r['avg_price']}$).")

            # Total deals
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT COUNT(*) as cnt, ROUND(AVG(ROUND((1 - fp.price / fp.regular_price) * 100))::numeric, 0) as avg_disc
                FROM fact_price fp
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date AND fp.regular_price IS NOT NULL AND fp.regular_price > fp.price AND fp.price IS NOT NULL
            """)
            r = cur.fetchone()
            if r and r['cnt']:
                insights.append(f"Il y a {r['cnt']} produits en solde cette semaine avec un rabais moyen de {r['avg_disc']}%.")

            # Biggest price drops
            cur.execute("""
                WITH dates AS (
                    SELECT DISTINCT d.date FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id ORDER BY d.date DESC LIMIT 2
                )
                SELECT p.comparable_name, r.name as retailer,
                       curr.price as current_price, prev.price as previous_price,
                       ROUND((1 - curr.price / prev.price) * 100) as pct_drop
                FROM fact_price curr
                JOIN dim_product p ON curr.product_id = p.product_id
                JOIN dim_retailer r ON curr.retailer_id = r.retailer_id
                JOIN dim_date dc ON curr.date_id = dc.date_id
                JOIN fact_price prev ON prev.product_id = curr.product_id AND prev.retailer_id = curr.retailer_id
                JOIN dim_date dp ON prev.date_id = dp.date_id
                WHERE dc.date = (SELECT MAX(date) FROM dates)
                  AND dp.date = (SELECT MIN(date) FROM dates)
                  AND curr.price < prev.price AND curr.price IS NOT NULL AND prev.price IS NOT NULL
                ORDER BY pct_drop ASC LIMIT 3
            """)
            drops = cur.fetchall()
            if drops:
                drop_texts = [f"{d['comparable_name']} ({d['pct_drop']}% chez {d['retailer']})" for d in drops]
                insights.append(f"Plus grosses baisses cette semaine: {', '.join(drop_texts)}.")

        return {"insights": insights}
    finally:
        conn.close()


def _tool_get_retailer_ranking(args):
    category = _resolve_category(args.get("category", ""))
    conn = get_db_connection()
    if not conn:
        return {"error": "Connexion BD echouee"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = """
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT r.name as retailer, ROUND(AVG(fp.price)::numeric, 2) as avg_price,
                       COUNT(*) as product_count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date AND fp.price IS NOT NULL AND p.category != 'Autre'
            """
            params = []
            if category:
                query += " AND p.category = %s"
                params.append(category)
            query += " GROUP BY r.name ORDER BY avg_price"
            cur.execute(query, params)
            ranking = [{"retailer": r["retailer"], "avg_price": float(r["avg_price"]), "product_count": r["product_count"]} for r in cur.fetchall()]

        label = f" pour {category}" if category else ""
        return {"ranking": ranking, "category": category or "toutes categories", "label": label}
    finally:
        conn.close()


def _tool_navigate(args):
    page = args.get("page", "deals")
    params = args.get("params", {})
    page_urls = {
        "deals": "/deals", "compare": "/compare", "basket": "/basket",
        "trends": "/trends", "historique": "/historique", "calendrier": "/calendrier",
        "admin": "/admin",
    }
    url = page_urls.get(page, "/deals")
    if params:
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        url += f"?{query_string}"
    actions = [{"action": "navigate", "url": url}]
    return {"navigating_to": page, "url": url}, actions


# ===== RATE LIMITING =====
import threading, time as _time
_rate_lock = threading.Lock()
_rate_buckets = {}  # ip -> list of timestamps
CHAT_RATE_LIMIT = 20   # max requests per minute per IP
CHAT_RATE_WINDOW = 60   # seconds

def _check_rate_limit():
    """Returns True if request is allowed, False if rate limited."""
    ip = request.remote_addr or '0.0.0.0'
    now = _time.time()
    with _rate_lock:
        timestamps = _rate_buckets.get(ip, [])
        # Prune old entries
        timestamps = [t for t in timestamps if now - t < CHAT_RATE_WINDOW]
        if len(timestamps) >= CHAT_RATE_LIMIT:
            _rate_buckets[ip] = timestamps
            return False
        timestamps.append(now)
        _rate_buckets[ip] = timestamps
        return True


# ===== MAIN ENDPOINT =====

@chat_bp.route('/api/chat', methods=['POST'])
def chat():
    """Process a chat message with OpenAI function calling."""
    if not _check_rate_limit():
        return jsonify({'error': 'Trop de requetes. Reessayez dans une minute.'}), 429
    if not OPENAI_API_KEY:
        return jsonify({'error': "L'assistant n'est pas configure (cle API manquante)"}), 500

    data = request.get_json()
    if not data or not isinstance(data.get('messages'), list):
        return jsonify({'error': 'Aucun message'}), 400

    # Sanitize messages: only allow user/assistant roles, limit count and length
    MAX_MESSAGES = 20
    MAX_CONTENT_LENGTH = 2000
    allowed_roles = {'user', 'assistant'}
    messages = []
    for m in data['messages'][-MAX_MESSAGES:]:
        if not isinstance(m, dict):
            continue
        role = m.get('role')
        content = m.get('content', '')
        if role not in allowed_roles or not isinstance(content, str):
            continue
        messages.append({'role': role, 'content': content[:MAX_CONTENT_LENGTH]})

    if not messages:
        return jsonify({'error': 'Aucun message'}), 400

    full_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
    all_actions = []

    for _ in range(5):  # max tool call rounds
        try:
            response = http_requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": CHAT_MODEL,
                    "messages": full_messages,
                    "tools": TOOLS,
                    "temperature": 0.3,
                    "max_tokens": 1024
                },
                timeout=30
            )
        except http_requests.exceptions.Timeout:
            return jsonify({'reply': "Desole, le serveur ne repond pas. Reessayez.", 'actions': []})
        except Exception as e:
            logger.error(f"OpenAI request error: {e}")
            return jsonify({'reply': "Desole, une erreur est survenue.", 'actions': []})

        if response.status_code != 200:
            logger.error(f"OpenAI error {response.status_code}: {response.text[:500]}")
            return jsonify({'reply': "Desole, une erreur est survenue. Reessayez.", 'actions': []})

        result = response.json()
        choice = result['choices'][0]
        message = choice['message']

        if message.get('tool_calls'):
            full_messages.append(message)

            for tool_call in message['tool_calls']:
                func_name = tool_call['function']['name']
                try:
                    func_args = json.loads(tool_call['function']['arguments'])
                except json.JSONDecodeError:
                    func_args = {}

                tool_result, actions = _execute_tool(func_name, func_args)
                all_actions.extend(actions)

                full_messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call['id'],
                    "content": json.dumps(tool_result, ensure_ascii=False, default=str)
                })
        else:
            reply = message.get('content', "Je n'ai pas pu traiter votre demande.")
            return jsonify({'reply': reply, 'actions': all_actions})

    return jsonify({
        'reply': "Desole, la requete est trop complexe. Essayez de reformuler.",
        'actions': all_actions
    })
