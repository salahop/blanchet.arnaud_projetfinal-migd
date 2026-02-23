# Analyse de la normalisation et du chevauchement inter-détaillants

## Contexte

Ce document présente les résultats de la normalisation des produits extraits de 60 circulaires d'épiceries du Québec (6 détaillants x 10 semaines), ainsi qu'une revue de la littérature académique sur le chevauchement d'assortiment entre supermarchés concurrents.

**Données analysées :** 17 352 produits normalisés, 4 172 noms comparables uniques, provenant de 6 détaillants : Adonis, IGA, Maxi, Metro, Provigo et Super C.

---

## 1. Distribution du chevauchement inter-détaillants

### Tableau de distribution

| Nombre de détaillants | Noms comparables | % du total |
|-----------------------|------------------|------------|
| 1 seul (singletons)  | 2 779            | 66,6%      |
| 2 détaillants         | 633              | 15,2%      |
| 3 détaillants         | 307              | 7,4%       |
| 4 détaillants         | 194              | 4,7%       |
| 5 détaillants         | 124              | 3,0%       |
| 6 détaillants (tous)  | 135              | 3,2%       |

### Seuils cumulatifs

| Seuil       | Noms comparables | % du total |
|-------------|------------------|------------|
| 2+ détaillants | 1 393         | 33,4%      |
| 3+ détaillants | 760           | 18,2%      |
| 4+ détaillants | 453           | 10,9%      |
| 5+ détaillants | 259           | 6,2%       |
| 6 détaillants  | 135           | 3,2%       |

### Amélioration par rapport au prompt initial

| Métrique | Ancien prompt | Nouveau prompt | Variation |
|----------|---------------|----------------|-----------|
| Noms comparables uniques | 4 289 | 4 172 | -117 (-2,7%) |
| Produits à 4+ détaillants | 415 | **453** | **+38 (+9,2%)** |
| Produits à 6 détaillants | 124 | **135** | **+11 (+8,9%)** |

---

## 2. Analyse par détaillant

### Taux de singletons par détaillant

| Détaillant | Produits totaux | Singletons (%) | Produits à 4+ détaillants (%) |
|------------|-----------------|-----------------|-------------------------------|
| Adonis     | 2 792           | ~47%            | Le plus bas                   |
| IGA        | 3 549           | ~47%            | Moyen                         |
| Maxi       | 2 665           | ~35%            | Moyen-haut                    |
| Metro      | 3 224           | ~38%            | Moyen                         |
| Provigo    | 2 322           | ~35%            | Moyen-haut                    |
| Super C    | 2 500           | ~26%            | **37,3% (le plus haut)**      |

**Observations :**
- **Adonis** a le taux de singletons le plus élevé (~47%), ce qui est attendu : c'est un supermarché spécialisé dans les produits méditerranéens et moyen-orientaux (halloumi, labneh, feuille de vigne, ghee, maamoul, molokhia, etc.) que les autres détaillants ne vendent généralement pas.
- **Super C** a le taux de singletons le plus bas (~26%) et le meilleur taux de produits à 4+ détaillants (37,3%). En tant que chaîne d'escompte, Super C promeut principalement des produits grand public communs à tous les détaillants.
- **IGA** a un taux de singletons élevé (~47%) en raison de ses produits de spécialité (Kim Phat pour les produits asiatiques, VUÉ LOG pour les desserts, etc.).

---

## 3. Exemples de produits par niveau de chevauchement

### Produits présents chez les 6 détaillants (135 produits)

Ces produits représentent les items les plus universellement promus dans les circulaires québécoises :

| Produit | Occurrences totales | Exemples de noms originaux |
|---------|--------------------|-----------------------------|
| Céréale | 97 | Céréales General Mills, Céréales Kellogg's |
| Yogourt | 93 | Yogourt Riviera, Yogourt Activia, Yogourt iögo |
| Pâte | 85 | Pâtes Barilla, Pâtes Catelli |
| Pepsi | 83 | Pepsi (identique partout) |
| Café | 82 | Café (diverses marques) |
| Biscuit | 81 | Biscuits (diverses marques) |
| Papier hygiénique | 80 | Papier hygiénique Cashmere, Royale, etc. |
| Croustille Pringles | ~60 | Croustilles Pringles (identique partout) |
| Craquelin Goldfish | ~60 | Craquelins Goldfish Pepperidge Farm |
| Bière Coors Light | ~55 | Bière Coors Light (identique partout) |
| Ananas | ~50 | Ananas, Ananas Honeyglow, Ananas Dole |
| Framboise | ~50 | Framboises (identique partout) |
| Huile d'olive extra vierge | ~45 | Huile d'olive extra vierge (diverses marques) |
| Pomme de terre Russet | ~40 | Pommes de terre Russet (identique partout) |

### Exemples de singletons par détaillant

**Adonis** (produits ethniques/méditerranéens) :
- Ghee, Courgette baladi, Mélasse de grenade, Piment grec, Tube de calmar, Brochette filet mignon, Gaufrette Caprice

**IGA** (produits de spécialité) :
- Bûche chocolat au lait VUÉ LOG, Contenant Glasslock, Jus pressé à froid Loop, Goberge d'Alaska saveur crabe, Fromage de chèvre émietté

**Maxi** (marques exclusives/régionales) :
- Bière Moosehead, Express Passe, Pomme de terre La Raphaëlle, Smoothie Oasis, Soupe Aylmer, Kronenbourg

**Metro** (produits maison/artisanaux) :
- Bûche chocolat caramel Irresistible, Mini pets de soeur, Betterave rouge, Pain kaiser sésame, Friandise chocolatée Brookside

**Provigo** (marques importées) :
- Bière Asahi, Dessert glacé Drumstick, Ensemble Old El Paso, Salsa Tostitos, Vinaigrette réfrigérée Renee's

**Super C** (produits de niche) :
- Corona Cero, Maamoul assortis Adonis, Parmesan râpé irrésistible, Tomate heirloom

---

## 4. Revue de la littérature académique

### Étude principale : Hwang, Bronnenberg & Thomadsen (2010)

**Référence :** Hwang, M., Bronnenberg, B. J., & Thomadsen, R. (2010). An Empirical Analysis of Assortment Similarities Across U.S. Supermarkets. *Marketing Science*, 29(5), 858-879. https://doi.org/10.1287/mksc.1100.0564

**Résultats clés :**
- Les articles les plus vendus, qui représentent cumulativement **~50% des ventes**, sont vendus dans **presque tous les magasins**
- Les autres articles sont considérés comme « optionnels » et varient significativement entre les détaillants
- Les supermarchés appartenant à la **même chaîne** ont des assortiments similaires ; l'effet de la concurrence locale sur la similarité d'assortiment est **d'un ordre de grandeur inférieur** à l'effet de la structure de propriété
- La présence d'au moins un magasin indépendant dans une paire de magasins **diminue le chevauchement d'assortiment de 5 à 7%**, avec un effet pouvant atteindre 9% (cola) à 17% (café moulu) en variation maximale observée

**Pertinence pour notre étude :** Nos résultats sont cohérents avec cette littérature. Les produits de base (fruits, légumes, grandes marques nationales) apparaissent chez tous les détaillants, tandis qu'une longue traîne de produits est spécifique à chaque détaillant — produits ethniques chez Adonis, marques maison chez Metro/IGA, exclusivités régionales.

### Étude complémentaire : Assortment overlap et comportement d'achat

**Référence :** Fox, E. J., & Sethuraman, R. (1999). Assortment overlap: its effect on shopping patterns in a retail market when the distributions of prices and goods are known. *Journal of Retailing*, 75(3), 371-386. https://doi.org/10.1016/S0022-4359(99)00013-5

**Résultats clés :**
- Le chevauchement d'assortiment et la distance entre magasins sont des déterminants du patronage partagé (les consommateurs fréquentent plusieurs magasins)
- Une étude de 27 supermarchés et épiceries dans une zone métropolitaine du Midwest américain a montré que le chevauchement d'assortiment influence directement les comportements d'achat

### Étude sur les fusions : Berlingieri, Calligaris & Criscuolo (2021)

**Référence :** Berlingieri, G., Calligaris, S., & Criscuolo, C. (2021). The effect of mergers on variety in grocery retailing. *International Journal of Industrial Organization*, 79, 102825. https://doi.org/10.1016/S0167-7187(21)00082-5

**Résultats clés :**
- Après une fusion, les assortiments des magasins convergent dans les zones sans chevauchement géographique direct
- Les entités fusionnées choisissent un assortiment plus uniforme au niveau national pour rationaliser les coûts d'approvisionnement

### Nombre de SKU par type de détaillant

| Type de magasin | SKU typiques |
|-----------------|-------------|
| Trader Joe's (escompte spécialisé) | ~4 000 |
| Supermarché conventionnel | 15 000 – 60 000 |
| Hypermarché | 30 000 – 50 000 |

**Source :** FMI (Food Marketing Institute), Minnesota Grocers Association, Save-A-Lot licensing model documentation.

---

## 5. Facteur critique : données de circulaires vs assortiment complet

Un facteur fondamental distingue notre analyse de la littérature sur le chevauchement d'assortiment : **nous analysons les produits en promotion dans les circulaires**, pas l'assortiment complet des magasins.

### Impact sur le taux de chevauchement observé

- Un supermarché typique porte **15 000 à 60 000 SKU**
- Une circulaire hebdomadaire promeut typiquement **100 à 300 produits**
- Sur 10 semaines, un détaillant promeut donc ~1 500 à 3 000 produits distincts (avec répétitions)
- Deux magasins peuvent tous les deux vendre des Doritos, mais **ne pas les mettre en promotion la même semaine**

Cela signifie que notre taux de singletons de 66,6% est **attendu et probablement plus élevé** que le chevauchement d'assortiment réel entre ces détaillants. Un produit identifié comme « singleton » dans nos données n'est pas nécessairement absent des autres magasins — il n'a simplement pas été promu dans leurs circulaires pendant notre fenêtre d'observation de 10 semaines.

### Estimation de l'effet

Si on considère que chaque détaillant promeut ~250 produits par semaine sur un assortiment de ~20 000 SKU, la probabilité qu'un produit donné soit promu dans une semaine donnée est d'environ 1,25%. Sur 10 semaines, cette probabilité monte à ~12%. La probabilité que le même produit soit promu chez les 6 détaillants dans la même fenêtre de 10 semaines est donc très faible pour les produits non essentiels.

---

## 6. Méthodologie de normalisation

### Pipeline en trois niveaux

| Champ | Méthode | Exemple |
|-------|---------|---------|
| `name` | Extraction VLM directe | "Filet de saumon de l'Atlantique régulier ou mariné" |
| `normalized_name` | GPT-5.2 (texte seul, lots de 50) | "Filet de saumon" |
| `comparable_name` | Post-traitement local déterministe | "filet de saumon" |

### Règles de normalisation LLM

Le prompt instruit le modèle à :
1. **Retirer** les marques fabricant (Oikos, Lindt, Natrel)
2. **Garder** les marques qui sont le produit (Pepsi, Nutella, Oreo)
3. **Garder** les marques qui distinguent un système (K-Cup ≠ Nespresso)
4. **Garder** les attributs distinctifs (% gras du lait, variété de fruit, coupe de viande)
5. **Retirer** taille, contenant, origine, descripteurs de qualité
6. **Mettre au singulier** français
7. **Séparer** les produits « ou » quand il s'agit de produits différents

### Post-traitement local (`comparable_name`)

1. Mise en minuscule + suppression des accents
2. Suppression par regex de ~40 patterns (préparation, taille, origines résiduelles, contenants, artéfacts OCR)
3. Regroupement flou intra-catégorie (SequenceMatcher >= 0,85 → même nom canonique)

### Tentatives d'amélioration et résultats

| Approche testée | Résultat | Décision |
|----------------|----------|----------|
| Nouveaux patterns de descripteurs | +2 à 4+ détaillants | Gardée |
| Suppression des mots vides français | Interférence avec matching flou | Revertée |
| Tri alphabétique des tokens | -17 à 4+ détaillants | Revertée |
| Abaissement du seuil à 0,80 | Faux positifs (bavette ≠ boulette) | Rejetée |
| Token Jaccard | +4 avec fusions erronées | Rejetée |
| Regroupement cross-catégorie | Impact nul | Rejetée |
| Synonymes (dinde/dindon) | Impact nul | Rejetée |
| Suppression des marques résiduelles | -5 à 4+ détaillants | Rejetée |
| **Amélioration du prompt LLM** | **+38 à 4+ détaillants (+9,2%)** | **Gardée** |

---

## 7. Conclusion

Le taux de chevauchement observé (33,4% des produits à 2+ détaillants, 10,9% à 4+, 3,2% à tous les 6) est cohérent avec la littérature académique sur la similarité d'assortiment entre supermarchés, particulièrement en tenant compte du fait que nous analysons des circulaires promotionnelles (sélection de ~250 produits/semaine) et non l'assortiment complet des magasins (~20 000+ SKU).

Les produits universellement promus sont les produits de base attendus : fruits et légumes frais, grandes marques nationales (Pepsi, Pringles, Goldfish, Coors Light), et catégories essentielles (céréales, yogourt, pâtes, café). Les singletons sont majoritairement des produits de spécialité (ethniques, régionaux, marques exclusives) ou des produits qui n'ont simplement pas été promus par les autres détaillants durant notre fenêtre d'observation.

---

## Références

1. Hwang, M., Bronnenberg, B. J., & Thomadsen, R. (2010). An Empirical Analysis of Assortment Similarities Across U.S. Supermarkets. *Marketing Science*, 29(5), 858-879. https://doi.org/10.1287/mksc.1100.0564

2. Fox, E. J., & Sethuraman, R. (1999). Assortment overlap: its effect on shopping patterns in a retail market when the distributions of prices and goods are known. *Journal of Retailing*, 75(3), 371-386. https://doi.org/10.1016/S0022-4359(99)00013-5

3. Berlingieri, G., Calligaris, S., & Criscuolo, C. (2021). The effect of mergers on variety in grocery retailing. *International Journal of Industrial Organization*, 79, 102825. https://doi.org/10.1016/S0167-7187(21)00082-5

4. Briesch, R. A., Chintagunta, P. K., & Fox, E. J. (2009). How Does Assortment Affect Grocery Store Choice? *Journal of Marketing Research*, 46(2), 176-189. https://doi.org/10.1509/jmkr.46.2.176

5. FMI - The Food Industry Association. Grocery Productivity Numbers to Watch. https://www.fmi.org/blog/view/fmi-blog/2019/12/02/grocery-productivity-numbers-to-watch
