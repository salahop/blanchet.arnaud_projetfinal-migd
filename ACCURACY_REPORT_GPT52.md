# GPT-5.2 Extraction Accuracy Report

**Date**: 2026-02-16
**Model**: OpenAI GPT-5.2 (migrated from GPT-4o)
**Flyers**: 20260212 (6 retailers, 1 random page each)
**Pages evaluated**: 6
**Total ground truth products**: 141
**Total extracted products**: 154

## Comparison with Previous Benchmark (GPT-4o, 20260205)

| Attribute | GPT-4o (20260205) | GPT-5.2 (20260212) | Change |
|-----------|-------------------|--------------------|---------| 
| Name Recall | 97.2% | 94.3% | -2.9pp |
| Name Precision | 90.9% | 86.4% | -4.5pp |
| Origins | 92.1% | 85.7% | -6.4pp |
| Quantities | 85.1% | 91.0% | +5.9pp |
| Sale Prices | 94.2% | 96.2% | +2.0pp |
| Regular Prices | 71.7% | 85.7% | +14.0pp |

## Overall Accuracy (GPT-5.2)

| Attribute | Correct | Total | Accuracy |
|-----------|---------|-------|----------|
| **Product Names (Recall)** | 133 | 141 | **94.3%** |
| **Product Names (Precision)** | 133 | 154 | **86.4%** |
| **Origins** | 66 | 77 | **85.7%** |
| **Quantities** | 121 | 133 | **91.0%** |
| **Sale Prices** | 127 | 132 | **96.2%** |
| **Regular Prices** | 72 | 84 | **85.7%** |

> Origin false positives (extraction added origin where GT has none): 5

## Accuracy by Retailer

| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |
|----------|------|-------------|---------|------------|-------------|----------------|
| Adonis | adonis_20260212_page3 | 100.0% | 87.1% | 90.3% | 96.8% | 96.8% |
| Iga | iga_20260212_page5 | 95.5% | 100.0% | 85.7% | 95.2% | 92.9% |
| Maxi | maxi_20260212_page4 | 88.0% | 66.7% | 95.5% | 100.0% | N/A |
| Metro | metro_20260212_page6 | 94.7% | 75.0% | 77.8% | 94.4% | 64.7% |
| Provigo | provigo_20260212_page4 | 90.5% | 83.3% | 100.0% | 100.0% | N/A |
| Superc | superc_20260212_page3 | 95.7% | 85.0% | 95.5% | 90.9% | 81.8% |

## Detailed Errors by Page

### adonis_20260212_page3

GT products: 31, Extracted: 33, Matched: 31

```
  Quantity mismatch: 'Avocats' GT='6 unités' EXT='unité'
  Quantity mismatch: 'Laitues coeurs de romaine' GT='3 unités' EXT='unité'
  Origin mismatch: 'Oignons jaunes' GT='Québec' EXT='Canada'
  Origin mismatch: 'Pommes de terre jaunes, russets ou rouges' GT='Québec' EXT='Canada'
  Origin mismatch: 'Pêches et nectarines' GT='Chili' EXT='None'
  Origin mismatch: 'Cantaloup' GT='Guatemala, Honduras' EXT='None'
  Price mismatch: 'Cantaloup' GT=3.99 EXT=2.99
  Regular price mismatch: 'Cantaloup' GT=5.99 EXT=3.99
  Quantity mismatch: 'Champignons blancs' GT='227 g' EXT='unité'
  EXTRA product: 'Fèves'
  EXTRA product: 'Oranges Cara cara, sanguine ou tangelo'
```

### iga_20260212_page5

GT products: 22, Extracted: 24, Matched: 21

```
  Quantity mismatch: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT='500g' EXT='580g'
  Quantity mismatch: 'Bologne Lafleur ou Olymel' GT='500-675 g' EXT='675g'
  MISSING product: 'Combo de saucisses fraîches Lafleur'
  Price mismatch: 'Jambon fumé Lafleur' GT=11.49 EXT=3.19
  Quantity mismatch: 'Poitrines de poulet frais désossées Maple Leaf' GT='1 lb' EXT='4 unités'
  Regular price mismatch: 'Terrine, Confit, Gelé ou Pâté' GT=11.49 EXT=10.49
  EXTRA product: 'Soupe surgelée Kim Lam'
  EXTRA product: 'Boulettes de viande prêtes à cuire tranchées Stefano Faita'
  EXTRA product: 'Combo de saucisses fraîches La Fernandière ou saucisses fraîches à déjeuner Lafleur'
```

### maxi_20260212_page4

GT products: 25, Extracted: 29, Matched: 22

```
  Quantity mismatch: 'Agneau d'Australie haché maigre frais' GT='2x700g' EXT='700g'
  MISSING product: 'Saucisses géantes Montpak certaines variétés surgelées'
  MISSING product: 'Pâté St-Hubert certaines variétés surgelé'
  MISSING product: 'Tofu Unisoya certaines variétés'
  Origin mismatch: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés Jonathan Garnier' GT='Québec' EXT='Canada'
  Origin mismatch: 'Trousse solution repas O'Solo Mio certaines variétés' GT='Québec' EXT='None'
  EXTRA product: 'Saucisses géantes Marcangelo'
  EXTRA product: 'Pâté St-Hubert'
  EXTRA product: 'Filets de poissons SeaQuest'
  EXTRA product: 'Cubes pour tartare Jonathan Garnier ou saumon fumé Jonathan Garnier'
  EXTRA product: 'Crevettes nordiques'
  EXTRA product: 'Tofu Unisoya'
  EXTRA product: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés'
```

### metro_20260212_page6

GT products: 19, Extracted: 18, Matched: 18

```
  Quantity mismatch: 'Bière Michelob Ultra Zero ou Corona Cero' GT='12x355ml' EXT='12/330-355 ml'
  Quantity mismatch: 'Bière Labatt, Bud Light ou Budweiser' GT='12x355ml' EXT='12/341-355 ml'
  Quantity mismatch: 'Bière Corona Extra ou Stella Artois' GT='12x355ml' EXT='12/330-355 ml'
  Origin mismatch: 'Bière Archibald ou Goose Island' GT='Québec' EXT='None'
  MISSING product: 'Yogourt grec Liberté extra crémeux ou protéines'
  Quantity mismatch: 'Yogourt grec Liberté Nature' GT='1 kg' EXT='650-750g'
  Price mismatch: 'Yogourt grec Liberté Nature' GT=8.49 EXT=6.99
  Regular price mismatch: 'Yogourt grec Liberté Nature' GT=9.99 EXT=8.99
  Regular price mismatch: 'Détergent pour la vaisselle Dawn' GT=6.79 EXT=5.99
  Regular price mismatch: 'Essuie-tout Bounty' GT=18.29 EXT=12.99
  Regular price mismatch: 'Pastilles pour lave-vaisselle Cascade' GT=27.99 EXT=24.99
  Regular price mismatch: 'Détergent pour la lessive Tide' GT=29.99 EXT=28.99
  Regular price mismatch: 'Détergent pour la lessive Gain ou assouplissant Downy' GT=10.49 EXT=8.99
```

### provigo_20260212_page4

GT products: 21, Extracted: 25, Matched: 19

```
  Origin mismatch: 'Boeuf haché maigre Québec' GT='Québec' EXT='Canada'
  MISSING product: 'Roti Santosh nature ou blé entier'
  MISSING product: 'Tulipes'
  EXTRA product: 'Cocktail d’huîtres fraîches'
  EXTRA product: 'Rondelles de calmar Seaquest'
  EXTRA product: 'Trempette à cuire et servir au saumon fumé ou crabe et homard PC'
  EXTRA product: 'Roti Santosh'
  EXTRA product: 'Carrés Délices du Marché PC'
  EXTRA product: 'Tulipes plus-d’une-douzaine'
```

### superc_20260212_page3

GT products: 23, Extracted: 25, Matched: 22

```
  Price mismatch: 'Poivrons rouges, orange ou jaunes de serre' GT=3.99 EXT=None
  Regular price mismatch: 'Poivrons rouges, orange ou jaunes de serre' GT=5.99 EXT=None
  Price mismatch: 'Mélange de salade Attitude' GT=4.49 EXT=3.99
  Regular price mismatch: 'Mélange de salade Attitude' GT=5.99 EXT=4.99
  MISSING product: 'Salade Attitude'
  Origin mismatch: 'Radis en feuilles ou oignons verts' GT='Mexique' EXT='Québec, États-Unis, Mexique'
  Origin mismatch: 'Pommes Cortland ou McIntosh' GT='Canada' EXT='Québec, Canada'
  Origin mismatch: 'Kiwis jaunes sucrés SunGold' GT='Italie' EXT='Grèce, Italie'
  Quantity mismatch: 'Kiwis jaunes sucrés SunGold' GT='454g' EXT='2lb'
  Regular price mismatch: 'Carottes nantaises douces' GT=3.99 EXT=3.49
  Regular price mismatch: 'Panais' GT=3.99 EXT=3.49
  EXTRA product: 'Framboises'
  EXTRA product: 'Bleuets'
  EXTRA product: 'Cerises de terre'
```
