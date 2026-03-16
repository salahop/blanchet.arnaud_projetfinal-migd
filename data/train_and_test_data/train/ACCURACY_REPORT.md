# GPT-5.2 Train Set — Accuracy Report

**Model**: OpenAI GPT-5.2
**Train set**: GPT-5.2 train set — 6 pages, 141 produits vérifiés
**Pages evaluated**: 6
**Total ground truth products**: 141
**Total extracted products**: 156

## Overall Metrics

| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |
|-----------|---------|----------|-----------|--------|-----------|---------|
| **Product Names** | 139 | 141 | 156 | **98.6%** | **89.1%** | **93.6%** |
| **Origins (produce)** | 49 | 52 | 55 | **94.2%** | **89.1%** | **91.6%** |
| **Quantities** | 132 | 141 | 156 | **93.6%** | **84.6%** | **88.9%** |
| **Sale Prices** | 129 | 140 | 147 | **92.1%** | **87.8%** | **89.9%** |
| **Regular Prices** | 80 | 86 | 94 | **93.0%** | **85.1%** | **88.9%** |

> Origin false positives (extraction added origin where GT has none): 4

## Metrics by Retailer

### Adonis — adonis_20260212_page3

GT: 31 products, Extracted: 33, Matched: 31

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 93.9% | 96.9% |
| Origins (produce) | 96.8% | 100.0% | 98.4% |
| Quantities | 93.5% | 87.9% | 90.6% |
| Sale Prices | 100.0% | 93.9% | 96.9% |
| Regular Prices | 100.0% | 93.9% | 96.9% |

### Iga — iga_20260212_page5

GT: 22 products, Extracted: 25, Matched: 22

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 88.0% | 93.6% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 90.9% | 80.0% | 85.1% |
| Sale Prices | 95.5% | 84.0% | 89.4% |
| Regular Prices | 93.3% | 63.6% | 75.7% |

### Maxi — maxi_20260212_page4

GT: 25 products, Extracted: 29, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 86.2% | 92.6% |
| Origins (produce) | 100.0% | 50.0% | 66.7% |
| Quantities | 100.0% | 86.2% | 92.6% |
| Sale Prices | 100.0% | 86.2% | 92.6% |
| Regular Prices | N/A | N/A | N/A |

### Metro — metro_20260212_page6

GT: 19 products, Extracted: 18, Matched: 18

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 94.7% | 100.0% | 97.3% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 89.5% | 94.4% | 91.9% |
| Sale Prices | 89.5% | 94.4% | 91.9% |
| Regular Prices | 83.3% | 83.3% | 83.3% |

### Provigo — provigo_20260212_page4

GT: 21 products, Extracted: 26, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 80.8% | 89.4% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 95.2% | 76.9% | 85.1% |
| Sale Prices | 75.0% | 88.2% | 81.1% |
| Regular Prices | N/A | N/A | N/A |

### Superc — superc_20260212_page3

GT: 23 products, Extracted: 25, Matched: 22

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.7% | 88.0% | 91.7% |
| Origins (produce) | 90.0% | 78.3% | 83.7% |
| Quantities | 91.3% | 84.0% | 87.5% |
| Sale Prices | 87.0% | 80.0% | 83.3% |
| Regular Prices | 90.9% | 95.2% | 93.0% |

## Comparison with Previous Benchmark (GPT-4o, 20260205)

| Attribute | GPT-4o (20260205) | GPT-5.2 (20260212) | Change |
|-----------|-------------------|--------------------|---------| 
| Name Recall | 97.2% | 98.6% | +1.4pp |
| Name Precision | 90.9% | 89.1% | -1.8pp |
| Origins | 92.1% | 94.2% | +2.1pp |
| Quantities | 85.1% | 93.6% | +8.5pp |
| Sale Prices | 94.2% | 92.1% | -2.1pp |
| Regular Prices | 71.7% | 93.0% | +21.3pp |

## Detailed Errors by Page

### adonis_20260212_page3

GT products: 31, Extracted: 33, Matched: 31

```
  Quantity mismatch: 'Avocats' GT=6 unités EXT=unité
  Quantity mismatch: 'Laitues coeurs de romaine' GT=3 unités EXT=unité
  Origin mismatch: 'Pêches et nectarines' GT='Chili' EXT='None'
  EXTRA product: 'Fèves gourganes'
  EXTRA product: 'Oranges Cara cara, sanguine ou tangelo'
```

### iga_20260212_page5

GT products: 22, Extracted: 25, Matched: 22

```
  Quantity mismatch: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT=500g EXT=580g
  Price mismatch: 'Jambon fumé Lafleur' GT=11.49 EXT=3.19
  Regular price mismatch: 'Jambon fumé Lafleur' GT=13.99 EXT=None
  Quantity mismatch: 'Poitrines de poulet frais désossées Maple Leaf' GT=1 lb EXT=4 unité
  EXTRA product: 'Saucisses cocktail fumées Hygrade'
  EXTRA product: 'Soupe surgelée Kim Lam'
  EXTRA product: 'Boulettes de viande prêtes à cuire tranchées Stefano Faita'
```

### maxi_20260212_page4

GT products: 25, Extracted: 29, Matched: 25

```
  EXTRA product: 'Filets de poissons SeaQuest'
  EXTRA product: 'Cubes pour tartare Jonathan Garnier ou saumon fumé Jonathan Garnier'
  EXTRA product: 'Crevettes nordiques'
  EXTRA product: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés'
```

### metro_20260212_page6

GT products: 19, Extracted: 18, Matched: 18

```
  Regular price mismatch: 'Yogourt grec Liberté extra crémeux ou protéines' GT=8.99 EXT=9.99
  Quantity mismatch: 'Yogourt grec Liberté Nature' GT=1 kg EXT=900g
  Price mismatch: 'Yogourt grec Liberté Nature' GT=8.49 EXT=6.99
  Regular price mismatch: 'Yogourt grec Liberté Nature' GT=9.99 EXT=8.99
  MISSING product: 'Yogourt Méditerranée Liberté'
```

### provigo_20260212_page4

GT products: 21, Extracted: 26, Matched: 21

```
  Price mismatch: 'Croissants ou pâtisseries tout beurre' GT=5.0 EXT=None
  Price mismatch: 'Pain cannelle et raisins ou croissants au chocolat' GT=4.0 EXT=None
  Price mismatch: 'Petits gâteaux Délices du Marché' GT=5.0 EXT=None
  Price mismatch: 'Carrés Délices du Marché' GT=8.0 EXT=None
  Price mismatch: 'Roti Santosh nature ou blé entier' GT=3.5 EXT=None
  Quantity mismatch: 'Tulipes' GT=douzaine EXT=plus-d'une-douzaine
  EXTRA product: 'Cocktail d’huîtres fraîches'
  EXTRA product: 'Rondelles de calmar Seaquest'
  EXTRA product: 'Trempette à cuire et servir au saumon fumé ou crabe et homard PC'
  EXTRA product: 'Carrés Délices du Marché (Farmer's Market Squares)'
  EXTRA product: 'Roti Santosh'
```

### superc_20260212_page3

GT products: 23, Extracted: 25, Matched: 22

```
  Price mismatch: 'Poivrons rouges, orange ou jaunes de serre' GT=3.99 EXT=2.99
  Regular price mismatch: 'Poivrons rouges, orange ou jaunes de serre' GT=5.99 EXT=None
  Price mismatch: 'Mélange de salade Attitude' GT=4.49 EXT=3.99
  MISSING product: 'Salade Attitude'
  Quantity mismatch: 'Kiwis jaunes sucrés SunGold' GT=454g EXT=2lb
  Origin mismatch: 'Panais' GT='Québec' EXT='None'
  Regular price mismatch: 'Céleri' GT=4.49 EXT=3.99
  Origin mismatch: 'Haricots français verts' GT='Mexique ou Guatemala' EXT='None'
  EXTRA product: 'Framboises'
  EXTRA product: 'Bleuets'
  EXTRA product: 'Cerises de terre'
```
