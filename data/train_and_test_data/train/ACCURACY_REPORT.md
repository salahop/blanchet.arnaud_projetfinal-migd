# GPT-5.2 Train Set — Accuracy Report

**Model**: OpenAI GPT-5.2
**Train set**: GPT-5.2 train set — 6 pages, 141 produits vérifiés
**Pages evaluated**: 6
**Total ground truth products**: 141
**Total extracted products**: 153

## Overall Metrics

| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |
|-----------|---------|----------|-----------|--------|-----------|---------|
| **Product Names** | 133 | 141 | 153 | **94.3%** | **86.9%** | **90.5%** |
| **Origins (produce)** | 48 | 52 | 57 | **92.3%** | **84.2%** | **88.1%** |
| **Quantities** | 122 | 141 | 153 | **86.5%** | **79.7%** | **83.0%** |
| **Sale Prices** | 128 | 140 | 148 | **91.4%** | **86.5%** | **88.9%** |
| **Regular Prices** | 80 | 86 | 93 | **93.0%** | **86.0%** | **89.4%** |

> Origin false positives (extraction added origin where GT has none): 13

## Metrics by Retailer

### Adonis — adonis_20260212_page3

GT: 31 products, Extracted: 33, Matched: 31

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 93.9% | 96.9% |
| Origins (produce) | 96.8% | 100.0% | 98.4% |
| Quantities | 87.1% | 81.8% | 84.4% |
| Sale Prices | 100.0% | 93.9% | 96.9% |
| Regular Prices | 96.8% | 100.0% | 98.4% |

### Iga — iga_20260212_page5

GT: 22 products, Extracted: 25, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.5% | 84.0% | 89.4% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 77.3% | 68.0% | 72.3% |
| Sale Prices | 90.9% | 83.3% | 87.0% |
| Regular Prices | 93.3% | 58.3% | 71.8% |

### Maxi — maxi_20260212_page4

GT: 25 products, Extracted: 28, Matched: 22

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 88.0% | 78.6% | 83.0% |
| Origins (produce) | 100.0% | 50.0% | 66.7% |
| Quantities | 84.0% | 75.0% | 79.2% |
| Sale Prices | 88.0% | 78.6% | 83.0% |
| Regular Prices | N/A | N/A | N/A |

### Metro — metro_20260212_page6

GT: 19 products, Extracted: 18, Matched: 18

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 94.7% | 100.0% | 97.3% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 89.5% | 94.4% | 91.9% |
| Sale Prices | 89.5% | 94.4% | 91.9% |
| Regular Prices | 88.9% | 88.9% | 88.9% |

### Provigo — provigo_20260212_page4

GT: 21 products, Extracted: 24, Matched: 19

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 90.5% | 79.2% | 84.4% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 90.5% | 79.2% | 84.4% |
| Sale Prices | 90.0% | 90.0% | 90.0% |
| Regular Prices | N/A | N/A | N/A |

### Superc — superc_20260212_page3

GT: 23 products, Extracted: 25, Matched: 22

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 95.7% | 88.0% | 91.7% |
| Origins (produce) | 85.0% | 68.0% | 75.6% |
| Quantities | 91.3% | 84.0% | 87.5% |
| Sale Prices | 87.0% | 80.0% | 83.3% |
| Regular Prices | 90.9% | 95.2% | 93.0% |

## Comparison with Previous Benchmark (GPT-4o, 20260205)

| Attribute | GPT-4o (20260205) | GPT-5.2 (20260212) | Change |
|-----------|-------------------|--------------------|---------| 
| Name Recall | 97.2% | 94.3% | -2.9pp |
| Name Precision | 90.9% | 86.9% | -4.0pp |
| Origins | 92.1% | 92.3% | +0.2pp |
| Quantities | 85.1% | 86.5% | +1.4pp |
| Sale Prices | 94.2% | 91.4% | -2.8pp |
| Regular Prices | 71.7% | 93.0% | +21.3pp |

## Detailed Errors by Page

### adonis_20260212_page3

GT products: 31, Extracted: 33, Matched: 31

```
  Quantity mismatch: 'Avocats' GT=6 unités EXT=unité
  Quantity mismatch: 'Laitues coeurs de romaine' GT=3 unités EXT=unité
  Origin mismatch: 'Pêches et nectarines' GT='Chili' EXT='None'
  Regular price mismatch: 'Pêches et nectarines' GT=5.99 EXT=None
  Quantity mismatch: 'Champignons blancs' GT=227 g EXT=unité
  Quantity mismatch: 'Salades Folia ou Dole' GT=227-397 g EXT=unité
  EXTRA product: 'Fèves gourganes'
  EXTRA product: 'Oranges Cara cara, sanguine ou tangelo'
```

### iga_20260212_page5

GT products: 22, Extracted: 25, Matched: 21

```
  Quantity mismatch: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT=500g EXT=580g
  Price mismatch: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT=10.99 EXT=None
  Quantity mismatch: 'Jambon fumé Olymel' GT=100 g EXT=1lb
  Quantity mismatch: 'Bologne Lafleur ou Olymel' GT=500-675 g EXT=675g
  MISSING product: 'Combo de saucisses fraîches Lafleur'
  Quantity mismatch: 'Hauts de cuisse de poulet désossés frais' GT=1 lb EXT=unité
  EXTRA product: 'Saucisses cocktail fumées Hygrade'
  EXTRA product: 'Soupe surgelée Kim Lam'
  EXTRA product: 'Boulettes de viande prêtes à cuire tranchées Stefano Faita'
  EXTRA product: 'Combo de saucisses fraîches La Fernandière ou saucisses fraîches à déjeuner Lafleur'
```

### maxi_20260212_page4

GT products: 25, Extracted: 28, Matched: 22

```
  Quantity mismatch: 'Agneau d'Australie haché maigre frais' GT=2x700g EXT=700g
  MISSING product: 'Saucisses géantes Montpak certaines variétés surgelées'
  MISSING product: 'Pâté St-Hubert certaines variétés surgelé'
  MISSING product: 'Tofu Unisoya certaines variétés'
  EXTRA product: 'Saucisses géantes Marcangelo'
  EXTRA product: 'Pâté St-Hubert'
  EXTRA product: 'Filets de poissons SeaQuest'
  EXTRA product: 'Crevettes nordiques'
  EXTRA product: 'Tofu Unisoya'
  EXTRA product: 'Tartinades de salade Plaisirs Gastronomiques'
```

### metro_20260212_page6

GT products: 19, Extracted: 18, Matched: 18

```
  MISSING product: 'Yogourt grec Liberté extra crémeux ou protéines'
  Quantity mismatch: 'Yogourt grec Liberté Nature' GT=1 kg EXT=650-750g
  Price mismatch: 'Yogourt grec Liberté Nature' GT=8.49 EXT=6.99
  Regular price mismatch: 'Yogourt grec Liberté Nature' GT=9.99 EXT=8.99
```

### provigo_20260212_page4

GT products: 21, Extracted: 24, Matched: 19

```
  MISSING product: 'Roti Santosh nature ou blé entier'
  MISSING product: 'Tulipes'
  EXTRA product: 'Cocktail d’huîtres fraîches'
  EXTRA product: 'Rondelles de calmar Seaquest'
  EXTRA product: 'Trempette à cuire et servir au saumon fumé ou crabe et homard PC'
  EXTRA product: 'Roti Santosh'
  EXTRA product: 'Tulipes plus-d’une-douzaine'
```

### superc_20260212_page3

GT products: 23, Extracted: 25, Matched: 22

```
  Price mismatch: 'Poivrons rouges, orange ou jaunes de serre' GT=3.99 EXT=2.99
  Regular price mismatch: 'Poivrons rouges, orange ou jaunes de serre' GT=5.99 EXT=None
  Price mismatch: 'Mélange de salade Attitude' GT=4.49 EXT=3.99
  Regular price mismatch: 'Mélange de salade Attitude' GT=5.99 EXT=4.99
  MISSING product: 'Salade Attitude'
  Origin mismatch: 'Radis en feuilles ou oignons verts' GT='Mexique' EXT='Québec, États-Unis, Mexique'
  Origin mismatch: 'Pommes Cortland ou McIntosh' GT='Canada' EXT='Québec, Canada'
  Origin mismatch: 'Kiwis jaunes sucrés SunGold' GT='Italie' EXT='Grèce, Italie'
  Quantity mismatch: 'Kiwis jaunes sucrés SunGold' GT=454g EXT=2lb
  EXTRA product: 'Framboises'
  EXTRA product: 'Bleuets'
  EXTRA product: 'Cerises de terre'
```
