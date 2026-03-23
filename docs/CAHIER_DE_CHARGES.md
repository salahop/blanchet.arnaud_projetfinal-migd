# Cahier de charges — NutriPrix

## 1. Presentation du projet

### 1.1 Contexte

NutriPrix est un systeme complet de collecte, d'extraction par intelligence artificielle, de normalisation et de visualisation de donnees de circulaires d'epiceries au Quebec. L'application compare les prix hebdomadaires de 6 detaillants et offre aux consommateurs des outils d'analyse pour optimiser leurs achats alimentaires.

### 1.2 Objectifs

- Collecter automatiquement les circulaires PDF de 6 epiceries quebecoises chaque semaine
- Extraire les produits, prix, quantites et origines par modeles de langage visuel (VLM)
- Normaliser les noms de produits pour permettre la comparaison inter-detaillants
- Offrir un tableau de bord web interactif pour la consultation et l'analyse des prix
- Automatiser l'ensemble du pipeline via un orchestrateur hebdomadaire

### 1.3 Detaillants supportes

| # | Detaillant | Type |
|---|-----------|------|
| 1 | Adonis | Epicerie specialisee |
| 2 | IGA | Banniere Sobeys |
| 3 | Maxi | Banniere Loblaw (escompte) |
| 4 | Metro | Banniere Metro |
| 5 | Provigo | Banniere Loblaw |
| 6 | Super C | Banniere Metro (escompte) |

---

## 2. Architecture du systeme

### 2.1 Vue d'ensemble

```
Circulaires PDF (6 detaillants)
    |  [Telechargement automatique]
    v
data/flyers/{detaillant}_{date}.pdf
    |  [Pipeline d'extraction VLM en 6 etapes]
    v
data/output/{detaillant}_{date}.json
    |  [Normalisation LLM + post-traitement local]
    v
data/normalized_output/{detaillant}_{date}_normalized.json
    |  [Chargement incremental PostgreSQL]
    v
Base de donnees PostgreSQL (schema en etoile)
    |  [Service web Flask + API REST]
    v
Tableau de bord web (www.nutriprix.ca)
```

### 2.2 Composants principaux

| Composant | Fichier | Role |
|-----------|---------|------|
| Telechargeur | `src/download_flyers.py` | Telecharge les circulaires PDF depuis les sites des detaillants |
| Pipeline d'extraction | `src/extraction/orchestrator.py` | Extraction en 6 etapes par VLM (GPT-5.2) |
| Interface VLM | `src/ocr_llm.py` | Interface unifiee OpenAI / Anthropic / Mistral avec retry 429 |
| Extracteur par lot | `run_batch_extraction.py` | Extraction parallele par page avec ThreadPoolExecutor |
| Normalisation | `normalize_outputs.py` | Normalisation LLM (Mistral) + post-traitement deterministe |
| Chargeur BD | `src/load_db.py` | Chargement incremental dans PostgreSQL (hash SHA-256) |
| Service web | `src/viz_service.py` | Application Flask (fabrique + Blueprints) |
| Chatbot | `src/api/chat.py` | Assistant conversationnel GPT-4.1-mini avec 10 outils |
| Orchestrateur | `run_weekly_pipeline.py` | Pipeline hebdomadaire automatise en 5 etapes |
| Utilitaires | `src/helpers.py` | Connexion BD, analyse de quantites, prix unitaires |

---

## 3. Exigences fonctionnelles

### 3.1 Collecte de donnees

**EF-COL-01** : Le systeme doit telecharger automatiquement les circulaires PDF des 6 detaillants.

**EF-COL-02** : Chaque telechargeur doit retourner un resultat structure `{retailer, files_created, success, error}`.

**EF-COL-03** : Les fichiers PDF doivent etre enregistres selon la convention `{detaillant}_{date}.pdf` dans `data/flyers/`.

**EF-COL-04** : Le telechargement doit fonctionner via le site `circulaires.com`, en assemblant les pages d'images en PDF avec `img2pdf`.

### 3.2 Extraction VLM

**EF-EXT-01** : L'extraction doit suivre un pipeline en 6 etapes sequentielles, chacune traitant un attribut specifique.

| Etape | Attribut | DPI | Modele |
|-------|----------|-----|--------|
| 1 | Noms de produits | 300 | GPT-5.2 |
| 2 | Pays d'origine | 300 | GPT-5.2 |
| 3 | Quantites | 300 | GPT-5.2 |
| 4 | Prix de vente | 300 | GPT-5.2 |
| 5 | Prix reguliers (barres) | 500 | GPT-5.2 |
| 6 | Validation et correction | 500 | GPT-5.2 + Claude |

**EF-EXT-02** : L'etape 5 doit utiliser le vote majoritaire multi-temperature (0.1, 0.3, 0.5) pour filtrer les erreurs de chiffres aleatoires.

**EF-EXT-03** : L'etape 5 doit effectuer une auto-correction en 2 passes pour les valeurs suspectes (rabais > 50%).

**EF-EXT-04** : L'etape 6 doit effectuer 3 taches de validation :
- Detection de doublons (similarite > 85%, verification VLM)
- Re-extraction des origines manquantes (OpenAI puis Anthropic en repli)
- Re-extraction des prix reguliers manquants (extraction aveugle Anthropic, sans biais d'ancrage)

**EF-EXT-05** : Le systeme doit utiliser le DPI dual — 300 DPI pour le texte de grande taille (etapes 1-4) et 500 DPI pour le texte petit/barre (etapes 5-6).

**EF-EXT-06** : L'extraction par lot doit supporter la concurrence par page (defaut : 4 pages simultanees, configurable jusqu'a 8+).

**EF-EXT-07** : Le systeme doit reprendre automatiquement les extractions incompletes (detection des pages deja traitees).

**EF-EXT-08** : Les fichiers par page doivent etre fusionnes automatiquement en un fichier unique par circulaire quand toutes les pages sont terminees.

### 3.3 Normalisation

**EF-NOR-01** : La normalisation doit s'effectuer en 2 phases :
- Phase 1 (LLM) : Categorisation, nom normalise et separation de produits multiples via Mistral Large 3
- Phase 2 (locale) : Singularisation, de-generalisation, prix unitaires, noms comparables

**EF-NOR-02** : Le systeme doit supporter 16 categories de produits :

| # | Categorie |
|---|-----------|
| 1 | Fruits et legumes |
| 2 | Viandes et volailles |
| 3 | Poissons et fruits de mer |
| 4 | Produits laitiers et oeufs |
| 5 | Boulangerie et patisserie |
| 6 | Charcuterie et fromages |
| 7 | Surgeles |
| 8 | Conserves et pret-a-manger |
| 9 | Pates, riz et cereales |
| 10 | Condiments et sauces |
| 11 | Collations et confiseries |
| 12 | Boissons |
| 13 | Produits menagers |
| 14 | Soins personnels et sante |
| 15 | Animaux |
| 16 | Autre |

**EF-NOR-03** : Le systeme doit maintenir une hierarchie de noms a 3 niveaux :

| Champ | Role | Exemple |
|-------|------|---------|
| `name` | Nom extrait original | "Filet de saumon de l'Atlantique regulier ou marine" |
| `normalized_name` | Nom d'affichage riche (marques conservees) | "Filet de saumon de l'Atlantique marine" |
| `comparable_name` | Racine taxonomique pour comparaison | "saumon" |

**EF-NOR-04** : Le `comparable_name` doit etre genere par `make_comparable()` en utilisant, dans l'ordre : COMPOUND_PRODUCTS (~40 noms composes) → PRODUCT_ROOTS (~80 racines) → BRAND_ROOT_MAP (~30 correspondances marque→racine).

**EF-NOR-05** : La singularisation francaise doit appliquer des regles deterministes (-s, -eaux→-eau, -aux→-al, -es→-e) avec liste de mots invariables.

**EF-NOR-06** : La de-generalisation doit enrichir les noms generiques (17 categories de regles : yogourt, fromage, pizza, etc.).

**EF-NOR-07** : Les prix unitaires doivent etre calcules pour ~95% des produits en $/kg, $/L ou $/unite.

**EF-NOR-08** : Le groupement flou doit utiliser un seuil de 0.90 avec liste noire de 20 paires confondables.

**EF-NOR-09** : La re-execution du post-traitement local seul doit etre possible via `--reprocess` (sans appels API, ~5 secondes).

**EF-NOR-10** : Les marques des cereales, pains, jus et yogourts doivent etre conservees dans le `normalized_name`.

### 3.4 Base de donnees

**EF-BD-01** : Le schema doit suivre un modele en etoile avec les tables suivantes :

**Tables de dimensions :**

| Table | Colonnes cles |
|-------|---------------|
| `dim_retailer` | `retailer_id`, `name` (UNIQUE) |
| `dim_date` | `date_id`, `date` (UNIQUE) |
| `dim_product` | `product_id`, `comparable_name`, `category` (UNIQUE ensemble) |

**Tables de faits :**

| Table | Colonnes cles |
|-------|---------------|
| `fact_price` | `product_id FK`, `retailer_id FK`, `date_id FK`, `name`, `normalized_name`, `origin`, `quantity`, `price`, `regular_price`, `unit_price`, `unit_type`, `page`, `is_price_suspect` |
| `fact_economic_indicators` | `indicator_name`, `value`, `date_id FK` |

**Tables de feedback (protegees contre la suppression) :**

| Table | Colonnes cles |
|-------|---------------|
| `feedback_survey` | Ratings 1-5 pour 7 fonctionnalites + note globale + commentaire |
| `feedback_deal_flags` | Nom produit, detaillant, prix, type d'erreur, description, statut resolution |

**EF-BD-02** : Le chargement doit etre incremental via hachage SHA-256 des fichiers (`_load_metadata`).

**EF-BD-03** : Le systeme doit charger simultanement dans la BD locale (Docker) et production (Railway) quand `PRODUCTION_DATABASE_URL` est configure.

**EF-BD-04** : Les entrees orphelines de `dim_product` (non referencees par `fact_price`) doivent etre nettoyees apres chaque chargement.

**EF-BD-05** : Les tables de feedback (`feedback_survey`, `feedback_deal_flags`) ne doivent JAMAIS etre incluses dans `DROP_SQL` — les donnees utilisateur sont irrecuperables.

### 3.5 Tableau de bord web

Le service web doit offrir 10 pages accessibles via une barre laterale de navigation. Toutes les pages doivent etre responsives (mobile < 768px).

#### 3.5.1 Aubaines (`/deals`)

**EF-WEB-01** : Afficher les offres de la semaine sous forme de cartes avec :
- Visuel du produit (emoji par categorie)
- Badge de rabais en pourcentage
- Badge de marche (vert/bleu/rouge selon positionnement vs mediane)
- Ruban "Faux rabais" quand le prix est superieur a la mediane du marche
- Badge "Plus bas prix" quand c'est le prix le plus bas historique
- Prix de vente, prix regulier barre, economies
- Prix unitaire ($/kg, $/L, $/unite)
- Badge de categorie et detaillant
- Lien "Voir alternatives"
- Bouton d'ajout au panier
- Bouton de signalement d'erreur (drapeau)

**EF-WEB-02** : Supporter les filtres : categorie, detaillant, origine (local/importe/pays), recherche textuelle.

**EF-WEB-03** : Supporter 4 modes de tri :
- Plus gros rabais (`discount_pct DESC`)
- Meilleur vs marche (`vs_market_pct DESC`)
- Faux rabais (`vs_market_pct ASC`)
- Meilleur prix unitaire (`unit_price ASC`)

**EF-WEB-04** : Afficher des statistiques de synthese (nombre de produits, rabais moyen, economies totales, etc.).

**EF-WEB-05** : La pagination doit etre supportee.

#### 3.5.2 Comparateur (`/compare`)

**EF-WEB-06** : Permettre la recherche d'un produit avec autocompletion.

**EF-WEB-07** : Afficher les prix courants et reguliers estimes chez tous les detaillants portant le produit.

**EF-WEB-08** : Les prix estimes (produit absent de la circulaire courante) doivent etre identifies avec un badge "Prix estime" et une bordure en pointilles.

**EF-WEB-09** : Afficher un graphique d'historique des prix (Chart.js).

**EF-WEB-10** : Permettre de selectionner une carte et d'ajouter le produit au panier avec le detaillant choisi.

**EF-WEB-11** : Afficher les produits relies et substituts.

#### 3.5.3 Mon Panier (`/basket`)

**EF-WEB-12** : Permettre la construction d'une liste d'achats avec :
- Ajout par recherche avec autocompletion
- Choix du detaillant lors de l'ajout (affichage des prix disponibles)
- Ajustement des quantites
- Suppression d'articles

**EF-WEB-13** : Afficher un indicateur de meilleur prix quand un autre detaillant offre le produit moins cher.

**EF-WEB-14** : Calculer les economies par rapport aux prix reguliers estimes.

**EF-WEB-15** : Afficher le cout total du panier avec le nombre d'articles et les economies.

#### 3.5.4 Tendances (`/trends`)

**EF-WEB-16** : Afficher une carte de chaleur categorie × detaillant des prix moyens (Chart.js matrix).

**EF-WEB-17** : Afficher un classement des detaillants par prix (global et par categorie).

**EF-WEB-18** : Generer automatiquement 14+ constatations textuelles (detaillant le moins cher, leaders par categorie, tendances d'inflation, baisses de prix, promotions locales, volatilite).

#### 3.5.5 Quand acheter? (`/calendrier`)

**EF-WEB-19** : Afficher un calendrier de promotions sous forme de grille CSS (detaillants × dates).

**EF-WEB-20** : Afficher un graphique d'historique des prix pour le produit recherche.

**EF-WEB-21** : Predire la frequence de promotion (nombre d'observations avec `regular_price > price` / total).

#### 3.5.6 Explorateur (`/explorer`)

**EF-WEB-22** : Offrir une exploration en 3 niveaux :
1. Categories (dropdown)
2. Produits comparables dans la categorie (grille de cartes)
3. Produits individuels (normalized_names) avec prix, detaillants, badges de rabais

#### 3.5.7 Le coin de Mon Mart (`/monmart`)

**EF-WEB-23** : Afficher un tableau de bord personnalise avec les meilleures offres par categorie.

#### 3.5.8 Admin BD (`/admin`)

**EF-WEB-24** : Permettre la navigation de tous les produits en BD avec :
- Recherche textuelle
- Filtres : categorie, detaillant, date
- Pagination

#### 3.5.9 Normalisation (`/normalization`)

**EF-WEB-25** : Afficher les metriques de qualite de normalisation :
- Statistiques inter-detaillants (comparable_name et normalized_name)
- Estimation de precision
- Tableau des faux regroupements
- Graphique de distribution par categorie (doughnut Chart.js)

#### 3.5.10 Splash page et feedback

**EF-WEB-26** : Afficher une modale d'accueil au premier acces (localStorage) avec :
- Presentation de l'application et de ses 7 fonctionnalites
- Formulaire de sondage integre (7 notes sur 5 etoiles + note globale + commentaire)
- Les reponses sont stockees dans `feedback_survey` (PostgreSQL)

**EF-WEB-27** : Chaque carte de deal doit avoir un bouton de signalement (drapeau) permettant de reporter :
- Prix incorrect
- Quantite incorrecte
- Mauvais produit / nom incorrect
- Autre
- Les signalements sont stockes dans `feedback_deal_flags` (PostgreSQL)

### 3.6 Chatbot

**EF-CHAT-01** : L'assistant NutriPrix doit etre accessible via un bouton flottant (FAB) en bas a droite de toutes les pages.

**EF-CHAT-02** : Le chatbot doit utiliser GPT-4.1-mini avec appel de fonctions (function calling) et disposer de 10 outils :

| # | Outil | Description |
|---|-------|-------------|
| 1 | `search_products` | Rechercher des produits par nom |
| 2 | `get_price` | Prix chez tous les detaillants |
| 3 | `add_to_basket` | Ajouter au panier avec nom, detaillant |
| 4 | `get_deals` | Meilleures offres courantes |
| 5 | `get_price_history` | Historique des prix + verdict bonne affaire |
| 6 | `get_promotion_calendar` | Calendrier de promotions |
| 7 | `compare_basket` | Comparaison de cout inter-detaillants |
| 8 | `get_trends` | Tendances et analyses |
| 9 | `get_retailer_ranking` | Classement des detaillants |
| 10 | `navigate_to` | Navigation vers une page du site |

**EF-CHAT-03** : Le chatbot doit supporter un maximum de 5 tours d'appels d'outils par requete.

**EF-CHAT-04** : L'historique de conversation doit etre limite a 20 messages (gere cote client).

**EF-CHAT-05** : Le cout par tour doit rester sous ~0,005$.

### 3.7 Pipeline hebdomadaire

**EF-PIP-01** : Le pipeline doit enchainer 5 etapes dans l'ordre :

| # | Etape | Retry max | Delai | Cout estime |
|---|-------|-----------|-------|-------------|
| 1 | Telechargement | 3 | 30s | 0$ |
| 2 | Extraction | 2 | 60s | ~5$/tentative |
| 3 | Normalisation | 2 | 30s | ~2$/tentative |
| 4 | Chargement BD | 3 | 10s | 0$ |
| 5 | Tests de fumee | 1 | — | 0$ |

**EF-PIP-02** : Chaque etape doit passer des portes de qualite configurables :
- Telechargement : taille PDF entre 100 Ko et 50 Mo; minimum 5/6 detaillants
- Extraction : entre 80 et 500 produits par detaillant
- Normalisation : ≥90% couverture prix unitaires, ≥80% precision, <2% noms vides
- Chargement BD : divergence ≤5% entre fichiers et BD

**EF-PIP-03** : Le budget total hebdomadaire ne doit pas depasser 25$ (configurable).

**EF-PIP-04** : Des notifications par courriel doivent etre envoyees en cas de succes, avertissement ou echec (SMTP Gmail).

**EF-PIP-05** : Le pipeline doit supporter les options CLI : `--dry-run`, `--step`, `--skip-notify`, `--skip-smoke`, `--test-notify`.

**EF-PIP-06** : Codes de sortie : 0 = succes, 1 = avertissement, 2 = echec, 3 = erreur de configuration.

### 3.8 Evaluation et benchmark

**EF-EVAL-01** : Le systeme doit supporter un jeu d'entrainement (6 pages, 20260212) et un jeu de test (6 pages, 20260305) avec des fichiers de verite terrain verifies manuellement.

**EF-EVAL-02** : Les benchmarks doivent calculer le rappel, la precision et le F-score pour tous les attributs (noms, origines, quantites, prix de vente, prix reguliers).

**EF-EVAL-03** : L'evaluation de la normalisation doit inclure :
- Evaluation par heuristiques de ratio de prix (gold standard)
- Etude d'ablation (8 configurations)
- Comparaison avec des baselines (exact, Jaccard, TF-IDF)
- Intervalles de confiance bootstrap (2000 re-echantillonnages)

---

## 4. Exigences non fonctionnelles

### 4.1 Performance

**ENF-PERF-01** : L'extraction d'une circulaire complete (~10 pages) doit prendre moins de 10 minutes.

**ENF-PERF-02** : La normalisation de toutes les circulaires d'une semaine (~6 fichiers) doit prendre moins de 5 minutes.

**ENF-PERF-03** : Le post-traitement local (`--reprocess`) doit s'executer en moins de 10 secondes.

**ENF-PERF-04** : Les endpoints API doivent repondre en moins de 2 secondes sous charge normale.

**ENF-PERF-05** : Les metriques de normalisation doivent etre mises en cache (TTL de 5 minutes).

### 4.2 Fiabilite

**ENF-FIAB-01** : Tous les appels API VLM doivent supporter le retry infini avec backoff exponentiel (5s → 120s max) en cas d'erreur 429.

**ENF-FIAB-02** : Le chargement en BD doit etre incremental (hash SHA-256) pour eviter les doublons.

**ENF-FIAB-03** : Le pipeline doit supporter la reprise automatique — les pages deja extraites sont ignorees.

**ENF-FIAB-04** : Les tables de feedback utilisateur ne doivent jamais etre supprimees, meme lors d'un `--reset` de la base.

### 4.3 Precision

Les seuils d'exactitude minimaux sont bases sur le benchmark GPT-5.2 (6 pages, 141 produits) :

| Attribut | Seuil minimum (F-score) |
|----------|------------------------|
| Noms de produits | 90% |
| Origines (fruits et legumes frais) | 85% |
| Quantites | 85% |
| Prix de vente | 90% |
| Prix reguliers | 85% |
| Precision de normalisation | 80% |
| Couverture prix unitaires | 90% |

### 4.4 Securite

**ENF-SEC-01** : Les cles API (OpenAI, Anthropic, Mistral) doivent etre stockees dans des variables d'environnement (`.env`), jamais dans le code.

**ENF-SEC-02** : Les requetes SQL doivent utiliser des parametres prepares (`%s`) pour prevenir l'injection SQL.

**ENF-SEC-03** : Le fichier `.env` ne doit jamais etre commite dans le depot Git.

### 4.5 Deploiement

**ENF-DEP-01** : Le service web doit etre deploye sur Railway avec un Dockerfile slim (`requirements-web.txt`, ~6 dependances, sans torch).

**ENF-DEP-02** : Le domaine personnalise `www.nutriprix.ca` doit etre configure avec CNAME DNS.

**ENF-DEP-03** : L'infrastructure locale doit fonctionner via Docker Compose avec 3 services principaux :
- `postgres` (PostgreSQL 13, port 5432)
- `viz-service` (Flask, port 5001→5000)
- `pipeline` (execution a la demande, profil `pipeline`)

**ENF-DEP-04** : Le deploiement doit exclure `data/`, `.venv/`, `docs/`, `scripts/`, `tests/` (`.railwayignore`).

### 4.6 Responsive et accessibilite

**ENF-RESP-01** : Toutes les pages doivent etre responsives avec des styles `@media (max-width: 768px)`.

**ENF-RESP-02** : La barre laterale doit se transformer en barre d'onglets en bas sur mobile.

**ENF-RESP-03** : Le formatage des prix doit suivre la convention quebecoise (virgule decimale : 3,99$).

**ENF-RESP-04** : L'interface doit etre entierement en francais.

---

## 5. API REST

### 5.1 Endpoints principaux

| Endpoint | Methode | Description |
|----------|---------|-------------|
| `/api/deals` | GET | Offres paginables avec filtres (categorie, detaillant, origine, recherche, tri) |
| `/api/deals/stats` | GET | Statistiques de synthese, listes de categories/detaillants/origines |
| `/api/compare/<produit>` | GET | Prix inter-detaillants (courants + estimes), historique, produits relies |
| `/api/suggestions?q=` | GET | Autocompletion sur tous les produits (retourne `{value, label}`) |
| `/api/basket/compare` | POST | Comparaison du cout d'un panier, repartition optimale |
| `/api/trends/heatmap` | GET | Matrice categorie × detaillant des prix moyens |
| `/api/trends/ranking` | GET | Classement des detaillants (global ou par categorie) |
| `/api/trends/insights` | GET | 14+ constatations auto-generees |
| `/api/historique/product/<nom>` | GET | Historique de prix, verdict bonne affaire |
| `/api/historique/category-trends` | GET | Inflation par categorie sur toutes les semaines |
| `/api/calendrier/product/<nom>` | GET | Grille de promotions (detaillants × dates), prediction de frequence |
| `/api/explorer/categories` | GET | Liste des categories |
| `/api/explorer/<categorie>` | GET | Produits comparables dans une categorie |
| `/api/explorer-products/<nom>` | GET | Produits individuels pour un nom comparable |
| `/api/monmart` | GET | Offres personnalisees par categorie |
| `/api/monmart/stats` | GET | Statistiques Mon Mart |
| `/api/admin/products` | GET | Navigateur de produits avec pagination |
| `/api/normalization/metrics` | GET | Metriques de qualite de normalisation (cache 5 min) |
| `/api/chat` | POST | Chatbot (messages + historique → reponse + actions) |
| `/api/health` | GET | Verification de sante |

### 5.2 Endpoints de feedback

| Endpoint | Methode | Description |
|----------|---------|-------------|
| `/api/feedback/survey` | POST | Soumettre un sondage (7 notes + globale + commentaire) |
| `/api/feedback/survey/results` | GET | Consulter les resultats (admin) avec moyennes |
| `/api/feedback/deal-flag` | POST | Signaler un deal inexact |
| `/api/feedback/deal-flags` | GET | Lister les signalements (filtrable `?resolved=false`) |
| `/api/feedback/deal-flags/<id>/resolve` | PATCH | Marquer un signalement comme resolu |

### 5.3 Logique metier cle

**Prix juste du marche :**
- `fair_price` : mediane (`PERCENTILE_CONT(0.5)`) sur les detaillants portant le produit (minimum 3 detaillants)
- `vs_market_pct` : `ROUND((1 - prix / mediane) * 100)` — positif = sous le marche, negatif = au-dessus

**Verdict bonne affaire :**
- Excellent : ≥15% sous la moyenne 11 semaines
- Bon : ≥5% sous la moyenne
- Moyen : ±5%
- Mauvais : >5% au-dessus

---

## 6. Dependances externes

| Fournisseur | Modele | Utilisation | Cout approximatif |
|-------------|--------|-------------|-------------------|
| OpenAI | GPT-5.2 | Extraction VLM (6 etapes) | ~0,21$/page |
| OpenAI | GPT-4.1-mini | Chatbot conversationnel | ~0,003$/tour |
| Anthropic | Claude Sonnet | Verification croisee etape 6 | Inclus dans etape 6 |
| Mistral AI | Mistral Large 3 | Normalisation (texte seul) | ~0,20$/fichier |
| circulaires.com | — | Source des circulaires | Gratuit |
| Statistique Canada | — | Indicateurs economiques | Gratuit |

Budget hebdomadaire total : ~7-10$ (extraction ~5$ + normalisation ~2$). Maximum configure : 25$/semaine.

---

## 7. Infrastructure et configuration

### 7.1 Fichiers de configuration

| Fichier | Role |
|---------|------|
| `config/pipeline_config.yaml` | Seuils du pipeline, politique de retry, budget, SMTP, tests de fumee |
| `config/docker-compose.yml` | Services Docker : PostgreSQL, viz-service, pipeline, Airflow |
| `config/Dockerfile` | Conteneur pipeline (poppler + Python) |
| `config/Dockerfile.viz` | Conteneur viz-service |
| `Dockerfile` | Image de production Railway (slim) |
| `railway.json` | Configuration Railway |
| `.railwayignore` | Fichiers exclus du deploiement |
| `requirements-web.txt` | Dependances web de production |
| `.env` | Secrets locaux (cles API, BD) |

### 7.2 Variables d'environnement requises

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | Cle API OpenAI (extraction + chatbot) |
| `ANTHROPIC_API_KEY` | Cle API Anthropic (verification croisee) |
| `MISTRAL_API_KEY` | Cle API Mistral (normalisation) |
| `DATABASE_URL` ou `POSTGRES_HOST/DB/USER/PASSWORD` | Connexion BD locale |
| `PRODUCTION_DATABASE_URL` | Connexion BD Railway (optionnel) |
| `PIPELINE_SMTP_USER` | Courriel SMTP pour notifications |
| `PIPELINE_SMTP_PASS` | Mot de passe SMTP |
| `PIPELINE_ALERT_EMAIL` | Destinataire des alertes |

---

## 8. Tests et assurance qualite

### 8.1 Tests unitaires et d'integration

| Suite | Fichier | Nombre | Couverture |
|-------|---------|--------|------------|
| Normalisation | `tests/test_normalization.py` | 75+ tests, 10 classes | Singularisation, poids/volumes, prix unitaires, `make_comparable()`, marques, de-generalisation, groupement flou |
| Chargeur BD | `tests/test_load_db.py` | — | Schema, chargement incremental, nettoyage orphelins |
| Pipeline E2E | `tests/test_pipeline_e2e.py` | — | Flux complet du pipeline |
| Service web | `tests/test_viz_service.py` | — | Reponses HTTP, 32 routes |

### 8.2 Benchmarks

| Script | Jeu de donnees | Pages | Produits GT |
|--------|---------------|-------|-------------|
| `benchmark_accuracy_train_data.py` | Train (20260212) | 6 | 141 |
| `benchmark_accuracy_test_data.py` | Test (20260305) | 6 | 130 |

### 8.3 Evaluation de la normalisation

| Script | Type | Methode |
|--------|------|---------|
| `evaluate_normalization.py` | Gold standard | Heuristiques de ratio de prix, courbes PR |
| `evaluate_advanced.py --ablation` | Ablation | 8 configurations testees |
| `evaluate_advanced.py --baselines` | Baselines | Exact, Jaccard, TF-IDF |
| `evaluate_advanced.py --bootstrap` | IC | Bootstrap 2000 re-echantillonnages |

---

## 9. Donnees actuelles (mars 2026)

| Metrique | Valeur |
|----------|--------|
| Detaillants | 6 |
| Semaines de donnees | 13+ |
| Fichiers de circulaires | 78+ |
| Produits normalises | 23 000+ |
| Noms comparables uniques | 2 770+ |
| Noms normalises uniques | ~8 500 |
| Inter-detaillants (comparable, 2+) | 615 |
| Inter-detaillants (comparable, 6/6) | 136 |
| Couverture prix unitaires | ~95% |
| Noms normalises vides | 0 |

---

## 10. Glossaire

| Terme | Definition |
|-------|-----------|
| VLM | Vision Language Model — modele de langage multimodal capable d'analyser des images |
| comparable_name | Racine taxonomique d'un produit pour maximiser la comparaison inter-detaillants |
| normalized_name | Nom d'affichage riche preservant les marques et descripteurs |
| fair_price | Prix juste du marche base sur la mediane des prix inter-detaillants |
| faux rabais | Produit annonce "en promotion" mais au-dessus de la mediane du marche |
| CV | Coefficient de variation (ecart-type / moyenne × 100) — mesure de consistance des prix |
| DPI dual | Strategie de resolution differenciee (300 pour le texte large, 500 pour le texte petit/barre) |
| post-traitement local | Phase 2 de normalisation sans appels API (singularisation, de-generalisation, prix unitaires) |
