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

## Phase 9 : Normalisation et comparaison inter-détaillants (22 février 2026)

Avec les 11 644 produits extraits de 54 circulaires, l'étape suivante était de permettre la comparaison de prix entre les détaillants. Le défi : le même produit peut s'appeler « Avocats Hass biologiques du Mexique » chez Adonis, « Avocat Hass bio » chez Metro, et « Avocats » chez Maxi. Pour comparer, il faut ramener ces noms à une forme commune.

### Construction du pipeline de normalisation

J'ai créé `normalize_outputs.py`, un script qui lit les fichiers JSON extraits et ajoute à chaque produit trois nouveaux champs :

1. **`category`** : Catégorie du produit (Fruits et légumes, Viande, Boulangerie, etc.) — assignée par un LLM (GPT-5.2 en mode texte seul, sans image)
2. **`normalized_name`** : Nom générique nettoyé par le LLM, sans marque fabricant, sans provenance, au singulier
3. **`comparable_name`** : Transformation locale supplémentaire du nom normalisé pour le matching cross-détaillant

Le script utilise GPT-5.2 en mode texte uniquement (pas de vision) avec un prompt qui instruit le modèle à retirer les marques fabricant, les tailles, les contenants, les origines, et à mettre au singulier. Le traitement est fait en lots de 50 produits pour limiter les appels API.

Une fonctionnalité de **séparation des produits « ou »** a aussi été ajoutée : quand un nom contient deux produits différents reliés par « ou » (ex: « Avocats ou oranges »), le LLM les sépare en deux entrées distinctes. Mais les variantes d'un même produit (ex: « Filet de saumon régulier ou mariné ») restent groupées.

### Le champ `comparable_name` — post-traitement local

Le `comparable_name` est dérivé du `normalized_name` par une série de transformations locales rapides (sans appel API) :

1. **Suppression des accents** : « Légume mélangé » → « legume melange »
2. **Suppression de descripteurs** par regex : préparation (désossé, mariné, fumé, surgelé), taille (gros, petit, moyen), origines résiduelles (du Québec, du Mexique), marques résiduelles (Délices du Marché, Sans Nom)
3. **Regroupement flou** : Les noms dans la même catégorie avec >85% de similarité (SequenceMatcher) sont fusionnés vers la forme la plus courte

### Premiers résultats

Le premier passage a donné **4 289 noms comparables uniques** pour 17 184 produits (les 11 644 originaux plus les entrées dédoublées par le splitting « ou »). Cependant, seulement **415 produits apparaissaient chez 4+ détaillants** sur 6, et **68% des noms n'apparaissaient que chez un seul détaillant**.

Ce résultat semblait trop bas — ces six épiceries vendent largement les mêmes produits de base. J'ai donc entamé une investigation approfondie pour comprendre pourquoi et tenter d'améliorer le matching.

### Investigation des noms à un seul détaillant

Une analyse détaillée a révélé plusieurs causes :

- **~40% sont des produits véritablement uniques** : produits ethniques chez Adonis (halloumi, labneh, feuille de vigne), exclusivités de marque (K-Cup, Nespresso), produits de niche. C'est normal et attendu.
- **Divergence de prépositions** : « tartinade de noisettes » vs « tartinade aux noisettes » — le même produit avec une préposition différente
- **Descripteurs résiduels non nettoyés** : « pané », « moulu », « rôti », « grillé » — des mots de préparation qui n'étaient pas dans les patterns de suppression
- **Contenu entre parenthèses** : artéfacts OCR comme « (pâtisserie) », « (format économique) »
- **Modificateurs de qualité** : « original », « classique », « premium »

### Tentatives d'amélioration locale — résultats mitigés

J'ai testé systématiquement 7 approches différentes, en mesurant l'impact de chacune sur le nombre de produits à 4+ détaillants :

**1. Suppression des mots vides français** (testée puis revertée) : Retirer « de », « du », « des », « aux », « au », « le », « la », etc. Isolément, ça donnait +2 produits à 4+. Mais combiné avec les nouveaux patterns (ci-dessous), le résultat était *pire* que les patterns seuls — les mots vides modifient les séquences de caractères de façon qui perturbait le SequenceMatcher, cassant des groupements flous qui fonctionnaient auparavant.

**2. Nouveaux patterns de descripteurs** (gardée, +2) : Ajout de 14 patterns de suppression : cuisson (pané, moulu, rôti, grillé, cuit, cru, frit, farci, mélangé), qualité (original, classique, traditionnel, premium, deluxe, enrichi, fortifié), contenants (en sachet, en pot, en boîte), contenu entre parenthèses, et nombres en fin de nom. Impact modeste mais positif : 4 126 noms uniques (+163 regroupements).

**3. Tri alphabétique des tokens dans le matching flou** (testée puis revertée) : Trier les mots avant de comparer (pour que « sauce tomate » matche « tomate sauce »). A causé une *dégradation* de 427 à 410 produits à 4+ — le tri altérait les ratios de similarité de façon inattendue.

**4. Abaissement du seuil de similarité** de 0,85 à 0,80 (rejetée) : A donné +9 produits à 4+ mais introduisait des faux positifs inacceptables : « bavette » fusionnée avec « boulette », « veau » avec « agneau ».

**5. Similarité Token Jaccard** (testée, impact marginal) : Mesurer le recouvrement des mots plutôt que la séquence de caractères. Donnait +4 à 4+ mais au prix de fusions erronées.

**6. Regroupement cross-catégorie** (rejetée) : Permettre le matching entre catégories différentes. Impact nul — les produits similaires sont déjà dans la même catégorie.

**7. Synonymes** comme dinde/dindon (testée, impact nul) : Trop peu de cas pour faire une différence mesurable.

### Constat : les limites du post-traitement local

Après tous ces tests, le résultat final du post-traitement local était de **416 produits à 4+ détaillants** (+1 par rapport au baseline de 415). Les nouveaux patterns de descripteurs avaient un effet modeste, et toutes les autres approches étaient neutres ou négatives.

L'analyse par catégorie a révélé pourquoi : **Fruits et légumes** avait déjà un taux de matching cross-détaillant de 88% — les noms sont naturellement similaires (« Avocat », « Banane »). Les catégories comme **Viande et volaille** (65%) et **Produits laitiers** (60%) avaient plus de variation, mais cette variation venait souvent de la normalisation LLM elle-même (« Yogourt grec » vs « Yogourt à la grecque », « Café en capsule K-Cup » vs « Capsule de café K-Cup »).

En d'autres mots, le vrai problème n'était pas le post-traitement — c'était **l'incohérence du LLM** dans la normalisation initiale.

### Analyse de la contamination par les marques

J'ai ensuite examiné si les marques résiduelles dans les noms normalisés causaient des problèmes de matching. L'analyse a trouvé 338 produits dont le `comparable_name` contenait encore un nom de marque — par exemple, « Yoplait » apparaissant dans 6 noms à un seul détaillant, « Hershey » dans 13, « Cadbury » dans 6.

Mais tenter de supprimer ces marques *empirait* les résultats (-5 produits à 4+ détaillants). La raison : une fois la marque retirée, ces produits devenaient des noms génériques comme « chocolat » ou « yogourt » qui matchaient déjà à 6 détaillants, créant du bruit dans les groupements flous.

### Amélioration du prompt LLM

Puisque le post-traitement local avait atteint ses limites, j'ai concentré les efforts sur l'amélioration du prompt de normalisation envoyé au LLM. L'analyse des échecs de matching a guidé la réécriture :

**Première version du prompt amélioré :** Des règles claires pour le retrait des marques, avec un test explicite : « Si tu retires la marque, est-ce que le produit reste identifiable ? ». Des exemples concrets et des instructions de cohérence structurelle. Cependant, cette version était trop agressive — elle retirait des marques qui distinguent des types de produits (K-Cup ≠ Nespresso) et des attributs importants comme le pourcentage de gras du lait.

**Version finale du prompt :** Après rétroaction, le prompt a été affiné avec des règles plus nuancées :

- **Retirer** la marque fabricant : « Yogourt Oikos » → « Yogourt grec », « Chocolat Lindt » → « Chocolat »
- **Garder** la marque si elle EST le produit : « Pepsi » → « Pepsi », « Nutella » → « Nutella »
- **Garder** la marque si elle distingue un système/format : « Capsule K-Cup » (≠ Nespresso), « Café Nespresso » (≠ K-Cup)
- **Garder** les attributs distinctifs : pourcentage de gras du lait (2% ≠ 3,25%), variétés de fruits (Gala ≠ Honeycrisp), sous-types (yogourt grec ≠ yogourt à boire), coupes de viande (poitrine ≠ cuisse)
- **Cohérence structurelle** : toujours utiliser la même structure pour le même produit, avec 9 exemples concrets

### Exécution du prompt amélioré

Le nouveau prompt a été exécuté sur les 60 circulaires (281 appels API, ~11 minutes à concurrence 8). Les résultats montrent une amélioration significative par rapport à l'ancien prompt :

| Métrique | Ancien prompt | Nouveau prompt | Variation |
|----------|---------------|----------------|-----------|
| Noms comparables uniques | 4 289 | 4 172 | -117 (-2,7%) |
| Produits à 4+ détaillants | 415 | **453** | **+38 (+9,2%)** |
| Produits à 6 détaillants | 124 | **135** | **+11 (+8,9%)** |

Le prompt amélioré génère des noms plus cohérents entre détaillants, ce qui permet au matching flou de regrouper davantage de produits.

### Analyse du chevauchement et revue de la littérature

J'ai créé `NORMALIZATION_ANALYSIS.md`, un document d'analyse complet comprenant :

- **Distribution du chevauchement** : 66,6% des produits n'apparaissent que chez un seul détaillant, 33,4% à 2+, 10,9% à 4+, 3,2% chez les 6. 135 produits universels (céréales, yogourt, pâtes, Pepsi, café, biscuits, papier hygiénique, etc.)
- **Analyse par détaillant** : Adonis a le plus haut taux de singletons (~47%, produits méditerranéens), Super C le plus bas (~26%, chaîne d'escompte avec produits grand public)
- **Revue de la littérature académique** : Trois études principales — Hwang, Bronnenberg & Thomadsen (2010) sur la similarité d'assortiment entre supermarchés américains, Fox & Sethuraman (1999) sur le patronage partagé, et Berlingieri, Calligaris & Criscuolo (2021) sur l'effet des fusions
- **Facteur critique** : Nos données sont des circulaires promotionnelles (~250 produits/semaine) et non l'assortiment complet (~20 000+ SKU). Un produit « singleton » n'est pas nécessairement absent des autres magasins — il n'a simplement pas été promu dans notre fenêtre de 10 semaines

### Comparaison de modèles moins chers

Le coût de normalisation (~10$ par exécution complète avec GPT-5.2) a motivé une exploration de modèles moins chers :

| Modèle | Coût input/output par M tokens | Économie vs GPT-5.2 |
|--------|-------------------------------|---------------------|
| GPT-5.2 | $1,75 / $14,00 | (référence) |
| GPT-4.1-mini | $0,40 / $1,60 | ~10x moins cher |
| GPT-4o-mini | $0,15 / $0,60 | ~23x moins cher |

**GPT-4.1-mini** : Testé sur les 10 circulaires Adonis. Résultat : **40,9% de divergence** dans les noms normalisés par rapport à GPT-5.2. Problèmes principaux : garde des marques qu'il devrait retirer, conserve des descripteurs inutiles, sur-découpe les variantes.

**GPT-4o-mini** : Testé sur une circulaire. Résultat : **45,7% de divergence**. Encore pire : incapable de mettre au singulier correctement en français, suppression trop agressive de certains attributs, ajout de préfixes redondants.

**Conclusion** : GPT-5.2 est indispensable pour cette tâche de normalisation en français. Les modèles moins chers ne suivent pas les instructions nuancées du prompt. Le flag `--model` a été ajouté au script pour faciliter les tests futurs, mais GPT-5.2 reste le défaut recommandé. L'approche `--reprocess` (gratuite, ~5 secondes) reste le meilleur levier pour itérer sur le post-traitement local.

### Corrections du post-traitement local

Trois corrections ont été apportées au post-traitement local (`comparable_name`) :

1. **Liste noire de paires confusables** : Le regroupement flou fusionnait « cuisse de poulet » avec « saucisse de poulet » (ratio 0,882, au-dessus du seuil de 0,85). J'ai ajouté un `CONFUSABLE_BLACKLIST` — un ensemble de frozensets de paires à ne jamais fusionner, même si leur similarité dépasse le seuil. Six paires identifiées au total.

2. **Stripping context-aware de « rôti »** : Le pattern `\brôti\b` supprimait « rôti » même quand c'est le nom principal du produit (« Rôti de bœuf » → « de bœuf »). Remplacé par `(?<=\w\s)rôti` avec lookbehind — ne supprime « rôti » que quand il est précédé d'un mot (« poulet rôti » → « poulet »), mais le garde quand il est en tête.

3. **Fallback pour noms vides** : 44 produits (« Frite », « Mélange », « Délices du Marché ») voyaient leur nom entièrement supprimé par les regex (le pattern `\bfrit(?:e|s|es)?\b` matchait « Frite » intégralement). Ajout d'un fallback : si le stripping produit une chaîne vide, le nom original est conservé.

### Résultats finaux de la normalisation

Après toutes les améliorations (prompt + post-traitement local) :

| Métrique | Valeur |
|----------|--------|
| Produits en entrée | 13 336 |
| Produits normalisés | 17 349 (après splits « ou ») |
| Noms comparables uniques | 4 177 |
| Produits à 4+ détaillants | 444 |
| Produits à 6 détaillants | 127 |
| Produits sans comparable_name | 0 |

### Leçons de la normalisation

1. **Le post-traitement local a des limites fondamentales** : les regex et le matching flou peuvent corriger des variations mineures, mais pas les incohérences sémantiques du LLM
2. **Les optimisations locales peuvent interférer** : combiner deux améliorations individuellement positives peut donner un résultat négatif (stop words + patterns)
3. **Le seuil de 0,85 en similarité est bien calibré** : 0,80 crée des faux positifs dangereux, 0,90 perd des matches légitimes
4. **~40% des produits à un seul détaillant sont véritablement uniques** — pas un échec du système
5. **La cohérence du prompt est plus importante que la complexité du post-traitement** : le meilleur levier est d'obtenir des noms cohérents dès la normalisation LLM
6. **GPT-5.2 est irremplaçable pour la normalisation** : les modèles moins chers (4.1-mini, 4o-mini) ne suivent pas les instructions nuancées en français — 40-46% de divergence
7. **Le `--reprocess` est le meilleur levier d'itération** : gratuit et instantané (~5s), permet de tester les regex et le matching flou sans coût API
8. **Toujours vérifier les cas limites des regex** : un pattern comme `\bfrite?\b` peut matcher un nom entier et le supprimer complètement

## Phase 10 : Base de données PostgreSQL, tableau de bord et analyse de marché (23 février 2026)

### Migration vers PostgreSQL

Avec 17 349 produits normalisés prêts à être exploités, j'ai mis en place une base de données PostgreSQL en schéma étoile pour alimenter le tableau de bord web. Le script `src/load_db.py` charge les fichiers JSON normalisés dans quatre tables :

- **dim_product** : `product_id`, `comparable_name`, `category` — un produit unique par `comparable_name`
- **dim_retailer** : `retailer_id`, `name` — les 6 détaillants
- **dim_date** : `date_id`, `date` — les 10 semaines de circulaires
- **fact_price** : clés étrangères + `price`, `regular_price`, `quantity`, `origin`, `normalized_name` — une ligne par occurrence produit/détaillant/date

Le tout est dockerisé via `config/docker-compose.yml` avec un conteneur PostgreSQL et un conteneur viz-service Flask.

### Refonte complète du tableau de bord

Le tableau de bord Flask (`src/viz_service.py`) a été entièrement refondu avec un design inspiré de Material Design 3. Un template de base (`base.html`) fournit une navigation latérale cohérente entre les 5 pages principales.

**Page Aubaines (`/deals`)** — La page la plus riche. Chaque produit en solde est affiché dans une carte avec :
- Un header visuel coloré avec un emoji du produit (~90 mappings de produits courants : fruits, légumes, viandes, fruits de mer, produits laitiers, boulangerie, boissons, etc.)
- Le gradient de couleur correspond à la catégorie (15 catégories, chacune avec sa palette)
- Le matching emoji fonctionne en 3 niveaux : correspondance exacte du `comparable_name` → correspondance par sous-chaîne (clés plus longues en premier pour la spécificité) → emoji de la catégorie par défaut
- Un badge de rabais (ex: "-35%")
- Un badge de comparaison au marché (vert/turquoise/rouge) quand les données sont disponibles

Un hero section animé affiche les statistiques globales (nombre d'aubaines, rabais moyen, économies totales). Les filtres incluent un dropdown de catégorie, un dropdown de détaillant, et un tri avec trois options.

**Page Comparateur (`/compare`)** — Recherche d'un produit avec autocomplétion, affichage des prix chez les 6 détaillants dans des cartes comparatives avec normalisation des prix unitaires, graphique d'historique des prix (Chart.js), et produits similaires cliquables.

**Page Mon Panier (`/basket`)** — Construction d'une liste de courses, comparaison du coût total par détaillant, et optimisation "achat fractionné" qui identifie le détaillant le moins cher pour chaque article.

**Page Tendances (`/trends`)** — Carte thermique catégorie × détaillant, classement des détaillants (global et par catégorie), et insights textuels auto-générés (détaillant le moins cher, leaders par catégorie, tendances d'inflation).

**Page Admin BD (`/admin`)** — Navigateur de produits avec recherche, filtres multiples (catégorie, détaillant, date), tableau à colonnes fixes, et pagination.

### Normalisation des prix unitaires

Pour comparer les prix de façon équitable entre détaillants, j'ai développé `parse_quantity()` dans `viz_service.py`. Cette fonction analyse les chaînes de quantité (« 6 unité », « 1lb », « 454g », « 12x355ml », « le 100 g ») et retourne un tuple `(count, unit_type)`. La logique distingue :
- Les prix au poids (lb, kg) — comparés en prix par unité de poids
- Les prix per-100g (deli/charcuterie) — convertis en prix/kg
- Les poids de produit (150g, 454g) — traités comme 1 unité (c'est le produit entier)
- Les multi-packs (12x355ml) — traités comme N unités
- Les volumes (750ml, 2L) — traités comme 1 unité

`enrich_with_unit_prices()` détermine ensuite l'unité dominante pour un groupe de prix et signale les incompatibilités (ex: un détaillant vend au lb quand les autres vendent à l'unité).

### Prix juste cross-détaillant (Layer 1)

La fonctionnalité la plus significative : pour chaque produit en solde, calculer si le prix est réellement bon comparé au marché. L'approche utilise la médiane PostgreSQL (`PERCENTILE_CONT(0.5)`) sur tous les détaillants qui vendent ce produit la même semaine :

```sql
fair_prices AS (
    SELECT p.comparable_name,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY fp.price) as median_price,
           COUNT(DISTINCT r.name) as retailer_count
    FROM fact_price fp ...
    HAVING COUNT(DISTINCT r.name) >= 3
)
```

Le seuil de 3 détaillants minimum évite les médianes peu fiables. Chaque aubaine reçoit un `vs_market_pct = ROUND((1 - prix / médiane) * 100)` — positif = en dessous du marché, négatif = au-dessus.

Trois niveaux de badges visuels :
- **Vert** (≥15% sous la médiane) : vraie aubaine
- **Turquoise** (0-14% sous la médiane) : bon prix
- **Rouge** (au-dessus de la médiane) : faux rabais — le prix « en solde » est plus cher que la médiane du marché

**Découverte clé** : environ 40% des produits avec données de comparaison sont en fait au-dessus de la médiane du marché malgré leur rabais affiché. Un tri « Faux rabais » permet aux consommateurs de voir les pires cas.

### Exception de marque pour les céréales

Lors de l'analyse de la page d'aubaines, j'ai constaté que plusieurs produits de céréales apparaissaient simplement comme « Céréale » — sans marque. L'investigation a révélé que le prompt de normalisation LLM (Phase 1 de `normalize_outputs.py`) traite les marques de céréales (Kellogg's, Cheerios, etc.) comme des marques fabricant à retirer, alors que pour les céréales, la marque EST le différenciateur. « Céréale Kellogg's Frosted Flakes » et « Céréale Cheerios » sont des produits complètement différents — les réduire à « Céréale » perd toute l'information.

Ce problème ne peut pas être corrigé localement (il se produit dans la Phase 1 LLM). J'ai ajouté une exception ciblée au prompt de normalisation :

```
CÉRÉALES: TOUJOURS garder la marque car c'est le seul différenciateur:
"Céréales Kellogg's" → "Céréale Kellogg's", "Céréales Cheerios" → "Céréale Cheerios"
(JAMAIS juste "Céréale")
```

Avec deux exemples explicites pour renforcer la règle. L'application de ce changement nécessite un `python3 normalize_outputs.py --force` (appels API).

---

## Phase 11 : Benchmark Mistral Large 3 et correction du bug de température (27 février 2026)

### Contexte : pourquoi tester Mistral ?

Avec le pipeline GPT-5.2 coûtant ~200$ pour extraire les 692 pages, j'ai voulu explorer des alternatives moins chères. Trois approches Mistral avaient été testées précédemment :

1. **Mistral OCR 3** (OCR → markdown → LLM structuring) : Catastrophique — 8,5% de rappel des noms. L'OCR produisait du texte illisible (« ionzane coupes en grappes », « BIBEUFFAUCHE », « climastines avec feuilles »).

2. **Mistral VLM en single-shot** (Pixtral Large et Mistral Large 3) : Médiocre — 29,8% et 57,4% de rappel respectivement. Sans le pipeline par étapes, les VLM ne parviennent pas à extraire systématiquement tous les attributs.

3. **Mistral Large 3 avec le pipeline 5 étapes** : Prometteur — 93,6% de rappel, très proche de GPT-5.2 (94,3%). C'est cette approche qui méritait une investigation plus poussée.

### Découverte du bug de température

En analysant les résultats du benchmark Mistral 5 étapes, j'ai remarqué une note dans le rapport : `_call_mistral()` hardcodait `temperature: 0`, ignorant le paramètre passé par `_call_llm()`. De plus, `_call_llm()` ne transmettait ni `temperature` ni `max_tokens` à `_call_mistral()`.

L'impact était significatif : l'étape 5 (prix réguliers) utilise un vote majoritaire multi-température — trois extractions à températures 0,1, 0,3 et 0,5 pour filtrer le bruit aléatoire des chiffres. Avec le bug, les trois appels étaient identiques (température 0), gaspillant 6 appels API par page sans aucun bénéfice de précision.

**Correction** (2 lignes dans `src/ocr_llm.py`) :
1. Le dispatcher `_call_llm()` transmet maintenant `max_tokens` et `temperature` à `_call_mistral()`
2. La méthode `_call_mistral()` accepte ces paramètres au lieu de hardcoder `temperature: 0`

### Résultats du benchmark après correction

La correction a eu un impact mesurable, surtout sur le rappel des noms :

| Métrique | Avant (temp=0) | Après (temp corrigé) | Variation | GPT-5.2 |
|----------|:-:|:-:|:-:|:-:|
| Rappel des noms | 93,6% | **95,7%** | **+2,1pp** | 94,3% |
| Précision des noms | 86,3% | 85,4% | -0,9pp | 86,9% |
| Origines | 92,1% | 91,0% | -1,1pp | 94,8% |
| Quantités | 90,9% | **91,9%** | **+1,0pp** | 91,7% |
| Prix de vente | 95,4% | 94,0% | -1,4pp | 97,0% |
| Prix réguliers | 95,2% | **95,2%** | 0,0pp | 95,2% |

Mistral Large 3 dépasse maintenant GPT-5.2 sur le rappel des noms (95,7% vs 94,3%) et les quantités (91,9% vs 91,7%), et fait match nul sur les prix réguliers (95,2%).

### Révision de l'évaluation des origines

En analysant les erreurs d'origine, j'ai constaté que le benchmark pénalisait des erreurs sur des produits non pertinents :
- **Metro** : « Bière Archibald ou Goose Island » — la bière n'a pas besoin d'une origine pays
- **Provigo** : « Rôti d'intérieur de ronde provenant de boeuf » — la viande transformée n'est pas de la production fraîche

Les origines ont réellement de l'importance pour les fruits et légumes frais (le consommateur veut savoir d'où viennent ses fraises, pas sa bière). J'ai modifié les deux scripts de benchmark pour n'évaluer les origines que sur les fruits et légumes frais.

**Changements techniques** :
- Remplacement de `MEAT_DAIRY_KEYWORDS` + `is_meat_or_dairy()` par `FRESH_FRUIT_VEG_KEYWORDS` + `is_fresh_fruit_or_vegetable()`
- Utilisation de regex word-boundary (`\b` + mot-clé + `[es]?\b`) pour éviter les faux positifs — « ail » (l'ail, un légume) ne matche plus « ailes de poulet » (de la volaille)
- IGA, Metro et Provigo passent à N/A pour les origines (aucun produit frais sur leurs pages benchmark)

**Impact sur les métriques** :
- GPT-5.2 origines : 85,7% → 92,3% (48/52 produits frais)
- Mistral origines : 91,0% → 90,4% (47/52 produits frais)

### Ajout du cache d'extraction

Pour éviter de relancer les extractions API à chaque modification du benchmark, j'ai ajouté un mécanisme de cache : les résultats d'extraction sont sauvegardés dans `data/benchmark/mistral_5step_cache/` et réutilisés automatiquement. Le flag `--force` permet de forcer une ré-extraction.

### Comparaison par détaillant et par attribut

L'analyse détaillée par détaillant révèle que les deux modèles font largement les mêmes erreurs :

**Mistral gagne** :
- Rappel des noms : Maxi +4,0pp, Provigo +4,7pp
- Quantités : IGA +4,7pp
- Prix réguliers : Super C +4,6pp

**GPT-5.2 gagne** :
- Prix de vente : Metro -5,5pp, Provigo -5,3pp, Maxi -4,3pp
- Origines : Adonis -3,3pp

**Match nul** sur la majorité des combinaisons détaillant/attribut.

### Comparaison de coûts

| Approche | Coût estimé (692 pages) | Ratio |
|----------|------------------------|-------|
| GPT-5.2 (6 étapes + multi-temp + validation) | ~200$ | 1x |
| Mistral Large 3 (5 étapes, mêmes prompts) | ~55$ | 3,6x moins cher |

Avec la correction du bug de température, le coût pourrait descendre à ~41$ (4,9x moins cher) puisque les 3 appels multi-température produisent maintenant des résultats différents et utiles.

### Leçon clé

L'architecture du pipeline (extraction par étapes, division en sections, vote majoritaire) compte bien plus que le modèle utilisé. Mistral Large 3, un modèle ~3,6x moins cher, atteint 95-97% de la précision de GPT-5.2 quand il utilise exactement le même pipeline. La plus grosse différence vient d'un simple bug (température hardcodée) plutôt que de la capacité du modèle.

## Phase 12 : Critique académique, migration Mistral et refonte de la normalisation (28 février 2026)

### Améliorations UI de la page d'aubaines (26 février)

La page d'aubaines (`/deals`) a subi une refonte visuelle significative avec 342 lignes de nouveau code : amélioration des cartes de produits, meilleur responsive design, et perfectionnement de l'interface utilisateur.

### Critique académique de la normalisation (28 février)

J'ai rédigé `NORMALIZATION_CRITIQUE.md`, un document de plus de 800 lignes structuré en 4 parties, identifiant 7 problèmes critiques dans le pipeline de normalisation existant :

1. **Stripping sémantiquement destructeur** : Les patterns de suppression de descripteurs (`haché`, `surgelé`, `fumé`, `cru`, `cuit`, `pané`, `frit`, `entier`, `tranché`) retiraient des mots qui *définissent* le produit, pas juste le modifient. « Poulet haché » et « Poulet entier » se retrouvaient fusionnés dans un seul bucket « poulet » avec un écart de prix de 13x.

2. **Fusions floues catastrophiques** : Le seuil de 0,85 en SequenceMatcher était trop permissif. 12+ fusions fausses identifiées : nourriture pour chat/chien (ratio 0,87), radis rouge/raisin rouge (0,86), pamplemousse rose/rouge (0,91), concombre libanais/anglais (0,88).

3. **Inconsistance taxonomique** : 8,1% des `comparable_name` apparaissaient dans plusieurs catégories, empêchant le matching flou intra-catégorie.

4. **Singularisation incohérente** : 573 produits encore au pluriel malgré l'instruction LLM.

5. **Divergence GPT vs Mistral** : 36% de divergence dans les noms normalisés entre les deux modèles.

6. **Méthodologie d'évaluation circulaire** : Le pipeline ne mesurait que le rappel cross-détaillant, jamais la précision (faux positifs jamais détectés).

7. **Pipeline en deux phases destructeur** : La Phase 2 (post-traitement local) détruisait les distinctions sémantiques de la Phase 1 (LLM).

### Migration de la normalisation vers Mistral Large 3

Motivé par le coût (~10$ par exécution complète avec GPT-5.2), j'ai d'abord créé `normalize_mistral.py` comme pipeline alternatif, puis consolidé le tout dans `normalize_outputs.py` en remplaçant GPT-5.2 par Mistral Large 3 (`mistral-large-2512`).

**Changements majeurs du pipeline :**

**Prompt LLM v2** : Réécriture complète avec 35+ exemples concrets, règles explicites de préservation des sous-types (types de fromage, variétés de yogourt, pourcentages de gras, coupes de viande, méthodes de préparation).

**Seuil de similarité relevé de 0,85 à 0,90** : Élimine la plupart des fusions fausses au coût de ~10 matches cross-détaillant perdus. Plus conservateur mais plus précis.

**Liste noire étendue** : 14 nouvelles paires confusables ajoutées (20 au total), incluant pomme de terre rouge/russet, concombre libanais/anglais, bœuf mi-maigre/maigre, pamplemousse rose/rouge, radis rouge/raisin rouge, côte levée/côtelette de porc, croustille Tostitos/Doritos, fromage fondu/à fondue.

**Patterns de stripping conservateurs** : Retrait des patterns qui supprimaient des descripteurs définissant le produit : `haché`, `cru`, `cuit`, `surgelé`, `fumé`, `pané`, `frit`, `entier`, `tranché`, `mélangé`, `farci`, `grillé`, `rôti` (comme modificateur), et les formats de contenants (`en sachet`, `en pot`, `en boîte`). Ces mots sont maintenant préservés car ils distinguent des produits différents.

**Singularisation déterministe** : Ajout de `singularize_french()` et `singularize_product_name()` — règles locales de singularisation française qui gèrent : pluriels réguliers en -s, patterns -eaux→-eau, -aux→-al, -es→-e, mots invariables (ananas, radis, riz, noix, brebis), et mots intrinsèquement pluriels (pâtes, lentilles, épinards, frites, céréales). Appliqué uniquement au dernier mot des noms composés.

**Dé-généralisation** : Règles locales pour enrichir les noms normalisés trop génériques. 17 catégories couvertes avec extraction de sous-types par patterns regex :
- Yogourt : 1 bucket → 15+ sous-types (grec, probiotique, à boire, nature, méditerranéen, crémeux, skyr, glacé, protéiné, végétal, balkan, islandais)
- Fromage : 1 → 15+ sous-types (cheddar, crème, feta, mozzarella, brie, OKA, tranches, râpé, raclette, halloumi)
- Pizza : 1 → 8+ sous-types (réduction de 56→5 produits dans le bucket générique, **-91%**)
- Croustille : 99→53 produits dans le bucket générique
- Soupe, lait, biscuit, pain, sauce, bouillon, tartinade, friandise, nettoyant, craquelin

**Prix unitaires** : Ajout de `parse_weight_kg()`, `parse_volume_litre()`, `compute_unit_price()` pour normaliser les prix en unités comparables ($/kg, $/L, $/unité). 95% des produits ont un prix unitaire calculé. Chaque produit reçoit deux nouveaux champs : `unit_price` (float) et `unit_type` (string).

**Récupération des noms vides** : Pour les entrées « ou » complexes où Mistral retourne des chaînes vides, fallback vers le nom original après suppression de la marque.

**Matching cross-catégorie** : Les produits dans des catégories différentes peuvent matcher à un seuil plus élevé (0,95 vs 0,90 intra-catégorie).

**Nouvelle catégorie « Animaux »** : Ajoutée pour les produits pour animaux qui étaient mal classés.

**Normalisation des ligatures et guillemets** : `make_comparable()` gère maintenant œ→oe, æ→ae, et les guillemets typographiques.

**Taille de lot réduite** : Passée de 50 à 30 produits par appel API pour éviter les troncations JSON avec Mistral.

### Suite d'évaluation de niveau recherche

Pour répondre à la critique #6 (méthodologie circulaire), j'ai développé trois outils d'évaluation :

**`evaluate_normalization.py`** — Gold standard automatisé :
- Création d'un standard de référence par heuristiques + ratios de prix
- Précision estimée par distribution des ratios de prix : ratio ≤2x → probablement correct, >10x → probablement faux
- Analyse de sur-généralisation (top 20 groupes les plus sur-généralisés)
- Export CSV du gold standard pour revue manuelle
- Sweep de seuils pour courbes précision-rappel

**`evaluate_advanced.py`** — Suite d'évaluation avancée :
- **Étude d'ablation** (8 configurations) : teste chaque composant en l'activant/désactivant. Le regroupement flou est le composant le plus impactant (+259 noms uniques). Le stripping de marques et la singularisation ont un impact marginal nul sur le matching cross-détaillant
- **Comparaisons baseline** : exact match (66,4% précision), Jaccard 3-gram (60,3%), TF-IDF cosine (61,7%) vs pipeline actuel (64,5% précision — meilleur équilibre)
- **Analyse temporelle** : Tendances de prix sur 10 semaines pour 267 produits à 4+ détaillants. 65,9% des produits sont volatils (>50% de variation intra-détaillant)
- **Intervalles de confiance bootstrap** : 2 000 rééchantillonnages. Précision (≤3x) : 64,5% [62,1%, 67,2%]. Groupes à 4+ : 436 [402, 470] (±8%)
- **Gold standard amélioré** : Export de 436 groupes avec auto-labelling (65 « probablement corrects », 202 « incertains », 169 « probablement incorrects »)

**`test_normalization.py`** — Suite de tests unitaires :
- 54 tests couvrant 10 classes : singularisation française, parsing poids/volume, prix unitaires, noms comparables, stripping de marques, dé-généralisation, liste noire confusable
- Exécutable avec `pytest` ou en standalone

### Nettoyage et consolidation (28 février)

- **normalize_mistral.py** → fusionné dans **normalize_outputs.py** (suppression du fichier séparé)
- **data/normalized_output_mistral/** → supprimé (résultats consolidés dans data/normalized_output/)
- **Fichiers supprimés** : `benchmark_mistral_ocr3.py`, `benchmark_mistral_vlm.py`, `ACCURACY_REPORT_MISTRAL_OCR3.md`, `ACCURACY_REPORT_MISTRAL_VLM.md`, `NORMALIZATION_ANALYSIS.md`, `analyze_normalized.py`, `analyze_retailer_overlap.py`, `data/benchmark/mistral_ocr3_markdowns.json`
- Tous les 60 fichiers normalisés re-générés avec le nouveau pipeline Mistral

### Résultats finaux de la normalisation (post-migration Mistral)

| Métrique | Avant (GPT-5.2) | Après (Mistral + améliorations) | Variation |
|----------|:---:|:---:|:---:|
| Noms comparables uniques | 4 177 | 4 978 | **+801 (+19,2%)** |
| Produits à 4+ détaillants | 444 | 436 | -8 (faux positifs éliminés) |
| Produits à 6 détaillants | 127 | 123 | -4 |
| Noms normalisés vides | ? | 0 | **100% corrigés** |
| Prix unitaires calculés | 0 | 16 346 | **Nouveau** |

**Distribution des ratios de prix** (1 373 groupes cross-détaillant) :
- ≤2x (excellent) : 46,0%
- 2-3x (bon) : 18,6%
- 3-5x (acceptable) : 16,2%
- 5-10x (faible) : 12,1%
- >10x (probablement faux) : 7,2%

### Problèmes résiduels documentés

1. **Tarification par unité vs par poids** (7,2% des matches) : Quand un détaillant vend au lb et un autre à l'unité sans poids connu, la normalisation unitaire ne peut pas résoudre (limitation structurelle au niveau de l'extraction)
2. **Artefacts vin/bière** : Certaines entrées tarifées au verre vs à la bouteille créent des écarts de 230x
3. **Buckets génériques résiduels** : 51 entrées « soupe » non corrigeables sans changement au niveau de l'extraction
4. **Inconsistance catégorielle** : 359 `comparable_names` apparaissent encore dans plusieurs catégories

### Leçons de la migration Mistral

1. **Mistral Large 3 est viable pour la normalisation** : Avec un post-traitement local amélioré, la qualité est comparable à GPT-5.2 à ~4x moins cher
2. **Le post-traitement local compense les faiblesses du LLM** : La dé-généralisation, la singularisation et le stripping conservateur compensent les inconsistances du modèle
3. **La précision compte autant que le rappel** : L'ancienne méthodologie ne mesurait que le nombre de matches cross-détaillant. Les 7,2% de faux positifs à >10x de ratio de prix montrent qu'il faut mesurer les deux
4. **L'ablation révèle les composants utiles** : Le regroupement flou domine ; le stripping de marques et la singularisation ont un impact marginal
5. **Les intervalles de confiance quantifient l'incertitude** : ±8% sur les groupes à 4+ détaillants — important pour les affirmations dans un contexte académique

---

## 2026-03-01 — Automatisation du pipeline et migration vers Mistral pour l'extraction

### Objectif

Créer un pipeline hebdomadaire entièrement automatisé (téléchargement → extraction → normalisation → chargement BD → tests de fumée) capable de fonctionner dans Docker sans intervention humaine, et migrer le fournisseur VLM principal de OpenAI GPT-5.2 vers Mistral Large 3 pour l'extraction.

### Pipeline orchestrateur (`run_weekly_pipeline.py`)

Création d'un orchestrateur complet qui enchaîne les 5 étapes avec :

- **`StepResult` dataclass** : Chaque étape retourne un résultat structuré (status, métriques, erreurs, avertissements, durée, coût API, tentative)
- **`CostTracker`** : Suivi cumulatif des coûts API avec budget hebdomadaire configurable (25$ par défaut)
- **`run_with_retry()`** : Wrapper de retry avec backoff, sensible au budget de coûts
- **Quality gates** (`src/pipeline/quality_gates.py`) : Validation entre chaque étape avec seuils configurables
- **Notifications email** (`src/pipeline/notifications.py`) : Rapport HTML via SMTP (smtplib natif, zéro dépendance)
- **Smoke tests** (`src/pipeline/smoke_tests.py`) : Tests HTTP des endpoints API + exécution de pytest
- **Configuration YAML** (`config/pipeline_config.yaml`) : Seuils, retry, budget, SMTP, endpoints

#### Flags CLI

```
--dry-run          Afficher ce qui serait exécuté
--step STEP        Exécuter une seule étape
--skip-notify      Sauter la notification email
--skip-smoke       Sauter les smoke tests
--test-notify      Envoyer une notification de test
```

#### Codes de sortie

| Code | Signification |
|------|---------------|
| 0 | Toutes les étapes réussies |
| 1 | Succès partiel (avertissements) |
| 2 | Échec critique (pipeline arrêté) |
| 3 | Erreur de configuration |

### Chargement BD incrémental (`src/load_db.py`)

Modification de `load_db.py` pour supporter le chargement incrémental :

- Table `_load_metadata` avec hash SHA-256 de chaque fichier chargé
- Seuls les fichiers nouveaux ou modifiés sont rechargés
- Retour d'un dict structuré `{rows_loaded, new_files, updated_files, skipped_files, total_fact_rows}`

### Migration vers Mistral pour l'extraction

#### Le bug de routage (critique)

Lors du premier test end-to-end en Docker, les logs ont révélé 454 appels OpenAI contre seulement 76 appels Mistral. Investigation :

- `orchestrator.py` passait bien `provider="mistral"` aux 6 étapes
- **Mais les étapes 1 à 5 n'avaient pas de branche `elif provider == "mistral"`**
- Le code tombait dans le `else` qui utilisait OpenAI par défaut
- Seule l'étape 6 (ajoutée lors d'une session précédente) avait la branche Mistral

**Correction** : Ajout de `elif provider == "mistral": vlm = LLMOCRExtractor(provider="mistral")` dans les 5 fichiers d'étapes.

#### Fichiers modifiés pour la migration

| Fichier | Changement |
|---------|------------|
| `src/ocr_llm.py` | Modèle Mistral par défaut : `pixtral-large-latest` → `mistral-large-2512` |
| `src/extraction/orchestrator.py` | Provider par défaut : `"openai"` → `"mistral"` pour les 6 étapes |
| `src/extraction/step1_extract_names.py` | Ajout branche `elif provider == "mistral"` |
| `src/extraction/step2_extract_origins.py` | Ajout branche `elif provider == "mistral"` |
| `src/extraction/step3_extract_quantities.py` | Ajout branche `elif provider == "mistral"` |
| `src/extraction/step4_extract_prices.py` | Ajout branche `elif provider == "mistral"` |
| `src/extraction/step5_extract_regular_prices.py` | Ajout branche `elif provider == "mistral"` |
| `config/pipeline_config.yaml` | `extraction_provider: mistral` |

### Configuration Docker

#### Nouveau service `pipeline` dans `docker-compose.yml`

```yaml
pipeline:
  build:
    context: ..
    dockerfile: config/Dockerfile
  container_name: pipeline-runner
  volumes:
    - ../src:/app/src
    - ../data:/app/data
    - ../config/pipeline_config.yaml:/app/config/pipeline_config.yaml
    - ../run_weekly_pipeline.py:/app/run_weekly_pipeline.py
    - ../run_batch_extraction.py:/app/run_batch_extraction.py
    - ../normalize_outputs.py:/app/normalize_outputs.py
    - ../evaluate_normalization.py:/app/evaluate_normalization.py
    - ../test_normalization.py:/app/test_normalization.py
    - ../logs:/app/logs
  env_file:
    - ../.env
  environment:
    - POSTGRES_HOST=postgres
    - PIPELINE_VIZ_URL=http://viz-service:5000
  profiles:
    - pipeline
```

- **`profiles: [pipeline]`** : Le service ne démarre pas avec `docker compose up` — il faut `--profile pipeline`
- **Volume mounts** : Le code source est monté pour permettre les modifications sans rebuild
- **`PIPELINE_VIZ_URL`** : Variable d'environnement pour que les smoke tests utilisent le réseau Docker interne

#### Commandes Docker

```bash
# Lancer le pipeline complet
docker compose -f config/docker-compose.yml --profile pipeline run --rm pipeline

# Lancer une seule étape
docker compose -f config/docker-compose.yml --profile pipeline run --rm pipeline \
  python run_weekly_pipeline.py --step extraction --skip-notify

# Smoke tests seulement
docker compose -f config/docker-compose.yml --profile pipeline run --rm pipeline \
  python run_weekly_pipeline.py --step smoke_tests --skip-notify
```

### Correction de la condition de course dans le merge

Lors du test, un fichier `maxi_20260226_page12.json` a survécu au merge. Cause : le nettoyage utilisait `range(1, total_pages+1)` pour supprimer les fichiers page par page, mais avec la latence de synchronisation des volumes Docker, certains fichiers n'étaient pas encore visibles.

**Correction** : Remplacement par un nettoyage basé sur glob :

```python
import glob as _glob
page_pattern = str(output_dir / f"{retailer}_{date}_page*.json")
for page_file in _glob.glob(page_pattern):
    Path(page_file).unlink()
```

### Dépendances ajoutées

- `PyYAML==6.0.1` — requis par `run_weekly_pipeline.py` pour lire la config YAML
- `pytest==8.3.4` — requis par les smoke tests pour exécuter les tests unitaires dans Docker

### Test end-to-end réussi (Docker)

Le pipeline a été exécuté avec succès de bout en bout dans Docker pour les circulaires du 20260226 :

| Étape | Durée | Coût | Résultat |
|-------|-------|------|----------|
| Téléchargement | 6s | 0,00$ | 6 circulaires (déjà présentes) |
| Extraction | 40min | 3,60$ | 692 pages, 6 circulaires complètes |
| Normalisation | 23min | 1,40$ | 17 000+ produits normalisés |
| Chargement BD | 1s | 0,00$ | Données chargées avec succès |
| Smoke tests | 1s | 0,00$ | 5/5 endpoints OK, pytest OK |
| **Total** | **~63min** | **5,00$** | **Succès complet** |

#### Distribution des appels API (extraction)

- **Mistral** : 3 852+ appels (étapes 1-5, provider principal)
- **Anthropic** : 346+ appels (étape 6, vérification croisée aveugle)
- **OpenAI** : 0 appels (confirmé après correction du bug de routage)

### Résultats d'extraction mis à jour

Avec l'ajout des circulaires du 20260226, le corpus passe à 66 circulaires :

| Détaillant | Circulaires | Produits |
|------------|------------|----------|
| Adonis | 11 | ~2 400 |
| IGA | 11 | ~2 800 |
| Maxi | 11 | ~2 100 |
| Metro | 11 | ~3 100 |
| Provigo | 11 | ~1 800 |
| Super C | 11 | ~2 300 |
| **Total** | **66** | **~14 500** |

### Fichiers créés

```
src/pipeline/__init__.py          # Package init
src/pipeline/notifications.py     # Email via SMTP
src/pipeline/quality_gates.py     # Validation entre étapes
src/pipeline/smoke_tests.py       # Tests HTTP + pytest
config/pipeline_config.yaml       # Configuration du pipeline
run_weekly_pipeline.py            # Orchestrateur principal
```

### Fichiers modifiés

```
src/load_db.py                    # Chargement incrémental avec hash SHA-256
src/download_flyers.py            # Retour de résultat structuré par download()
src/ocr_llm.py                    # Retry 429 Mistral, modèle par défaut
src/extraction/orchestrator.py    # Provider Mistral par défaut
src/extraction/step1-5            # Ajout branche provider Mistral
config/docker-compose.yml         # Service pipeline
config/Dockerfile                 # Fichiers pipeline inclus
requirements.txt                  # PyYAML, pytest
run_batch_extraction.py           # Correction merge race condition
CLAUDE.md                         # Documentation mise à jour
```

### Leçons apprises

1. **Toujours vérifier le routage du provider** : Un `if/else` sans branche `elif` pour un nouveau provider est un bug silencieux — les appels tombent dans le mauvais provider sans erreur
2. **Les volumes Docker ajoutent de la latence** : Les opérations sur les fichiers (merge, nettoyage) doivent utiliser des patterns glob plutôt que des listes prédéfinies
3. **Le pipeline Mistral est ~3.6x moins cher** : 5,00$ pour un run complet de 66 circulaires vs ~18$ estimé avec GPT-5.2
4. **L'architecture en profils Docker** est idéale pour les services on-demand comme le pipeline — pas de conteneur qui tourne en permanence
5. **Les smoke tests dans Docker** doivent utiliser les noms de service Docker (`viz-service:5000`) et non `localhost` — d'où la variable `PIPELINE_VIZ_URL`

---

## Phase 10 : Séparation en Blueprints, tableau de bord de normalisation et 6 nouvelles fonctionnalités (1er mars 2026)

Cette phase est consacrée à la modularisation du code backend et à l'ajout de fonctionnalités de visualisation pour exploiter pleinement les données accumulées (17 047 produits, 11 semaines, 6 détaillants).

### Séparation API/Frontend en Blueprints Flask

Le fichier `viz_service.py`, qui avait atteint ~1 400 lignes, a été découpé en modules spécialisés :

- **`src/helpers.py`** (164 lignes) : Utilitaires partagés — `get_db_connection()`, `parse_quantity()`, `UNIT_LABELS`, `enrich_with_unit_prices()`. Ces fonctions étaient auparavant dans `viz_service.py` et sont maintenant importées par les deux blueprints.
- **`src/api/routes.py`** (~1 650 lignes) : Tous les endpoints `/api/*` (deals, compare, basket, trends, admin, historique, calendrier). C'est le plus gros fichier du service de visualisation.
- **`src/api/normalization.py`** (161 lignes) : L'endpoint `/api/normalization/metrics` avec un cache TTL de 5 minutes (les métriques de normalisation changent rarement).
- **`src/frontend/routes.py`** (111 lignes) : Toutes les routes HTML — chaque page est un simple `render_template()` sauf le dashboard qui requête les indicateurs économiques.
- **`src/viz_service.py`** réduit à 33 lignes : App factory qui enregistre les 3 blueprints (`api_bp`, `normalization_bp`, `frontend_bp`), configure Jinja2 et le filtre `formatPrice`.

Les 97 tests existants passent tous sans modification, validant que la séparation est transparente.

### Tableau de bord de normalisation

Nouvelle page `/normalization` pour visualiser la qualité de la normalisation des produits :

- **Statistiques cross-retailer** : Nombre de produits à 1, 2, 3, 4, 5, 6 détaillants
- **Estimation de précision** : Basée sur les ratios de prix — si deux produits portent le même `comparable_name` mais ont des prix très différents, c'est probablement une fausse correspondance
- **Candidats de faux merges** : Liste des groupes de produits suspects avec leurs prix par détaillant
- **Distribution par catégorie** : Graphique en beignet (Chart.js doughnut) montrant la répartition des 16 catégories

L'endpoint `/api/normalization/metrics` utilise un cache TTL de 5 minutes pour éviter les requêtes lourdes à chaque chargement.

### 6 nouvelles fonctionnalités consommateur

#### Feature 5 — Tooltip sur les badges faux rabais

Les badges « faux rabais » (ruban rouge sur les deals au-dessus du marché) et les badges de comparaison de marché affichent maintenant un tooltip au survol avec le prix juste et le pourcentage de comparaison. Changement mineur (~10 lignes dans `deals.html`).

#### Feature 3 — Tri par prix unitaire sur la page Aubaines

Ajout de l'option « Meilleur prix unitaire » dans le menu de tri. Comme `unit_price` est calculé en Python (pas une colonne SQL), l'implémentation récupère tous les deals, les enrichit avec `enrich_with_unit_prices()`, trie par `unit_price ASC` (les produits sans prix unitaire sont repoussés à la fin avec `float('inf')`), puis applique la pagination en Python.

#### Feature 2 — Filtre de provenance et badges d'origine

- **Filtre dropdown** : « Toute provenance », « Produits locaux 🇨🇦 », « Importés 🌍 », « Avec provenance »
- **Badges visuels** : Remplacement du texte brut par des badges colorés — vert avec drapeau canadien pour les produits locaux (Canada/Québec), gris avec drapeau du pays pour les importés
- **26 pays mappés** avec leur emoji drapeau (États-Unis, Mexique, Chili, France, Espagne, etc.)
- **Endpoint stats** : `/api/deals/stats` retourne maintenant la liste des origines distinctes

#### Feature 4 — 14+ insights auto-générés

5 nouvelles requêtes d'insights ajoutées à `/api/trends/insights`, portant le total à ~14+ :

1. **Plus grosses baisses de prix** : Compare la dernière semaine à la précédente, affiche les 3 plus grosses baisses
2. **Catégorie la plus promue** : Pourcentage de produits avec `regular_price > price` par catégorie
3. **Meilleures aubaines locales** : Top 3 des produits canadiens/québécois avec les plus gros rabais
4. **Détaillant avec le plus de nouvelles promos** : Différence du nombre de promotions vs la semaine précédente
5. **Produit le plus volatile** : Coefficient de variation le plus élevé (stddev/avg) sur 5+ semaines

Chaque requête est enveloppée dans un `try/except` individuel pour que l'échec d'une requête n'affecte pas les autres.

#### Feature 1 — Page « Historique des prix » (`/historique`)

Nouvelle page dédiée à l'exploration de l'évolution des prix :

- **Recherche** : Champ de saisie avec autocomplétion via `<datalist>` et `/api/suggestions`
- **Indicateur « bon deal »** : Compare le prix actuel le plus bas à la moyenne sur toutes les semaines observées. Quatre niveaux : Excellent (≥15% sous la moyenne), Bon (≥5%), Moyen (±5%), Élevé (>5% au-dessus)
- **Graphique historique** : Chart.js en ligne, une courbe par détaillant + ligne pointillée de la moyenne historique
- **Inflation par catégorie** : Barres horizontales montrant la variation du prix moyen entre la première et la dernière semaine. Vert = déflation, rouge = inflation

Deux nouveaux endpoints API :
- `/api/historique/product/<name>` : Historique complet, moyenne, prix actuel, verdict bon-deal
- `/api/historique/category-trends` : Inflation par catégorie

#### Feature 6 — Page « Quand acheter ? » (`/calendrier`)

Calendrier de promotions pour savoir quand un produit est en solde :

- **Recherche** : Même système d'autocomplétion que l'historique
- **Carte de prédiction** : Affiche la fréquence de promotion du produit (ex: « Ce produit est en promotion 45% du temps — surveille les semaines paires »)
- **Grille de promotions** : CSS Grid avec les détaillants en lignes et les dates en colonnes
  - Cellule verte `-XX%` : En promotion avec le pourcentage de rabais
  - Cellule grise avec prix : Disponible mais pas en solde
  - Cellule vide `—` : Non disponible chez ce détaillant cette semaine
- **Légende** : Explication des couleurs

Nouvel endpoint API :
- `/api/calendrier/product/<name>` : Matrice complète {détaillant → {date → {on_promo, price, discount_pct}}}, prédiction de fréquence

### Navigation mise à jour

Le menu latéral de `base.html` passe de 6 à 9 pages avec l'ajout de :
- **Historique** (icône `fa-clock-rotate-left`)
- **Quand acheter?** (icône `fa-calendar-days`)
- **Normalisation** (icône `fa-spell-check`)

### Fichiers créés

```
src/helpers.py                    # Utilitaires partagés
src/api/__init__.py               # Package init
src/api/routes.py                 # Endpoints API
src/api/normalization.py          # Métriques de normalisation
src/frontend/__init__.py          # Package init
src/frontend/routes.py            # Routes HTML
src/templates/historique.html     # Page historique des prix
src/templates/calendrier.html     # Page calendrier de promotions
src/templates/normalization.html  # Page qualité de normalisation
```

### Fichiers modifiés

```
src/viz_service.py                # Réduit à 33 lignes (app factory)
src/templates/base.html           # 3 nouveaux liens de navigation
src/templates/deals.html          # Badges d'origine, tri prix unitaire, tooltip faux rabais
CLAUDE.md                         # Documentation mise à jour
JOURNAL.md                        # Ce journal
```

### Leçons apprises

1. **Les Blueprints Flask simplifient la maintenance** : Séparer un fichier de 1 400 lignes en modules thématiques rend le code navigable sans casser aucun test
2. **Le tri Python-side est nécessaire pour les colonnes calculées** : `unit_price` n'existe pas en base — il faut récupérer tous les résultats, enrichir, trier, puis paginer. Coût acceptable car la page `/deals` a typiquement <500 résultats par requête
3. **Les insights individuels doivent être indépendants** : Un `try/except` par requête empêche un timeout ou une erreur SQL de supprimer tous les insights
4. **Le cache TTL est suffisant pour les métriques de normalisation** : Les données ne changent qu'après un re-chargement DB, donc 5 minutes de cache est largement acceptable

---

## Phase 12 : Retour à GPT-5.2 et améliorations de la normalisation (2 mars 2026)

### Retour à GPT-5.2 pour l'extraction

Après avoir testé Mistral Large 3 comme modèle d'extraction principal pendant une semaine, les résultats se sont avérés sensiblement moins bons que GPT-5.2. Les noms de produits étaient moins précis, les prix avaient plus d'erreurs, et la qualité globale ne justifiait pas l'économie de coût (~3.6x moins cher). J'ai donc rebasculé l'orchestrateur sur GPT-5.2 pour les 6 étapes d'extraction, en gardant Anthropic Claude comme fallback pour l'étape 6 (vérification croisée). Mistral reste utilisé uniquement pour la normalisation (tâche text-only où sa qualité est suffisante).

J'ai supprimé tous les fichiers de la semaine 20260226 (extraction + normalisation) et relancé le pipeline complet avec GPT-5.2. L'extraction des 99 pages (incluant quelques pages manquantes d'anciennes circulaires) a pris 60.7 minutes à 1.6 pages/minute. Un problème de quota OpenAI (429 persistants) a retardé le début — il a fallu ajouter des crédits avant que les appels passent.

### Amélioration de la normalisation : marques de pains et jus

En inspectant les résultats dans l'application, j'ai constaté que les pains et les jus perdaient leur marque et parfois leur type lors de la normalisation. Par exemple, "Pain blanc Villaggio" devenait simplement "Pain blanc", et "Jus d'orange Tropicana" devenait "Jus d'orange". Ce comportement empêchait de distinguer les produits.

J'ai appliqué le même patron que pour les céréales (qui gardaient déjà leur marque) :

1. **Prompt LLM** : Ajout de règles explicites PAINS et JUS/NECTARS demandant de toujours garder le type ET la marque
2. **Listes de marques** : 11 marques de pain (Pom, Villaggio, Bon Matin, St-Méthode, Dempster's, Country Harvest, Première Moisson, Wonder, etc.) et 10 marques de jus (Tropicana, Oasis, Minute Maid, Del Monte, Mott's, Nestlé, SunRype) déplacées de BRANDS_TO_STRIP vers BRANDS_TO_KEEP
3. **Dé-généralisation** : Ajout de 12 règles pour 'jus' (orange, pomme, raisin, canneberge, mangue, ananas, pamplemousse, légume, fruit, citron, pêche, grenade) et 4 pour 'nectar'

Le résultat est nettement meilleur : "Pain hamburger Pom", "Pain tranché Villaggio", "Jus Minute Maid Fruité", "Mélange de jus Oasis". Le trade-off est une réduction des correspondances cross-retailer (un "Pain tranché Villaggio" ne matche plus avec un "Pain tranché Bon Matin"), mais les noms de produits sont beaucoup plus informatifs et fidèles à la réalité.

### Affichage de la période de validité des circulaires

J'ai remplacé la date du jour dans l'en-tête de l'application par la période de validité de la circulaire courante. Le header affiche maintenant "Circulaire du 26 février 2026 au 4 mars 2026" en récupérant la date du flyer le plus récent depuis l'API `/api/deals/stats` et en ajoutant 6 jours pour la fin de validité. La date se met à jour automatiquement lorsque de nouvelles circulaires sont chargées dans la base de données.

### Fichiers modifiés

```
src/extraction/orchestrator.py    # Steps 1-6 repassés de "mistral" à "openai"
config/pipeline_config.yaml       # extraction_provider: openai
normalize_outputs.py              # Marques pain/jus gardées, dé-généralisation jus/nectar
src/templates/base.html           # Période de validité des circulaires dans le header
CLAUDE.md                         # Documentation mise à jour
JOURNAL.md                        # Ce journal
```

### Leçons apprises

1. **L'architecture du pipeline compte plus que le modèle** : GPT-5.2 reste supérieur à Mistral pour l'extraction VLM (images complexes), mais Mistral est suffisant pour la normalisation (texte seul). Le choix du modèle devrait être adapté à chaque tâche
2. **Les marques sont des différenciateurs importants** : Pour les pains et jus, la marque est la seule façon de distinguer des produits visuellement identiques. Garder la marque améliore la qualité de l'information même si ça réduit les correspondances cross-retailer
3. **Les erreurs 429 persistantes indiquent un problème de facturation, pas de rate limiting** : Un vrai rate limit se résout en 1-2 retries. Des 429 systématiques après 6+ tentatives pointent vers un quota épuisé

---

## Phase 13 : Corrections de prix unitaires, parsing et UX du comparateur (3 mars 2026)

### Correction du parsing slash (packs vs variantes)

Un bug important dans le parsing des quantités a été découvert en analysant le tableau des fusions suspectes dans `/normalization`. Des produits comme Molson Export (`48/355 ml`) étaient parsés comme 0.355L au lieu de 17.04L, ce qui donnait des prix unitaires absurdes ($198/L au lieu de $4.14/L). Le problème venait du fait que le handler de variantes slash (`max(48, 355) = 355 ml`) s'exécutait avant le regex de multi-pack et détruisait l'information de pack.

La solution utilise une heuristique basée sur le ratio des deux nombres :
- Si `val1 / val2 < 0.3` (ex: 48/355 = 0.14) → c'est un pack `val1 × val2` → on laisse le regex multi-pack gérer
- Si `val1 / val2 >= 0.3` (ex: 637/850 = 0.75) → c'est une variante de taille → on prend le max (comportement existant)

Cette correction a été appliquée dans les trois fonctions : `parse_quantity()` (helpers.py), `parse_weight_kg()` et `parse_volume_litre()` (normalize_outputs.py). Un handler dédié pour les multi-packs en poids (`6/54 g` → 0.324 kg) a aussi été ajouté à `parse_quantity()`.

### Détection de fusions suspectes par unité commune

Le tableau des fusions suspectes montrait des ratios de prix absurdes (79x, 54x, 48x) parce qu'il comparait directement $/kg vs $/L vs $/unit pour le même `comparable_name`. Par exemple, le salami à $2.39/unité (paquet) vs $189.80/kg (charcuterie en vrac) donnait un ratio de 79x — ce n'est pas une fausse fusion, c'est une comparaison d'unités incompatibles.

La correction modifie `_compute_metrics()` pour :
1. Sous-grouper les items par `unit_type` avant de calculer les ratios
2. Fusionner $/kg et $/L en un groupe `$/mass_vol` (densité ≈ 1.0 pour la plupart des produits d'épicerie)
3. Ne signaler `has_unit_mismatch` que quand $/unit coexiste avec $/kg ou $/L (vraiment incompatible)
4. Ajouter une colonne "Unités" au tableau avec un badge orange "mixte" pour les cas d'unités incompatibles

La précision estimée est passée de 79.5% à 84.8%.

### Refonte de l'affichage du comparateur

Le comparateur affichait le prix unitaire normalisé ($/kg) en gros comme prix principal, ce qui n'avait pas de sens pour le consommateur. Par exemple, pour le fromage gouda, on voyait "$35.00" (prix au kg) au lieu de "$7.00" (prix en magasin pour 200g).

L'affichage a été corrigé pour montrer :
1. **Prix en magasin** en gros (ce que le consommateur paie à la caisse)
2. **Quantité** en dessous (ex: "170-200 g")
3. **Prix unitaire normalisé** en petit dans un pill coloré (ex: "$35.00 le kg") pour la comparaison
4. Le tri reste basé sur le prix unitaire pour identifier le meilleur rapport qualité-prix

### Filtrage des suggestions par semaine courante

Les suggestions d'autocomplétion proposaient des produits qui n'existaient plus dans les circulaires actuelles (ex: "barre a l'avoine" d'une ancienne semaine). L'API a été modifiée pour joindre `dim_product` avec `fact_price` et un CTE `latest_per_retailer` qui ne retient que la date la plus récente par détaillant. Les produits avec " ou " dans le nom (résidus de produits splittés) sont aussi exclus.

### Corrections de quantités post-extraction

La fonction `fix_quantity_mismatches()` a été finalisée pour corriger automatiquement les quantités quand deux indices concordent : un ratio de prix > 2x entre produits identiques ET une confirmation par le prix régulier. `compute_unit_price()` a été amélioré pour diviser par le nombre d'unités quand la quantité est "N unité" (ex: "5 unité" à $2.99 → $0.60/unité).

### Fichiers modifiés

```
src/helpers.py                    # parse_quantity() slash fix, multi-pack weight, kg↔L conversion
normalize_outputs.py              # parse_weight_kg/volume slash fix, fix_quantity_mismatches, compute_unit_price
src/api/normalization.py          # Unit-aware false merge detection, $/mass_vol grouping
src/api/routes.py                 # Suggestions filtered to current week, "ou" exclusion
src/templates/compare.html        # Item price in large, unit price in small pill
src/templates/normalization.html  # "Unités" column with "mixte" badge
tests/test_normalization.py       # 3 new slash pack tests (78 total)
data/normalized_output/*          # All 66 files reprocessed with corrected parsing
CLAUDE.md                         # Documentation mise à jour
docs/JOURNAL.md                   # Ce journal
```

### Leçons apprises

1. **Les ratios entre unités différentes ne sont pas des fusions suspectes** : Comparer $/kg vs $/unit produit des ratios artificiellement élevés qui polluent les métriques. Il faut toujours comparer sur une base commune
2. **Le consommateur veut voir le prix en magasin** : Le prix unitaire normalisé est utile pour la comparaison, mais le prix principal affiché doit être celui que le consommateur paie à la caisse
3. **Les suggestions doivent refléter l'état actuel des données** : Proposer des produits d'anciennes semaines sans résultats crée de la friction. Filtrer par semaine courante élimine les faux positifs
4. **Le ratio val1/val2 distingue packs et variantes** : `48/355 ml` (ratio 0.14 → pack) vs `637/850 g` (ratio 0.75 → variante). Le seuil de 0.3 sépare proprement les deux cas

## Phase 14 : Prix réguliers estimés, choix de détaillant, économies (4 mars 2026)

### Problème : le panier ne permet pas d'estimer le coût complet

L'application ne montrait que les ~1 233 produits en circulaire cette semaine sur les 5 780 produits uniques dans la base de données. Un consommateur qui veut estimer son panier d'épicerie complet (lait, pain, fromage, etc.) ne pouvait pas le faire si ces items n'étaient pas en solde cette semaine.

### Solution : prix réguliers estimés

Pour chaque produit absent des circulaires courantes, on récupère sa dernière apparition dans nos données historiques (11 semaines). La logique de prix estimé : `COALESCE(regular_price, price)` — si le produit avait un prix barré (regular_price), c'est le prix tablette; sinon le prix affiché était déjà le prix régulier.

**Changements API** :
- `/api/suggestions` : Recherche dans TOUS les 5 780 produits de la BD, plus seulement la semaine courante
- `/api/compare/<product>` : Retourne les prix courants ET les prix réguliers estimés pour les détaillants absents cette semaine. Chaque entrée porte un flag `is_estimated` et une `last_seen_date`
- Requête SQL avec `DISTINCT ON (r.name) ... ORDER BY r.name, d.date DESC` pour prendre le prix le plus récent par détaillant

**Changements UI** :
- **Comparateur** : Les cartes de prix estimés ont une bordure en pointillés, un badge "Prix estimé" jaune avec icône horloge, et un tooltip avec la date de dernière observation
- **Panier** : Icône horloge à côté des prix estimés, compteur "N prix estimés*" dans le résumé du total
- **Pickers de détaillant** : Les options estimées sont marquées d'un badge "estimé"

### Choix du détaillant dans le panier et le comparateur

Auparavant, le système sélectionnait automatiquement le détaillant le moins cher. Le consommateur n'avait aucun contrôle — il ne veut pas forcément visiter 5 magasins pour quelques cents d'économie.

**Panier** : À l'ajout d'un produit via la recherche, un panneau inline affiche tous les détaillants avec leurs prix, triés par prix unitaire. L'utilisateur choisit son magasin. Un bouton "changer" sur chaque item permet de basculer vers un autre détaillant.

**Comparateur** : Les cartes sont maintenant sélectionnables (clic = cercle de sélection visuel dans le coin), puis le bouton "Ajouter au panier" ajoute le produit chez le détaillant sélectionné.

**Déduplication** : Un même produit ne peut apparaître qu'une seule fois dans le panier (dédup sur le nom). Si on l'ajoute chez un autre détaillant, le détaillant est mis à jour.

### Calculateur d'économies vs prix régulier

Le panier affiche maintenant un bandeau vert "X$ d'économies" calculé en comparant la somme des prix en solde vs la somme des prix réguliers pour tous les items qui ont un `regular_price` supérieur au prix de vente.

### Prix unitaire par unité pour la boulangerie

Les produits de la catégorie "Boulangerie et pâtisserie" utilisaient le poids ($/kg) comme base de comparaison, ce qui n'a pas de sens pour le consommateur (un pain est comparé à l'unité, pas au kilogramme). Ajout de `PER_UNIT_CATEGORIES` dans `src/helpers.py` pour forcer la comparaison $/unité. Le prix unitaire est maintenant toujours affiché entre parenthèses, même quand il est égal au prix de l'item.

### Fichiers modifiés

| Fichier | Changement |
|---------|------------|
| `src/api/routes.py` | Suggestions all-DB, compare avec prix estimés |
| `src/templates/compare.html` | Cartes estimées, sélection visuelle |
| `src/templates/basket.html` | Retailer picker, estimated support, savings |
| `src/templates/base.html` | `addToBasketGlobal(name, retailer)` |
| `src/helpers.py` | `PER_UNIT_CATEGORIES` pour boulangerie |

### Leçons apprises

1. **5 780 produits vs 1 233 en circulaire** : La majorité des produits alimentaires ne sont pas en promotion dans une semaine donnée. Sans prix réguliers estimés, le panier est inutile pour l'estimation du coût réel
2. **Le consommateur veut choisir son magasin** : L'optimisation automatique multi-magasin est théoriquement meilleure, mais peu de gens veulent visiter 5 épiceries. Le choix du détaillant est essentiel
3. **Le pain se compare à l'unité** : Même si les quantités en grammes sont extraites des circulaires, la base de comparaison naturelle pour le pain est le prix par miche, pas par kilogramme

## Phase 15 : Chatbot NutriPrix et améliorations du panier (4 mars 2026)

### Le chatbot : pourquoi et comment

L'idée d'un chatbot est venue du constat que le site offre beaucoup de fonctionnalités (aubaines, comparaison, panier, historique, calendrier, tendances), mais que la navigation entre elles demande plusieurs clics. Un assistant en langage naturel permet à l'utilisateur de poser une question et d'obtenir une réponse en une seule interaction, en combinant potentiellement plusieurs outils du site.

### Architecture : OpenAI Function Calling

J'ai choisi l'approche « function calling » d'OpenAI plutôt qu'un simple prompt engineering. Le modèle GPT-4.1-mini reçoit la conversation + les définitions de 10 outils, décide lesquels appeler, et le backend exécute les requêtes DB correspondantes. Le résultat est renvoyé au modèle qui formule la réponse finale.

**Les 10 outils du chatbot** :

| Outil | Description | Action frontend |
|-------|-------------|-----------------|
| `search_products` | Cherche des produits par nom dans la BD | — |
| `get_price` | Prix d'un produit chez tous les détaillants | — |
| `add_to_basket` | Ajoute des produits au panier | `addToBasketGlobal()` |
| `get_deals` | Meilleures aubaines (catégorie, détaillant, tri) | — |
| `get_price_history` | Historique de prix sur 11 semaines | — |
| `get_promotion_calendar` | Calendrier des promotions | — |
| `compare_basket` | Compare le coût du panier par détaillant | — |
| `get_trends` | Insights et tendances de prix | — |
| `get_retailer_ranking` | Classement des détaillants par prix | — |
| `navigate_to` | Navigation vers une page du site | `window.location.href` |

Chaque outil est une fonction Python qui exécute directement des requêtes SQL sur la BD PostgreSQL, sans passer par les endpoints API existants. C'est plus direct et évite les problèmes de sérialisation.

Le endpoint `/api/chat` (POST) reçoit `{messages: [{role, content}, ...]}`, exécute une boucle de max 5 rounds de tool calls, et retourne `{reply: "...", actions: [{action, name, retailer}, ...]}`. Les actions sont exécutées côté frontend (ajout au panier, navigation).

### Widget UI

Le chatbot apparaît comme un bouton flottant vert (FAB) en bas à droite de toutes les pages. Un clic ouvre un panneau de 380px de large avec :
- Un header vert avec avatar et titre « Assistant NutriPrix »
- Une zone de messages scrollable (bulles vertes pour l'utilisateur, grises pour le bot)
- Des chips d'actions rapides : « Meilleures aubaines », « Magasin le moins cher », « Remplir mon panier »
- Un input avec bouton d'envoi

L'historique de conversation (20 derniers messages) est géré côté client et envoyé à chaque requête.

### Le défi de la résolution de noms

Le plus gros défi technique n'a pas été l'intégration d'OpenAI, mais la résolution robuste des noms de produits. Le problème : le LLM reçoit des noms en langage naturel (« avocats hass », « pain tranché biologique Première Moisson ») et doit les mapper vers des `comparable_name` dans la BD (« avocat hass », « pain tranche premiere moisson »).

**Problèmes rencontrés** :
1. **Tirets vs espaces** : Le LLM envoyait parfois « pomme-granny-smith » au lieu de « pomme granny smith »
2. **Pluriels** : « Avocats Hass » ne matchait pas « avocat hass » (singulier dans la BD)
3. **Mots en trop** : « Pain tranché biologique Première Moisson » échouait car « biologique » n'est pas dans le `comparable_name`
4. **Hallucinations** : Le LLM inventait des noms au lieu d'utiliser les `comparable_name` retournés par les outils

**Solution : `_resolve_product_name()`** — Un résolveur partagé utilisé par les 10 outils :
1. Normalisation : minuscules, tirets→espaces, suppression des accents, singularisation française
2. Match exact sur `comparable_name`
3. ILIKE substring (préfère les noms courts)
4. Multi-word AND avec dropout : cherche les produits contenant TOUS les mots significatifs, puis essaie en retirant un mot à la fois. C'est ce qui résout « pain tranche biologique premiere moisson » → « pain tranche premiere moisson »
5. Mots individuels en dernier recours

**Instructions au LLM** : Le system prompt a été affiné pour :
- Utiliser `comparable_name` (pas `name`) pour `add_to_basket`
- Passer le `retailer` des deals directement sans rappeler `search_products`
- Ne jamais inventer de noms — toujours utiliser ceux retournés par les outils

### Alignement du panier en grille CSS

Le panier utilisait une grille CSS à 5 colonnes avec des colonnes `auto` qui se dimensionnaient indépendamment par ligne, causant un désalignement visible. Migration vers une grille à 6 colonnes avec largeurs fixes :

```
checkbox (20px) | nom (1fr) | détaillant (110px) | quantité (58px) | prix (70px) | supprimer (24px)
```

Chaque élément (badge détaillant, quantité, prix) est dans sa propre cellule de grille, garantissant l'alignement vertical parfait entre toutes les lignes.

### Indicateur de meilleur prix

Quand l'utilisateur choisit un détaillant qui n'est pas le moins cher, le panier affiche maintenant « ↓ X$ chez Y (-Z$) » sous l'item. Ce texte vert est cliquable et ouvre le sélecteur de détaillants pour faciliter le changement. L'information est déjà disponible dans `allPriceData` (tous les prix sont chargés lors du `fetchBestPrice`).

### Contrôle des coûts

Le chatbot utilise GPT-4.1-mini (~$0.40/M tokens input, ~$1.60/M output) avec un max de 1024 tokens par réponse. L'historique est limité à 20 messages côté client. Les résultats des outils sont tronqués (max 10 deals, 15 produits). Coût estimé : ~$0.002-0.005 par tour de conversation.

### Fichiers modifiés

| Fichier | Changement |
|---------|------------|
| `src/api/chat.py` | **NOUVEAU** — Blueprint chatbot avec 10 outils OpenAI, résolution de noms robuste |
| `src/viz_service.py` | Enregistrement du blueprint `chat_bp` |
| `src/templates/base.html` | Widget chat overlay (CSS + HTML + JS), `addToBasketGlobal` avec normalisation |
| `src/templates/basket.html` | Grille 6 colonnes, indicateur meilleur prix, normalisation tirets |
| `src/api/routes.py` | Suggestions avec `normalized_name`, compare avec normalisation tirets |
| `src/templates/historique.html` | Support `displayName` |
| `src/templates/calendrier.html` | Support `displayName` |

### Leçons apprises

1. **La résolution de noms est le vrai défi** : L'intégration LLM est simple; mapper des noms en langage naturel vers des clés de BD est le problème difficile. Chaque étape de normalisation (tirets, accents, pluriels, mots en trop) est un cas limite qui fait échouer silencieusement des requêtes
2. **Le LLM a besoin de contraintes explicites** : Sans `_hint` dans les résultats d'outils et instructions précises dans le system prompt, le LLM invente des noms ou ignore le champ `comparable_name`. Les exemples concrets dans le prompt sont essentiels
3. **Le multi-word AND avec dropout est robuste** : Chercher `comparable_name ILIKE %mot1% AND ILIKE %mot2% AND ...` puis retirer un mot à la fois couvre les cas où le `comparable_name` diffère de la requête utilisateur
4. **Les colonnes `auto` en CSS Grid ne s'alignent pas entre conteneurs** : Chaque `.basket-item` est un conteneur de grille indépendant. Les colonnes `auto` se dimensionnent par rapport au contenu de CETTE ligne, pas des autres. Des largeurs fixes sont nécessaires
5. **Le flow conversationnel doit être cohérent** : Quand le chatbot montre des deals chez Metro et que l'utilisateur dit « ajoute-les au panier », il faut garder Metro comme détaillant, même si un prix plus bas existe ailleurs. Sinon la conversation perd son sens
4. **`COALESCE(regular_price, price)` est la bonne heuristique** : Si un produit était en solde, son `regular_price` est le prix tablette. S'il n'était pas en solde, `price` est déjà le prix régulier. Les deux cas donnent le bon prix estimé

## Phase 16 : Déploiement en production sur Railway (4 mars 2026)

### Choix de la plateforme

Après comparaison de Railway, Render et Fly.io, Railway a été choisi pour sa simplicité (CLI + Dockerfile), l'add-on PostgreSQL intégré, l'absence de cold starts, et un coût raisonnable (~5$/mois).

### Image Docker slim

Le premier déploiement a échoué : le `requirements.txt` complet inclut `sentence_transformers` qui tire `torch` (~2 Go). Or ces dépendances ne servent que pour la normalisation locale, pas pour le dashboard web. Solution : créer `requirements-web.txt` avec seulement 6 dépendances (Flask, gunicorn, psycopg2, requests, dotenv, flask-cors) et un `Dockerfile` dédié à la racine du projet. L'image finale fait ~50 Mo au lieu de 2 Go+.

### Support DATABASE_URL

Railway fournit une variable `DATABASE_URL` unique (au lieu de `POSTGRES_HOST`, `POSTGRES_PORT`, etc.). `get_db_connection()` dans `helpers.py` a été modifié pour supporter les deux patterns avec fallback.

### Chargement dual (local + production)

`load_db.py` charge maintenant dans les deux BD simultanément. `get_production_connection()` lit `PRODUCTION_DATABASE_URL` depuis l'environnement. Le chargement incrémental (hashes SHA-256) fonctionne indépendamment sur chaque BD. Premier seed : 16 355 produits + 85 indicateurs économiques en ~2 minutes.

### Injection de port Railway

Le Dockerfile utilise `${PORT:-5000}` en shell form pour que Railway puisse injecter son propre port. La première version codait en dur le port 5000, ce qui causait un 502.

### Corrections responsive

En production (fenêtre non maximisée), des éléments étaient coupés sur la page Aubaines. Causes identifiées :
- `overflow-x: hidden` sur `body` masquait silencieusement le débordement
- La barre de filtres utilisait `flex-shrink: 0` empêchant les éléments de rétrécir
- Le champ de recherche avait une largeur fixe de 220px
- La grille de deals utilisait `minmax(270px, 1fr)` sans `min()` pour les petits écrans

Corrections : `overflow-x: hidden` déplacé sur `.main-content` uniquement, filtres en `flex-wrap: wrap`, recherche flexible (`min-width: 140px`), grille avec `minmax(min(270px, 100%), 1fr)`.

### Domaine custom

Achat de `nutriprix.ca` sur Squarespace. Configuration : CNAME `www` → `pxutkt34.up.railway.app`. Le domaine racine nécessite un A record (Squarespace ne supporte pas CNAME sur `@`). Railway émet automatiquement un certificat SSL via Let's Encrypt.

### Favicon et page d'accueil

Ajout d'un favicon SVG inline (carré teal avec icône panier). La route `/` redirige maintenant vers `/deals` (la page principale). Le dashboard est accessible à `/dashboard`.

### Fichiers créés

| Fichier | Rôle |
|---------|------|
| `Dockerfile` | Image Docker slim pour Railway |
| `railway.json` | Config Railway (builder DOCKERFILE) |
| `.railwayignore` | Exclut data/, .venv/, docs/, scripts/, tests/ |
| `requirements-web.txt` | 6 dépendances web (pas de torch) |
| `Procfile` | Fallback pour plateformes PaaS |
| `DEPLOYMENT.md` | Guide de déploiement complet |

### Fichiers modifiés

| Fichier | Changement |
|---------|------------|
| `src/helpers.py` | Support `DATABASE_URL` dans `get_db_connection()` |
| `src/load_db.py` | `get_production_connection()`, chargement dual dans `main()` |
| `src/frontend/routes.py` | `/` redirige vers `/deals`, dashboard à `/dashboard` |
| `src/templates/base.html` | Favicon SVG, lien sidebar `/dashboard`, `overflow-x` corrigé |
| `src/templates/deals.html` | Filtres `flex-wrap`, recherche flexible, grille responsive |
| `src/templates/analysis.html` | Favicon SVG |
| `config/Dockerfile.viz` | CMD gunicorn |
| `requirements.txt` | Ajout gunicorn |

### Leçons apprises

1. **Nixpacks ignore buildCommand** : Railway Nixpacks auto-détecte `requirements.txt` et l'installe, peu importe la config `buildCommand`. Utiliser un Dockerfile explicite est plus fiable
2. **Railway injecte `$PORT`** : Ne jamais coder en dur le port dans le Dockerfile. Utiliser la shell form du CMD pour l'expansion de variable
3. **`overflow-x: hidden` sur body est un piège** : Ça masque les problèmes au lieu de les résoudre. Mieux vaut le mettre sur le conteneur de contenu uniquement
4. **CNAME sur domaine racine** : Impossible en DNS standard. Squarespace ne supporte pas ALIAS/ANAME. Options : A record (fragile), Cloudflare CNAME flattening (robuste), ou utiliser `www.` comme domaine principal
5. **Le chargement dual simplifie le workflow** : Pas besoin de script séparé pour la production. Un seul `python src/load_db.py` met à jour local + production

---

## Phase 17 : Mobile responsive, quantités au panier, changements de prix (5–7 mars 2026)

### Design responsive pour mobile

Après le déploiement sur Railway, les tests sur mobile ont révélé de nombreux problèmes d'affichage. J'ai ajouté des styles CSS `@media (max-width: 768px)` sur les 10 pages du tableau de bord :

- **Sidebar → barre d'onglets** : La navigation latérale se transforme en une barre d'onglets fixe en bas de l'écran sur mobile, avec icônes et labels abrégés
- **Cartes d'aubaines** : Passage en une colonne, badges repositionnés pour éviter les chevauchements, drapeaux de pays redimensionnés
- **Panier** : Les colonnes fixes (détaillant 110px, quantité 58px, prix 70px) s'adaptent en empilant les éléments
- **Comparateur, tendances, historique, calendrier, normalisation** : Grilles et tableaux rendus scrollables horizontalement ou empilés verticalement
- **Chat** : Le panneau de chat prend toute la largeur sur mobile et s'ouvre avec auto-focus sur le champ de saisie
- **Header** : Les chips de région et de date passent sur une seconde ligne dédiée pour ne pas encombrer la barre de titre

### Quantités au panier

Le panier ne gérait pas les quantités — chaque produit apparaissait avec une quantité implicite de 1. J'ai ajouté un sélecteur de quantité (boutons +/−) sur chaque item, avec mise à jour du prix total et des économies en temps réel. L'indicateur de meilleur prix a été corrigé pour utiliser les prix unitaires au lieu des prix bruts, évitant de fausses comparaisons quand les quantités diffèrent.

### Page « Changements de prix »

Nouvelle page `/changements` affichant les variations de prix d'une semaine à l'autre. L'API compare les prix de la dernière semaine avec ceux de la semaine précédente en utilisant une comparaison par prix unitaire normalisé (via `enrich_with_unit_prices()`) pour éviter les faux changements causés par des différences de format ou de quantité. L'endpoint utilise un fallback vers la table de normalisation quand les données de `fact_price` sont incomplètes.

### Favicon feuille

Le favicon a été changé du panier d'épicerie vers un design en feuille verte, plus distinctif et cohérent avec l'identité visuelle NutriPrix.

### 12e semaine de données

Les circulaires du 5 mars 2026 ont été extraites et chargées, portant le corpus à 72 circulaires (6 détaillants × 12 semaines) et ~18 200 produits normalisés.

### Corrections du pipeline

- **`run_batch_extraction.py`** : Correction de bugs d'extraction pour certaines pages problématiques, ajout de corrections de prix pour des anomalies connues
- **`run_weekly_pipeline.py`** : Corrections mineures de la gestion des erreurs
- **`src/helpers.py`** : Correction d'un bug mineur dans le parsing de quantités

### Fichiers modifiés

```
src/templates/base.html           # Sidebar responsive, header mobile, chat mobile
src/templates/deals.html          # Cartes responsive, badges, drapeaux
src/templates/basket.html         # Quantités, meilleur prix en prix unitaire
src/templates/compare.html        # Responsive mobile
src/templates/trends.html         # Responsive mobile
src/templates/historique.html     # Responsive mobile
src/templates/calendrier.html     # Responsive mobile
src/templates/normalization.html  # Responsive mobile
src/templates/changements.html    # NOUVELLE page changements de prix
src/api/routes.py                 # Endpoint changements avec comparaison par unité
run_batch_extraction.py           # Corrections extraction
run_weekly_pipeline.py            # Corrections pipeline
src/helpers.py                    # Correction parsing
```

### Leçons apprises

1. **Le responsive est un travail page par page** : Chaque page a ses propres composants (grilles, tableaux, cartes) qui nécessitent des breakpoints spécifiques. Il n'y a pas de solution magique globale
2. **Les prix unitaires sont essentiels pour les comparaisons** : L'indicateur de meilleur prix donnait de faux résultats en comparant les prix bruts. Toujours normaliser par unité avant de comparer
3. **Les quantités au panier changent le modèle de données** : Le total, les économies et les comparaisons de prix doivent tous tenir compte de la quantité sélectionnée

---

## Phase 18 : Normalisation des yogourts, benchmarks GPT-5.4 et optimisation de cache (9 mars 2026)

### Correction de la normalisation des yogourts

En inspectant les résultats dans l'application, j'ai remarqué que tous les produits de yogourt apparaissaient simplement comme « Yogourt nature » — sans marque ni pourcentage de gras, alors que le lait conservait correctement ces attributs (« Lait Natrel 2% »).

**Diagnostic** — 4 causes racines identifiées :

1. **Marques dans la mauvaise liste** : Les marques de yogourt (Liberté, Danone, Oikos, Activia, Iögo, Olympic, Yoplait, Riviera, Danino, DanActive, Skyr) étaient dans `BRANDS_TO_STRIP` au lieu de `BRANDS_TO_KEEP`. Elles étaient donc retirées du nom normalisé
2. **Pas de règles de dé-généralisation** : Contrairement aux fromages, pizzas et soupes qui avaient des `DEGENERALIZE_RULES` pour enrichir les noms génériques, le yogourt n'en avait aucune. Un yogourt grec et un yogourt à boire se retrouvaient tous les deux comme « Yogourt »
3. **Exemples LLM incorrects** : Le prompt de normalisation LLM contenait des exemples montrant la suppression de la marque pour les yogourts : « Yogourt grec Oikos 2% → Yogourt grec 2% ». Le LLM suivait fidèlement ces exemples
4. **Récupération de marque trop tardive** : La logique de récupération de marque dans `BRANDS_TO_KEEP` s'exécutait après que le LLM ait déjà fait le dégât, et ne pouvait pas restaurer le sous-type

**Correctifs appliqués** (tous dans `normalize_outputs.py`) :

- **12+ marques de yogourt** déplacées vers `BRANDS_TO_KEEP`
- **20 règles de dé-généralisation** ajoutées pour le yogourt : pourcentages de gras (0%, 1%, 2%, 3.25%), types (grec, à boire, nature, probiotique, skyr, végétal, sans lactose, crémeux), saveurs (vanille, fraise, bleuet, framboise, cerise, mangue, pêche, fruits)
- **4 exemples LLM corrigés** : « Yogourt grec Liberté 2% → Yogourt grec Liberté 2% » (garde tout)
- **Reprocessing** de tous les 72 fichiers normalisés

Résultat : les yogourts apparaissent maintenant comme « Yogourt grec Liberté 2% », « Yogourt probiotique Activia », « Yogourt à boire DanActive », etc.

### Benchmark GPT-5.4

Après le succès de GPT-5.2, j'ai voulu tester si GPT-5.4 (la version plus récente) apporterait des améliorations. J'ai créé une branche `feature/test-gpt54`, changé le modèle dans les 7 fichiers concernés, et ajouté un système de tracking des tokens pour mesurer les coûts précisément.

**Système de tracking des tokens** (ajouté à `LLMOCRExtractor`) :
- Variables de classe : `_total_input_tokens`, `_total_output_tokens`, `_total_cached_tokens`, `_total_calls`
- Méthodes `reset_token_counters()` et `get_token_usage()`
- Extraction des données de `usage` de la réponse API OpenAI, incluant `prompt_tokens_details.cached_tokens`

**Résultats du benchmark GPT-5.4** (6 pages GT, 188 appels API) :

| Attribut | GPT-5.2 (ref) | GPT-5.4 | Delta |
|----------|:---:|:---:|:---:|
| Rappel des noms | **94,3%** | 92,2% | -2,1pp |
| Origines | **92,3%** | 78,4% | **-13,9pp** |
| Quantités | **91,7%** | 86,9% | -4,8pp |
| Prix de vente | **97,0%** | 83,7% | **-13,3pp** |
| Prix réguliers | **95,2%** | 85,2% | **-10,0pp** |

**Coûts** :
- GPT-5.4 : $2,50/M input, $15/M output → $0,283/page
- GPT-5.2 : $1,75/M input, $14/M output → $0,212/page
- Ratio : GPT-5.4 est 1,34x plus cher

**Verdict** : GPT-5.4 est nettement inférieur sur tous les attributs (surtout origines, prix de vente et prix réguliers) ET 34% plus cher. Branche supprimée, retour à GPT-5.2.

**Observation sur le cache** : Le tracking a révélé que le cache automatique d'OpenAI fonctionne déjà — 15,3% des tokens d'input (96 384 sur 629 831) sont servis depuis le cache, confirmant que l'optimisation préfixe est active sans intervention.

### Investigation de l'optimisation du cache prompt

L'objectif était de réduire les coûts d'API en exploitant mieux le cache de préfixe d'OpenAI. Le constat : chaque page est envoyée ~5 fois (une fois par étape 1-5) à OpenAI avec la même image mais un prompt système différent. Le cache automatique ne fonctionne pas entre les étapes car le préfixe (`system` message) change.

**Approche testée** : Restructurer les appels pour mettre l'image en tant que préfixe commun :
1. Un `system` message court et fixe (20 tokens)
2. Dans le `user` content : d'abord l'image (~2000 tokens), puis le prompt d'extraction (variable)

Ainsi, le préfixe `system(20) + image(2000)` = ~2020 tokens serait identique entre les étapes, dépassant le seuil de 1024 tokens pour le cache automatique.

**Résultat du benchmark** : FAIL

| Attribut | Avant (ref) | Après (image-prefix) | Delta |
|----------|:---:|:---:|:---:|
| Rappel des noms | **94,3%** | 91,5% | -2,8pp |
| Prix de vente | **97,0%** | 93,8% | -3,2pp |

Metro et Provigo ont été sévèrement affectés : Metro -15,8pp et Provigo -22,2pp en rappel des noms.

**Cause** : GPT-5.2 traite les instructions `system` avec plus de priorité et de rigueur que les instructions `user`. Déplacer les prompts d'extraction du rôle `system` vers le rôle `user` dégrade la qualité de suivi des instructions, surtout pour les pages complexes.

**Conclusion** : Le cache automatique d'OpenAI fournit déjà ~15% d'économies sans aucune modification. Les tentatives d'optimisation supplémentaire compromettent la précision. Le coût hebdomadaire de ~19$ pour 90 pages est acceptable pour le niveau de précision obtenu.

### Leçons apprises

1. **Les marques de yogourt sont des différenciateurs** : Comme pour les céréales, les pains et les jus, la marque d'un yogourt est le principal critère de distinction. Le patron est clair : pour toute catégorie où la marque définit le produit, il faut l'ajouter à `BRANDS_TO_KEEP` et créer des `DEGENERALIZE_RULES`
2. **GPT-5.4 n'est pas toujours meilleur que GPT-5.2** : Le numéro de version ne garantit pas une amélioration. Pour les tâches très structurées comme l'extraction de circulaires, un modèle plus récent peut être moins bon et plus cher. Toujours benchmarker avant de migrer
3. **Le rôle `system` d'OpenAI n'est pas interchangeable avec `user`** : Les instructions en `system` ont un poids sémantique différent. Les déplacer vers `user` pour des raisons de cache dégrade la qualité, surtout sur les pages complexes
4. **Le tracking des tokens est précieux** : L'ajout de compteurs dans `LLMOCRExtractor` a permis de confirmer que le cache automatique fonctionne (15%) et de calculer les coûts réels par page
5. **Toujours tester sur une branche séparée** : Les deux expériences (cache et GPT-5.4) ont été faites sur des branches dédiées, permettant un revert propre sans impact sur main

---

## Rétrospective et leçons apprises (mise à jour mars 2026)

**Ce qui a fonctionné :**
- Le pipeline par étapes est transférable entre modèles — Mistral Large 3 atteint 95-97% de GPT-5.2 avec le même pipeline
- Le vote majoritaire multi-température fonctionne aussi bien avec Mistral qu'avec OpenAI (une fois le bug de température corrigé)
- L'approche par étapes (un attribut à la fois) plutôt que tout-en-un
- La division des pages en sections superposées pour réduire la confusion
- La validation en deux passes avec self-correction
- Le vote majoritaire multi-température pour filtrer le bruit aléatoire
- L'ensemble cross-provider (OpenAI + Anthropic) pour attraper les erreurs
- La parallélisation par page plutôt que par circulaire — 8 pages simultanées sans 429
- Le retry infini avec backoff exponentiel pour les erreurs transitoires
- La hiérarchie à trois niveaux de noms (brut → normalisé → comparable) pour la comparaison inter-détaillants
- Le regroupement flou par catégorie avec seuil de 0,90 — bien calibré entre précision et rappel
- La méthodologie rigoureuse de test : mesurer chaque changement isolément avant de combiner
- L'amélioration du prompt LLM plutôt que du post-traitement local — +9,2% de produits à 4+ détaillants
- La liste noire de paires confusables pour empêcher les faux positifs du matching flou
- Le fallback pour noms vides après stripping regex — protection contre les cas limites
- La médiane cross-détaillant comme « prix juste » — simple, sans ML, et révèle que ~40% des « soldes » sont au-dessus du marché
- La normalisation des prix unitaires (parse_quantity) pour comparer équitablement des formats différents
- Les emojis par produit plutôt que par catégorie — bien meilleure pertinence visuelle, ~90 mappings couvrent la majorité des cas
- Le patron BRANDS_TO_KEEP + DEGENERALIZE_RULES pour les catégories à marques distinctives (céréales, pains, jus, yogourts)
- Le déploiement Railway avec image Docker slim (~50 Mo) — simple, pas de cold starts, domaine custom
- Le chatbot avec function calling — 10 outils couvrent la majorité des interactions

**Ce qui n'a pas fonctionné :**
- Mistral OCR 3 (OCR → markdown → LLM) — 8,5% de rappel, texte OCR illisible sur les circulaires
- Mistral VLM single-shot (sans pipeline) — 29-57% de rappel, prouve que le pipeline est indispensable
- PaddleOCR seul — trop d'erreurs sur les documents visuellement complexes
- Les approches hybrides OCR + VLM — la complexité supplémentaire n'apportait pas assez de valeur par rapport au VLM pur
- La vérification par ensemble avec ancrage — le biais d'ancrage est réel et pernicieux
- L'augmentation du DPI sans compression adaptée par provider
- La parallélisation de plusieurs détaillants simultanément — déclenche des 429 massifs même à faible concurrence
- Le retry limité (5 tentatives) — insuffisant pour les rafales de 429, cause des données vides silencieuses
- La suppression des mots vides français — interférait avec le matching flou quand combinée avec d'autres améliorations
- Le tri alphabétique des tokens pour le matching — altérait les ratios de similarité de façon imprévisible
- L'abaissement du seuil de similarité à 0,80 — créait des faux positifs inacceptables (bavette ≠ boulette)
- La suppression automatique des marques dans les noms comparables — les noms génériques résultants dégradaient le matching
- Les modèles moins chers (GPT-4.1-mini, GPT-4o-mini) pour la normalisation — 40-46% de divergence, incapables de suivre les instructions nuancées en français
- **GPT-5.4 pour l'extraction** — pire sur TOUS les attributs (origines -13,9pp, prix de vente -13,3pp, prix réguliers -10pp) ET 34% plus cher que GPT-5.2
- **Déplacement des prompts de system→user pour le cache** — GPT traite les instructions system avec plus de rigueur, le déplacement vers user dégrade la qualité d'extraction

**Pistes d'amélioration future :**
- ~~Tester Mistral Large 3 avec le pipeline 5 étapes~~ → Fait : 95,7% rappel, 3,6x moins cher, pipeline > modèle
- ~~Corriger le bug de température Mistral~~ → Fait : +2,1pp rappel des noms
- ~~Exécuter le nouveau prompt de normalisation amélioré~~ → Fait : +38 à 4+ détaillants (+9,2%)
- ~~Ajouter un prix juste cross-détaillant~~ → Fait : médiane PERCENTILE_CONT(0.5) avec badges visuels
- ~~Exception céréales dans le prompt de normalisation~~ → Fait : marque toujours gardée
- ~~Migrer la normalisation vers Mistral Large 3~~ → Fait : ~4x moins cher, qualité équivalente avec post-traitement amélioré
- ~~Critique académique de la normalisation~~ → Fait : 7 problèmes critiques identifiés et corrigés
- ~~Suite d'évaluation de niveau recherche~~ → Fait : ablation, baselines, bootstrap CIs, gold standard
- ~~Tester GPT-5.4~~ → Fait : inférieur à GPT-5.2, plus cher, rejeté
- ~~Optimiser le cache de préfixe~~ → Fait : le cache auto fonctionne déjà (15%), les optimisations supplémentaires dégradent la qualité
- ~~Mobile responsive~~ → Fait : les 10 pages sont adaptées aux écrans <768px
- ~~Ré-essayer le DPI 400~~ → Fait : implémenté en DPI double (300+500), intégré au pipeline principal
- ~~Ajouter plus de pages de benchmark~~ → Fait : nouveau test set 20260305 (6 pages, 130 produits) avec GT vérifiés sur les circulaires les plus récentes
- Explorer le fine-tuning d'un modèle de vision sur les circulaires d'épicerie
- Distinguer les erreurs de quota (429 permanent) des rate limits (429 temporaire) dans `ocr_llm.py`
- Explorer des approches d'embeddings sémantiques pour le matching cross-détaillant (au lieu du SequenceMatcher textuel)
- Layer 2 : Prédiction de prix par modèle temporel (historique par produit — données actuellement trop creuses, 12 semaines, ~3 points par produit)
- Layer 3 : Élasticité prix/promotion — ML sur les rabais récurrents vs les promotions exceptionnelles

## Phase 14 : DPI double, nouveau test set et nettoyage du projet (15 mars 2026)

### DPI double dans le pipeline principal

L'orchestrateur principal (`src/extraction/orchestrator.py`) a été mis à jour pour utiliser un DPI double, une amélioration développée dans des scripts de test séparés (`extract_single_page.py`, `extract_test_pages_improved.py`) :

- **300 DPI** pour les étapes 1-4 : noms, origines, quantités, prix de vente (texte large, bien visible)
- **500 DPI** pour les étapes 5-6 : prix réguliers et validation (petits caractères barrés, nécessitent plus de résolution)

L'étape 3 (quantités) reste à 300 DPI car les tests avaient montré que le 500 DPI causait de la confusion sur les chiffres. Les coordonnées de section (`_section_bounds`) sont automatiquement mises à l'échelle lors du passage entre résolutions.

### Nouveau test set 20260305

L'ancien test set (14 pages des circulaires 20260205 et 20260122, datant de l'ère GPT-4o) a été remplacé par un nouveau test set de 6 pages des circulaires du 20260305 (une par détaillant, 130 produits), avec des fichiers de vérité terrain (GT) créés à partir des circulaires les plus récentes. Résultats du benchmark :

| Attribut | Rappel | Précision | F-score |
|----------|--------|-----------|---------|
| Noms | 97,7% | 92,7% | 95,1% |
| Origines | 100,0% | 87,0% | 93,0% |
| Quantités | 93,1% | 88,3% | 90,6% |
| Prix de vente | 92,3% | 91,6% | 92,0% |
| Prix réguliers | 85,5% | 92,9% | 89,0% |

### Corrections du benchmark

Plusieurs améliorations au script de benchmark pour éliminer les faux mismatch :

- **Bonus Jaccard** : pour les produits composés « ou » avec vocabulaire partagé (ex: « Ketchup Heinz ou Miracle Whip... » → « Ketchup aux tomates Heinz ou Miracle Whip Kraft »)
- **Garde de contenance** : le bonus de sous-chaîne nécessite maintenant ≥3 mots dans le nom court pour éviter que « Miracle Whip » (2 mots) ne vole le match d'un produit composé
- **Exclusion aliments préparés** : les mots-clés de produits frais ne s'appliquent plus aux aliments transformés (soupe, pizza, crevette, etc.)
- **Équivalences de quantité** : « emballage de 6 » = « 6 unités », « 6/70g » = « 6 unités »
- **Correction GT IGA** : prix réguliers $/lb vs $/kg, prix Scène+ vs prix de vente

### Nettoyage du projet

Suppression de tous les artefacts du pipeline CropFirst (approche manuelle d'extraction par découpage d'images, qui avait servi de benchmark de référence mais dont les améliorations ont été intégrées au pipeline principal) :

- Scripts : `run_cropfirst_pipeline.py`, `run_batch_cropfirst.py`, `run_auto_cropfirst.py`
- Module : `src/ocr_pipeline/` (prepare_sections, classify_raw, batch_extract)
- Prompts : `config/cropfirst_*.txt`
- Benchmarks : `scripts/benchmark_accuracy_cropfirst.py`, `scripts/extract_single_page.py`, `scripts/extract_test_pages_improved.py`, `scripts/compare_*.py`
- Données : `data/output_raw/`, `data/output_ocr/`, `data/ocr_sections/`, résultats cropfirst/gpt4o/improved
- Caches : `__pycache__/` (25+ fichiers .pyc de modules supprimés), `.DS_Store`

## Phase 20 : Normalisation enrichie — marques dans les noms, taxonomie comparable, statistiques (16 mars 2026)

### Problème

Les noms de produits affichés aux utilisateurs étaient trop génériques — « Pain tranché », « Papier hygiénique », « Fromage cheddar » — sans aucune marque, rendant impossible l'identification du produit exact. Parallèlement, le `comparable_name` gardait trop de détails (sous-types comme « cheddar » vs « mozzarella ») ce qui limitait les correspondances inter-détaillants. Enfin, il n'y avait aucune information statistique sur les quantités typiques ou les prix réguliers habituels pour un produit donné.

### Solution : hiérarchie à trois niveaux

Nous avons restructuré la hiérarchie des noms de produits :

| Champ | Avant | Après | Exemple |
|-------|-------|-------|---------|
| `normalized_name` | Générique (marques retirées) | **Riche en détails** (marques, formats, descripteurs) | "Fromage cheddar Black Diamond" |
| `comparable_name` | Semi-spécifique (sous-types gardés) | **Racine taxonomique** (maximum de correspondances) | "fromage" |

Le `comparable_name` est désormais le **type de produit le plus simple possible** — un consommateur qui cherche « n'importe quel fromage » verra toutes les options à travers les 6 détaillants.

### Changements au `normalized_name`

Le prompt Mistral Large 3 a été modifié pour garder le maximum de détails :

```
RÈGLES POUR LE NOM NORMALISÉ:
a) GARDE le maximum de détails — marque, format, descripteurs
b) RETIRE SEULEMENT: taille/poids (675g, 1L), origines, marketing redondant
c) SINGULIER français
d) Structure: [Produit] [Sous-type] [Descripteur] [Marque]
```

Les appels à `strip_brands_from_products()` ont été supprimés de `normalize_file()` et `reprocess_local()`. Le bloc de récupération de marques `enrich_generic_with_brand()` a aussi été retiré puisque les marques sont désormais présentes dès la sortie du LLM.

### Réécriture de `make_comparable()`

La fonction `make_comparable()` a été complètement réécrite avec une approche d'extraction de racine :

1. **Retrait de TOUTES les marques** (BRANDS_TO_STRIP + BRANDS_TO_KEEP)
2. **Correspondance composée** (`COMPOUND_PRODUCTS`, ~40 entrées) : préfixe le plus long d'abord
   - Exemples : « macaroni au fromage », « beurre d'amande », « noix de cajou », « crème de champignon »
3. **Correspondance de racine** (`PRODUCT_ROOTS`, ~80 entrées) : n'importe quel mot
   - Exemples : « fromage », « yogourt », « bière », « café », « huile »
4. **Correspondance de marque** (`BRAND_ROOT_MAP`, ~30 entrées) : pour les produits dont le nom est la marque
   - Exemples : « Heineken » → « biere », « Canada Dry » → « boisson gazeuse »

La gestion des apostrophes utilise deux formes : une forme de correspondance (apostrophes → espaces) et une forme d'affichage (apostrophes préservées) pour que « beurre d'amande » s'affiche correctement.

### Statistiques de quantité et de prix régulier

Deux nouvelles fonctions calculent des statistiques par `comparable_name` à travers toutes les données :

- `compute_quantity_stats()` : min/max/avg de la quantité parsée (en kg, L ou unité)
- `compute_regular_price_stats()` : min/max/avg du prix régulier

Champs ajoutés : `qty_min`, `qty_max`, `qty_avg`, `qty_unit`, `reg_price_min`, `reg_price_max`, `reg_price_avg`.

### Correction de la déduplication

Un bug critique a été découvert : la déduplication groupait par `comparable_name`, ce qui fusionnait des produits différents partageant la même racine taxonomique (ex: « Fromage cheddar » et « Fromage mozzarella » → tous les deux « fromage »). Exécuter `--reprocess` plusieurs fois causait des pertes en cascade (de 23 000 à 12 500 produits).

**Correction** : la déduplication groupe maintenant par `normalized_name` (nom spécifique avec marque), ce qui préserve les produits distincts.

### Tableau de bord de normalisation

Le tableau de bord (`/normalization`) affiche maintenant deux sections de correspondances inter-détaillants côte à côte :
- **Par `comparable_name`** (taxonomie) : correspondances larges
- **Par `normalized_name`** (produit spécifique) : correspondances exactes

La précision est maintenant calculée sur les groupes `normalized_name` (plus significatif qu'avec les groupes taxonomiques). La table des fusions suspectes utilise aussi `normalized_name`.

### Compétences personnalisées Claude Code

Deux compétences (skills) ont été créées dans `.claude/skills/` :
- `/deploy` : charge les BDs, déploie sur Railway, redémarre viz-service, met à jour CLAUDE.md, JOURNAL.md et README.md
- `/push` : commit + push vers origin (crée la branche distante si nécessaire)

### Résultats

| Métrique | Valeur |
|----------|--------|
| Produits normalisés | 23 437 (13 semaines) |
| Noms comparables uniques | 2 770 |
| Correspondances 2+ détaillants | 615 |
| Correspondances 3+ détaillants | 336 |
| Correspondances 4+ détaillants | 239 |
| Correspondances 5+ détaillants | 189 |
| Correspondances 6 détaillants | 136 |

### Leçons apprises

1. **Le niveau d'abstraction du nom détermine tout** : un `comparable_name` trop spécifique limite les correspondances inter-détaillants, trop générique crée des comparaisons de prix trompeuses. La solution est de séparer clairement affichage (détaillé) et correspondance (taxonomique)
2. **La déduplication doit utiliser le nom le plus spécifique** : grouper par nom taxonomique pour dédupliquer supprime des produits légitimes
3. **Les métriques de qualité doivent suivre l'abstraction** : la précision basée sur les ratios de prix n'a de sens que sur des groupes de produits spécifiques, pas sur des taxonomies larges

---

## Phase 18 : Parité BD local/production et correction lb/kg élargie (16 mars 2026)

### Divergence de précision entre environnements

En comparant le tableau de bord de normalisation local et en production, une divergence de la précision estimée a été observée. L'investigation a révélé la cause racine : en local, l'API lit les fichiers JSON normalisés qui contiennent des `unit_price` et `unit_type` pré-calculés. En production (sans accès aux fichiers), l'API recalculait les prix unitaires via `parse_quantity()` avec des résultats différents.

**Correction** : ajout des colonnes `unit_price NUMERIC(10,4)` et `unit_type TEXT` dans la table `fact_price`. Le loader (`src/load_db.py`) stocke maintenant les valeurs pré-calculées des fichiers JSON. L'API (`src/api/normalization.py`) lit ces valeurs directement au lieu de recalculer.

### Nettoyage des lignes orphelines

Les normalisations successives accumulaient des lignes orphelines dans `dim_product` (~12 000 par BD) — des produits dont le nom avait changé entre normalisations mais dont l'ancienne entrée persistait via `ON CONFLICT DO NOTHING`. Ajout d'un nettoyage automatique après chaque chargement :

```sql
DELETE FROM dim_product
WHERE product_id NOT IN (SELECT DISTINCT product_id FROM fact_price)
```

### Correction lb/kg élargie aux viandes et fruits de mer

En investiguant un rabais suspect sur « Poitrine de poulet désossée fraîche Maple Leaf Prime » chez IGA (prix $10.99, prix régulier $30.99, rabais apparent de 64.5%), trois erreurs ont été identifiées :

1. **Quantité erronée** : le VLM a extrait « 4 unité » au lieu de « 1 lb » (confusion avec « Emballage de 4 »)
2. **Prix régulier en $/kg vs prix de vente en $/lb** : IGA affiche les deux unités, le VLM prend parfois la mauvaise
3. **Les corrections existantes exigeaient "lb" dans la quantité** : si le VLM extrait mal la quantité, la correction ne s'applique pas

**Amélioration** : `fix_lb_kg_regular_prices()` détecte maintenant la confusion lb/kg même sans "lb" dans la quantité, pour les catégories « Viandes et volailles » et « Poissons et fruits de mer ». Ratio cible [2.2, 2.95] avec rabais corrigé minimum de 5%.

### Résultats

| Métrique | Avant | Après |
|----------|-------|-------|
| Corrections lb/kg (avec lb) | 124 | 124 |
| Corrections lb/kg (sans lb) | 0 | 9 |
| Maple Leaf Prime reg. | $30.99 (64.5%) | $14.06 (21.8%) |
| Précision local | 90.6% | 90.6% |
| Précision production | différente | 90.6% (identique) |
| Lignes orphelines nettoyées | 0 | ~12 000/BD |

### Leçons apprises

1. **Toujours matérialiser les valeurs calculées** : recalculer en production avec une logique légèrement différente crée des divergences silencieuses. Mieux vaut stocker une fois et lire partout
2. **Les corrections en cascade dépendent de données en amont** : si l'extraction se trompe sur la quantité, les corrections basées sur la quantité ne s'appliquent pas. Il faut des heuristiques complémentaires basées sur d'autres signaux (catégorie, ratio de prix)
3. **Restreindre les heuristiques par catégorie** : une première tentative appliquait la correction à toutes les catégories, produisant des faux positifs (papier hygiénique, bière, détergent). Restreindre aux catégories vendues au lb élimine ces erreurs

## Phase 21 : Correctifs chatbot, nouvelles pages et déploiement (20 mars 2026)

Cette phase corrige un bug critique dans le flux chatbot→panier et ajoute de nouvelles pages à l'application.

### Problème chatbot : mauvais produits dans le panier

Le chatbot NutriPrix avait un bug fondamental dans le flux « meilleurs deals → ajouter au panier ». Quand l'utilisateur demandait les meilleures aubaines puis disait « ajoute-les au panier », le panier montrait des produits complètement différents. Par exemple :

| Deal affiché | Produit dans le panier |
|---|---|
| Pain tranché — 2,10$ chez Metro | Pain tranché La Baguetterie — 3,50$ chez Maxi |
| Essuie-tout Sponge Towels Ultra — 4,99$ chez Metro | Essuie-tout Compliments Ultra — 17,99$ chez Maxi |
| Papier hygiénique Cashmere — 4,99$ chez Metro | Papier hygiénique Compliments géant — 25,98$ chez Metro |

**Cause racine** : le champ `_add_all_to_basket` de `get_deals` envoyait uniquement le `comparable_name` (ex: "pain", "essuie-tout") — un identifiant taxonomique trop générique. Le panier cherchait alors n'importe quel produit correspondant à cette catégorie, trouvant un produit aléatoire chez un détaillant aléatoire.

**Correctif** : `_add_all_to_basket` inclut maintenant le `name` (normalized_name spécifique, ex: "Pain tranché"), le `comparable_name` et le `retailer`. `_tool_add_to_basket` utilise le `name` comme identifiant pour le panier, permettant à `/api/compare/{name}` de trouver le produit exact.

### Bug de normalisation des tirets

Un deuxième bug empêchait la résolution de produits contenant des tirets. La fonction `_normalize_name()` convertissait les tirets en espaces ("essuie-tout" → "essuie tout"), mais la BD stocke `comparable_name = "essuie-tout"` avec tiret. Résultat : même quand le LLM envoyait le bon nom, la correspondance exacte échouait.

**Correctifs multiples** :
- `_resolve_comparable_name()` : essaie le nom brut d'abord (préserve les tirets), ajoute `REPLACE(comparable_name, '-', ' ')` pour correspondance flexible
- Frontend `addToBasketGlobal()` et `addItem()` : ne supprime plus les tirets des noms
- `/api/compare` : gère les deux variantes (tiret et espace)

### Règles anti-substitution du chatbot

L'ancienne fonction `_resolve_product_name()` faisait un fallback agressif sur les mots individuels, causant des substitutions silencieuses (ex: "crème glacée vanille" → produit "vanille"). Remplacée par `_resolve_comparable_name()` avec des stratégies sûres : correspondance exacte brute → exacte normalisée → tiret flexible → ILIKE inverse → correspondance via normalized_name. Le prompt système interdit explicitement la substitution automatique.

### Nouvelles pages

- **Explorateur** (`/explorer`) : navigation hiérarchique en 3 niveaux — catégorie → produits comparables → produits individuels avec prix, détaillants, badges de rabais et prix estimés
- **Mon Mart** (`/monmart`) : tableau de bord personnalisé avec meilleures aubaines par catégorie et suggestions
- **Calendrier redesigné** (`/calendrier`) : fusion avec l'historique, cartes produits avec graphique d'historique de prix
- Pages supprimées : `changements.html` et `dashboard.html`

### Résultats

| Métrique | Avant | Après |
|----------|-------|-------|
| Produits dans le panier | Mauvais produit/détaillant | Exact (même normalized_name, même détaillant) |
| Résolution "essuie-tout" | Échec (tiret supprimé) | Succès (3 stratégies) |
| Substitution automatique | Fréquente et silencieuse | Interdite, confirmation requise |
| Pages web | 10 | 9 (2 supprimées, 3 ajoutées) |
| Produits en BD | 23 437 | 23 408 |

### Leçons apprises

1. **Les identifiants génériques causent des erreurs silencieuses** : utiliser un `comparable_name` taxonomique ("pain") comme identifiant de panier semblait logique mais se résolvait en un produit aléatoire. Il faut toujours utiliser l'identifiant le plus spécifique possible (`normalized_name`)
2. **La normalisation doit être réversible** : supprimer les tirets dans le frontend pour "simplifier" les noms brise la correspondance avec la BD. Les caractères significatifs doivent être préservés dans toute la chaîne
3. **Les LLM ne suivent pas toujours les instructions** : malgré des instructions explicites dans le prompt système, GPT-4.1-mini continuait parfois à appeler `search_products` au lieu d'utiliser `_add_all_to_basket`. Il faut donc que le code backend soit robuste et produise le bon résultat même si le LLM ne suit pas le chemin optimal

## Phase 22 : Système de feedback et cahier de charges (22 mars 2026)

L'application NutriPrix étant maintenant fonctionnelle et déployée, il était temps de mettre en place un système permettant de recueillir les retours des utilisateurs. Deux fonctionnalités ont été ajoutées sur une branche `feedback` : une page d'accueil (splash page) avec un sondage intégré, et un mécanisme de signalement de deals inexacts.

### Splash page et sondage

Au premier accès, une modale d'accueil s'affiche (vérification via `localStorage`), présentant l'application et ses 7 fonctionnalités. L'utilisateur peut choisir de répondre à un court sondage (étoiles interactives en CSS/JS pur, sans librairie externe) ou de continuer vers le site.

Le sondage couvre les 7 sections du site avec un système de notation de 1 à 5 étoiles :

| Fonctionnalité | Champ |
|---------------|-------|
| Aubaines | `rating_aubaines` |
| Comparateur | `rating_comparateur` |
| Mon Panier | `rating_panier` |
| Tendances | `rating_tendances` |
| Quand acheter? | `rating_calendrier` |
| Explorateur | `rating_explorer` |
| Le coin de Mon Mart | `rating_monmart` |
| Note globale | `overall_rating` |

Un champ de commentaire libre complète le formulaire. Les réponses sont stockées dans PostgreSQL (`feedback_survey`) et consultables via `GET /api/feedback/survey/results` qui retourne les réponses individuelles et les moyennes par fonctionnalité.

### Signalement de deals inexacts

Chaque carte de deal affiche désormais un petit bouton drapeau rouge (discret, opacité 0.5 au repos, 1.0 au survol de la carte). Un clic ouvre une modale pré-remplie avec le nom du produit, le détaillant et le prix affiché. L'utilisateur choisit un type d'erreur :

- Prix incorrect
- Quantité incorrecte
- Mauvais produit / nom incorrect
- Autre

Un champ de description optionnel permet de préciser le problème. Les signalements sont stockés dans `feedback_deal_flags` avec un système de résolution (`resolved`, `resolution_note`) pour le suivi administratif.

### Protection des données de feedback

Un point critique : les tables de feedback (`feedback_survey`, `feedback_deal_flags`) sont créées avec `CREATE TABLE IF NOT EXISTS` dans le SCHEMA_SQL mais ne sont **pas** incluses dans le DROP_SQL. Cela garantit que même un `--reset` de la base de données ou l'exécution du pipeline hebdomadaire ne supprimera jamais les retours utilisateurs — ces données sont irremplaçables.

### Cahier de charges

Un document de spécification complet (`docs/CAHIER_DE_CHARGES.md`, 600 lignes) a été rédigé, documentant l'ensemble des exigences du système tel qu'il est actuellement :

- **50+ exigences fonctionnelles** : collecte (4 EF), extraction VLM (8 EF), normalisation (10 EF), base de données (5 EF), 10 pages web (27 EF), chatbot (5 EF), pipeline (6 EF), évaluation (3 EF)
- **Exigences non fonctionnelles** : performance, fiabilité, précision (seuils minimaux par attribut), sécurité, déploiement, responsive
- **Référence API complète** : tous les endpoints avec méthodes et descriptions
- **Dépendances externes** : fournisseurs, modèles, coûts approximatifs
- **Infrastructure et tests** : Docker, Railway, suites de tests

### Endpoints API ajoutés

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/feedback/survey` | POST | Soumettre un sondage |
| `/api/feedback/survey/results` | GET | Résultats et moyennes (admin) |
| `/api/feedback/deal-flag` | POST | Signaler un deal inexact |
| `/api/feedback/deal-flags` | GET | Lister les signalements |
| `/api/feedback/deal-flags/<id>/resolve` | PATCH | Marquer résolu |

### Leçons apprises

1. **Les données utilisateur sont sacrées** : les tables de feedback doivent être protégées contre toute suppression accidentelle. Le pattern `IF NOT EXISTS` + exclusion du `DROP_SQL` est la bonne approche
2. **Le localStorage suffit pour les splash pages** : pas besoin d'un endpoint API pour vérifier si la splash a été vue — `localStorage` est simple, fiable et ne nécessite aucune infrastructure
3. **Les étoiles interactives en CSS/JS pur fonctionnent bien** : pas besoin d'une librairie de rating externe quand on peut créer un composant simple avec des boutons et une classe `.active`

## Phase 23 : Refonte du prix juste — comparaison par prix unitaire (22 mars 2026)

### Problème identifié

Le calcul du « prix juste » (fair price) utilisait auparavant le `comparable_name` (taxonomie) pour grouper les produits, ce qui comparait des produits très différents (ex: « fromage » regroupant du cheddar à 5$ et du brie à 15$). Dans un premier temps, le passage au `normalized_name` a amélioré la précision, mais un problème fondamental persistait : la comparaison se faisait sur le **prix affiché** (`price`) plutôt que sur le **prix unitaire** (`unit_price`).

Résultat : des pourcentages « faux rabais » absurdes. Exemple concret :

| Produit | Détaillant | Prix | Quantité | Prix unitaire |
|---------|-----------|------|----------|---------------|
| Mangue rouge | Maxi | 1,50$ | unité | 1,50$/un |
| Mangue rouge | IGA | 1,99$ | unité | 1,99$/un |
| Mangue rouge | Adonis | 2,50$ | unité | 2,50$/un |
| Mangue rouge | Metro | 7,99$ | 2kg | 4,00$/kg |
| Mangue rouge | Provigo | 9,88$ | caisse 9lb | 2,42$/kg |

La médiane des prix bruts donnait ~2,50$, et Metro à 7,99$ apparaissait comme « -220% vs marché » — absurde, car c'est simplement un format de vente différent (au poids vs à l'unité).

### Solution en 4 volets

**1. Comparaison par prix unitaire** : les CTEs `nn_fair` et `nn_hist` utilisent maintenant `fp.unit_price` au lieu de `fp.price`. Le `vs_market_pct` compare aussi le `unit_price` du deal au `fair_unit_price`.

**2. Groupement par type d'unité** : les prix sont groupés par `(normalized_name, unit_group)`. Le `unit_group` fusionne `$/kg` et `$/L` en `$/mass_vol` (densité ≈ 1), mais ne compare jamais `$/unit` à `$/kg`. Cela élimine les cas comme Asperge (2,50$/unité chez Provigo vs 15,35$/kg chez Adonis).

**3. Filtres d'outliers** :
- CTE `nn_fair` : `HAVING MAX(unit_price) / MIN(unit_price) <= 4` — exclut les groupes avec des prix unitaires incohérents (causés par des quantités mal parsées comme "12-15/355 ml")
- CTE `nn_hist` : `HAVING STDDEV(unit_price) / AVG(unit_price) <= 0.5` — exclut les produits avec un historique de prix trop volatile

**4. Plafonnement à ±80%** : `GREATEST(-80, LEAST(80, ...))` dans le SQL pour empêcher les pourcentages extrêmes résiduels.

### Bug d'affichage des deals

Après l'ajout de `fp.unit_price` et `fp.unit_type` dans la CTE `deals`, les cartes de deals ont cessé de s'afficher. Aucune erreur visible dans la console du navigateur ni dans les logs du serveur. L'API retournait des données correctes.

Cause : pour les produits dont `parse_quantity()` ne pouvait pas parser la quantité (ex: "218 à 600 mL"), le `unit_price` SQL de type `NUMERIC` était sérialisé en **string** (`"4.9500"`) plutôt qu'en float dans le JSON. Le template literal JavaScript échouait silencieusement dans le `try/catch` de `loadDeals()`, cachant le spinner mais ne montrant jamais la grille.

Fix : ajout de `'unit_price'` à la boucle de conversion float dans le post-traitement des deals.

### Parser de quantités amélioré

`parse_quantity()` dans `src/helpers.py` ne reconnaissait pas le format abrégé "5un." — uniquement "unité/unités". Ajouté `un\.?` comme alias dans les deux patterns regex (singulier et N-unités). "5un." parse maintenant correctement comme `(5.0, 'unité')`, permettant le calcul du prix unitaire pour des produits comme les avocats.

### Résultats

| Métrique | Avant | Après |
|----------|-------|-------|
| Pire faux rabais | -220% | -80% (plafonné) |
| Couverture fair price | ~50% des deals | ~44% (plus strict) |
| Distribution | N/A | 197 sous marché, 54 au marché, 193 au-dessus |
| Formats "un." reconnus | 0 | tous (5un., 12 un., etc.) |

### Leçons apprises

1. **Comparer des prix bruts entre détaillants est trompeur** : sans normaliser par unité, les formats de vente différents (à l'unité vs au poids vs en caisse) produisent des comparaisons absurdes
2. **Les types d'unité doivent être séparés** : $/unit et $/kg ne sont pas comparables — il faut grouper par type d'unité
3. **Les erreurs de parsing de quantités se propagent** : une quantité ambiguë ("12-15/355 ml") produit un prix unitaire aberrant qui contamine la médiane du groupe entier — d'où la nécessité du filtre de spread
4. **Les types SQL importent en JSON** : PostgreSQL `NUMERIC` sérialisé en string par psycopg2 peut casser le JavaScript côté client sans erreur visible
