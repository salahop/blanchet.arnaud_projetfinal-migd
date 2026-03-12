# GPT-5.2 Test Set — Accuracy Report

**Model**: OpenAI GPT-5.2
**Test set**: GPT-5.2 test set — 14 pages, ~250 produits vérifiés
**Pages evaluated**: 14
**Total ground truth products**: 323
**Total extracted products**: 346

## Overall Metrics

| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |
|-----------|---------|----------|-----------|--------|-----------|---------|
| **Product Names** | 315 | 323 | 346 | **97.5%** | **91.0%** | **94.2%** |
| **Origins (produce)** | 34 | 43 | 45 | **79.1%** | **75.6%** | **77.3%** |
| **Quantities** | 254 | 316 | 346 | **80.4%** | **73.4%** | **76.7%** |
| **Sale Prices** | 289 | 321 | 342 | **90.0%** | **84.5%** | **87.2%** |
| **Regular Prices** | 133 | 219 | 195 | **60.7%** | **68.2%** | **64.3%** |

> Origin false positives (extraction added origin where GT has none): 16

## Metrics by Retailer

### Adonis — adonis_20260122_page1

GT: 27 products, Extracted: 27, Matched: 27

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 96.0% | 88.9% | 92.3% |
| Sale Prices | 96.3% | 96.3% | 96.3% |
| Regular Prices | 84.6% | 81.5% | 83.0% |

### Adonis — adonis_20260122_page7

GT: 16 products, Extracted: 16, Matched: 16

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 93.3% | 93.3% | 93.3% |
| Quantities | 81.2% | 81.2% | 81.2% |
| Sale Prices | 87.5% | 87.5% | 87.5% |
| Regular Prices | 87.5% | 87.5% | 87.5% |

### Adonis — adonis_20260205_page1

GT: 21 products, Extracted: 23, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 91.3% | 95.5% |
| Origins (produce) | 100.0% | 66.7% | 80.0% |
| Quantities | 100.0% | 82.6% | 90.5% |
| Sale Prices | 85.7% | 78.3% | 81.8% |
| Regular Prices | 76.2% | 84.2% | 80.0% |

### Adonis — adonis_20260205_page5

GT: 23 products, Extracted: 24, Matched: 23

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 95.8% | 97.9% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 95.7% | 91.7% | 93.6% |
| Sale Prices | 87.0% | 83.3% | 85.1% |
| Regular Prices | 91.3% | 91.3% | 91.3% |

### Iga — iga_20260205_page2

GT: 26 products, Extracted: 27, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.2% | 92.6% | 94.3% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 84.6% | 81.5% | 83.0% |
| Sale Prices | 88.5% | 85.2% | 86.8% |
| Regular Prices | 50.0% | 50.0% | 50.0% |

### Iga — iga_20260205_page8

GT: 28 products, Extracted: 36, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 89.3% | 69.4% | 78.1% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 84.0% | 58.3% | 68.9% |
| Sale Prices | 75.0% | 63.6% | 68.9% |
| Regular Prices | 39.3% | 34.4% | 36.7% |

### Maxi — maxi_20260205_page2

GT: 26 products, Extracted: 26, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 96.2% | 96.2% | 96.2% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | N/A | 0.0% | N/A |

### Maxi — maxi_20260205_page6

GT: 20 products, Extracted: 20, Matched: 20

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 95.0% | 95.0% | 95.0% |
| Sale Prices | 95.0% | 95.0% | 95.0% |
| Regular Prices | N/A | N/A | N/A |

### Metro — metro_20260205_page3

GT: 19 products, Extracted: 23, Matched: 18

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 94.7% | 78.3% | 85.7% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 78.9% | 65.2% | 71.4% |
| Sale Prices | 88.9% | 69.6% | 78.0% |
| Regular Prices | 60.0% | 90.0% | 72.0% |

### Metro — metro_20260205_page10

GT: 27 products, Extracted: 26, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 92.6% | 96.2% | 94.3% |
| Origins (produce) | N/A | 0.0% | N/A |
| Quantities | 59.3% | 61.5% | 60.4% |
| Sale Prices | 88.9% | 96.0% | 92.3% |
| Regular Prices | 15.4% | 66.7% | 25.0% |

### Provigo — provigo_20260205_page2

GT: 26 products, Extracted: 26, Matched: 26

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 57.7% | 57.7% | 57.7% |
| Sale Prices | 92.3% | 92.3% | 92.3% |
| Regular Prices | N/A | 0.0% | N/A |

### Provigo — provigo_20260205_page3

GT: 21 products, Extracted: 27, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 77.8% | 87.5% |
| Origins (produce) | 50.0% | 46.2% | 48.0% |
| Quantities | 85.7% | 66.7% | 75.0% |
| Sale Prices | 90.0% | 66.7% | 76.6% |
| Regular Prices | 0.0% | N/A | N/A |

### Superc — superc_20260205_page2

GT: 21 products, Extracted: 22, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 95.5% | 97.7% |
| Origins (produce) | 0.0% | N/A | N/A |
| Quantities | 52.4% | 50.0% | 51.2% |
| Sale Prices | 100.0% | 95.5% | 97.7% |
| Regular Prices | 78.9% | 75.0% | 76.9% |

### Superc — superc_20260205_page8

GT: 22 products, Extracted: 23, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.5% | 91.3% | 93.3% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 63.6% | 60.9% | 62.2% |
| Sale Prices | 86.4% | 82.6% | 84.4% |
| Regular Prices | 44.4% | 61.5% | 51.6% |

## Detailed Errors by Page

### adonis_20260122_page1

GT products: 27, Extracted: 27, Matched: 27

```
  Regular price mismatch: 'Poivrons verts ou tomates italiennes' GT=2.99 EXT=3.99
  Regular price mismatch: 'Pâtes DeCocco ou coulis de tomates italiennes Cesar' GT=3.29 EXT=3.39
  Quantity mismatch: 'Bar brownie Leclerc chocomax' GT=unit/ EXT=175 g
  Price mismatch: 'Bar brownie Leclerc chocomax' GT=1.99 EXT=4.99
  Regular price mismatch: 'Bar brownie Leclerc chocomax' GT=3.79 EXT=7.99
  Regular price mismatch: 'Frite Cavendish ou pomme de terre Cedar' GT=8.99 EXT=9.99
```

### adonis_20260122_page7

GT products: 16, Extracted: 16, Matched: 16

```
  Origin mismatch: 'Citrons' GT='Etats-Unis, Egypte' EXT='États-Unis, Afrique du Sud'
  Quantity mismatch: 'Citrons' GT=2lb EXT=unité
  Price mismatch: 'Citrons' GT=4.99 EXT=0.5
  Regular price mismatch: 'Citrons' GT=5.99 EXT=0.99
  Quantity mismatch: 'Pamplemousse Rose' GT=1lb EXT=unité
  Quantity mismatch: 'Pamplemousse Rose' GT=sac 3lb EXT=unité
  Price mismatch: 'Pamplemousse Rose' GT=6.99 EXT=1.99
  Regular price mismatch: 'Pamplemousse Rose' GT=7.99 EXT=2.49
```

### adonis_20260205_page1

GT products: 21, Extracted: 23, Matched: 21

```
  Regular price mismatch: 'Fromage régulier ou léger La Vache qui rit' GT=10.59 EXT=10.5
  Regular price mismatch: 'Fromage Oka ou Saint-Paulin' GT=5.59 EXT=4.99
  Regular price mismatch: 'Yogourt grec Oikos ou Activia Expert' GT=8.49 EXT=8.59
  Price mismatch: 'Yogourt nature Halal Cedar' GT=1.97 EXT=2.77
  Price mismatch: 'Dattes branchées Daia' GT=7.99 EXT=10.99
  Regular price mismatch: 'Dattes branchées Daia' GT=10.99 EXT=None
  Price mismatch: 'Datte sukkari ruttab Castle Farms' GT=7.99 EXT=12.99
  Regular price mismatch: 'Datte sukkari ruttab Castle Farms' GT=12.99 EXT=None
  EXTRA product: 'Tomates en dés Unico'
  EXTRA product: 'Spaghetti La Molisana'
```

### adonis_20260205_page5

GT products: 23, Extracted: 24, Matched: 23

```
  Price mismatch: 'Fromage feta Saputo' GT=4.49 EXT=3.99
  Quantity mismatch: 'Crème 10-35% Lactantia' GT=473ml EXT=473ml-1L
  Price mismatch: 'Crème 10-35% Lactantia' GT=4.79 EXT=3.55
  Regular price mismatch: 'Crème 10-35% Lactantia' GT=6.49 EXT=6.79
  Price mismatch: 'Yogourt Astro Original' GT=4.99 EXT=3.99
  Regular price mismatch: 'Yogourt Astro Original' GT=7.49 EXT=None
  EXTRA product: 'Crème Lactantia'
```

### iga_20260205_page2

GT products: 26, Extracted: 27, Matched: 25

```
  Regular price mismatch: 'Pâtisseries' GT=4.49 EXT=4.29
  Quantity mismatch: 'Fromage à la crème Lactantia' GT=227g EXT=250g
  Regular price mismatch: 'Essuie-tout Sponge Towels ou mouchoirs Scotties ou papier hygiénique Cashmere' GT=19.49 EXT=22.49
  MISSING product: 'Barres, carrés au riz ou tartelettes Kellogg's'
  Regular price mismatch: 'Cocktail aux légumes ou de tomate et de palourdes Mott's Clamato ou thé glacé Nestea' GT=4.99 EXT=5.79
  Regular price mismatch: 'Bouillon Campbell's' GT=2.69 EXT=3.19
  Regular price mismatch: 'Pâtes alimentaires Catelli' GT=2.69 EXT=3.19
  Regular price mismatch: 'Céréales ou substitut de repas Kellogg's' GT=7.99 EXT=8.49
  Regular price mismatch: 'Bière Coors Light, Budweiser ou Sleeman Clear 2.0' GT=44.99 EXT=45.49
  Quantity mismatch: 'Vin blanc ou rouge Nicolas Laloux, Wallaroo Trail ou Keep Calm' GT=750ml EXT=4 L
  Regular price mismatch: 'Vin blanc ou rouge Nicolas Laloux, Wallaroo Trail ou Keep Calm' GT=46.99 EXT=52.99
  Quantity mismatch: 'Poivrons verts' GT=3lb EXT=1lb
  Price mismatch: 'Poivrons verts' GT=4.99 EXT=0.74
  Regular price mismatch: 'Poivrons verts' GT=6.99 EXT=None
  Price mismatch: 'Asperges' GT=4.99 EXT=1.99
  Regular price mismatch: 'Asperges' GT=5.99 EXT=4.99
  Regular price mismatch: 'Vinaigrette Kraft' GT=4.69 EXT=4.99
  Regular price mismatch: 'Dinde ou poulet haché extra maigre Maple Leaf' GT=9.99 EXT=9.69
  EXTRA product: 'Barres Nutri-Grain Kellogg's'
  EXTRA product: 'Pizza style New York fraîche C'est Prêt!'
```

### iga_20260205_page8

GT products: 28, Extracted: 36, Matched: 25

```
  Regular price mismatch: 'Boisson de malt alcoolisée Smirnoff Ice ou SVNS Hard 7-Up ou Twisted Tea' GT=23.99 EXT=27.99
  Regular price mismatch: 'Bière Archibald Ensemble ou Boréale Série Artisan Escapade ou Brasseur de Montréal Sélection du Quartier ou Unibroue Mixte' GT=24.99 EXT=26.99
  Price mismatch: 'Mocktail Mox' GT=2.75 EXT=None
  Regular price mismatch: 'Sleeman Honey Brown ou Bud Light ou Rickard's Red' GT=23.99 EXT=24.99
  Price mismatch: 'Pepsi ou Coca-Cola' GT=7.49 EXT=None
  Regular price mismatch: 'Boisson énergisante Red Bull' GT=11.99 EXT=12.79
  Regular price mismatch: 'Cocktail aux fruits Ocean Spray' GT=5.79 EXT=6.99
  Price mismatch: 'Eau de source naturelle gazéifiée Montellier' GT=1.69 EXT=1.33
  Regular price mismatch: 'Eau de source naturelle Eska' GT=6.79 EXT=None
  Quantity mismatch: 'Croustilles Tostitos' GT=205g EXT=405 g à 450 g
  Price mismatch: 'Croustilles Tostitos' GT=3.47 EXT=2.97
  Regular price mismatch: 'Croustilles Kettle Brand' GT=4.79 EXT=3.99
  Regular price mismatch: 'Croustilles tortilla ou salsa Pretty Ugly' GT=5.99 EXT=6.99
  MISSING product: 'Crispy Minis'
  MISSING product: 'Crispers'
  Regular price mismatch: 'Biscuits Dare suprême érable' GT=3.49 EXT=4.99
  Regular price mismatch: 'Biscuits Whippet' GT=3.79 EXT=4.99
  Quantity mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=3x110ml EXT=473ml à 1L
  Regular price mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=8.49 EXT=9.49
  MISSING product: 'Panure Compliments'
  Regular price mismatch: 'Assaisonnement Club House La Grille' GT=6.49 EXT=None
  Regular price mismatch: 'Assaisonnement St-Hubert ou Club House ou Montana's' GT=5.49 EXT=None
  Regular price mismatch: 'Pommes de terre frites surgelées McCain' GT=4.99 EXT=5.29
  EXTRA product: 'Vin blanc ou rouge Miss Susi ou vin québécois à base de chef'
  EXTRA product: 'Bière Bud Light, Rickard’s Red ou OKR. Sleeman Honey Brown'
  EXTRA product: 'Mocktail Mix'
  EXTRA product: 'Collations Christie Crispers'
  EXTRA product: 'Croustilles Crispy Minis Quaker'
  EXTRA product: 'Croustilles ou galettes de riz Quaker'
  EXTRA product: 'Friandises Nestlé Aero ou Sour Patch'
  EXTRA product: 'Friandises M&M's'
  EXTRA product: 'Mélange à panure Club House'
  EXTRA product: 'Assouplissant textile Downy ou Downy Odor Gain'
  EXTRA product: 'Agent de rinçage Downy ou rehausseur de parfum Downy'
```

### maxi_20260205_page2

GT products: 26, Extracted: 26, Matched: 26

```
  Quantity mismatch: 'Frites Les Fermes Cavendish' GT=900g EXT=800g
```

### maxi_20260205_page6

GT products: 20, Extracted: 20, Matched: 20

```
  Quantity mismatch: 'Mélange à soupe Lipton ou Knorr' GT=40-166g EXT=40-86g
  Price mismatch: 'Friandises glacées super Chapman's' GT=5.5 EXT=5.0
```

### metro_20260205_page3

GT products: 19, Extracted: 23, Matched: 18

```
  Regular price mismatch: 'Filets de truite' GT=14.99 EXT=None
  Regular price mismatch: 'Dattes Medjool Sunlovin' GT=15.99 EXT=None
  Regular price mismatch: 'Bacon Selection' GT=7.99 EXT=None
  MISSING product: 'Pâtisseries Metro'
  Price mismatch: 'Petits gâteaux Vachon' GT=2.0 EXT=1.0
  Regular price mismatch: 'Coquille-repas aux fruits de mer' GT=8.0 EXT=None
  Quantity mismatch: 'Yogourt grec Liberté' GT=750g EXT=500g
  Quantity mismatch: 'Gruau Quaker' GT=1kg EXT=510 g-1 kg
  Quantity mismatch: 'Maxi Fruits Dare' GT=300g EXT=unité
  Price mismatch: 'Maxi Fruits Dare' GT=2.49 EXT=2.99
  Regular price mismatch: 'Maxi Fruits Dare' GT=4.99 EXT=None
  EXTRA product: 'Feuilles de palmier'
  EXTRA product: 'Soupe Campbell's ou sandwich chaud Esta ou Cordon Bleu'
  EXTRA product: 'Gruau rapide Quaker'
  EXTRA product: 'Granola Quaker érable et cassonade'
  EXTRA product: 'Céréales Maxi Fruits'
```

### metro_20260205_page10

GT products: 27, Extracted: 26, Matched: 25

```
  Quantity mismatch: 'Côtes de dos de porc cuites St-Hubert' GT=625g EXT=1.5kg
  Regular price mismatch: 'Côtes de dos de porc cuites St-Hubert' GT=17.99 EXT=None
  Regular price mismatch: 'Ailes de poulet Benny & Co.' GT=22.59 EXT=None
  Regular price mismatch: 'Saucisses fraîches format économique' GT=6.99 EXT=None
  Regular price mismatch: 'Saucisses cocktail Hygrade' GT=5.99 EXT=None
  Regular price mismatch: 'Saucisses fumées Johnsonville' GT=7.99 EXT=None
  Quantity mismatch: 'Hors-d'oeuvre Irresistible, Mieux-être, Selection' GT=215-900g EXT=225-500g
  Regular price mismatch: 'Hors-d'oeuvre Irresistible, Mieux-être, Selection' GT=8.99 EXT=12.99
  MISSING product: 'Bouchées de poulet Buffalo Muldoon's'
  Quantity mismatch: 'Hors-d'oeuvre Wong Wing' GT=620g EXT=680g
  Quantity mismatch: 'Trempettes Schneiders' GT=2x300g EXT=300g
  Price mismatch: 'Trempettes Schneiders' GT=13.99 EXT=None
  Regular price mismatch: 'Trempettes Schneiders' GT=16.99 EXT=13.99
  Quantity mismatch: 'Poitrines de poulet de grain Mieux-être Naturalia' GT=900g EXT=1lb
  Regular price mismatch: 'Poitrines de poulet de grain Mieux-être Naturalia' GT=13.19 EXT=None
  Regular price mismatch: 'Poulet entier Exceldor' GT=5.79 EXT=None
  Regular price mismatch: 'Boeuf haché maigre Famille Fontaine' GT=11.99 EXT=None
  Quantity mismatch: 'Longe de porc duBreton' GT=525g EXT=1lb
  Regular price mismatch: 'Longe de porc duBreton' GT=10.99 EXT=None
  Quantity mismatch: 'Filet de veau de grain Famille Fontaine' GT=700g EXT=1lb
  Regular price mismatch: 'Filet de veau de grain Famille Fontaine' GT=36.18 EXT=None
  Regular price mismatch: 'Picanha ou macreuse Metrogo' GT=9.49 EXT=None
  Regular price mismatch: 'Saucisses fumées Lafleur' GT=6.49 EXT=None
  Regular price mismatch: 'Pâtes farcies Irrésistible' GT=9.99 EXT=None
  Regular price mismatch: 'Portions de poulet panées Pinty's' GT=9.99 EXT=None
  Quantity mismatch: 'Souvlakis Marc Angelo' GT=160-600g EXT=500g
  Regular price mismatch: 'Souvlakis Marc Angelo' GT=8.99 EXT=None
  Quantity mismatch: 'Pâté St-Hubert' GT=800g EXT=300g
  Regular price mismatch: 'Pâté St-Hubert' GT=14.99 EXT=None
  Regular price mismatch: 'Jambon fumé Gaspésien' GT=13.99 EXT=None
  MISSING product: 'Cornichons Strub's'
  Regular price mismatch: 'Effilochés de porc BBQ Bâton Rouge' GT=9.49 EXT=None
  EXTRA product: 'Saucisses enrobées de pâte Pogo Original'
```

### provigo_20260205_page2

GT products: 26, Extracted: 26, Matched: 26

```
  Quantity mismatch: 'Collection de hors-d'œuvre PC' GT=210-576g EXT=340-570g
  Price mismatch: 'Boissons gazeuses PepsiCo, grignotines Frito Lay's, Ruffles, Bubly, Tostitos ou Minis Crispy Quaker' GT=7.5 EXT=8.0
  Quantity mismatch: 'Tartes de 8 pouces' GT=635-750g EXT=8 pouces
  Quantity mismatch: 'Croustilles de tortilla aromatisées Doritos ou croustilles de tortilla Tostitos' GT=205-295g EXT=200-235g
  Quantity mismatch: 'Contenants de noix de cajou, amandes ou noix mélangées ou noix de cajou aromatisées Planters' GT=145-275g EXT=145-325g
  Quantity mismatch: 'Yogourt Activia Expert ou yogourt à boire Activia' GT=12x100g EXT=650g-750g
  Quantity mismatch: 'Thon blanc Ocean's ou chili Stagg' GT=170g EXT=142ml
  Price mismatch: 'Craquelins, craquelins de pita ou bâtonnets au fromage PC' GT=3.0 EXT=3.5
  Quantity mismatch: 'Eau de source naturelle PC' GT=4x500ml EXT=24x500ml
  Quantity mismatch: 'Détergent à lessive Tide ou Gain Flings' GT=3.91L EXT=3.8L / 45 unités
  Quantity mismatch: 'Papier hygiénique Cashmere ou mouchoirs Scotties' GT=8-16 rouleaux EXT=16 rouleaux / 6 unité
  Quantity mismatch: 'Bière Corona ou Stella Artois' GT=12x330ml EXT=24x330ml
  Quantity mismatch: 'Bière Carling Black Label ou Pabst Blue Ribbon' GT=12x355ml EXT=24x355ml
```

### provigo_20260205_page3

GT products: 21, Extracted: 27, Matched: 21

```
  Origin mismatch: 'Mûres' GT='Mexique, États-Unis' EXT='Mexique'
  Origin mismatch: 'Très gros raisins rouges sans pépins PC ou très gros raisins verts sans pépins PC' GT='Afrique du Sud, Pérou ou Chili' EXT='États-Unis'
  Origin mismatch: 'Bleuets géants' GT='Mexique, Pérou ou Maroc' EXT='Mexique, Maroc'
  Origin mismatch: 'Kiwi, mangues rouges ou grosses limes' GT='Grèce, Pérou ou Mexique' EXT='None'
  Price mismatch: 'Kiwi, mangues rouges ou grosses limes' GT=1.0 EXT=2.99
  Origin mismatch: 'Cantaloups ou mini-melons d'eau sans pépins' GT='Guatemala ou Honduras' EXT='Guatemala, Honduras, Costa Rica, Mexique, Brésil'
  Origin mismatch: 'Fraîses' GT='Mexique' EXT='Canada, Mexique'
  Quantity mismatch: 'Fraîses' GT=454g EXT=1lb
  Quantity mismatch: 'Pepperoni tranché Roma' GT=900g EXT=500g
  Price mismatch: 'Hummus Fontaine Santé' GT=3.5 EXT=5.0
  Quantity mismatch: 'Seau de 30 morceaux d'ailes de poulet et frites en quartiers' GT=1.2kg EXT=30 unité
  Regular price mismatch: 'Rouleaux californiens Bento' GT=9.99 EXT=None
  EXTRA product: 'Kiwi ou mangues rouges ou grosses limes'
  EXTRA product: 'Tomates de serre Beefsteak'
  EXTRA product: 'Cantaloups ou mini pastèques'
  EXTRA product: 'Vinaigrette réfrigérée Renee's'
  EXTRA product: 'Trempette Fontaine Santé'
  EXTRA product: 'Viandes de dinde PC ou Menu Bleu Le Choix Naturel (comptoir de service)'
```

### superc_20260205_page2

GT products: 21, Extracted: 22, Matched: 21

```
  Origin mismatch: 'Jus de tomate Heinz' GT='Canada' EXT='None'
  Quantity mismatch: 'Jus de tomate Heinz' GT=540ml EXT=1,36L
  Quantity mismatch: 'Légumes Géant Vert ou Le Sieur' GT=341-398ml EXT=341 ml
  Origin mismatch: 'Tomates Selection' GT='Canada' EXT='None'
  Quantity mismatch: 'Tomates Selection' GT=796ml EXT=398 ml
  Quantity mismatch: 'Émincé de jambon Selection' GT=400g EXT=300 g
  Quantity mismatch: 'Bâtonnets de fromage Ficello' GT=336g EXT=16x20 g
  Regular price mismatch: 'Croustilles tortilla Tostitos ou Doritos ou Ruffles' GT=4.29 EXT=4.49
  Quantity mismatch: 'Riz blanc Oxhead' GT=8kg EXT=7kg
  Quantity mismatch: 'Thon pâle listao Clover Leaf' GT=85-170g EXT=85g
  Quantity mismatch: 'Céréales General Mills' GT=format familial EXT=345g
  Regular price mismatch: 'Bière Labatt, Molson ou Sleeman' GT=41.29 EXT=41.47
  Quantity mismatch: 'Bière non alcoolisée Corona Cero ou Heineken' GT=12x330-355ml EXT=12x355ml
  Regular price mismatch: 'Bière non alcoolisée Corona Cero ou Heineken' GT=26.19 EXT=26.49
  Quantity mismatch: 'Bière Corona, Stella Artois ou Heineken' GT=24x330-355ml EXT=24x355ml
  Regular price mismatch: 'Bière Corona, Stella Artois ou Heineken' GT=44.29 EXT=42.99
  EXTRA product: 'Fromage emmental Sélection'
```

### superc_20260205_page8

GT products: 22, Extracted: 23, Matched: 21

```
  Regular price mismatch: 'Sauce soya VH' GT=3.99 EXT=4.99
  Quantity mismatch: 'Riz Bistro Express Ben's Original' GT=240-250g EXT=184-250 g
  Regular price mismatch: 'Riz Bistro Express Ben's Original' GT=3.29 EXT=3.69
  Quantity mismatch: 'Soupe prête-à-servir Habitant' GT=796ml EXT=398 ml
  Regular price mismatch: 'Soupe prête-à-servir Habitant' GT=3.49 EXT=None
  Quantity mismatch: 'Dîner Selection' GT=215g EXT=4 kg
  Price mismatch: 'Dîner Selection' GT=1.29 EXT=9.99
  Quantity mismatch: 'Nettoyant tout usage Hertel' GT=700ml EXT=1,4 L
  Regular price mismatch: 'Nettoyant tout usage Hertel' GT=3.79 EXT=None
  Regular price mismatch: 'Purificateur d'Air Wick' GT=7.49 EXT=None
  Regular price mismatch: 'Cocktail ou jus de canneberge Ocean Spray' GT=5.29 EXT=None
  Regular price mismatch: 'Pâté de tomates Hunt's' GT=1.49 EXT=None
  Regular price mismatch: 'Nourriture pour chiens Lily & Jax' GT=16.49 EXT=None
  Quantity mismatch: 'Litière Selection' GT=15kg EXT=284g
  Price mismatch: 'Litière Selection' GT=9.99 EXT=1.67
  Regular price mismatch: 'Bagels style Montréal Bagelwichs' GT=4.99 EXT=4.54
  Quantity mismatch: 'Chocolatines La Petite Bretonne' GT=320g EXT=300g
  Quantity mismatch: 'Tortillas Pom' GT=480-610g EXT=8 unités
  MISSING product: 'Pain à l'ail Selection'
  EXTRA product: 'Dîner Selection (macaroni et fromage)'
  EXTRA product: 'Madeleines La Petite Bretonne'
```
