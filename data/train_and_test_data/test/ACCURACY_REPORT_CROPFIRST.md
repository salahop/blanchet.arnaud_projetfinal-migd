# Crop-First 2-Pass — Accuracy Report

**Model**: Claude Code (Opus 4.6 vision, zero-cost via Max plan)
**Test set**: GPT-5.2 test set — 14 pages, ~250 produits vérifiés
**Pages evaluated**: 14
**Total ground truth products**: 323
**Total extracted products**: 321

## Overall Metrics

| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |
|-----------|---------|----------|-----------|--------|-----------|---------|
| **Product Names** | 317 | 323 | 321 | **98.1%** | **98.8%** | **98.4%** |
| **Origins (produce)** | 40 | 43 | 43 | **93.0%** | **93.0%** | **93.0%** |
| **Quantities** | 284 | 316 | 319 | **89.9%** | **89.0%** | **89.4%** |
| **Sale Prices** | 306 | 321 | 315 | **95.3%** | **97.1%** | **96.2%** |
| **Regular Prices** | 185 | 219 | 220 | **84.5%** | **84.1%** | **84.3%** |

> Origin false positives (extraction added origin where GT has none): 9

## Comparison vs GPT-5.2

| Attribute | Crop-First Recall | GPT-5.2 Recall | Delta | Crop-First Prec | GPT-5.2 Prec | Delta |
|-----------|:-:|:-:|:-:|:-:|:-:|:-:|
| Names | 98.1% | 97.5% | +0.6pp | 98.8% | 91.0% | +7.7pp |
| Origins (produce) | 93.0% | 79.1% | +14.0pp | 93.0% | 75.6% | +17.5pp |
| Quantities | 89.9% | 80.4% | +9.5pp | 89.0% | 73.4% | +15.6pp |
| Sale Prices | 95.3% | 90.0% | +5.3pp | 97.1% | 84.5% | +12.6pp |
| Regular Prices | 84.5% | 60.7% | +23.7pp | 84.1% | 68.2% | +15.9pp |

## Metrics by Page

### Adonis — adonis_20260122_page1

GT: 27 products, Extracted: 27, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.3% | 96.3% | 96.3% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 92.0% | 88.5% | 90.2% |
| Sale Prices | 96.3% | 96.3% | 96.3% |
| Regular Prices | 80.8% | 77.8% | 79.2% |

### Adonis — adonis_20260122_page7

GT: 16 products, Extracted: 16, Matched: 16

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 86.7% | 86.7% | 86.7% |
| Quantities | 87.5% | 87.5% | 87.5% |
| Sale Prices | 87.5% | 87.5% | 87.5% |
| Regular Prices | 87.5% | 87.5% | 87.5% |

### Adonis — adonis_20260205_page1

GT: 21 products, Extracted: 21, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 100.0% | 90.5% | 95.0% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 90.5% | 90.5% | 90.5% |

### Adonis — adonis_20260205_page5

GT: 23 products, Extracted: 23, Matched: 23

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 95.7% | 95.7% | 95.7% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 100.0% | 100.0% | 100.0% |

### Iga — iga_20260205_page2

GT: 26 products, Extracted: 26, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 88.5% | 88.5% | 88.5% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 73.1% | 73.1% | 73.1% |

### Iga — iga_20260205_page8

GT: 28 products, Extracted: 29, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 92.9% | 89.7% | 91.2% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 84.0% | 75.0% | 79.2% |
| Sale Prices | 89.3% | 86.2% | 87.7% |
| Regular Prices | 78.6% | 75.9% | 77.2% |

### Maxi — maxi_20260205_page2

GT: 26 products, Extracted: 25, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.2% | 100.0% | 98.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 96.2% | 100.0% | 98.0% |
| Sale Prices | 96.2% | 100.0% | 98.0% |
| Regular Prices | N/A | N/A | N/A |

### Maxi — maxi_20260205_page6

GT: 20 products, Extracted: 20, Matched: 20

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 100.0% | 100.0% | 100.0% |
| Sale Prices | 95.0% | 95.0% | 95.0% |
| Regular Prices | N/A | N/A | N/A |

### Metro — metro_20260205_page3

GT: 19 products, Extracted: 19, Matched: 19

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 94.7% | 94.7% | 94.7% |
| Sale Prices | 77.8% | 100.0% | 87.5% |
| Regular Prices | 93.3% | 93.3% | 93.3% |

### Metro — metro_20260205_page10

GT: 27 products, Extracted: 27, Matched: 27

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 92.6% | 92.6% | 92.6% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 76.9% | 76.9% | 76.9% |

### Provigo — provigo_20260205_page2

GT: 26 products, Extracted: 26, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 80.8% | 80.8% | 80.8% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | N/A | N/A | N/A |

### Provigo — provigo_20260205_page3

GT: 21 products, Extracted: 21, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 91.7% | 91.7% | 91.7% |
| Quantities | 100.0% | 100.0% | 100.0% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 0.0% | N/A | N/A |

### Superc — superc_20260205_page2

GT: 21 products, Extracted: 21, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 81.0% | 81.0% | 81.0% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 94.7% | 94.7% | 94.7% |

### Superc — superc_20260205_page8

GT: 22 products, Extracted: 20, Matched: 20

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 90.9% | 100.0% | 95.2% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 68.2% | 75.0% | 71.4% |
| Sale Prices | 86.4% | 95.0% | 90.5% |
| Regular Prices | 83.3% | 83.3% | 83.3% |

## Detailed Errors by Page

### adonis_20260122_page1

GT products: 27, Extracted: 27, Matched: 26

```
  Regular price mismatch: 'Poivrons verts ou tomates italiennes' GT=2.99 EXT=3.99
  MISSING product: 'Darnes de thon'
  Regular price mismatch: 'Pâtes DeCocco ou coulis de tomates italiennes Cesar' GT=3.29 EXT=3.49
  Quantity mismatch: 'Bar brownie Leclerc chocomax' GT=unit/ EXT=175g
  Regular price mismatch: 'Bar brownie Leclerc chocomax' GT=3.79 EXT=4.99
  Regular price mismatch: 'Frite Cavendish ou pomme de terre Cedar' GT=8.99 EXT=9.99
  EXTRA product: 'Darnes de thon surgelées ou décongelées'
```

### adonis_20260122_page7

GT products: 16, Extracted: 16, Matched: 16

```
  Origin mismatch: 'Pamplemousse Rose' GT='Turquie' EXT='États-Unis'
  Quantity mismatch: 'Pamplemousse Rose' GT=1lb EXT=sac 3lb
  Price mismatch: 'Pamplemousse Rose' GT=1.99 EXT=6.99
  Regular price mismatch: 'Pamplemousse Rose' GT=2.49 EXT=7.99
  Origin mismatch: 'Pamplemousse Rose' GT='États-Unis' EXT='Turquie'
  Quantity mismatch: 'Pamplemousse Rose' GT=sac 3lb EXT=unité
  Price mismatch: 'Pamplemousse Rose' GT=6.99 EXT=1.99
  Regular price mismatch: 'Pamplemousse Rose' GT=7.99 EXT=2.49
```

### adonis_20260205_page1

GT products: 21, Extracted: 21, Matched: 21

```
  Regular price mismatch: 'Yogourt grec Oikos ou Activia Expert' GT=8.49 EXT=8.59
  Regular price mismatch: 'Poivrons rouges, jaunes, oranges ou verts' GT=3.99 EXT=5.49
```

### adonis_20260205_page5

GT products: 23, Extracted: 23, Matched: 23

```
  Quantity mismatch: 'Crème 10-35% Lactantia' GT=473ml EXT=473ml-1L
```

### iga_20260205_page2

GT products: 26, Extracted: 26, Matched: 26

```
  Regular price mismatch: 'Essuie-tout Sponge Towels ou mouchoirs Scotties ou papier hygiénique Cashmere' GT=19.49 EXT=22.49
  Regular price mismatch: 'Cocktail aux légumes ou de tomate et de palourdes Mott's Clamato ou thé glacé Nestea' GT=4.99 EXT=5.79
  Regular price mismatch: 'Bouillon Campbell's' GT=2.69 EXT=3.19
  Regular price mismatch: 'Pâtes alimentaires Catelli' GT=2.69 EXT=3.49
  Regular price mismatch: 'Céréales ou substitut de repas Kellogg's' GT=7.99 EXT=8.49
  Regular price mismatch: 'Bière Coors Light, Budweiser ou Sleeman Clear 2.0' GT=44.99 EXT=45.49
  Quantity mismatch: 'Vin blanc ou rouge Nicolas Laloux, Wallaroo Trail ou Keep Calm' GT=750ml EXT=4L
  Regular price mismatch: 'Vin blanc ou rouge Nicolas Laloux, Wallaroo Trail ou Keep Calm' GT=46.99 EXT=52.99
  Quantity mismatch: 'Poivrons verts' GT=3lb EXT=4 unité
  Quantity mismatch: 'Asperges' GT=1lb EXT=325g
```

### iga_20260205_page8

GT products: 28, Extracted: 29, Matched: 26

```
  Price mismatch: 'Croustilles tortilla ou salsa Pretty Ugly' GT=4.99 EXT=5.99
  Regular price mismatch: 'Croustilles tortilla ou salsa Pretty Ugly' GT=5.99 EXT=6.99
  MISSING product: 'Crispy Minis'
  MISSING product: 'Crispers'
  Quantity mismatch: 'Biscuits Whippet' GT=258g EXT=144 à 235g
  Quantity mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=3x110ml EXT=3x100ml
  Regular price mismatch: 'Assaisonnement Club House La Grille' GT=6.49 EXT=6.79
  Regular price mismatch: 'Détergent à lessive liquide Tide ou Ivory Neige ou Gain' GT=17.99 EXT=12.99
  Quantity mismatch: 'Nettoyant Windex ou Fantastik' GT=765 à 946ml EXT=650 à 946ml
  Regular price mismatch: 'Détergent à vaisselle liquide Compliments' GT=3.29 EXT=3.19
  EXTRA product: 'Croustilles ou galettes de riz Crispy Minis'
  EXTRA product: 'Collations Christie Crispers Méli-Mélo'
  EXTRA product: 'Friandises Nestlé, Sour Patch ou Maynards'
```

### maxi_20260205_page2

GT products: 26, Extracted: 25, Matched: 25

```
  MISSING product: 'Riz précuit ou blanc No Name'
```

### maxi_20260205_page6

GT products: 20, Extracted: 20, Matched: 20

```
  Price mismatch: 'Friandises glacées super Chapman's' GT=5.5 EXT=5.0
```

### metro_20260205_page3

GT products: 19, Extracted: 19, Matched: 19

```
  Price mismatch: 'Pain tranché Villaggio Classico' GT=1.0 EXT=None
  Price mismatch: 'Pain POM Superclub Sandwich' GT=1.0 EXT=None
  Price mismatch: 'Pain Sun-Maid Raisin' GT=1.0 EXT=None
  Price mismatch: 'Petits gâteaux Vachon' GT=2.0 EXT=None
  Regular price mismatch: 'Biscuits Christie Chips Ahoy! ou Oreo' GT=7.2 EXT=7.29
  Quantity mismatch: 'Barres Leclerc ChocoMax ou MuffinMax ou Go Pure ou Nugabar' GT=140-200g EXT=140-223g
```

### metro_20260205_page10

GT products: 27, Extracted: 27, Matched: 27

```
  Regular price mismatch: 'Ailes de poulet Benny & Co.' GT=22.59 EXT=22.99
  Regular price mismatch: 'Saucisses cocktail Hygrade' GT=5.99 EXT=5.59
  Regular price mismatch: 'Hors-d'oeuvre Irresistible, Mieux-être, Selection' GT=8.99 EXT=12.49
  Quantity mismatch: 'Trempettes Schneiders' GT=2x300g EXT=300g
  Regular price mismatch: 'Trempettes Schneiders' GT=16.99 EXT=14.99
  Regular price mismatch: 'Poulet entier Exceldor' GT=5.79 EXT=5.19
  Regular price mismatch: 'Filet de veau de grain Famille Fontaine' GT=36.18 EXT=33.94
  Quantity mismatch: 'Souvlakis Marc Angelo' GT=160-600g EXT=600g
```

### provigo_20260205_page2

GT products: 26, Extracted: 26, Matched: 26

```
  Quantity mismatch: 'Collection de hors-d'œuvre PC' GT=210-576g EXT=240-574g
  Quantity mismatch: 'Contenants de noix de cajou, amandes ou noix mélangées ou noix de cajou aromatisées Planters' GT=145-275g EXT=145-225g
  Quantity mismatch: 'Thon blanc Ocean's ou chili Stagg' GT=170g EXT=170g/425ml
  Quantity mismatch: 'Eau de source naturelle PC' GT=4x500ml EXT=24x500ml
  Quantity mismatch: 'Détergent à lessive Tide ou Gain Flings' GT=3.91L EXT=3.6L
```

### provigo_20260205_page3

GT products: 21, Extracted: 21, Matched: 21

```
  Origin mismatch: 'Tomates raisins ou mini-concombres Délices du marché' GT='Canada, Mexique' EXT='Canada, Mexique, États-Unis'
  Regular price mismatch: 'Rouleaux californiens Bento' GT=9.99 EXT=None
```

### superc_20260205_page2

GT products: 21, Extracted: 21, Matched: 21

```
  Quantity mismatch: 'Croustilles tortilla Tostitos ou Doritos ou Ruffles' GT=165-180g EXT=155-300g
  Regular price mismatch: 'Croustilles tortilla Tostitos ou Doritos ou Ruffles' GT=4.29 EXT=4.49
  Quantity mismatch: 'Mélange maison ou café moulu Maxwell House' GT=270g EXT=631-900g
  Quantity mismatch: 'Riz blanc Oxhead' GT=8kg EXT=7kg
  Quantity mismatch: 'Biscuits Whippet Dare' GT=290-315g EXT=230-285g
```

### superc_20260205_page8

GT products: 22, Extracted: 20, Matched: 20

```
  Quantity mismatch: 'Pastilles pour lave-vaisselle Cascade Platinum Plus' GT=51-100 un. EXT=51-90 un.
  Price mismatch: 'Pastilles pour lave-vaisselle Cascade Platinum Plus' GT=10.99 EXT=19.99
  MISSING product: 'Détergent à lessive Tide'
  MISSING product: 'Pastilles pour lave-vaisselle Cascade'
  Regular price mismatch: 'Purificateur d'Air Wick' GT=7.49 EXT=7.99
  Quantity mismatch: 'Nourriture pour chiens Lily & Jax' GT=2kg EXT=7kg
  Regular price mismatch: 'Nourriture pour chiens Lily & Jax' GT=16.49 EXT=16.99
  Quantity mismatch: 'Litière Selection' GT=15kg EXT=14kg
  Quantity mismatch: 'Tortillas Pom' GT=480-610g EXT=408-618g
  Quantity mismatch: 'Pain belge tranché à l'ancienne Première Moisson' GT=500g EXT=300g
```
