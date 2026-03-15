# Crop-First 2-Pass — Accuracy Report

**Model**: Claude Opus 4.6 via Batch API ($2.50/MTok input, $12.50/MTok output)
**Test set**: GPT-5.2 test set — 14 pages, ~250 produits vérifiés
**Pages evaluated**: 14
**Total ground truth products**: 323
**Total extracted products**: 442

## Overall Metrics

| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |
|-----------|---------|----------|-----------|--------|-----------|---------|
| **Product Names** | 297 | 323 | 442 | **92.0%** | **67.2%** | **77.6%** |
| **Origins (produce)** | 25 | 43 | 47 | **58.1%** | **53.2%** | **55.6%** |
| **Quantities** | 209 | 316 | 442 | **66.1%** | **47.3%** | **55.1%** |
| **Sale Prices** | 271 | 321 | 435 | **84.4%** | **62.3%** | **71.7%** |
| **Regular Prices** | 154 | 219 | 306 | **70.3%** | **50.3%** | **58.7%** |

> Origin false positives (extraction added origin where GT has none): 0

## Comparison vs GPT-5.2

| Attribute | Crop-First Recall | GPT-5.2 Recall | Delta | Crop-First Prec | GPT-5.2 Prec | Delta |
|-----------|:-:|:-:|:-:|:-:|:-:|:-:|
| Names | 92.0% | 97.5% | -5.6pp | 67.2% | 91.0% | -23.8pp |
| Origins (produce) | 58.1% | 79.1% | -20.9pp | 53.2% | 75.6% | -22.4pp |
| Quantities | 66.1% | 80.4% | -14.2pp | 47.3% | 73.4% | -26.1pp |
| Sale Prices | 84.4% | 90.0% | -5.6pp | 62.3% | 84.5% | -22.2pp |
| Regular Prices | 70.3% | 60.7% | +9.6pp | 50.3% | 68.2% | -17.9pp |

## Metrics by Page

### Adonis — adonis_20260122_page1

GT: 27 products, Extracted: 39, Matched: 24

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 88.9% | 61.5% | 72.7% |
| Origins (produce) | 66.7% | 33.3% | 44.4% |
| Quantities | 80.0% | 51.3% | 62.5% |
| Sale Prices | 85.2% | 59.0% | 69.7% |
| Regular Prices | 65.4% | 43.6% | 52.3% |

### Adonis — adonis_20260122_page7

GT: 16 products, Extracted: 16, Matched: 16

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 86.7% | 86.7% | 86.7% |
| Quantities | 43.8% | 43.8% | 43.8% |
| Sale Prices | 75.0% | 75.0% | 75.0% |
| Regular Prices | 75.0% | 75.0% | 75.0% |

### Adonis — adonis_20260205_page1

GT: 21 products, Extracted: 24, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 87.5% | 93.3% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 63.2% | 50.0% | 55.8% |
| Sale Prices | 100.0% | 87.5% | 93.3% |
| Regular Prices | 85.7% | 75.0% | 80.0% |

### Adonis — adonis_20260205_page5

GT: 23 products, Extracted: 23, Matched: 23

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 78.3% | 78.3% | 78.3% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 100.0% | 100.0% | 100.0% |

### Iga — iga_20260205_page2

GT: 26 products, Extracted: 38, Matched: 23

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 88.5% | 60.5% | 71.9% |
| Origins (produce) | 0.0% | 0.0% | N/A |
| Quantities | 53.8% | 36.8% | 43.8% |
| Sale Prices | 84.6% | 57.9% | 68.8% |
| Regular Prices | 61.5% | 42.1% | 50.0% |

### Iga — iga_20260205_page8

GT: 28 products, Extracted: 44, Matched: 23

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 82.1% | 52.3% | 63.9% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 76.0% | 43.2% | 55.1% |
| Sale Prices | 53.6% | 34.1% | 41.7% |
| Regular Prices | 35.7% | 22.7% | 27.8% |

### Maxi — maxi_20260205_page2

GT: 26 products, Extracted: 35, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.2% | 71.4% | 82.0% |
| Origins (produce) | 0.0% | 0.0% | N/A |
| Quantities | 69.2% | 51.4% | 59.0% |
| Sale Prices | 96.2% | 71.4% | 82.0% |
| Regular Prices | N/A | 0.0% | N/A |

### Maxi — maxi_20260205_page6

GT: 20 products, Extracted: 27, Matched: 19

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.0% | 70.4% | 80.9% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 80.0% | 59.3% | 68.1% |
| Sale Prices | 90.0% | 66.7% | 76.6% |
| Regular Prices | N/A | N/A | N/A |

### Metro — metro_20260205_page3

GT: 19 products, Extracted: 34, Matched: 12

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 63.2% | 35.3% | 45.3% |
| Origins (produce) | 0.0% | N/A | N/A |
| Quantities | 42.1% | 23.5% | 30.2% |
| Sale Prices | 55.6% | 37.0% | 44.4% |
| Regular Prices | 53.3% | 26.7% | 35.6% |

### Metro — metro_20260205_page10

GT: 27 products, Extracted: 29, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.3% | 89.7% | 92.9% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 66.7% | 62.1% | 64.3% |
| Sale Prices | 96.3% | 89.7% | 92.9% |
| Regular Prices | 65.4% | 63.0% | 64.2% |

### Provigo — provigo_20260205_page2

GT: 26 products, Extracted: 43, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.2% | 58.1% | 72.5% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 73.1% | 44.2% | 55.1% |
| Sale Prices | 80.8% | 48.8% | 60.9% |
| Regular Prices | N/A | 0.0% | N/A |

### Provigo — provigo_20260205_page3

GT: 21 products, Extracted: 28, Matched: 19

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 90.5% | 67.9% | 77.6% |
| Origins (produce) | 50.0% | 37.5% | 42.9% |
| Quantities | 66.7% | 50.0% | 57.1% |
| Sale Prices | 80.0% | 57.1% | 66.7% |
| Regular Prices | 0.0% | N/A | N/A |

### Superc — superc_20260205_page2

GT: 21 products, Extracted: 35, Matched: 20

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.2% | 57.1% | 71.4% |
| Origins (produce) | 0.0% | N/A | N/A |
| Quantities | 66.7% | 40.0% | 50.0% |
| Sale Prices | 95.2% | 57.1% | 71.4% |
| Regular Prices | 89.5% | 51.5% | 65.4% |

### Superc — superc_20260205_page8

GT: 22 products, Extracted: 27, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.5% | 77.8% | 85.7% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 54.5% | 44.4% | 49.0% |
| Sale Prices | 86.4% | 70.4% | 77.6% |
| Regular Prices | 88.9% | 64.0% | 74.4% |

## Detailed Errors by Page

### adonis_20260122_page1

GT products: 27, Extracted: 39, Matched: 24

```
  Regular price mismatch: 'Raisons verts, rouges, noires sans pépins' GT=5.99 EXT=2.72
  Regular price mismatch: 'Oranges Cara Cara ou sanguine' GT=3.99 EXT=1.81
  Regular price mismatch: 'Pilons de poulet' GT=4.99 EXT=2.26
  Origin mismatch: 'Poivrons verts ou tomates italiennes' GT='Canada, États-Unis Mexique' EXT='None'
  Quantity mismatch: 'Poivrons verts ou tomates italiennes' GT=1lb EXT=690 ml
  Price mismatch: 'Poivrons verts ou tomates italiennes' GT=1.85 EXT=2.0
  Regular price mismatch: 'Poivrons verts ou tomates italiennes' GT=2.99 EXT=3.49
  MISSING product: 'Darnes de thon'
  MISSING product: 'Pâtes DeCocco ou coulis de tomates italiennes Cesar'
  Quantity mismatch: 'Bar brownie Leclerc chocomax' GT=unit/ EXT=175 g
  Regular price mismatch: 'Bar brownie Leclerc chocomax' GT=3.79 EXT=4.99
  Regular price mismatch: 'Frite Cavendish ou pomme de terre Cedar' GT=8.99 EXT=9.99
  MISSING product: 'Fromage Alexis de Portneuf ou fromage fondu Emmi ou fromage raclette Monsieur Gustav ou prosciutto Marc Angelo'
  EXTRA product: 'oranges sanguine'
  EXTRA product: 'brocoli couronne'
  EXTRA product: 'poivrons verts'
  EXTRA product: 'tomates italiennes'
  EXTRA product: 'darnes de thon surgelées ou décongelées'
  EXTRA product: 'fromage Alexis de Portneuf'
  EXTRA product: 'fromage fondue Emmi'
  EXTRA product: 'fromage raclette Monsieur Gustav'
  EXTRA product: 'prosciutto Marc Angelo'
  EXTRA product: 'tourtière St-Hubert'
  EXTRA product: 'noix de grenobles Cedar'
  EXTRA product: 'pâtes DeCecco'
  EXTRA product: 'okra Cedar'
  EXTRA product: 'riz basmati Kubba'
  EXTRA product: 'frite Cavendish'
```

### adonis_20260122_page7

GT products: 16, Extracted: 16, Matched: 16

```
  Price mismatch: 'Citrons' GT=0.5 EXT=4.99
  Price mismatch: 'Limettes' GT=0.66 EXT=1.99
  Quantity mismatch: 'Tangelo Minneola' GT=1lb EXT=unite
  Quantity mismatch: 'Oranges Cara Cara' GT=1lb EXT=unite
  Regular price mismatch: 'Oranges Cara Cara' GT=3.99 EXT=1.81
  Quantity mismatch: 'Oranges Navel' GT=1lb EXT=unite
  Quantity mismatch: 'Oranges sanguines' GT=1lb EXT=unite
  Regular price mismatch: 'Oranges sanguines' GT=3.99 EXT=1.81
  Quantity mismatch: 'Pomelo' GT=1lb EXT=unite
  Origin mismatch: 'Pamplemousse Rose' GT='Turquie' EXT='États-Unis'
  Quantity mismatch: 'Pamplemousse Rose' GT=1lb EXT=sac 3 lb
  Price mismatch: 'Pamplemousse Rose' GT=1.99 EXT=6.99
  Regular price mismatch: 'Pamplemousse Rose' GT=2.49 EXT=7.99
  Quantity mismatch: 'Clémentines avec feuilles' GT=1lb EXT=unite
  Quantity mismatch: 'Mandarines Sumo' GT=1lb EXT=unite
  Origin mismatch: 'Pamplemousse Rose' GT='États-Unis' EXT='Turquie'
  Quantity mismatch: 'Pamplemousse Rose' GT=sac 3lb EXT=unite
  Price mismatch: 'Pamplemousse Rose' GT=6.99 EXT=1.99
  Regular price mismatch: 'Pamplemousse Rose' GT=7.99 EXT=2.49
```

### adonis_20260205_page1

GT products: 21, Extracted: 24, Matched: 21

```
  Quantity mismatch: 'Poitrines de poulet désossées régulières ou marinées' GT=1lb EXT=unite
  Quantity mismatch: 'Veau de grain haché maigre' GT=1lb EXT=unite
  Quantity mismatch: 'Filet de saumon coho décongelé ou surgelé' GT=1lb EXT=unite
  Quantity mismatch: 'Fromage Oka ou Saint-Paulin' GT=100g EXT=unite
  Quantity mismatch: 'Raisins verts, rouges ou noirs sans pépins' GT=1lb EXT=unite
  Regular price mismatch: 'Raisins verts, rouges ou noirs sans pépins' GT=5.99 EXT=2.72
  Regular price mismatch: 'Yogourt grec Oikos ou Activia Expert' GT=8.49 EXT=8.59
  Quantity mismatch: 'Poivrons rouges, jaunes, oranges ou verts' GT=1lb EXT=unite
  Regular price mismatch: 'Poivrons rouges, jaunes, oranges ou verts' GT=3.99 EXT=5.49
  Quantity mismatch: 'Pâtes alimentaires Molisana ou tomates Unico' GT=450g, 796 ml EXT=450 g
  EXTRA product: 'fromage Oka'
  EXTRA product: 'Activia Expert'
  EXTRA product: 'tomates Unico'
```

### adonis_20260205_page5

GT products: 23, Extracted: 23, Matched: 23

```
  Quantity mismatch: 'Loup de mer (bar commun) frais' GT=1lb EXT=unite
  Quantity mismatch: 'Maquereau décongelé, surgelé' GT=1lb EXT=unite
  Quantity mismatch: 'Filets de tilapia' GT=1lb EXT=unite
  Quantity mismatch: 'Crevettes tigrées crues 21-25 régulier ou marinées' GT=1lb EXT=unite
  Quantity mismatch: 'Crème 10-35% Lactantia' GT=473ml EXT=473 ml-1 L
```

### iga_20260205_page2

GT products: 26, Extracted: 38, Matched: 23

```
  Price mismatch: 'Pâtisseries' GT=3.5 EXT=14.0
  Origin mismatch: 'Raisins verts sans pépins' GT='Afrique du Sud, Chili' EXT='Produit d'Afrique du Sud ou du Chili'
  Quantity mismatch: 'Raisins verts sans pépins' GT=1lb EXT=unite
  Quantity mismatch: 'Oeufs blancs Compliments' GT=12 unité EXT=12
  Quantity mismatch: 'Fromage à la crème Lactantia' GT=227g EXT=227 ou/or 250 g
  MISSING product: 'Essuie-tout Sponge Towels ou mouchoirs Scotties ou papier hygiénique Cashmere'
  Quantity mismatch: 'Café Van Houtte' GT=340 g à 908 g EXT=650 à 900 g
  Quantity mismatch: 'Barres, carrés au riz ou tartelettes Kellogg's' GT=unité EXT=Special K (125 g), Nutri-Grain (295 g), Rice Krispies (198 g), Pop-Tarts (384 g)
  MISSING product: 'Jus Oasis'
  Quantity mismatch: 'Nectar Del Monte' GT=1,54 L EXT=960 mL
  MISSING product: 'Jos Louis'
  Regular price mismatch: 'Cocktail aux légumes ou de tomate et de palourdes Mott's Clamato ou thé glacé Nestea' GT=4.99 EXT=5.79
  Regular price mismatch: 'Bouillon Campbell's' GT=2.69 EXT=3.19
  Regular price mismatch: 'Pâtes alimentaires Catelli' GT=2.69 EXT=3.49
  Regular price mismatch: 'Céréales ou substitut de repas Kellogg's' GT=7.99 EXT=8.49
  Regular price mismatch: 'Bière Coors Light, Budweiser ou Sleeman Clear 2.0' GT=44.99 EXT=45.49
  Quantity mismatch: 'Vin blanc ou rouge Nicolas Laloux, Wallaroo Trail ou Keep Calm' GT=750ml EXT=4 L
  Regular price mismatch: 'Vin blanc ou rouge Nicolas Laloux, Wallaroo Trail ou Keep Calm' GT=46.99 EXT=52.99
  Origin mismatch: 'Poivrons verts' GT='Mexique, États-Unis' EXT='Produit du Mexique ou des États-Unis'
  Quantity mismatch: 'Poivrons verts' GT=3lb EXT=Emballage de 4
  Origin mismatch: 'Asperges' GT='Mexique' EXT='Produit du Mexique'
  Quantity mismatch: 'Asperges' GT=1lb EXT=325 g
  Regular price mismatch: 'Vinaigrette Kraft' GT=4.69 EXT=4.99
  EXTRA product: 'Essuie-tout Sponge Towels Ultra, Ultra Pro'
  EXTRA product: 'Mouchoirs de papier Scotties'
  EXTRA product: 'Papier hygiénique Cashmere'
  EXTRA product: 'Café Van Houtte K-Cup'
  EXTRA product: 'Café Lavazza K-Cup'
  EXTRA product: 'Café Brûlerie Mont-Royal Moulu'
  EXTRA product: 'Jus de fruits ou cocktail aux légumes Oasis'
  EXTRA product: 'Thé glacé Arizona'
  EXTRA product: 'Biscuits Sara Lee Rondeau'
  EXTRA product: 'Thé glacé Nestea'
  EXTRA product: 'Bière Coors Light'
  EXTRA product: 'Bière Budweiser'
  EXTRA product: 'Vin blanc ou rouge Wallaroo Trail'
  EXTRA product: 'Vin blanc ou rouge Smoky Bay'
  EXTRA product: 'Vin blanc ou rouge Keep Calm'
```

### iga_20260205_page8

GT products: 28, Extracted: 44, Matched: 23

```
  Regular price mismatch: 'Boisson de malt alcoolisée Smirnoff Ice ou SVNS Hard 7-Up ou Twisted Tea' GT=23.99 EXT=27.99
  MISSING product: 'Bière Archibald Ensemble ou Boréale Série Artisan Escapade ou Brasseur de Montréal Sélection du Quartier ou Unibroue Mixte'
  Price mismatch: 'Mocktail Mox' GT=2.75 EXT=5.5
  MISSING product: 'Sleeman Honey Brown ou Bud Light ou Rickard's Red'
  Price mismatch: 'Pepsi ou Coca-Cola' GT=7.49 EXT=12.0
  Regular price mismatch: 'Boisson énergisante Red Bull' GT=11.99 EXT=12.79
  Regular price mismatch: 'Cocktail aux fruits Ocean Spray' GT=5.79 EXT=6.79
  Price mismatch: 'Eau de source naturelle gazéifiée Montellier' GT=1.69 EXT=3.99
  Price mismatch: 'Croustilles Tostitos' GT=3.47 EXT=2.97
  Regular price mismatch: 'Croustilles Kettle Brand' GT=4.79 EXT=4.99
  Regular price mismatch: 'Croustilles tortilla ou salsa Pretty Ugly' GT=5.99 EXT=7.49
  MISSING product: 'Crispy Minis'
  MISSING product: 'Crispers'
  Price mismatch: 'Biscuits Dare suprême érable' GT=3.0 EXT=6.0
  Regular price mismatch: 'Biscuits Dare suprême érable' GT=3.49 EXT=4.49
  Price mismatch: 'Biscuits Whippet' GT=3.5 EXT=7.0
  Regular price mismatch: 'Biscuits Whippet' GT=3.79 EXT=5.29
  Quantity mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=3x110ml EXT=unite
  Price mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=5.5 EXT=11.0
  Regular price mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=8.49 EXT=9.49
  Regular price mismatch: 'Pizza pochettes surgelées McCain' GT=5.29 EXT=5.49
  Regular price mismatch: 'Panure Compliments' GT=2.49 EXT=2.99
  Regular price mismatch: 'Assaisonnement Club House La Grille' GT=6.49 EXT=8.79
  Quantity mismatch: 'Assaisonnement St-Hubert ou Club House ou Montana's' GT=111 à 205g EXT=111 à 225 mL
  Regular price mismatch: 'Assaisonnement St-Hubert ou Club House ou Montana's' GT=5.49 EXT=7.99
  Price mismatch: 'Pommes de terre frites surgelées McCain' GT=4.99 EXT=9.98
  Regular price mismatch: 'Pommes de terre frites surgelées McCain' GT=4.99 EXT=5.29
  MISSING product: 'Détergent à lessive liquide Tide ou Ivory Neige ou Gain'
  Quantity mismatch: 'Nettoyant Windex ou Fantastik' GT=765 à 946ml EXT=650 mL
  EXTRA product: 'Boisson de malt alcoolisée Smirnoff Ice Assortiment'
  EXTRA product: 'Boisson de malt alcoolisée Simply Spiked'
  EXTRA product: 'Boisson de malt alcoolisée Twisted Tea'
  EXTRA product: 'Bière Archibald Ensemble Classique'
  EXTRA product: 'Bière Boréale Série Artisan Escapade'
  EXTRA product: 'Bière Brasseur de Montréal Sélection du Quartier'
  EXTRA product: 'Bière Unibroue Mixte'
  EXTRA product: 'Bière Bud Light'
  EXTRA product: 'Bière Rickard's Red'
  EXTRA product: 'Bière Sleeman Honey Brown'
  EXTRA product: 'Vin blanc ou rouge Miss Sushi'
  EXTRA product: 'Pepsi'
  EXTRA product: 'Collations Christie Crispers, Méli-Mélo'
  EXTRA product: 'Croustilles ou galettes de riz Crispy Minis'
  EXTRA product: 'Friandises Nestlé'
  EXTRA product: 'Friandises Sour Patch'
  EXTRA product: 'Friandises Maynards'
  EXTRA product: 'Crème glacée Ben & Jerry's'
  EXTRA product: 'Détergent à lessive liquide Tide, Ivory Neige ou Gain / Assouplissant textile Downy, Bounce ou Gain / Agent de rinçage Downy / Rehausseur de parfum Downy ou Gain'
  EXTRA product: 'Nettoyant Windex'
  EXTRA product: 'Nettoyant Scrubbing Bubbles'
```

### maxi_20260205_page2

GT products: 26, Extracted: 35, Matched: 25

```
  Origin mismatch: 'Oignons verts' GT='Mexique' EXT='produit du Mexique'
  Origin mismatch: 'Tomates sur vigne' GT='Canada, Mexique' EXT='produit du Canada ou du Mexique'
  Quantity mismatch: 'Tomates sur vigne' GT=1lb EXT=unite
  Origin mismatch: 'Mandarines Nardocott' GT='Maroc, Espagne' EXT='produit du Maroc ou d'Espagne'
  Quantity mismatch: 'Mandarines Nardocott' GT=4lb EXT=sac de 4 lb
  Quantity mismatch: 'Cuisses de poulet avec dos, format club' GT=1lb EXT=unite
  Quantity mismatch: 'Boeuf haché maigre' GT=900g EXT=2 un., 900 g
  Quantity mismatch: 'Beurre d'érable ou tartinade au caramel Appalaches' GT=250ml EXT=190 mL
  Quantity mismatch: 'Fromage Alexis de Portneuf ou Classique Bergeron' GT=125-200g EXT=125-170 g
  MISSING product: 'Riz précuit ou blanc No Name'
  Quantity mismatch: 'Frites Les Fermes Cavendish' GT=900g EXT=800 g
  EXTRA product: 'yogourt Astro ou iÖGO'
  EXTRA product: 'yogourt Liberté'
  EXTRA product: 'margarine Becel'
  EXTRA product: 'pâtés Plaisirs Gastronomiques'
  EXTRA product: 'charcuteries Marcangelo'
  EXTRA product: 'beurre d'érable Appalaches'
  EXTRA product: 'tire Appalaches'
  EXTRA product: 'fromage Classique Bergeron'
  EXTRA product: 'riz basmati Tilda'
  EXTRA product: 'dentifrice Colgate'
```

### maxi_20260205_page6

GT products: 20, Extracted: 27, Matched: 19

```
  Quantity mismatch: 'Friandises Twizzlers ou Jolly Rancher' GT=311-454g EXT=283 g
  Quantity mismatch: 'Mélange à soupe Lipton ou Knorr' GT=40-166g EXT=40-156 g
  Price mismatch: 'Friandises glacées super Chapman's' GT=5.5 EXT=5.0
  MISSING product: 'Coeur Ferrero Rocher T16 ou Lindt'
  Quantity mismatch: 'Chocolat de Saint-Valentin Love n Mini Kinder ou coeurs Reese's' GT=107g/141g EXT=107 g
  EXTRA product: 'friandises Twizzlers 311-454 g'
  EXTRA product: 'mélange à soupe Knorr'
  EXTRA product: 'limonade PC 1,89 L'
  EXTRA product: 'limonade PC Biologique'
  EXTRA product: 'coeur T16 Ferrero 108 g'
  EXTRA product: 'coeur T16 Lindt 108 g'
  EXTRA product: 'coeurs au beurre d'arachide Reese's 141 g'
  EXTRA product: 'chocolat KitKat Nestlé'
```

### metro_20260205_page3

GT products: 19, Extracted: 34, Matched: 12

```
  MISSING product: 'Filets de truite'
  Origin mismatch: 'Dattes Medjool Sunlovin' GT='États-Unis' EXT='None'
  MISSING product: 'Pâtisseries Metro'
  Quantity mismatch: 'Pain tranché Villaggio Classico' GT=595-600g EXT=550-675g
  Price mismatch: 'Pain tranché Villaggio Classico' GT=1.0 EXT=None
  MISSING product: 'Pain POM Superclub Sandwich'
  MISSING product: 'Pain Sun-Maid Raisin'
  Price mismatch: 'Petits gâteaux Vachon' GT=2.0 EXT=None
  Regular price mismatch: 'Biscuits Christie Chips Ahoy! ou Oreo' GT=7.2 EXT=7.29
  Quantity mismatch: 'Yogourt grec Liberté' GT=750g EXT=650-750g, Méditerranée 900g
  MISSING product: 'Riz Ben's Original Bistro Express ou soupe Campbell's Chunky'
  Quantity mismatch: 'Gruau Quaker' GT=1kg EXT=900g-1kg, instantané 168-344g
  Regular price mismatch: 'Gruau Quaker' GT=5.29 EXT=6.49
  MISSING product: 'Barres Leclerc ChocoMax ou MuffinMax ou Go Pure ou Nugabar'
  MISSING product: 'Maxi Fruits Dare'
  Quantity mismatch: 'Nettoyant pour le corps Nivea ou produits Dove ou dentifrice Sensodyne' GT=355 ml / 45-74 g EXT=325-500ml
  EXTRA product: 'Filets de truite surgelés ou décongelés, format économique'
  EXTRA product: 'Feuilles de palmier'
  EXTRA product: 'Chaussons'
  EXTRA product: 'Bâtonnets'
  EXTRA product: 'Pain Pom'
  EXTRA product: 'Pain Bon Matin'
  EXTRA product: 'Biscuits Dad's'
  EXTRA product: 'Riz Ben's Original'
  EXTRA product: 'Mélange à soupe Knorr Lipton'
  EXTRA product: 'Soupe Campbell's Chunky prête à servir'
  EXTRA product: 'Plat d'accompagnement Tasty Bites'
  EXTRA product: 'Bouillon Campbell's'
  EXTRA product: 'Concentré Campbell's'
  EXTRA product: 'Barres Muffin Max, Chocomax, Go Pure, Nugabar Leclerc'
  EXTRA product: 'Biscuits Dare Maxi Fruits, Normandie, Meteo'
  EXTRA product: 'Essuie-tout Sponge Towels'
  EXTRA product: 'Détergent à lessive Gain, Flings'
  EXTRA product: 'Assouplisseur Gain, Downy'
  EXTRA product: 'Shampooing, revitalisant'
  EXTRA product: 'Antisudorifique-déodorant'
  EXTRA product: 'Savon en barres Dove'
  EXTRA product: 'Dentifrice Sensodyne'
```

### metro_20260205_page10

GT products: 27, Extracted: 29, Matched: 26

```
  Regular price mismatch: 'Ailes de poulet Benny & Co.' GT=22.59 EXT=22.99
  Quantity mismatch: 'Saucisses fraîches format économique' GT=1lb EXT=format économique
  Quantity mismatch: 'Hors-d'oeuvre Irresistible, Mieux-être, Selection' GT=215-900g EXT=216-500 g
  Regular price mismatch: 'Hors-d'oeuvre Irresistible, Mieux-être, Selection' GT=8.99 EXT=12.99
  MISSING product: 'Bouchées de poulet Buffalo Muldoon's'
  Quantity mismatch: 'Trempettes Schneiders' GT=2x300g EXT=536 g
  Regular price mismatch: 'Trempettes Schneiders' GT=16.99 EXT=14.99
  Quantity mismatch: 'Poitrines de poulet de grain Mieux-être Naturalia' GT=900g EXT=env. 900 g
  Regular price mismatch: 'Poitrines de poulet de grain Mieux-être Naturalia' GT=13.19 EXT=11.95
  Quantity mismatch: 'Poulet entier Exceldor' GT=unité EXT=moins de 2 kg
  Regular price mismatch: 'Poulet entier Exceldor' GT=5.79 EXT=5.19
  Quantity mismatch: 'Filet de veau de grain Famille Fontaine' GT=700g EXT=env. 700 g
  Regular price mismatch: 'Filet de veau de grain Famille Fontaine' GT=36.18 EXT=33.99
  Quantity mismatch: 'Pâtes farcies Irrésistible' GT=540-800g EXT=540-900 g
  Quantity mismatch: 'Souvlakis Marc Angelo' GT=160-600g EXT=300 g
  Regular price mismatch: 'Souvlakis Marc Angelo' GT=8.99 EXT=None
  Regular price mismatch: 'Cornichons Strub's' GT=7.49 EXT=7.39
  EXTRA product: 'hors-d'oeuvre Mieux-être'
  EXTRA product: 'hors-d'oeuvre Selection'
  EXTRA product: 'picanha Metrogo!'
```

### provigo_20260205_page2

GT products: 26, Extracted: 43, Matched: 25

```
  Quantity mismatch: 'Collection de hors-d'œuvre PC' GT=210-576g EXT=240-574 g
  MISSING product: 'Boissons gazeuses PepsiCo, grignotines Frito Lay's, Ruffles, Bubly, Tostitos ou Minis Crispy Quaker'
  Quantity mismatch: 'Contenants de noix de cajou, amandes ou noix mélangées ou noix de cajou aromatisées Planters' GT=145-275g EXT=145-225 g
  Price mismatch: 'Eau pétillante PC Menu Bleu' GT=5.5 EXT=6.49
  Quantity mismatch: 'Yogourt Activia Expert ou yogourt à boire Activia' GT=12x100g EXT=8x93 ml
  Price mismatch: 'Craquelins, craquelins de pita ou bâtonnets au fromage PC' GT=3.0 EXT=3.5
  Quantity mismatch: 'Eau de source naturelle PC' GT=4x500ml EXT=24x500 ml
  Quantity mismatch: 'Papier hygiénique Cashmere ou mouchoirs Scotties' GT=8-16 rouleaux EXT=8=16 rouleaux
  Price mismatch: 'Petits gâteaux Vachon' GT=2.67 EXT=2.0
  Price mismatch: 'Frites Cavendish' GT=2.0 EXT=2.67
  Quantity mismatch: 'Essuie-tout Tiger Royale' GT=6 rouleaux EXT=3=6 rouleaux
  EXTRA product: 'Kolbassa Piller's'
  EXTRA product: 'Croustilles de tortilla Tostitos'
  EXTRA product: 'Yogourt Activia Expert'
  EXTRA product: 'Yogourt Activia'
  EXTRA product: 'Chili Stagg'
  EXTRA product: 'Capsules PC'
  EXTRA product: 'Barres granola Chewy Quaker'
  EXTRA product: 'Power Pods Tide'
  EXTRA product: 'Pods Tide'
  EXTRA product: 'Flings Gain'
  EXTRA product: 'Mouchoirs Scotties'
  EXTRA product: 'Bière Archibald'
  EXTRA product: 'Bière Boréale'
  EXTRA product: 'Bière Corona'
  EXTRA product: 'Bière Pabst Blue Ribbon'
  EXTRA product: 'Boisson de malt alcoolisée Pabst Limonade Forte'
  EXTRA product: 'Simply Spiked'
  EXTRA product: 'Vizzy'
```

### provigo_20260205_page3

GT products: 21, Extracted: 28, Matched: 19

```
  Origin mismatch: 'Mûres' GT='Mexique, États-Unis' EXT='Mexique ou É.-U.'
  Quantity mismatch: 'Très gros raisins rouges sans pépins PC ou très gros raisins verts sans pépins PC' GT=1lb EXT=unite
  Quantity mismatch: 'Tomates beefsteak de serre' GT=1lb EXT=unite
  MISSING product: 'Kiwi, mangues rouges ou grosses limes'
  Origin mismatch: 'Cantaloups ou mini-melons d'eau sans pépins' GT='Guatemala ou Honduras' EXT='Guatemala, Honduras, Costa Rica, Mexico ou Brésil'
  Quantity mismatch: 'Pommes de terre Russet Délices du marché' GT=10lb EXT=sac de 10 lb
  Origin mismatch: 'Fraîses' GT='Mexique' EXT='Mexique ou É.-U.'
  Origin mismatch: 'Tomates raisins ou mini-concombres Délices du marché' GT='Canada, Mexique' EXT='Canada, Mexique ou É.-U.'
  MISSING product: 'Salades format familial'
  Quantity mismatch: 'Viandes de dinde PC ou Menu Bleu' GT=100g EXT=unite
  Quantity mismatch: 'Olives en vrac Sardo' GT=100g EXT=unite
  Price mismatch: 'Hummus Fontaine Santé' GT=3.5 EXT=7.0
  Price mismatch: 'Rouleaux californiens Bento' GT=8.5 EXT=14.0
  Regular price mismatch: 'Rouleaux californiens Bento' GT=9.99 EXT=None
  EXTRA product: 'Très gros raisins verts sans pépins PC'
  EXTRA product: 'Kiwi'
  EXTRA product: 'Mangues rouges'
  EXTRA product: 'Grosses limes'
  EXTRA product: 'Cantaloups'
  EXTRA product: 'Mini-concombres Délices du Marché'
  EXTRA product: 'Salades préparées en magasin'
  EXTRA product: 'Vinaigrette réfrigérée Renée's'
  EXTRA product: 'Viandes de dinde Menu Bleu Le Choix Naturel du comptoir de service'
```

### superc_20260205_page2

GT products: 21, Extracted: 35, Matched: 20

```
  Origin mismatch: 'Jus de tomate Heinz' GT='Canada' EXT='None'
  Origin mismatch: 'Tomates Selection' GT='Canada' EXT='None'
  Quantity mismatch: 'Émincé de jambon Selection' GT=400g EXT=unite
  Quantity mismatch: 'Croustilles tortilla Tostitos ou Doritos ou Ruffles' GT=165-180g EXT=205-300 g
  Regular price mismatch: 'Croustilles tortilla Tostitos ou Doritos ou Ruffles' GT=4.29 EXT=4.49
  Quantity mismatch: 'Mélange maison ou café moulu Maxwell House' GT=270g EXT=631-900 g
  Quantity mismatch: 'Riz blanc Oxhead' GT=8kg EXT=7 kg
  Quantity mismatch: 'Biscuits Whippet Dare' GT=290-315g EXT=200-285 g
  Quantity mismatch: 'Céréales General Mills' GT=format familial EXT=unite
  MISSING product: 'Bière Labatt, Molson ou Sleeman'
  EXTRA product: 'fromage emmental d'Allemagne Irrésistible'
  EXTRA product: 'saucisson sec Artisan Irrésistible'
  EXTRA product: 'Doritos'
  EXTRA product: 'Cheetos amuse-gueule'
  EXTRA product: 'maïs soufflé'
  EXTRA product: 'Ruffles croustilles'
  EXTRA product: 'capsules de café K-Cup Irrésistible'
  EXTRA product: 'Brunswick filets de sardines'
  EXTRA product: 'bière Labatt'
  EXTRA product: 'bière Molson'
  EXTRA product: 'bière Sleeman'
  EXTRA product: 'bière non alcoolisée Heineken 0.0'
  EXTRA product: 'bière non alcoolisée Michelob Zero'
  EXTRA product: 'bière Corona'
  EXTRA product: 'bière Heineken'
```

### superc_20260205_page8

GT products: 22, Extracted: 27, Matched: 21

```
  Quantity mismatch: 'Sauce soya VH' GT=341-355ml EXT=360 ml, 341-355 ml
  Quantity mismatch: 'Pastilles pour lave-vaisselle Cascade Platinum Plus' GT=51-100 un. EXT=51-90 un.
  Price mismatch: 'Pastilles pour lave-vaisselle Cascade Platinum Plus' GT=10.99 EXT=19.99
  Quantity mismatch: 'Détergent à lessive Tide' GT=4,4-9 L EXT=3,46-3,9 L
  Price mismatch: 'Détergent à lessive Tide' GT=10.99 EXT=19.99
  MISSING product: 'Pastilles pour lave-vaisselle Cascade'
  Regular price mismatch: 'Purificateur d'Air Wick' GT=7.49 EXT=7.99
  Quantity mismatch: 'Nourriture pour chiens Lily & Jax' GT=2kg EXT=7 kg
  Quantity mismatch: 'Litière Selection' GT=15kg EXT=18 kg
  Quantity mismatch: 'Petits gâteaux Vachon' GT=336g EXT=6-12 un.
  Quantity mismatch: 'Chocolatines La Petite Bretonne' GT=320g EXT=320 g, 6 un.
  Quantity mismatch: 'Tortillas Pom' GT=480-610g EXT=400-610 g
  Quantity mismatch: 'Pain belge tranché à l'ancienne Première Moisson' GT=500g EXT=300 g
  EXTRA product: 'Tide Pods'
  EXTRA product: 'Gain'
  EXTRA product: 'Downy rehausseur de parfum'
  EXTRA product: 'nourriture pour chats Lily & Jax'
  EXTRA product: 'madeleines La Petite Bretonne'
  EXTRA product: 'danoises aux fraises La Petite Bretonne'
```
