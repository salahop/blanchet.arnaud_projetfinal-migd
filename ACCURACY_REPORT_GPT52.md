# GPT-5.2 Extraction Accuracy Report

**Date**: 2026-02-16
**Model**: OpenAI GPT-5.2 (migrated from GPT-4o)
**Flyers**: 20260212 (6 retailers, 1 random page each)
**Pages evaluated**: 6
**Total ground truth products**: 141
**Total extracted products**: 153

## Comparison with Previous Benchmark (GPT-4o, 20260205)

| Attribute | GPT-4o (20260205) | GPT-5.2 (20260212) | Change |
|-----------|-------------------|--------------------|---------| 
| Name Recall | 97.2% | 94.3% | -2.9pp |
| Name Precision | 90.9% | 86.9% | -4.0pp |
| Origins | 92.1% | 94.8% | +2.7pp |
| Quantities | 85.1% | 91.7% | +6.6pp |
| Sale Prices | 94.2% | 97.0% | +2.8pp |
| Regular Prices | 71.7% | 95.2% | +23.5pp |

## Overall Accuracy (GPT-5.2)

| Attribute | Correct | Total | Accuracy |
|-----------|---------|-------|----------|
| **Product Names (Recall)** | 133 | 141 | **94.3%** |
| **Product Names (Precision)** | 133 | 153 | **86.9%** |
| **Origins** | 73 | 77 | **94.8%** |
| **Quantities** | 122 | 133 | **91.7%** |
| **Sale Prices** | 128 | 132 | **97.0%** |
| **Regular Prices** | 80 | 84 | **95.2%** |

> Origin false positives (extraction added origin where GT has none): 13

## Accuracy by Retailer

| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |
|----------|------|-------------|---------|------------|-------------|----------------|
| Adonis | adonis_20260212_page3 | 100.0% | 96.8% | 87.1% | 100.0% | 96.8% |
| Iga | iga_20260212_page5 | 95.5% | 100.0% | 81.0% | 95.2% | 100.0% |
| Maxi | maxi_20260212_page4 | 88.0% | 100.0% | 95.5% | 100.0% | N/A |
| Metro | metro_20260212_page6 | 94.7% | 100.0% | 94.4% | 94.4% | 94.1% |
| Provigo | provigo_20260212_page4 | 90.5% | 100.0% | 100.0% | 100.0% | N/A |
| Superc | superc_20260212_page3 | 95.7% | 85.0% | 95.5% | 90.9% | 90.9% |

## Detailed Errors by Page

### adonis_20260212_page3

GT products: 31, Extracted: 33, Matched: 31

```
  Quantity mismatch: 'Avocats' GT='6 unités' EXT='unité'
  Quantity mismatch: 'Laitues coeurs de romaine' GT='3 unités' EXT='unité'
  Origin mismatch: 'Pêches et nectarines' GT='Chili' EXT='None'
  Regular price mismatch: 'Pêches et nectarines' GT=5.99 EXT=None
  Quantity mismatch: 'Champignons blancs' GT='227 g' EXT='unité'
  Quantity mismatch: 'Salades Folia ou Dole' GT='227-397 g' EXT='unité'
  EXTRA product: 'Fèves gourganes'
  EXTRA product: 'Oranges Cara cara, sanguine ou tangelo'
```

### iga_20260212_page5

GT products: 22, Extracted: 25, Matched: 21

```
  Quantity mismatch: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT='500g' EXT='580g'
  Price mismatch: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT=10.99 EXT=None
  Quantity mismatch: 'Jambon fumé Olymel' GT='100 g' EXT='1lb'
  Quantity mismatch: 'Bologne Lafleur ou Olymel' GT='500-675 g' EXT='675g'
  MISSING product: 'Combo de saucisses fraîches Lafleur'
  Quantity mismatch: 'Hauts de cuisse de poulet désossés frais' GT='1 lb' EXT='unité'
  EXTRA product: 'Saucisses cocktail fumées Hygrade'
  EXTRA product: 'Soupe surgelée Kim Lam'
  EXTRA product: 'Boulettes de viande prêtes à cuire tranchées Stefano Faita'
  EXTRA product: 'Combo de saucisses fraîches La Fernandière ou saucisses fraîches à déjeuner Lafleur'
```

### maxi_20260212_page4

GT products: 25, Extracted: 28, Matched: 22

```
  Quantity mismatch: 'Agneau d'Australie haché maigre frais' GT='2x700g' EXT='700g'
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
  Quantity mismatch: 'Yogourt grec Liberté Nature' GT='1 kg' EXT='650-750g'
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
  Quantity mismatch: 'Kiwis jaunes sucrés SunGold' GT='454g' EXT='2lb'
  EXTRA product: 'Framboises'
  EXTRA product: 'Bleuets'
  EXTRA product: 'Cerises de terre'
```
