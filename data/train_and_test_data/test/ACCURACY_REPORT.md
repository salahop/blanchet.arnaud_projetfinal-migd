# GPT-5.2 Test Set — Accuracy Report

**Model**: OpenAI GPT-5.2
**Test set**: GPT-5.2 test set — 6 pages, 130 produits vérifiés
**Pages evaluated**: 6
**Total ground truth products**: 130
**Total extracted products**: 137

## Overall Metrics

| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |
|-----------|---------|----------|-----------|--------|-----------|---------|
| **Product Names** | 127 | 130 | 137 | **97.7%** | **92.7%** | **95.1%** |
| **Origins (produce)** | 20 | 20 | 23 | **100.0%** | **87.0%** | **93.0%** |
| **Quantities** | 121 | 130 | 137 | **93.1%** | **88.3%** | **90.6%** |
| **Sale Prices** | 120 | 130 | 131 | **92.3%** | **91.6%** | **92.0%** |
| **Regular Prices** | 65 | 76 | 70 | **85.5%** | **92.9%** | **89.0%** |

> Origin false positives (extraction added origin where GT has none): 2

## Metrics by Retailer

### Adonis — adonis_20260305_page1

GT: 27 products, Extracted: 27, Matched: 27

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 92.6% | 92.6% | 92.6% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 100.0% | 100.0% | 100.0% |

### Iga — iga_20260305_page3

GT: 23 products, Extracted: 28, Matched: 23

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 82.1% | 90.2% |
| Origins (produce) | 100.0% | 84.2% | 91.4% |
| Quantities | 100.0% | 82.1% | 90.2% |
| Sale Prices | 95.7% | 78.6% | 86.3% |
| Regular Prices | 76.2% | 88.9% | 82.1% |

### Maxi — maxi_20260305_page4

GT: 21 products, Extracted: 21, Matched: 21

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 100.0% | 100.0% | 100.0% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | N/A | N/A | N/A |

### Metro — metro_20260305_page3

GT: 14 products, Extracted: 15, Matched: 12

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 85.7% | 80.0% | 82.8% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 71.4% | 66.7% | 69.0% |
| Sale Prices | 42.9% | 66.7% | 52.2% |
| Regular Prices | 50.0% | 83.3% | 62.5% |

### Provigo — provigo_20260305_page2

GT: 26 products, Extracted: 27, Matched: 25

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 96.2% | 92.6% | 94.3% |
| Origins (produce) | 100.0% | 100.0% | 100.0% |
| Quantities | 92.3% | 88.9% | 90.6% |
| Sale Prices | 96.2% | 92.6% | 94.3% |
| Regular Prices | N/A | 0.0% | N/A |

### Superc — superc_20260305_page5

GT: 19 products, Extracted: 19, Matched: 19

| Attribute | Recall | Precision | F-score |
|-----------|--------|-----------|---------|
| Product Names | 100.0% | 100.0% | 100.0% |
| Origins (produce) | N/A | N/A | N/A |
| Quantities | 94.7% | 94.7% | 94.7% |
| Sale Prices | 100.0% | 100.0% | 100.0% |
| Regular Prices | 94.4% | 100.0% | 97.1% |

## Detailed Errors by Page

### adonis_20260305_page1

GT products: 27, Extracted: 27, Matched: 27

```
  Quantity mismatch: 'Salade Attitude' GT=312g EXT=unité
  Quantity mismatch: 'Poitrine de dinde Irrésistible' GT=100g EXT=1lb
```

### iga_20260305_page3

GT products: 23, Extracted: 28, Matched: 23

```
  Regular price mismatch: 'Pommes Cortland, McIntosh, Empire ou Spartan' GT=2.49 EXT=None
  Regular price mismatch: 'Pommes de terre fingerling à chair jaune' GT=4.99 EXT=None
  Regular price mismatch: 'Radis rouges ou laitue frisée rouge ou verte' GT=3.99 EXT=None
  Price mismatch: 'Avocat Hass biologique ou mangue biologique' GT=1.99 EXT=0.99
  Regular price mismatch: 'Avocat Hass biologique ou mangue biologique' GT=2.99 EXT=None
  Regular price mismatch: 'Champignons blancs entiers ou cremini entiers biologiques' GT=3.49 EXT=None
  EXTRA product: 'Poires Red Anjou ou Bosc'
  EXTRA product: 'Tomates rouges'
  EXTRA product: 'Pommes de terre fingerling à chair jaune La Gabrielle, La Raphaëlle'
  EXTRA product: 'Courgettes'
  EXTRA product: 'Pommes McIntosh'
```

### maxi_20260305_page4

GT products: 21, Extracted: 21, Matched: 21

No errors detected.

### metro_20260305_page3

GT products: 14, Extracted: 15, Matched: 12

```
  Price mismatch: 'Céréales Kellogg's' GT=3.99 EXT=None
  Price mismatch: 'Côtes de dos de porc cuites Irrésistible' GT=9.99 EXT=None
  Price mismatch: 'Fromage râpé Black Diamond ou Kraft' GT=6.99 EXT=None
  Price mismatch: 'Huile d'olive Bertolli' GT=12.99 EXT=None
  Regular price mismatch: 'Huile d'olive Bertolli' GT=18.99 EXT=None
  Regular price mismatch: 'Bière Michelob Ultra, Miller Lite ou Sleeman Clear 2.0' GT=45.99 EXT=None
  Quantity mismatch: 'Petits pains 5 variétés' GT=4 unités EXT=6/35 g
  Price mismatch: 'Petits pains 5 variétés' GT=1.25 EXT=0.92
  Regular price mismatch: 'Pains à sous-marin 9 pouces' GT=1.37 EXT=None
  Quantity mismatch: 'Pains à sous-marin 6 pouces' GT=6/70g EXT=4 unités
  Price mismatch: 'Pains à sous-marin 6 pouces' GT=0.83 EXT=1.25
  Regular price mismatch: 'Pains à sous-marin 6 pouces' GT=0.92 EXT=None
  MISSING product: 'Petits pains viennois'
  MISSING product: 'Pains à sous-marin 12 pouces'
  EXTRA product: 'Ketchup aux tomates Heinz'
  EXTRA product: 'Miracle Whip'
  EXTRA product: 'Vin rouge ou blanc (vinier)'
```

### provigo_20260305_page2

GT products: 26, Extracted: 27, Matched: 25

```
  Quantity mismatch: 'Tartelette au beurre à l'érable ou beignes d'Antan à l'érable' GT=6 unités/225g EXT=6 unité ou 325g
  MISSING product: 'Bière Corona, Heineken, Stella Artois ou importées'
  EXTRA product: 'Bière Corona, Heineken, Heineken Silver, Stella Artois, Sol, Sapporo, Blue Moon, Kronenbourg, Grolsch, Estrella Damm, Dos Equis, Modelo, Birra Moretti, Hoegaarden, Landshark, Peroni, Asahi, Beck's, Madri Excepcional ou Carib'
  EXTRA product: 'Bière Archibald, Goose Island IPA ou Unibroue'
```

### superc_20260305_page5

GT products: 19, Extracted: 19, Matched: 19

```
  Regular price mismatch: 'Rôti de longe de porc frais désossé' GT=6.49 EXT=None
  Quantity mismatch: 'Porc effiloché Plaisirs Gastronomiques' GT=420-900g EXT=400g
```
