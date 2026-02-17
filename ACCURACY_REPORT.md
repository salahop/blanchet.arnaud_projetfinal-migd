# Extraction Accuracy Report

**Date**: 2026-02-16
**Pages evaluated**: 14
**Total ground truth products**: 319
**Total extracted products**: 341

## Overall Accuracy

| Attribute | Correct | Total | Accuracy |
|-----------|---------|-------|----------|
| **Product Names (Recall)** | 310 | 319 | **97.2%** |
| **Product Names (Precision)** | 310 | 341 | **90.9%** |
| **Origins** | 70 | 76 | **92.1%** |
| **Quantities** | 258 | 303 | **85.1%** |
| **Sale Prices** | 290 | 308 | **94.2%** |
| **Regular Prices** | 152 | 212 | **71.7%** |

> Origin false positives (extraction added origin where GT has none): 14

## Accuracy by Retailer

| Retailer | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |
|----------|-------------|---------|------------|-------------|----------------|
| Adonis | 92.2% | 84.0% | 59.5% | 89.2% | 80.5% |
| Iga | 96.2% | 100.0% | 87.2% | 94.0% | 72.0% |
| Maxi | 100.0% | 100.0% | 97.8% | 100.0% | N/A |
| Metro | 100.0% | 90.0% | 95.5% | 90.7% | 71.4% |
| Provigo | 100.0% | 95.8% | 93.6% | 97.8% | 100.0% |
| Superc | 100.0% | 100.0% | 97.6% | 97.6% | 51.4% |

## Accuracy by Page

| Page | GT | Ext | Names | Origins | Quantities | Sale Prices | Regular Prices |
|------|-----|-----|-------|---------|------------|-------------|----------------|
| adonis_20260122_page1 | 30 | 26 | 26/30 (86.7%) | 3/4 (75.0%) | 16/24 (66.7%) | 26/26 (100.0%) | 22/25 (88.0%) |
| adonis_20260122_page7 | 16 | 17 | 16/16 (100.0%) | 13/16 (81.2%) | 10/16 (62.5%) | 14/16 (87.5%) | 14/16 (87.5%) |
| adonis_20260205_page1 | 21 | 18 | 18/21 (85.7%) | 5/5 (100.0%) | 2/16 (12.5%) | 15/18 (83.3%) | 12/18 (66.7%) |
| adonis_20260205_page5 | 23 | 25 | 23/23 (100.0%) | 0/0 (N/A) | 19/23 (82.6%) | 19/23 (82.6%) | 18/23 (78.3%) |
| iga_20260205_page2 | 24 | 31 | 24/24 (100.0%) | 7/7 (100.0%) | 21/24 (87.5%) | 24/24 (100.0%) | 21/24 (87.5%) |
| iga_20260205_page8 | 28 | 29 | 26/28 (92.9%) | 0/0 (N/A) | 20/23 (87.0%) | 23/26 (88.5%) | 15/26 (57.7%) |
| maxi_20260205_page2 | 25 | 26 | 25/25 (100.0%) | 3/3 (100.0%) | 24/25 (96.0%) | 25/25 (100.0%) | 0/0 (N/A) |
| maxi_20260205_page6 | 20 | 22 | 20/20 (100.0%) | 0/0 (N/A) | 20/20 (100.0%) | 20/20 (100.0%) | 0/0 (N/A) |
| metro_20260205_page10 | 27 | 27 | 27/27 (100.0%) | 9/9 (100.0%) | 25/27 (92.6%) | 27/27 (100.0%) | 22/26 (84.6%) |
| metro_20260205_page3 | 17 | 19 | 17/17 (100.0%) | 0/1 (0.0%) | 17/17 (100.0%) | 12/16 (75.0%) | 8/16 (50.0%) |
| provigo_20260205_page2 | 26 | 33 | 26/26 (100.0%) | 8/8 (100.0%) | 24/26 (92.3%) | 26/26 (100.0%) | 0/0 (N/A) |
| provigo_20260205_page3 | 21 | 25 | 21/21 (100.0%) | 15/16 (93.8%) | 20/21 (95.2%) | 19/20 (95.0%) | 1/1 (100.0%) |
| superc_20260205_page2 | 21 | 21 | 21/21 (100.0%) | 6/6 (100.0%) | 21/21 (100.0%) | 21/21 (100.0%) | 19/19 (100.0%) |
| superc_20260205_page8 | 20 | 22 | 20/20 (100.0%) | 1/1 (100.0%) | 19/20 (95.0%) | 19/20 (95.0%) | 0/18 (0.0%) |

## Detailed Errors by Page

### adonis_20260122_page1

GT products: 30, Extracted: 26, Matched: 26

```
  Quantity mismatch: 'Brocoli couronne ou champignons blancs 227g' GT='unité' EXT='227g'
  Origin mismatch: 'Poivrons verts ou tomates italiennes' GT='Canada, États-Unis Mexique' EXT='Canada, États-Unis, Mexique'
  MISSING product: 'Fromage Alexis de Portneuf'
  MISSING product: 'Fromage fondue Emmi'
  MISSING product: 'Fromage raclette Monsieur Gustav'
  MISSING product: 'Prosciutto Marc Angelo'
  Quantity mismatch: 'Jambon blanc Première Moisson' GT='100g' EXT='unité'
  Quantity mismatch: 'Pâtes DeCocco ou coulis de tomates italiennes Cesar' GT='unité' EXT='454g'
  Regular price mismatch: 'Pâtes DeCocco ou coulis de tomates italiennes Cesar' GT=3.29 EXT=3.49
  Quantity mismatch: 'Vinaigrette Le Grec' GT='unité' EXT='350ml'
  Quantity mismatch: 'Bar brownie Leclerc chocomax' GT='unit/' EXT='175g'
  Regular price mismatch: 'Bar brownie Leclerc chocomax' GT=3.79 EXT=4.99
  Quantity mismatch: 'Boissons de soya biologique Natur-a' GT='unité' EXT='946ml'
  Quantity mismatch: 'Riz basmati Kubba ou Phoenicia 555' GT='4.54kg' EXT='10lb'
  Quantity mismatch: 'Ketchup Heinz' GT='unité' EXT='1.5L'
  Regular price mismatch: 'Frite Cavendish ou pomme de terre Cedar' GT=8.99 EXT=9.99
```

### adonis_20260122_page7

GT products: 16, Extracted: 17, Matched: 16

```
  Quantity mismatch: 'Citrons' GT='2lb' EXT='unité'
  Price mismatch: 'Citrons' GT=4.99 EXT=0.5
  Regular price mismatch: 'Citrons' GT=5.99 EXT=0.65
  Origin mismatch: 'Oranges Cara Cara' GT='États Unis' EXT='États-Unis'
  Origin mismatch: 'Oranges sanguines' GT='Etats Unis' EXT='États-Unis'
  Quantity mismatch: 'Clémentines avec feuilles' GT='1lb' EXT='unité'
  Quantity mismatch: 'Clémentines' GT='sac 3lb' EXT='3lb'
  Quantity mismatch: 'Limes' GT='sac 1lb' EXT='1lb'
  Origin mismatch: 'Pamplemousse Rose' GT='États-Unis' EXT='None'
  Quantity mismatch: 'Pamplemousse Rose' GT='sac 3lb' EXT='1lb'
  Price mismatch: 'Pamplemousse Rose' GT=6.99 EXT=2.99
  Regular price mismatch: 'Pamplemousse Rose' GT=7.99 EXT=3.99
  Quantity mismatch: 'Oranges' GT='sac 3lb' EXT='3lb'
  EXTRA product: 'Citrons Meyer'
```

### adonis_20260205_page1

GT products: 21, Extracted: 18, Matched: 18

```
  Quantity mismatch: 'Filet de saumon coho décongelé ou surgelé' GT='1lb' EXT='None'
  Quantity mismatch: 'Fromage Oka ou Saint-Paulin' GT='100g' EXT='None'
  Regular price mismatch: 'Fromage Oka ou Saint-Paulin' GT=5.59 EXT=5.39
  Quantity mismatch: 'Raisins verts, rouges ou noirs sans pépins' GT='1lb' EXT='None'
  Regular price mismatch: 'Raisins verts, rouges ou noirs sans pépins' GT=5.99 EXT=5.69
  Quantity mismatch: 'Champignons blancs' GT='227g' EXT='None'
  Quantity mismatch: 'Crevettes sauvages d'Argentine Marina Del Rey' GT='unité' EXT='None'
  Quantity mismatch: 'Yogourt grec Oikos ou Activia Expert' GT='650g' EXT='None'
  Quantity mismatch: 'Poivrons rouges, jaunes, oranges ou verts' GT='1lb' EXT='None'
  Quantity mismatch: 'Huile d'olive extra vierge Cedar' GT='2.8L' EXT='None'
  Quantity mismatch: 'Fromage halloom Cedar' GT='400g' EXT='None'
  Quantity mismatch: 'Légumineuses Cedar' GT='540ml' EXT='None'
  Quantity mismatch: 'Yogourt nature Halal Cedar' GT='650g' EXT='None'
  Price mismatch: 'Yogourt nature Halal Cedar' GT=1.97 EXT=3.69
  Regular price mismatch: 'Yogourt nature Halal Cedar' GT=3.69 EXT=None
  Quantity mismatch: 'Tomates en dés Unico' GT='796ml' EXT='None'
  Regular price mismatch: 'Tomates en dés Unico' GT=3.29 EXT=2.59
  Quantity mismatch: 'Dattes branchées Daia' GT='1kg' EXT='None'
  Price mismatch: 'Dattes branchées Daia' GT=7.99 EXT=10.99
  Regular price mismatch: 'Dattes branchées Daia' GT=10.99 EXT=None
  Quantity mismatch: 'Datte sukkari ruttab Castle Farms' GT='850g' EXT='None'
  Price mismatch: 'Datte sukkari ruttab Castle Farms' GT=7.99 EXT=12.99
  Regular price mismatch: 'Datte sukkari ruttab Castle Farms' GT=12.99 EXT=None
  MISSING product: 'Feuilles de vigne Yergat'
  MISSING product: 'Café Maatouk'
  MISSING product: 'Huile de maïs ou canola Mazola'
```

### adonis_20260205_page5

GT products: 23, Extracted: 25, Matched: 23

```
  Quantity mismatch: 'Filets de tilapia' GT='1lb' EXT='unité'
  Price mismatch: 'Filets de tilapia' GT=9.99 EXT=5.99
  Regular price mismatch: 'Filets de tilapia' GT=12.99 EXT=None
  Quantity mismatch: 'Crevettes tigrées crues 21-25 régulier ou marinées' GT='1lb' EXT='unité'
  Price mismatch: 'Crevettes tigrées crues 21-25 régulier ou marinées' GT=12.99 EXT=8.99
  Regular price mismatch: 'Crevettes tigrées crues 21-25 régulier ou marinées' GT=15.99 EXT=None
  Quantity mismatch: 'Crevettes blanches crues 26-30 Blue Tide' GT='907g' EXT='2lb'
  Price mismatch: 'Fromage feta Saputo' GT=4.49 EXT=5.79
  Regular price mismatch: 'Fromage feta Saputo' GT=5.79 EXT=7.49
  Price mismatch: 'Crème 10-35% Lactantia' GT=4.79 EXT=6.49
  Regular price mismatch: 'Crème 10-35% Lactantia' GT=6.49 EXT=6.79
  Quantity mismatch: 'Jus Oasis' GT='1.5-1.65L' EXT='1.5-1.6L'
  Regular price mismatch: 'Fromage cheddar Balderson' GT=11.99 EXT=11.49
  EXTRA product: 'Crevettes tigrées crues régulier ou marine'
  EXTRA product: 'Feta Saputo'
```

### iga_20260205_page2

GT products: 24, Extracted: 31, Matched: 24

```
  Regular price mismatch: 'Barres, carrés au riz ou tartelettes Kellogg's' GT=4.99 EXT=4.59
  Quantity mismatch: 'Cocktail aux légumes ou de tomate et de palourdes Mott's Clamato ou thé glacé Nestea' GT='1.89L' EXT='945ml'
  Quantity mismatch: 'Céréales ou substitut de repas Kellogg's' GT='450g' EXT='480g'
  Regular price mismatch: 'Bière Coors Light, Budweiser ou Sleeman Clear 2.0' GT=44.99 EXT=48.99
  Regular price mismatch: 'Asperges' GT=5.99 EXT=6.99
  Quantity mismatch: 'Vinaigrette Kraft' GT='425ml' EXT='475ml'
  EXTRA product: 'Sponge Towels Ultra'
  EXTRA product: 'Scotties'
  EXTRA product: 'Van Houtte Café'
  EXTRA product: 'Nutri-Grain'
  EXTRA product: 'Céréales Kellogg's'
  EXTRA product: 'Pizza style New York'
  EXTRA product: 'Poivrons verts Compliments'
```

### iga_20260205_page8

GT products: 28, Extracted: 29, Matched: 26

```
  Price mismatch: 'Vin blanc ou rouge Le Barbecue à Bob le Chef ou Miss Sushi' GT=12.99 EXT=15.99
  Regular price mismatch: 'Vin blanc ou rouge Le Barbecue à Bob le Chef ou Miss Sushi' GT=15.99 EXT=None
  MISSING product: 'Mocktail Mox'
  Regular price mismatch: 'Sleeman Honey Brown ou Bud Light ou Rickard's Red' GT=23.99 EXT=24.99
  Quantity mismatch: 'Eau de source naturelle gazéifiée Montellier' GT='1L' EXT='3x1L'
  Price mismatch: 'Eau de source naturelle gazéifiée Montellier' GT=1.69 EXT=1.33
  Regular price mismatch: 'Eau de source naturelle gazéifiée Montellier' GT=1.79 EXT=3.79
  Regular price mismatch: 'Eau de source naturelle Eska' GT=6.79 EXT=7.49
  Price mismatch: 'Croustilles Tostitos' GT=3.47 EXT=2.97
  Regular price mismatch: 'Croustilles Tostitos' GT=4.99 EXT=3.49
  Regular price mismatch: 'Crispy Minis' GT=1.99 EXT=3.99
  MISSING product: 'Crispers'
  Regular price mismatch: 'Biscuits Dare suprême érable' GT=3.49 EXT=4.49
  Regular price mismatch: 'Biscuits Whippet' GT=3.79 EXT=5.79
  Regular price mismatch: 'Crème glacée ou barres de crème glacée Magnum' GT=8.49 EXT=7.99
  Regular price mismatch: 'Panure Compliments' GT=2.49 EXT=2.99
  Regular price mismatch: 'Pommes de terre frites surgelées McCain' GT=4.99 EXT=5.99
  Quantity mismatch: 'Nettoyant Windex ou Fantastik' GT='765 à 946ml' EXT='765 ml à 946 ml'
  Quantity mismatch: 'Détergent à vaisselle liquide Compliments' GT='591 à 828ml' EXT='591 ml ou 828 ml'
  EXTRA product: 'Bière Bud Light, Rickard's Red ou Sleeman Honey Brown'
  EXTRA product: 'Crispers assaisonnés'
  EXTRA product: 'Assouplissant textile Downy ou Gain'
```

### maxi_20260205_page2

GT products: 25, Extracted: 26, Matched: 25

```
  Quantity mismatch: 'Riz précuit ou blanc Mr. Goudas ou basmati Tilda' GT='4.54kg' EXT='8kg'
  EXTRA product: 'Boissons gazeuses Pepsi, grignotines ou croustilles Frito Lay, Ruffles ou Tostitos, eau pétillante Bubly ou croustilles ou galettes de riz Crispy minis Quaker'
```

### maxi_20260205_page6

GT products: 20, Extracted: 22, Matched: 20

```
  EXTRA product: 'Chocolat de Saint-Valentin Love n Mini Kinder 107 g ou coeurs au beurre d'arachide Reese's 141 g'
  EXTRA product: 'Chocolat KitKat ou Smarties Nestlé 30 un.'
```

### metro_20260205_page10

GT products: 27, Extracted: 27, Matched: 27

```
  Regular price mismatch: 'Ailes de poulet Benny & Co.' GT=22.59 EXT=22.99
  Quantity mismatch: 'Saucisses fraîches format économique' GT='1lb' EXT='1.5kg'
  Quantity mismatch: 'Saucisses cocktail Hygrade' GT='225g' EXT='375g'
  Regular price mismatch: 'Poulet entier Exceldor' GT=5.79 EXT=11.0
  Regular price mismatch: 'Saucisses fumées Lafleur' GT=6.49 EXT=None
  Regular price mismatch: 'Souvlakis Marc Angelo' GT=8.99 EXT=None
```

### metro_20260205_page3

GT products: 17, Extracted: 19, Matched: 17

```
  Origin mismatch: 'Dattes Medjool Sunlovin' GT='États-Unis' EXT='None'
  Price mismatch: 'Dattes Medjool Sunlovin' GT=9.99 EXT=None
  Regular price mismatch: 'Dattes Medjool Sunlovin' GT=15.99 EXT=None
  Price mismatch: 'Bacon Selection' GT=5.99 EXT=None
  Regular price mismatch: 'Bacon Selection' GT=7.99 EXT=None
  Regular price mismatch: 'Pâtisseries Metro' GT=4.99 EXT=None
  Regular price mismatch: 'Coquille-repas aux fruits de mer' GT=8.0 EXT=8.99
  Price mismatch: 'Gruau Quaker' GT=3.49 EXT=8.0
  Regular price mismatch: 'Gruau Quaker' GT=5.29 EXT=None
  Price mismatch: 'Barres Muffin Max, Chocomax, Go Pure, Nugabar Leclerc' GT=2.49 EXT=8.0
  Regular price mismatch: 'Barres Muffin Max, Chocomax, Go Pure, Nugabar Leclerc' GT=3.99 EXT=None
  Regular price mismatch: 'Papier hygiénique Cashmere' GT=8.79 EXT=6.79
  Regular price mismatch: 'Nettoyant pour le corps Nivea' GT=9.29 EXT=7.99
  EXTRA product: 'Dattes Medjool'
  EXTRA product: 'Feuilles de palmier'
```

### provigo_20260205_page2

GT products: 26, Extracted: 33, Matched: 26

```
  Quantity mismatch: 'Boisson sans produits laitiers aux amandes Earth's Own' GT='1.89L' EXT='1.75L'
  Quantity mismatch: 'Nourriture pour chats Whiskas' GT='12 unités' EXT='12 kg'
  EXTRA product: 'Café noir La Côte Ouest'
  EXTRA product: 'PC Craquelins pita ou torsades au fromage'
  EXTRA product: 'Brisures de chocolat PC'
  EXTRA product: 'Ensemble houblonné Archibald'
  EXTRA product: 'Corona Extra'
  EXTRA product: 'Pabst Blue Ribbon limonade forte'
  EXTRA product: 'Coors Seltzer arômes de sucré'
```

### provigo_20260205_page3

GT products: 21, Extracted: 25, Matched: 21

```
  Origin mismatch: 'Mûres' GT='Mexique, États-Unis' EXT='Mexique'
  Quantity mismatch: 'Fraîses' GT='454g' EXT='1lb'
  Price mismatch: 'Hummus Fontaine Santé' GT=3.5 EXT=2.5
  EXTRA product: 'Tomates greenhouse beefsteak'
  EXTRA product: 'Délices du marché tomates raisins ou mini concombres'
  EXTRA product: 'Vinaigrette réfrigérée Renée's'
  EXTRA product: 'Viandes de dinde PC ou Menu Bleu Le Choix Naturel'
```

### superc_20260205_page2

No errors detected.

### superc_20260205_page8

GT products: 20, Extracted: 22, Matched: 20

```
  Regular price mismatch: 'Sauce prunes ou sauce soya VH' GT=3.99 EXT=None
  Price mismatch: 'Pastilles pour lave-vaisselle Cascade ou détergent Tide' GT=19.99 EXT=10.99
  Regular price mismatch: 'Pastilles pour lave-vaisselle Cascade ou détergent Tide' GT=25.99 EXT=None
  Regular price mismatch: 'Riz Bistro Express Ben's Original' GT=3.29 EXT=None
  Regular price mismatch: 'Bagel Bites Heinz' GT=11.29 EXT=None
  Regular price mismatch: 'Soupe prête-à-servir Habitant' GT=3.49 EXT=None
  Regular price mismatch: 'Nettoyant tout usage Hertel' GT=3.79 EXT=None
  Regular price mismatch: 'Purificateur d'Air Wick' GT=7.49 EXT=None
  Regular price mismatch: 'Cocktail ou jus de canneberge Ocean Spray' GT=5.29 EXT=None
  Regular price mismatch: 'Pâté de tomates Hunt's' GT=1.49 EXT=None
  Quantity mismatch: 'Nourriture pour chiens Lily & Jax' GT='2kg' EXT='1.7kg'
  Regular price mismatch: 'Nourriture pour chiens Lily & Jax' GT=16.49 EXT=None
  Regular price mismatch: 'Petits gâteaux Vachon' GT=4.99 EXT=None
  Regular price mismatch: 'Bagels style Montréal Bagelwichs' GT=4.99 EXT=None
  Regular price mismatch: 'Chocolatines La Petite Bretonne' GT=4.99 EXT=None
  Regular price mismatch: 'Tortillas Pom' GT=4.99 EXT=None
  Regular price mismatch: 'Pain belge tranché à l'ancienne Première Moisson' GT=3.99 EXT=None
  Regular price mismatch: 'Millefeuille à la costarde' GT=8.99 EXT=None
  Regular price mismatch: 'Pain à l'ail Selection' GT=2.49 EXT=None
  Regular price mismatch: 'Pains à sous-marin' GT=4.99 EXT=None
  EXTRA product: 'Prunes ou sauce soya VH'
  EXTRA product: 'Pastilles pour lave-vaisselle Cascade'
```
