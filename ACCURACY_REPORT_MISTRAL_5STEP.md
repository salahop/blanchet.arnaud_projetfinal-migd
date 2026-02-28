# Mistral Large 3 — 5-Step Pipeline Benchmark

**Date**: 2026-02-27
**Model**: mistral-large-2512 (Mistral Large 3)
**Approach**: Same 5-step pipeline as GPT-5.2 (step1-step5)
**Provider**: mistral (via monkey-patched LLMOCRExtractor)
**Pages**: 6 (20260212, same as GPT-5.2 benchmark)
**Origins**: Evaluated only for fresh fruits & vegetables (not meat, dairy, beer, etc.)

## 3-Way Comparison

| Metric | GPT-5.2 (5-step) | Mistral L3 (single-shot) | Mistral L3 (5-step) |
|--------|-----------------|------------------------|-------------------|
| Name Recall | **94.3%** | 57.4% | **95.7%** (+38.3pp) |
| Name Precision | **86.9%** | 60.0% | 85.4% (+25.4pp) |
| Origins (produce only) | **92.3%** | 53.8% | 90.4% (+36.6pp) |
| Quantities | 91.7% | 44.4% | **91.9%** (+47.5pp) |
| Sale Prices | **97.0%** | 86.4% | 94.0% (+7.6pp) |
| Regular Prices | **95.2%** | 2.3% | **95.2%** (+92.9pp) |

## Cost Comparison (projected for 692 pages)

| Approach | Input $/1M | Output $/1M | Est. Total |
|----------|-----------|------------|------------|
| GPT-5.2 (6-step + multi-temp + validation) | $1.75 | $14.00 | ~$200 |
| Mistral Large 3 (5-step, same prompts) | $0.50 | $1.50 | ~$55 |

Mistral Large 3 is approximately **3.6x cheaper** than GPT-5.2.

## Accuracy by Retailer — Side-by-Side with GPT-5.2

### Name Recall

| Retailer | GPT-5.2 | Mistral L3 | Delta |
|----------|---------|------------|-------|
| Adonis | **100.0%** | **100.0%** | 0 |
| IGA | 95.5% | 95.5% | 0 |
| Maxi | 88.0% | **92.0%** | **+4.0pp** |
| Metro | 94.7% | 94.7% | 0 |
| Provigo | 90.5% | **95.2%** | **+4.7pp** |
| Super C | 95.7% | 95.7% | 0 |

### Origins (produce only)

| Retailer | GPT-5.2 | Mistral L3 | Delta |
|----------|---------|------------|-------|
| Adonis | **96.8%** (30/31) | 93.5% (29/31) | -3.3pp |
| IGA | N/A | N/A | — |
| Maxi | **100.0%** (1/1) | **100.0%** (1/1) | 0 |
| Metro | N/A | N/A | — |
| Provigo | N/A | N/A | — |
| Super C | **85.0%** (17/20) | **85.0%** (17/20) | 0 |

### Quantities

| Retailer | GPT-5.2 | Mistral L3 | Delta |
|----------|---------|------------|-------|
| Adonis | 87.1% | 87.1% | 0 |
| IGA | 81.0% | **85.7%** | **+4.7pp** |
| Maxi | **95.5%** | 91.3% | -4.2pp |
| Metro | 94.4% | 94.4% | 0 |
| Provigo | 100.0% | 100.0% | 0 |
| Super C | 95.5% | 95.5% | 0 |

### Sale Prices

| Retailer | GPT-5.2 | Mistral L3 | Delta |
|----------|---------|------------|-------|
| Adonis | **100.0%** | 96.8% | -3.2pp |
| IGA | 95.2% | 95.2% | 0 |
| Maxi | **100.0%** | 95.7% | -4.3pp |
| Metro | **94.4%** | 88.9% | **-5.5pp** |
| Provigo | **100.0%** | 94.7% | -5.3pp |
| Super C | 90.9% | 90.9% | 0 |

### Regular Prices

| Retailer | GPT-5.2 | Mistral L3 | Delta |
|----------|---------|------------|-------|
| Adonis | **96.8%** | 93.5% | -3.3pp |
| IGA | 100.0% | 100.0% | 0 |
| Maxi | N/A | N/A | — |
| Metro | 94.1% | 94.1% | 0 |
| Provigo | N/A | N/A | — |
| Super C | 90.9% | **95.5%** | **+4.6pp** |

### Summary

- **Mistral wins**: Name Recall (Maxi +4.0pp, Provigo +4.7pp), Quantities (IGA +4.7pp), Reg Prices (Super C +4.6pp)
- **GPT-5.2 wins**: Sale Prices (Metro -5.5pp, Provigo -5.3pp, Maxi -4.3pp), Origins (Adonis -3.3pp)
- **Tied** on most retailer/attribute combinations — the models make largely the same errors

## Detailed Errors

### adonis_20260212_page3
GT: 31, Ext: 33, Matched: 31
```
  Qty: 'Avocats' GT='6 unités' EXT='unité'
  Qty: 'Laitues coeurs de romaine' GT='3 unités' EXT='unité'
  Origin: 'Pêches et nectarines' GT='Chili' EXT='None'
  Reg: 'Pêches et nectarines' GT=5.99 EXT=None
  Origin: 'Cantaloup' GT='Guatemala, Honduras' EXT='None'
  Price: 'Cantaloup' GT=3.99 EXT=2.99
  Reg: 'Cantaloup' GT=5.99 EXT=None
  Qty: 'Champignons blancs' GT='227 g' EXT='unité'
  Qty: 'Salades Folia ou Dole' GT='227-397 g' EXT='unité'
  EXTRA: 'Fèves'
  EXTRA: 'Oranges Cara cara, sanguine ou tangelo'
```

### iga_20260212_page5
GT: 22, Ext: 25, Matched: 21
```
  Qty: 'Soupes à l'oignon ou parmesan Bâton Rouge' GT='500g' EXT='580g'
  Qty: 'Bologne Lafleur ou Olymel' GT='500-675 g' EXT='675g'
  MISSING: 'Combo de saucisses fraîches Lafleur'
  Price: 'Jambon fumé Lafleur' GT=11.49 EXT=3.19
  Qty: 'Hauts de cuisse de poulet désossés frais' GT='1 lb' EXT='unité'
  EXTRA: 'Saucisses cocktail fumées Hygrade'
  EXTRA: 'Soupe surgelée Kim Lam'
  EXTRA: 'Boulettes de viande prêtes à cuire tranchées Stefano Faita'
  EXTRA: 'Combo de saucisses fraîches La Fernandière ou saucisses fraîches à déjeuner Lafleur'
```

### maxi_20260212_page4
GT: 25, Ext: 30, Matched: 23
```
  Qty: 'Agneau d'Australie haché maigre frais' GT='2x700g' EXT='700 g'
  Qty: 'Saucisses géantes Montpak certaines variétés surgelées' GT='500-675 g' EXT='675-800 g'
  Price: 'Saucisses géantes Montpak certaines variétés surgelées' GT=7.0 EXT=8.99
  MISSING: 'Pâté St-Hubert certaines variétés surgelé'
  MISSING: 'Tofu Unisoya certaines variétés'
  EXTRA: 'Saucisses géantes Marcangelo'
  EXTRA: 'Filets de poissons SeaQuest'
  EXTRA: 'Cubes pour tartare ou saumon fumé Jonathan Garnier (certaines variétés, surgelés)'
  EXTRA: 'Crevettes nordiques'
  EXTRA: 'Tofu Unisoya'
  EXTRA: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés'
  EXTRA: 'Trousse solution repas O'Sole Mio'
```

### metro_20260212_page6
GT: 19, Ext: 18, Matched: 18
```
  Price: 'Coke ou Sprite' GT=8.5 EXT=8.75
  MISSING: 'Yogourt grec Liberté extra crémeux ou protéines'
  Qty: 'Yogourt grec Liberté Nature' GT='1 kg' EXT='650-750g'
  Price: 'Yogourt grec Liberté Nature' GT=8.49 EXT=6.99
  Reg: 'Yogourt grec Liberté Nature' GT=9.99 EXT=8.99
```

### provigo_20260212_page4
GT: 21, Ext: 27, Matched: 20
```
  Price: 'Roti Santosh nature ou blé entier' GT=3.5 EXT=3.0
  MISSING: 'Tulipes'
  EXTRA: 'Cocktail fraîches'
  EXTRA: 'Rondelles de calmar Seaquest'
  EXTRA: 'Trempette à cuire et servir au saumon fumé ou crabe et homard PC'
  EXTRA: 'Roti Santosh'
  EXTRA: 'Pain ou bagels Country Harvest'
  EXTRA: 'Carrés Délices du Marché (certaines variétés)'
  EXTRA: 'Tulipes plus-d'une-douzaine (couleurs variées)'
```

### superc_20260212_page3
GT: 23, Ext: 25, Matched: 22
```
  Price: 'Poivrons rouges, orange ou jaunes de serre' GT=3.99 EXT=None
  Reg: 'Poivrons rouges, orange ou jaunes de serre' GT=5.99 EXT=None
  Price: 'Mélange de salade Attitude' GT=4.49 EXT=3.99
  MISSING: 'Salade Attitude'
  Origin: 'Radis en feuilles ou oignons verts' GT='Mexique' EXT='Québec, États-Unis, Mexique'
  Origin: 'Pommes Cortland ou McIntosh' GT='Canada' EXT='Québec, Canada'
  Origin: 'Kiwis jaunes sucrés SunGold' GT='Italie' EXT='Grèce, Italie'
  Qty: 'Kiwis jaunes sucrés SunGold' GT='454g' EXT='2lb'
  EXTRA: 'Framboises'
  EXTRA: 'Bleuets'
  EXTRA: 'Cerises de terre'
```
