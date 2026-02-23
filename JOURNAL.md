# Journal de développement — Système de collecte et d'extraction de circulaires

## Contexte du projet

Ce projet a été développé dans le cadre du cours MIGD (Session 7) à l'UQAM. L'objectif est de bâtir un système complet pour collecter les circulaires d'épiceries du Québec, en extraire les données de produits (noms, origines, quantités, prix de vente, prix réguliers), et visualiser le tout dans un tableau de bord web. Six détaillants sont supportés : Adonis, IGA, Maxi, Metro, Provigo et Super C.

Ce document retrace chronologiquement toutes les étapes, les approches essayées, les succès et les échecs rencontrés au fil du développement.

---

## Phase 1 : Mise en place et téléchargement des circulaires (10–17 décembre 2025)

Le projet a débuté le 10 décembre 2025 avec un simple README. Dès le 17 décembre, j'ai développé le système de téléchargement automatique des circulaires PDF. J'ai commencé par les trois premiers détaillants (Adonis, IGA, Maxi), puis ajouté les trois autres (Metro, Provigo, Super C) le même jour. Chaque détaillant a sa propre logique de scraping puisque les sites web sont tous différents.

J'ai aussi ajouté une détection de doublons pour éviter de re-télécharger des circulaires déjà présentes. Le téléchargeur a été amélioré à plusieurs reprises par la suite, notamment pour corriger l'extraction de la date et pour résoudre un problème de résolution des PDFs téléchargés.

## Phase 2 : OCR avec PaddleOCR — la première tentative (25 décembre 2025)

Ma première approche pour l'extraction des données a été d'utiliser PaddleOCR, un moteur OCR open source. L'idée était de faire tourner l'OCR localement pour détecter les blocs de texte sur chaque page, puis de regrouper les résultats en produits structurés. J'ai développé `ocr_paddle.py` avec une logique assez élaborée de regroupement spatial des blocs de texte, un dictionnaire de produits (`product_dictionary.py`) pour aider à la reconnaissance, et un service de visualisation Flask (`viz_service.py`) pour afficher les résultats dans un tableau de bord.

Le 25 décembre, le système OCR était fonctionnel et j'ai commencé à accumuler des extractions. J'ai également mis en place un `document_ai_service.py` qui utilisait un LLM (d'abord Mistral via Pixtral, puis OpenAI GPT-4o) pour structurer le texte OCR en données de produits. Le lendemain, j'ai ajouté les extractions de la deuxième semaine de circulaires, ce qui m'a permis de valider que le système tournait de bout en bout.

Le problème principal avec PaddleOCR, c'est que la qualité de l'extraction restait médiocre. Les circulaires d'épicerie sont des documents visuellement complexes — beaucoup de couleurs, des prix affichés dans des formats variés, des textes superposés sur des images de produits. L'OCR avait du mal avec les prix barrés (prix réguliers), les origines en petit caractère, et confondait souvent les informations entre produits adjacents.

## Phase 3 : Tableau de bord et indicateurs économiques (28 décembre 2025 – 9 janvier 2026)

En parallèle des problèmes d'extraction, j'ai travaillé sur le frontend. J'ai ajouté les indicateurs économiques de Statistique Canada (inflation, IPC alimentaire) et construit une page d'analyse avec des histogrammes de l'inflation. Le tableau de bord Flask a subi de nombreuses itérations d'UI entre le 28 décembre et le 4 janvier — corrections de bugs d'affichage, améliorations visuelles, modifications au frontend. J'ai aussi dockerisé le système pour faciliter le déploiement.

Les circulaires du 1er et du 8 janvier 2026 ont été ajoutées et extraites avec le système OCR existant. Même si les résultats n'étaient pas parfaits, ça me permettait d'accumuler des données pour le tableau de bord.

## Phase 4 : Pivot vers une approche VLM directe (19 janvier 2026)

Le 19 janvier, j'ai fait un changement de direction important. Plutôt que de passer par l'OCR puis un LLM pour structurer le texte, j'ai décidé d'envoyer les images directement à un modèle de vision (VLM). J'ai expérimenté avec plusieurs approches en parallèle :

1. **Approche hybride OCR + VLM** (`ocr_hybrid_vlm.py`) : PaddleOCR détecte les blocs de texte, puis GPT-4o extrait les données structurées avec le contexte OCR. L'idée était de combiner la précision spatiale de l'OCR avec la compréhension contextuelle du VLM.

2. **Approche hybride V2** (`ocr_hybrid_vlm_v2.py`) : Deux passes — une première pour extraire tous les produits et prix de vente, une seconde pour enrichir avec les prix réguliers.

3. **Approche hybride optimisée** (`ocr_hybrid_optimized.py`) : Version optimisée pour l'exécution locale, combinant PaddleOCR avec un VLM optionnel.

4. **Approche VLM pure** (améliorations à `ocr_llm.py`) : Passage direct de l'image au LLM avec des prompts structurés, sans OCR intermédiaire. J'ai ajouté le redimensionnement intelligent des images, un meilleur encodage, et le support multi-provider (OpenAI, Anthropic, Mistral).

Le module `validation_service.py` a aussi été créé à ce stade pour valider les résultats d'extraction.

J'ai aussi corrigé un bug dans le téléchargeur de circulaires le 24 janvier et ajouté les flyers de Provigo et Super C du 22 janvier.

## Phase 5 : L'architecture en 6 étapes — le tournant (2–3 février 2026)

Le 2 février, j'ai complètement repensé l'architecture d'extraction. Au lieu d'essayer de tout extraire en une seule passe, j'ai découpé le problème en étapes distinctes, chacune ciblée sur un seul attribut. C'est cette approche qui a donné les meilleurs résultats.

**Étape 1 — Extraction des noms** : Le VLM reçoit l'image et doit extraire uniquement les noms de produits. Pour les pages longues, l'image est divisée en sections superposées pour réduire la confusion. Le premier test a donné **98,9% de F1-score** — un résultat très encourageant qui a validé l'approche par étapes.

**Étape 2 — Extraction des origines** : Pour chaque produit identifié à l'étape 1, le VLM cherche le pays d'origine. Cette étape utilise les coordonnées de section (`_section_bounds`) pour envoyer uniquement la portion pertinente de l'image.

**Étape 3 — Extraction des quantités** : Même logique — le VLM reçoit la section d'image et la liste de produits, et doit associer les quantités (lb, kg, g, unité).

**Étape 4 — Extraction des prix de vente** : Les prix promotionnels, généralement affichés en gros sur les circulaires.

**Étape 5 — Extraction des prix réguliers** : Les prix barrés, souvent en petit caractère. C'est l'étape la plus difficile. J'ai mis en place un système de **validation en deux passes** : le VLM extrait les prix réguliers, puis un second appel vérifie les résultats suspects (rabais supérieurs à 50%). Ce système de self-correction a permis d'atteindre une précision proche de 100% sur les prix de vente.

Le même jour, j'ai aussi développé un orchestrateur (`orchestrator.py`) qui enchaîne les 6 étapes automatiquement, avec support pour la reprise en cas d'interruption. L'orchestrateur convertit le PDF en images, gère la pagination, et sauvegarde les résultats intermédiaires.

Le 3 février, j'ai étendu les tests à plusieurs nouvelles pages de circulaires et les résultats étaient excellents. L'approche 5 étapes avec validation en 2 passes a donné environ 80% de précision globale, mais le rappel des noms était très élevé.

## Phase 6 : Étape 6 — Validation et correction (5 février 2026)

Le 5 février, j'ai ajouté une sixième étape de validation qui effectue trois tâches :

1. **Détection de doublons** : Identifie les produits avec des noms similaires (>85% de similarité) en utilisant le VLM pour confirmer s'il s'agit de vrais doublons, puis supprime celui avec le moins d'attributs.

2. **Ré-extraction des origines manquantes** : Pour les produits frais (fruits, légumes, viandes, poissons) sans origine, tente une seconde extraction avec un prompt plus ciblé. Si OpenAI échoue, essaie avec Anthropic Claude (différents VLM lisent différents textes mieux).

3. **Ré-extraction des prix réguliers manquants** : Si certains produits ont des prix réguliers mais d'autres non, tente une extraction ciblée pour les manquants.

J'ai aussi procédé à un grand nettoyage du code — suppression des fichiers obsolètes (`ocr_paddle.py`, `product_dictionary.py`, `validation_service.py`, les anciens tests) et restructuration du projet en déplaçant les fichiers d'extraction dans `src/extraction/`.

### Optimisations de l'étape 5 et 6 (5 février 2026)

En travaillant sur l'amélioration de la précision, j'ai testé 8 optimisations différentes, en gardant ou rejetant chacune en fonction des résultats mesurés :

- **Correction de l'encodage** (gardée) : Les étapes 3-5 utilisaient une limite de 4,5 Mo pensée pour Anthropic, mais elles tournent sur OpenAI qui accepte 20 Mo.
- **Amélioration d'image** (gardée) : Ajout de contraste (1,5x) et de netteté (2x) pour l'étape 6. Aide à lire les petits textes.
- **Mots-clés étendus** (gardée) : Plus de noms de viandes et poissons déclenchent la ré-extraction d'origines.
- **Deuxième passe Anthropic pour les origines** (gardée) : Après l'échec d'OpenAI, essayer avec Claude.
- **Vérification par ensemble ancré** (remplacée) : Envoyer les prix extraits à un second VLM pour vérification — souffrait de biais d'ancrage, le second LLM confirmait les erreurs.
- **DPI 400** (revertée) : Les images à 400 DPI dépassaient la limite de 5 Mo d'Anthropic, causant des échecs en cascade.
- **Extraction aveugle Anthropic** (gardée) : Envoyer uniquement les noms de produits (sans les prix extraits) à Anthropic pour une extraction indépendante, puis résoudre les désaccords par proximité à la médiane des rabais. Corrige les grosses erreurs sans biais d'ancrage.
- **Vote majoritaire multi-température** (gardée) : Exécuter l'extraction des prix réguliers à trois températures (0,1, 0,3, 0,5) et prendre le vote majoritaire. C'est l'amélioration la plus significative — la précision des prix réguliers est passée de ~78% à 88%.

Leçon clé : ne jamais montrer les valeurs extraites au LLM qui vérifie, sinon il confirme les erreurs par biais d'ancrage. L'échantillonnage multi-température filtre efficacement les confusions de chiffres aléatoires.

## Phase 7 : Ground truth, benchmarking et migration GPT-5.2 (16 février 2026)

Le 16 février, j'ai résolu un problème de résolution dans le téléchargeur de circulaires, puis j'ai préparé un benchmark rigoureux. J'ai créé des fichiers de vérité terrain (ground truth) pour 6 pages de circulaires du 12 février 2026 (une page par détaillant) en vérifiant manuellement chaque produit.

J'ai ensuite migré le pipeline de GPT-4o vers GPT-5.2 d'OpenAI. La migration était simple — un changement de modèle dans la configuration. J'ai exécuté les extractions sur les 6 pages de benchmark, puis développé un script de comparaison (`benchmark_accuracy_gpt52.py`) avec des comparaisons floues :
- Normalisation des accents et ligatures (œ → oe)
- Origines comparées par ensemble (insensible à l'ordre, "ou" ≡ ",")
- Quantités normalisées (espaces, virgules décimales, synonymes d'unités)
- Tolérances pour viandes/produits laitiers (origines non requises), quantités "unité" vs grammes spécifiques, et variantes "ou"

### Résultats finaux du benchmark GPT-5.2

| Attribut | Précision |
|----------|-----------|
| Rappel des noms | 94,3% |
| Précision des noms | 86,4% |
| Origines | 85,7% |
| Quantités | 91,0% |
| Prix de vente | 96,2% |
| Prix réguliers | 85,7% |

Par rapport au benchmark précédent avec GPT-4o, les prix réguliers se sont nettement améliorés (+14 pp) et les quantités ont progressé (+5,9 pp). Les prix de vente restent excellents à 96,2%. Le rappel des noms et les origines ont légèrement diminué, probablement dû aux pages de benchmark plus variées (viandes, produits laitiers, boissons — pas seulement fruits et légumes).

## Phase 8 : Corrections de précision et extraction en lot (19–22 février 2026)

### Améliorations de précision (19 février)

Suite au benchmark GPT-5.2, j'ai identifié que certaines combinaisons détaillant/attribut étaient en dessous de 75% de précision, notamment les prix réguliers de Metro (64,7%) et les origines de Maxi (66,7%). J'ai analysé les causes profondes et apporté des corrections ciblées :

**Étape 2 — Origines des produits emballés** : Le prompt demandait au VLM de ne pas extraire les origines pour les produits emballés/transformés. Mais certains de ces produits affichent un drapeau québécois ou un texte d'origine sur la circulaire. J'ai modifié le prompt pour distinguer : « ne devine pas l'origine basée sur la marque, MAIS si tu vois un drapeau ou texte d'origine imprimé, extrais-le ». J'ai aussi ajouté un guide visuel pour distinguer le drapeau du Québec (fond bleu, fleur de lys → « Québec ») du drapeau du Canada (rouge-blanc, feuille d'érable → « Canada »).

**Étape 5 — Produits multi-formats** : Les produits ménagers (Dawn, Bounty, Tide, etc.) montrent plusieurs tailles/formats avec des prix différents. Le VLM lisait parfois le prix régulier du petit format au lieu du format principal. J'ai ajouté une instruction de prendre le prix régulier le plus élevé visible, et un mécanisme de détection des quantités en range (ex: « 535-982 ml ») pour déclencher une vérification supplémentaire.

**Étape 6 — Ré-extraction des origines élargie** : La ré-extraction ne ciblait que les produits frais. J'ai élargi le périmètre : si plus de 30% des produits d'une page ont déjà une origine, les produits non-frais sans origine sont aussi renvoyés au VLM.

### Extraction en lot — Première tentative (19–20 février)

J'ai créé `run_batch_extraction.py` pour automatiser l'extraction des 54 circulaires (6 détaillants × 9 semaines, 606 pages au total). La première version utilisait une parallélisation au niveau des circulaires : le ThreadPoolExecutor lançait N circulaires simultanément, et chaque circulaire traitait ses pages séquentiellement.

**Adonis** (9 circulaires, 84 pages) : Extraction réussie en ~75 minutes avec concurrence 4, zéro erreur 429. Les fichiers par page ont ensuite été fusionnés en un fichier par circulaire à la demande de l'utilisateur.

**IGA** (9 circulaires, 162 pages) : 8/9 circulaires complétées avec succès. Pendant l'extraction de la dernière (iga_20260212), j'ai lancé Maxi en parallèle, ce qui a déclenché des erreurs 429 massives — 74 429 pour IGA et 246 pour Maxi. Les pages 10-14 de iga_20260212 se sont retrouvées vides (0 produit), et toutes les pages de Maxi également.

**Cause racine des 429** : L'API OpenAI a une limite de taux stricte. Avec 2 détaillants en concurrence (même à faible parallélisme), le nombre total de requêtes API simultanées (6 étapes × N sections × multi-température) dépassait largement la limite. Le mécanisme de retry initial (5 tentatives max) était insuffisant — les requêtes échouaient définitivement après 5 essais.

**Corrections apportées** :
1. Passage au retry infini avec backoff exponentiel (5s, 10s, 20s... plafonné à 120s) dans `ocr_llm.py` pour OpenAI et Anthropic
2. Fusion automatique des fichiers par page en un seul fichier par circulaire (`{retailer}_{date}.json`)
3. Détection des circulaires déjà fusionnées pour ne pas les retraiter

### Quota épuisé (20 février)

Le lendemain, toutes les requêtes retournaient un 429 « quota exceeded » — le crédit OpenAI était épuisé. Contrairement aux rate limits temporaires, ce type d'erreur ne se résout pas en attendant. Il a fallu ajouter des crédits au compte OpenAI.

### Extraction en lot — Version finale avec concurrence par page (22 février)

La version finale du script utilise une parallélisation au niveau des pages plutôt que des circulaires. Chaque page est un work item indépendant dans le ThreadPoolExecutor, ce qui permet d'avoir 8 pages de circulaires différentes en traitement simultané. Un mécanisme thread-safe (`flyer_page_tracker`) suit la complétion de chaque circulaire et déclenche la fusion quand toutes les pages sont terminées.

**Résultats finaux** :
- 54 circulaires extraites (37 nouvelles + 17 déjà complètes)
- 430 pages traitées en 1,9 heures (3,8 pages/minute)
- 11 644 produits extraits au total
- 0 échec, 1 seul 429 transitoire (auto-réessayé)
- Concurrence 8 sans problème de rate limit

| Détaillant | Circulaires | Produits |
|------------|-------------|----------|
| Adonis | 9 | 1 944 |
| IGA | 9 | 2 190 |
| Maxi | 9 | 1 714 |
| Metro | 9 | 2 489 |
| Provigo | 9 | 1 461 |
| Super C | 9 | 1 847 |
| **Total** | **54** | **11 644** |

---

## Rétrospective et leçons apprises

**Ce qui a fonctionné :**
- L'approche par étapes (un attribut à la fois) plutôt que tout-en-un
- La division des pages en sections superposées pour réduire la confusion
- La validation en deux passes avec self-correction
- Le vote majoritaire multi-température pour filtrer le bruit aléatoire
- L'ensemble cross-provider (OpenAI + Anthropic) pour attraper les erreurs
- La parallélisation par page plutôt que par circulaire — 8 pages simultanées sans 429
- Le retry infini avec backoff exponentiel pour les erreurs transitoires

**Ce qui n'a pas fonctionné :**
- PaddleOCR seul — trop d'erreurs sur les documents visuellement complexes
- Les approches hybrides OCR + VLM — la complexité supplémentaire n'apportait pas assez de valeur par rapport au VLM pur
- La vérification par ensemble avec ancrage — le biais d'ancrage est réel et pernicieux
- L'augmentation du DPI sans compression adaptée par provider
- La parallélisation de plusieurs détaillants simultanément — déclenche des 429 massifs même à faible concurrence
- Le retry limité (5 tentatives) — insuffisant pour les rafales de 429, cause des données vides silencieuses

**Pistes d'amélioration future :**
- Améliorer le rappel des noms en ajustant les seuils de déduplication
- Ré-essayer le DPI 400 maintenant que la compression par provider est en place
- Ajouter plus de pages de benchmark pour une évaluation plus robuste
- Explorer le fine-tuning d'un modèle de vision sur les circulaires d'épicerie
- Distinguer les erreurs de quota (429 permanent) des rate limits (429 temporaire) dans `ocr_llm.py`
