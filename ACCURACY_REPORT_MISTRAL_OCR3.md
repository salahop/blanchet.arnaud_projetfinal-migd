# Mistral OCR 3 Extraction Accuracy Report

**Date**: 2026-02-27
**OCR Model**: mistral-ocr-latest
**Structuring Model**: mistral-small-latest
**Approach**: 2-step (OCR → markdown → LLM structuring)
**Flyers**: 20260212 (6 retailers, 1 page each)
**Pages evaluated**: 6
**Total ground truth products**: 141
**Total extracted products**: 163

## Comparison: Mistral OCR 3 vs GPT-5.2

| Attribute | GPT-5.2 (VLM) | Mistral OCR 3 (OCR+LLM) | Difference |
|-----------|---------------|-------------------------|------------|
| Name Recall | 94.3% | 8.5% | -85.8pp |
| Name Precision | 86.4% | 7.4% | -79.0pp |
| Origins | 85.7% | 10.0% | -75.7pp |
| Quantities | 91.0% | 8.3% | -82.7pp |
| Sale Prices | 96.2% | 50.0% | -46.2pp |
| Regular Prices | 85.7% | 10.0% | -75.7pp |

## Overall Accuracy (Mistral OCR 3)

| Attribute | Correct | Total | Accuracy |
|-----------|---------|-------|----------|
| **Name Recall** | 12 | 141 | **8.5%** |
| **Name Precision** | 12 | 163 | **7.4%** |
| **Origins** | 1 | 10 | **10.0%** |
| **Quantities** | 1 | 12 | **8.3%** |
| **Sale Prices** | 6 | 12 | **50.0%** |
| **Regular Prices** | 1 | 10 | **10.0%** |

> Origin false positives: 0

## Accuracy by Retailer

| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |
|----------|------|-------------|---------|------------|-------------|----------------|
| Adonis | adonis_20260212_page3 | 29.0% | 0.0% | 0.0% | 66.7% | 0.0% |
| Iga | iga_20260212_page5 | 9.1% | 100.0% | 50.0% | 0.0% | 100.0% |
| Maxi | maxi_20260212_page4 | 4.0% | N/A | 0.0% | 0.0% | N/A |
| Metro | metro_20260212_page6 | 0.0% | N/A | N/A | N/A | N/A |
| Provigo | provigo_20260212_page4 | 0.0% | N/A | N/A | N/A | N/A |
| Superc | superc_20260212_page3 | 0.0% | N/A | N/A | N/A | N/A |

## Detailed Errors by Page

### adonis_20260212_page3

GT: 31, Extracted: 38, Matched: 9

```
  Origin: 'Aubergines' GT='États-Unis, Mexique' EXT='None'
  Quantity: 'Aubergines' GT='1 lb' EXT='None'
  Reg price: 'Aubergines' GT=2.99 EXT=None
  Origin: 'Courgettes baladi' GT='Mexique, États-Unis' EXT='None'
  Quantity: 'Courgettes baladi' GT='1 lb' EXT='None'
  Reg price: 'Courgettes baladi' GT=2.99 EXT=None
  Origin: 'Tomates rouges en grappes' GT='Canada, États-Unis, Mexique' EXT='None'
  Quantity: 'Tomates rouges en grappes' GT='1 lb' EXT='None'
  Reg price: 'Tomates rouges en grappes' GT=2.99 EXT=None
  MISSING: 'Concombres libanais'
  MISSING: 'Avocats'
  MISSING: 'Oranges'
  MISSING: 'Citrons'
  Origin: 'Clémentines avec feuilles' GT='Espagne' EXT='None'
  Quantity: 'Clémentines avec feuilles' GT='1 lb' EXT='None'
  Reg price: 'Clémentines avec feuilles' GT=4.99 EXT=None
  MISSING: 'Laitues coeurs de romaine'
  Origin: 'Chou vert plat' GT='États-Unis' EXT='None'
  Quantity: 'Chou vert plat' GT='1 lb' EXT='None'
  Reg price: 'Chou vert plat' GT=2.49 EXT=None
  MISSING: 'Oignons verts'
  Origin: 'Oignons jaunes' GT='Québec' EXT='None'
  Quantity: 'Oignons jaunes' GT='5 lb' EXT='None'
  Reg price: 'Oignons jaunes' GT=4.99 EXT=None
  Origin: 'Kiwis en panier' GT='Grèce' EXT='None'
  Quantity: 'Kiwis en panier' GT='2 lb' EXT='None'
  Price: 'Kiwis en panier' GT=5.99 EXT=3.99
  Reg price: 'Kiwis en panier' GT=7.99 EXT=None
  MISSING: 'Persil italien ou frisé'
  MISSING: 'Menthe'
  MISSING: 'Pommes de terre jaunes, russets ou rouges'
  Origin: 'Asperges' GT='Mexique, Pérou' EXT='None'
  Quantity: 'Asperges' GT='325 g' EXT='1000 ml'
  Price: 'Asperges' GT=3.99 EXT=6.49
  Reg price: 'Asperges' GT=6.99 EXT=6.55
  MISSING: 'Poivrons rouges, oranges, jaunes'
  MISSING: 'Raisins rouges, verts, noirs sans pépins'
  Origin: 'Gourganes' GT='États-Unis' EXT='None'
  Quantity: 'Gourganes' GT='1 lb' EXT='1000 ml'
  Price: 'Gourganes' GT=3.99 EXT=1.07
  Reg price: 'Gourganes' GT=4.99 EXT=6.55
  MISSING: 'Pêches et nectarines'
  MISSING: 'Oranges Cara cara, sanguine ou tangelo minneola'
  MISSING: 'Cantaloup'
  MISSING: 'Pommes Granny Smith, Cripps Pink et rouges délicieuses'
  MISSING: 'Poires Bartlett, Bosc ou rouges'
  MISSING: 'Ananas entier ou décortiqué'
  MISSING: 'Radis ou chou frisé'
  MISSING: 'Anis ou oignons rouges'
  MISSING: 'Champignons blancs'
  MISSING: 'Salades Folia ou Dole'
  MISSING: 'Fraises'
  EXTRA: 'aubergines baladi'
  EXTRA: 'aubergines baladi'
  EXTRA: 'aubergines'
  EXTRA: 'aubergines'
  EXTRA: 'aubergines'
  EXTRA: 'sucs en parier 2 lb'
  EXTRA: 'sucs en parier 2 lb'
  EXTRA: 'sucs en parier 2 lb'
  EXTRA: 'aubergines baladi'
  EXTRA: 'aubergines baladi'
  EXTRA: 'aubergines baladi'
  EXTRA: 'chou vert plat'
  EXTRA: 'chou vert plat'
  EXTRA: 'sucs en parier 2 lb'
  EXTRA: 'sucs en parier 2 lb'
  EXTRA: 'sucs en parier 2 lb'
  EXTRA: 'ionzane coupes en grappes'
  EXTRA: 'ionzane coupes en grappes'
  EXTRA: 'ionzane'
  EXTRA: 'ionzane'
  EXTRA: 'ionzane'
  EXTRA: 'climastines avec feuilles'
  EXTRA: 'climastines avec feuilles'
  EXTRA: 'signors jaunes'
  EXTRA: 'signors jaunes'
  EXTRA: 'sucs en parier'
  EXTRA: 'sucs en parier'
  EXTRA: 'sucs en parier'
  EXTRA: 'paiers'
```

### iga_20260212_page5

GT: 22, Extracted: 73, Matched: 2

```
  MISSING: 'Pommes de terre rissolées au bacon fumé'
  MISSING: 'Tourtière du Lac-Saint-Jean surgelée'
  MISSING: 'Soupes à l'oignon ou parmesan Bâton Rouge'
  MISSING: 'Soupe Miso Udon surgelée'
  MISSING: 'Boulettes de viande Stefano prêtes à cuire fraîches'
  MISSING: 'Côtes de dos de porc frais'
  Price: 'Saucisses cocktail fumées' GT=3.49 EXT=4.99
  MISSING: 'Saucisses à base de plantes Beyond Sausage'
  MISSING: 'Viande Fumée Tranchées Lévitts'
  MISSING: 'Bacon tranché Mère Michel'
  MISSING: 'Jambon fumé Olymel'
  MISSING: 'Bologne Lafleur ou Olymel'
  MISSING: 'Combo de saucisses fraîches Lafleur'
  MISSING: 'Jambon fumé Lafleur'
  MISSING: 'Poitrines de poulet frais désossées Maple Leaf'
  Quantity: 'Poulet entier Maple Leaf' GT='1 lb' EXT='500 g'
  Price: 'Poulet entier Maple Leaf' GT=4.49 EXT=6.99
  MISSING: 'Hauts de cuisse de poulet désossés frais'
  MISSING: 'Dinde ou poulet haché extra maigre'
  MISSING: 'Magret de canard frais'
  MISSING: 'Terrine, Confit, Gelé ou Pâté'
  MISSING: 'Demi-canard confit'
  MISSING: 'Foie gras de canard'
  EXTRA: 'Poulet rôti'
  EXTRA: 'Dinde fumée'
  EXTRA: 'Jambon cuit'
  EXTRA: 'Bœuf haché'
  EXTRA: 'Poulet haché'
  EXTRA: 'Porc haché'
  EXTRA: 'Bœuf moulu'
  EXTRA: 'Poulet moulu'
  EXTRA: 'Porc moulu'
  EXTRA: 'Bœuf à bourguignon'
  EXTRA: 'Poulet à la king'
  EXTRA: 'Porc à l'étouffée'
  EXTRA: 'Bœuf pour fajitas'
  EXTRA: 'Poulet pour fajitas'
  EXTRA: 'Porc pour fajitas'
  EXTRA: 'Bœuf pour tacos'
  EXTRA: 'Poulet pour tacos'
  EXTRA: 'Porc pour tacos'
  EXTRA: 'Bœuf pour burgers'
  EXTRA: 'Poulet pour burgers'
  EXTRA: 'Porc pour burgers'
  EXTRA: 'Bœuf pour kebabs'
  EXTRA: 'Poulet pour kebabs'
  EXTRA: 'Porc pour kebabs'
  EXTRA: 'Bœuf pour brochettes'
  EXTRA: 'Poulet pour brochettes'
  EXTRA: 'Porc pour brochettes'
  EXTRA: 'Bœuf pour sauté'
  EXTRA: 'Poulet pour sauté'
  EXTRA: 'Porc pour sauté'
  EXTRA: 'Bœuf pour ragoût'
  EXTRA: 'Poulet pour ragoût'
  EXTRA: 'Porc pour ragoût'
  EXTRA: 'Bœuf pour chili'
  EXTRA: 'Poulet pour chili'
  EXTRA: 'Porc pour chili'
  EXTRA: 'Bœuf pour soupe'
  EXTRA: 'Poulet pour soupe'
  EXTRA: 'Porc pour soupe'
  EXTRA: 'Bœuf pour bouillon'
  EXTRA: 'Poulet pour bouillon'
  EXTRA: 'Porc pour bouillon'
  EXTRA: 'Bœuf pour fondue'
  EXTRA: 'Poulet pour fondue'
  EXTRA: 'Porc pour fondue'
  EXTRA: 'Bœuf pour grillades'
  EXTRA: 'Poulet pour grillades'
  EXTRA: 'Porc pour grillades'
  EXTRA: 'Bœuf pour barbecue'
  EXTRA: 'Poulet pour barbecue'
  EXTRA: 'Porc pour barbecue'
  EXTRA: 'Bœuf pour marinade'
  EXTRA: 'Poulet pour marinade'
  EXTRA: 'Porc pour marinade'
  EXTRA: 'Bœuf pour sauté rapide'
  EXTRA: 'Poulet pour sauté rapide'
  EXTRA: 'Porc pour sauté rapide'
  EXTRA: 'Bœuf pour sauté lent'
  EXTRA: 'Porc pour sauté lent'
  EXTRA: 'Bœuf pour sauté moyen'
  EXTRA: 'Poulet pour sauté moyen'
  EXTRA: 'Porc pour sauté moyen'
  EXTRA: 'Bœuf pour sauté rapide'
  EXTRA: 'Poulet pour sauté rapide'
  EXTRA: 'Porc pour sauté rapide'
  EXTRA: 'Bœuf pour sauté lent'
  EXTRA: 'Poulet pour sauté lent'
  EXTRA: 'Porc pour sauté lent'
  EXTRA: 'Bœuf pour sauté moyen'
  EXTRA: 'Poulet pour sauté moyen'
  EXTRA: 'Porc pour sauté moyen'
```

### maxi_20260212_page4

GT: 25, Extracted: 23, Matched: 1

```
  MISSING: 'Côtes de dos de porc Olymel frais, emballage sous-vide'
  MISSING: 'Boeuf à ragoût désossé'
  MISSING: 'Ailes de poulet séparées ou hauts de cuisse désossés'
  Quantity: 'Viande chevaline hachée extra-maigre Richelieu' GT='450 g' EXT='100 g'
  Price: 'Viande chevaline hachée extra-maigre Richelieu' GT=7.0 EXT=6.0
  MISSING: 'Agneau d'Australie haché maigre frais'
  MISSING: 'Bologne Lafleur certaines variétés'
  MISSING: 'Saucisses géantes Montpak certaines variétés surgelées'
  MISSING: 'Pâté St-Hubert certaines variétés surgelé'
  MISSING: 'Filets de poissons SeaQuest ou saumon fumé coho Maski'
  MISSING: 'Cubes pour tartare ou saumon fumé Jonathan Garnier'
  MISSING: 'Crevettes nordiques Bluefish surgelées'
  MISSING: 'Cretons Norel ou pâté La Belle Bretagne certaines variétés'
  MISSING: 'Salami Mastro ou prosciutto San Daniele certaines variétés'
  MISSING: 'Charcuteries tranchées PC Splendido ou Marcangelo'
  MISSING: 'Fromage Mini Babybel certaines variétés'
  MISSING: 'Tranches de fromage Ziggy's ou gouda Henri Willig'
  MISSING: 'Barres de fromage PC ou brie ou camembert Agropur'
  MISSING: 'Tofu Unisoya certaines variétés'
  MISSING: 'Hummus Fontaine Santé certaines variétés'
  MISSING: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés Jonathan Garnier'
  MISSING: 'Trousse solution repas O'Solo Mio certaines variétés'
  MISSING: 'Pain de seigle Natural Bakery'
  MISSING: 'Charcuteries tranchées ou cretons Gaspésien certaines variétés'
  MISSING: 'Saucisses fumées sans nom certaines variétés'
  MISSING: 'Boeuf haché extra-maigre frais'
  EXTRA: 'cítrico de dos de porc'
  EXTRA: 'salsa de pualat alquenes'
  EXTRA: 'mando chocolate bache'
  EXTRA: 'cigarría chocolate bache'
  EXTRA: 'agarreo chocolate bache'
  EXTRA: 'capricorn griantes'
  EXTRA: 'piblé 10-9x6m²'
  EXTRA: 'Nuria de polímeros'
  EXTRA: 'calam paraí tartana'
  EXTRA: 'cremófilos nordiques'
  EXTRA: 'cretiera farral en'
  EXTRA: 'calamí Mastro'
  EXTRA: 'charcuterías tranchiles'
  EXTRA: 'fromage Mini Butiplad'
  EXTRA: 'tranchís de fromage'
  EXTRA: 'burren de fromage PC®'
  EXTRA: 'tofu'
  EXTRA: 'morcana alcorton'
  EXTRA: 'brin con limón'
  EXTRA: 'brin con limón'
  EXTRA: 'pairs de neigle'
  EXTRA: 'charcuterías tranchiles'
```

### metro_20260212_page6

GT: 19, Extracted: 24, Matched: 0

```
  MISSING: 'Bière Michelob Ultra Zero ou Corona Cero'
  MISSING: 'Bière Labatt, Bud Light ou Budweiser'
  MISSING: 'Bière Corona Extra ou Stella Artois'
  MISSING: 'Boisson de malt SVNS Hard'
  MISSING: 'Bière Archibald ou Goose Island'
  MISSING: 'Eau vitaminée Glaceau'
  MISSING: 'Boisson sportive Bodyarmor'
  MISSING: 'Boisson protéinée Core Power'
  MISSING: 'Coke ou Sprite mini canettes'
  MISSING: 'Coke ou Sprite'
  MISSING: 'Yogourt grec Liberté extra crémeux ou protéines'
  MISSING: 'Yogourt grec Liberté Nature'
  MISSING: 'Yogourt Méditerranée Liberté'
  MISSING: 'Yogourt Source 0% Yoplait'
  MISSING: 'Détergent pour la vaisselle Dawn'
  MISSING: 'Essuie-tout Bounty'
  MISSING: 'Pastilles pour lave-vaisselle Cascade'
  MISSING: 'Détergent pour la lessive Tide'
  MISSING: 'Détergent pour la lessive Gain ou assouplissant Downy'
  EXTRA: 'Lait 2% IGA'
  EXTRA: 'Lait 3,25% IGA'
  EXTRA: 'Lait 1% IGA'
  EXTRA: 'Lait 0% IGA'
  EXTRA: 'Lait 2% IGA'
  EXTRA: 'Lait 3,25% IGA'
  EXTRA: 'Lait 1% IGA'
  EXTRA: 'Lait 0% IGA'
  EXTRA: 'Lait 2% IGA'
  EXTRA: 'Lait 3,25% IGA'
  EXTRA: 'Lait 1% IGA'
  EXTRA: 'Lait 0% IGA'
  EXTRA: 'Lait 2% IGA'
  EXTRA: 'Lait 3,25% IGA'
  EXTRA: 'Lait 1% IGA'
  EXTRA: 'Lait 0% IGA'
  EXTRA: 'Lait 2% IGA'
  EXTRA: 'Lait 3,25% IGA'
  EXTRA: 'Lait 1% IGA'
  EXTRA: 'Lait 0% IGA'
  EXTRA: 'Lait 2% IGA'
  EXTRA: 'Lait 3,25% IGA'
  EXTRA: 'Lait 1% IGA'
  EXTRA: 'Lait 0% IGA'
```

### provigo_20260212_page4

GT: 21, Extracted: 5, Matched: 0

```
  MISSING: 'Boeuf haché maigre Québec'
  MISSING: 'Rôti d'intérieur de ronde provenant de boeuf'
  MISSING: 'Boulettes de boeuf moyennes'
  MISSING: 'Poulet haché ou haché de dinde PC'
  MISSING: 'Filets de poitrine de poulet'
  MISSING: 'Saucisses de porc PC certaines variétés'
  MISSING: 'Saucisses fumées Hygrade certaines variétés'
  MISSING: 'Poulet Général Tao ou rouleaux de printemps Kim Lam'
  MISSING: 'Piments jalapeños farcis bardés de bacon ou friands à la saucisse de porc PC'
  MISSING: 'Huîtres cocktail fraîches'
  MISSING: 'Rondelles de calamar SeaQuest non-cuites surgelées'
  MISSING: 'Tartare de saumon Grizzly ou bisque au homard PC'
  MISSING: 'Croissants ou pâtisseries tout beurre'
  MISSING: 'Pain cannelle et raisins ou croissants au chocolat'
  MISSING: 'Petits gâteaux Délices du Marché'
  MISSING: 'Carrés Délices du Marché'
  MISSING: 'Roti Santosh nature ou blé entier'
  MISSING: 'Pain ou bagels Country Harvest certaines variétés'
  MISSING: 'Roses de l'Équateur PC'
  MISSING: 'Tulipes'
  MISSING: 'Orchidées de la Saint-Valentin dans une boîte-cadeau'
  EXTRA: 'BIBEUFFAUCHE'
  EXTRA: 'BOUCHER SUGGEST'
  EXTRA: 'BAUCHGRIß'
  EXTRA: 'TARTARI DE BAUDRON'
  EXTRA: 'CROUPS'
```

### superc_20260212_page3

GT: 23, Extracted: 0, Matched: 0

```
  MISSING: 'Poires Rocha'
  MISSING: 'Tomates raisins de serre'
  MISSING: 'Framboises ou bleuets ou cerises de terre'
  MISSING: 'Poivrons rouges, orange ou jaunes de serre'
  MISSING: 'Raisins rouges ou verts sans pépins'
  MISSING: 'Mélange de salade Attitude'
  MISSING: 'Salade Attitude'
  MISSING: 'Très grosse papaye'
  MISSING: 'Mini melon d'eau sans pépins'
  MISSING: 'Radis en feuilles ou oignons verts'
  MISSING: 'Épinards'
  MISSING: 'Pommes Cortland ou McIntosh'
  MISSING: 'Kiwis jaunes sucrés SunGold'
  MISSING: 'Carottes nantaises douces'
  MISSING: 'Mini concombres'
  MISSING: 'Pêches ou nectarines'
  MISSING: 'Prunes noires'
  MISSING: 'Panais'
  MISSING: 'Asperges'
  MISSING: 'Céleri'
  MISSING: 'Fines herbes'
  MISSING: 'Haricots français verts'
  MISSING: 'Pommes de terre à chair jaune'
```

## Cost Comparison (projected for 692 pages)

| Approach | Cost per page | Total (692 pages) |
|----------|--------------|-------------------|
| GPT-5.2 VLM (6-step, multi-temp) | ~$2.50 | ~$1,700 |
| Mistral OCR 3 + Small (2-step) | ~$0.003 | ~$2.10 |
| **Savings** | | **~800x cheaper** |
