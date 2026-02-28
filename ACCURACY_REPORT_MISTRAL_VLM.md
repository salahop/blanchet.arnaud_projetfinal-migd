# Mistral VLM Benchmark — Grocery Flyer Extraction

**Date**: 2026-02-27
**Approach**: Direct image-to-JSON extraction (single VLM call per page)
**Flyers**: 20260212 (6 retailers, 1 page each)

## Model Comparison

| Metric | GPT-5.2 | Pixtral Large | Mistral Large 3 |
|--------|---------|---------------|-----------------|
| Name Recall | **94.3%** | 29.8% (-64.5pp) | 57.4% (-36.9pp) |
| Name Precision | **86.4%** | 33.6% (-52.8pp) | 60.0% (-26.4pp) |
| Origins | **85.7%** | 20.0% (-65.7pp) | 53.8% (-31.9pp) |
| Quantities | **91.0%** | 54.8% (-36.2pp) | 44.4% (-46.6pp) |
| Sale Prices | **96.2%** | 81.0% (-15.2pp) | 86.4% (-9.8pp) |
| Regular Prices | **85.7%** | 0.0% (-85.7pp) | 2.3% (-83.4pp) |

## Cost Comparison

| Model | Input $/1M | Output $/1M | Estimated cost for 692 pages |
|-------|-----------|------------|------------------------------|
| GPT-5.2 (6-step pipeline) | $1.75 | $14.00 | ~$1,700 |
| Pixtral Large (single-shot) | $2.00 | $6.00 | ~$200-400 |
| Mistral Large 3 (single-shot) | $0.50 | $1.50 | ~$50-100 |

*Note: GPT-5.2 cost includes 6 steps × multi-temperature × self-correction. Mistral models tested with a single-shot extraction (no multi-step pipeline). If a Mistral model shows promising accuracy, implementing the full 6-step pipeline could improve results further.*

## Pixtral Large — Detailed Results

### Accuracy by Retailer

| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Reg Prices |
|----------|------|-------------|---------|------------|-------------|------------|
| Adonis | adonis_20260212_page3 | 58.1% | 5.6% | 55.6% | 88.9% | 0.0% |
| Iga | iga_20260212_page5 | 18.2% | 100.0% | 75.0% | 50.0% | 0.0% |
| Maxi | maxi_20260212_page4 | 0.0% | N/A | N/A | N/A | N/A |
| Metro | metro_20260212_page6 | 21.1% | 100.0% | 75.0% | 75.0% | 0.0% |
| Provigo | provigo_20260212_page4 | 19.0% | 100.0% | 75.0% | 100.0% | N/A |
| Superc | superc_20260212_page3 | 52.2% | 0.0% | 33.3% | 75.0% | 0.0% |

### Errors

**adonis_20260212_page3** — GT: 31, Ext: 32, Matched: 18
```
  Origin: 'Aubergines' GT='États-Unis, Mexique' EXT='None'
  Reg: 'Aubergines' GT=2.99 EXT=2.79
  Origin: 'Courgettes baladi' GT='Mexique, États-Unis' EXT='None'
  Reg: 'Courgettes baladi' GT=2.99 EXT=2.79
  Origin: 'Tomates rouges en grappes' GT='Canada, États-Unis, Mexique' EXT='None'
  Reg: 'Tomates rouges en grappes' GT=2.99 EXT=3.49
  MISSING: 'Concombres libanais'
  MISSING: 'Avocats'
  Origin: 'Oranges' GT='Afrique du Sud, Égypte' EXT='None'
  Qty: 'Oranges' GT='3 lb' EXT='2 lb'
  Reg: 'Oranges' GT=5.99 EXT=None
  Origin: 'Citrons' GT='États-Unis' EXT='None'
  Price: 'Citrons' GT=0.4 EXT=0.99
  Reg: 'Citrons' GT=0.99 EXT=None
  Origin: 'Clémentines avec feuilles' GT='Espagne' EXT='None'
  Qty: 'Clémentines avec feuilles' GT='1 lb' EXT='2 lb'
  Reg: 'Clémentines avec feuilles' GT=4.99 EXT=None
  Qty: 'Laitues coeurs de romaine' GT='3 unités' EXT='1 unité'
  Reg: 'Laitues coeurs de romaine' GT=6.99 EXT=None
  MISSING: 'Chou vert plat'
  Origin: 'Oignons verts' GT='États-Unis, Mexique' EXT='None'
  Reg: 'Oignons verts' GT=1.99 EXT=None
  Origin: 'Oignons jaunes' GT='Québec' EXT='None'
  Qty: 'Oignons jaunes' GT='5 lb' EXT='3 lb'
  Reg: 'Oignons jaunes' GT=4.99 EXT=None
  MISSING: 'Kiwis en panier'
  Origin: 'Persil italien ou frisé' GT='Mexique' EXT='None'
  Reg: 'Persil italien ou frisé' GT=1.99 EXT=None
  Origin: 'Menthe' GT='Mexique' EXT='None'
  Reg: 'Menthe' GT=1.79 EXT=None
  MISSING: 'Pommes de terre jaunes, russets ou rouges'
  Origin: 'Asperges' GT='Mexique, Pérou' EXT='None'
  Qty: 'Asperges' GT='325 g' EXT='1 lb'
  Reg: 'Asperges' GT=6.99 EXT=None
  Origin: 'Poivrons rouges, oranges, jaunes' GT='Mexique, Honduras' EXT='None'
  Reg: 'Poivrons rouges, oranges, jaunes' GT=5.49 EXT=None
  Origin: 'Raisins rouges, verts, noirs sans pépins' GT='Afrique du Sud' EXT='None'
  Reg: 'Raisins rouges, verts, noirs sans pépins' GT=5.99 EXT=None
  MISSING: 'Gourganes'
  MISSING: 'Pêches et nectarines'
  MISSING: 'Oranges Cara cara, sanguine ou tangelo minneola'
  Origin: 'Cantaloup' GT='Guatemala, Honduras' EXT='None'
  Reg: 'Cantaloup' GT=5.99 EXT=None
  MISSING: 'Pommes Granny Smith, Cripps Pink et rouges délicieuses'
  MISSING: 'Poires Bartlett, Bosc ou rouges'
  MISSING: 'Ananas entier ou décortiqué'
  MISSING: 'Radis ou chou frisé'
  Origin: 'Anis ou oignons rouges' GT='Québec, États-Unis, Mexique' EXT='None'
  Qty: 'Anis ou oignons rouges' GT='3 lb' EXT='2 lb'
  Reg: 'Anis ou oignons rouges' GT=3.99 EXT=None
  Origin: 'Champignons blancs' GT='Canada' EXT='None'
  Qty: 'Champignons blancs' GT='227 g' EXT='12 unités'
  Price: 'Champignons blancs' GT=2.5 EXT=2.59
  Reg: 'Champignons blancs' GT=3.99 EXT=None
  MISSING: 'Salades Folia ou Dole'
  Origin: 'Fraises' GT='États-Unis, Mexique' EXT='None'
  Qty: 'Fraises' GT='454 g' EXT='1 pint'
  Reg: 'Fraises' GT=6.99 EXT=None
  EXTRA: 'Haricots verts'
  EXTRA: 'Brocoli'
  EXTRA: 'Laitue iceberg'
  EXTRA: 'Pommes de terre Yukon Gold'
  EXTRA: 'Brocoli râpé'
  EXTRA: 'Raisins sans pépins'
  EXTRA: 'Poivrons verts'
  EXTRA: 'Pommes McIntosh'
  EXTRA: 'Oranges navel'
  EXTRA: 'Poires'
  EXTRA: 'Pommes Granny Smith'
  EXTRA: 'Radis'
  EXTRA: 'Betteraves rouges'
  EXTRA: 'Yogourt grec'
```

**iga_20260212_page5** — GT: 22, Ext: 20, Matched: 4
```
  MISSING: 'Pommes de terre rissolées au bacon fumé'
  MISSING: 'Tourtière du Lac-Saint-Jean surgelée'
  MISSING: 'Soupes à l'oignon ou parmesan Bâton Rouge'
  Reg: 'Soupe Miso Udon surgelée' GT=8.99 EXT=None
  MISSING: 'Boulettes de viande Stefano prêtes à cuire fraîches'
  MISSING: 'Côtes de dos de porc frais'
  Price: 'Saucisses cocktail fumées' GT=3.49 EXT=10.0
  Reg: 'Saucisses cocktail fumées' GT=5.99 EXT=None
  MISSING: 'Saucisses à base de plantes Beyond Sausage'
  MISSING: 'Viande Fumée Tranchées Lévitts'
  MISSING: 'Bacon tranché Mère Michel'
  MISSING: 'Jambon fumé Olymel'
  MISSING: 'Bologne Lafleur ou Olymel'
  MISSING: 'Combo de saucisses fraîches Lafleur'
  MISSING: 'Jambon fumé Lafleur'
  MISSING: 'Poitrines de poulet frais désossées Maple Leaf'
  MISSING: 'Poulet entier Maple Leaf'
  MISSING: 'Hauts de cuisse de poulet désossés frais'
  Price: 'Dinde ou poulet haché extra maigre' GT=8.49 EXT=4.49
  Qty: 'Magret de canard frais' GT='1 lb' EXT='175 g'
  MISSING: 'Terrine, Confit, Gelé ou Pâté'
  MISSING: 'Demi-canard confit'
  MISSING: 'Foie gras de canard'
  EXTRA: 'DuBreton Smoked Bacon'
  EXTRA: 'Le Moulin de Saint-Laurent Lasagne à la bolognaise'
  EXTRA: 'Stefano Classique'
  EXTRA: 'Rosette de Lyon'
  EXTRA: 'Beyond Sausage Brat Original'
  EXTRA: 'Levitts Smoked Meat'
  EXTRA: 'Bacon fumé'
  EXTRA: 'Olymel Jambon cuit'
  EXTRA: 'LaFleur Bologne'
  EXTRA: 'Schneiders Saucisses à hot-dog'
  EXTRA: 'Schneiders Bacon'
  EXTRA: 'Saucisses à hot-dog'
  EXTRA: 'Porc haché maigre'
  EXTRA: 'Canard du Québec Terrine de canard'
  EXTRA: 'Canard du Québec Canard entier'
  EXTRA: 'Canard du Québec Poitrine de canard'
```

**maxi_20260212_page4** — GT: 25, Ext: 0, Matched: 0
```
  MISSING: 'Côtes de dos de porc Olymel frais, emballage sous-vide'
  MISSING: 'Boeuf à ragoût désossé'
  MISSING: 'Ailes de poulet séparées ou hauts de cuisse désossés'
  MISSING: 'Viande chevaline hachée extra-maigre Richelieu'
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
```

**metro_20260212_page6** — GT: 19, Ext: 24, Matched: 4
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
  Reg: 'Yogourt grec Liberté Nature' GT=9.99 EXT=None
  Qty: 'Yogourt Méditerranée Liberté' GT='900 g' EXT='500g'
  Reg: 'Yogourt Méditerranée Liberté' GT=8.99 EXT=None
  MISSING: 'Yogourt Source 0% Yoplait'
  MISSING: 'Détergent pour la vaisselle Dawn'
  Reg: 'Essuie-tout Bounty' GT=18.29 EXT=None
  Price: 'Pastilles pour lave-vaisselle Cascade' GT=19.99 EXT=9.99
  Reg: 'Pastilles pour lave-vaisselle Cascade' GT=27.99 EXT=None
  MISSING: 'Détergent pour la lessive Tide'
  MISSING: 'Détergent pour la lessive Gain ou assouplissant Downy'
  EXTRA: 'Labatt 50'
  EXTRA: 'Corona Extra'
  EXTRA: 'Corona Extra Zero'
  EXTRA: 'Bud Light'
  EXTRA: 'Budweiser'
  EXTRA: 'Stella Artois'
  EXTRA: 'SVEDKA Vodka'
  EXTRA: 'Sauce Alfredo'
  EXTRA: 'Vitamin Water'
  EXTRA: 'BodyArmor'
  EXTRA: 'Core Organic'
  EXTRA: 'Coca-Cola Mini'
  EXTRA: 'Coca-Cola Zero'
  EXTRA: 'Canada Dry Gingembre'
  EXTRA: 'Yoplait Liberté 0%'
  EXTRA: 'Yoplait Source'
  EXTRA: 'Tide Lessive Liquide'
  EXTRA: 'Downy Assouplissant'
  EXTRA: 'Charmin Papier Toilette'
  EXTRA: 'Tide Pods'
```

**provigo_20260212_page4** — GT: 21, Ext: 26, Matched: 4
```
  MISSING: 'Rôti d'intérieur de ronde provenant de boeuf'
  MISSING: 'Boulettes de boeuf moyennes'
  MISSING: 'Poulet haché ou haché de dinde PC'
  MISSING: 'Saucisses de porc PC certaines variétés'
  MISSING: 'Saucisses fumées Hygrade certaines variétés'
  MISSING: 'Poulet Général Tao ou rouleaux de printemps Kim Lam'
  MISSING: 'Piments jalapeños farcis bardés de bacon ou friands à la saucisse de porc PC'
  MISSING: 'Rondelles de calamar SeaQuest non-cuites surgelées'
  MISSING: 'Tartare de saumon Grizzly ou bisque au homard PC'
  MISSING: 'Croissants ou pâtisseries tout beurre'
  MISSING: 'Pain cannelle et raisins ou croissants au chocolat'
  MISSING: 'Petits gâteaux Délices du Marché'
  MISSING: 'Carrés Délices du Marché'
  MISSING: 'Roti Santosh nature ou blé entier'
  MISSING: 'Pain ou bagels Country Harvest certaines variétés'
  MISSING: 'Roses de l'Équateur PC'
  Qty: 'Tulipes' GT='douzaine' EXT='10 tiges'
  MISSING: 'Orchidées de la Saint-Valentin dans une boîte-cadeau'
  EXTRA: 'Côtes levées de dos sans os'
  EXTRA: 'Saucisses italiennes douces'
  EXTRA: 'Porc haché maigre'
  EXTRA: 'Saucisses à hot-dog'
  EXTRA: 'Saucisses à déjeuner'
  EXTRA: 'Poulet tandoori'
  EXTRA: 'Poulet général Tao'
  EXTRA: 'Poulet aux arachides'
  EXTRA: 'Poulet jalfrezi'
  EXTRA: 'Poulet tikka masala'
  EXTRA: 'Poulet butter chicken'
  EXTRA: 'Poulet shawarma'
  EXTRA: 'Poulet souvlaki'
  EXTRA: 'Filets de sole'
  EXTRA: 'Tartare de saumon'
  EXTRA: 'Croissants'
  EXTRA: 'Pain aux raisins'
  EXTRA: 'Pain aux bananes'
  EXTRA: 'Mélange de noix'
  EXTRA: 'Fromage cheddar'
  EXTRA: 'Roses'
  EXTRA: 'Rosé'
```

**superc_20260212_page3** — GT: 23, Ext: 23, Matched: 12
```
  Origin: 'Poires Rocha' GT='Portugal' EXT='None'
  Qty: 'Poires Rocha' GT='2.5 lb' EXT='unité'
  Reg: 'Poires Rocha' GT=6.99 EXT=None
  Origin: 'Tomates raisins de serre' GT='Mexique' EXT='None'
  Qty: 'Tomates raisins de serre' GT='283 g' EXT='454 g'
  Reg: 'Tomates raisins de serre' GT=4.99 EXT=None
  MISSING: 'Framboises ou bleuets ou cerises de terre'
  Origin: 'Poivrons rouges, orange ou jaunes de serre' GT='Mexique, Honduras' EXT='None'
  Qty: 'Poivrons rouges, orange ou jaunes de serre' GT='1 lb' EXT='unité'
  Reg: 'Poivrons rouges, orange ou jaunes de serre' GT=5.99 EXT=None
  Origin: 'Raisins rouges ou verts sans pépins' GT='Afrique du Sud' EXT='None'
  Reg: 'Raisins rouges ou verts sans pépins' GT=3.99 EXT=None
  Qty: 'Mélange de salade Attitude' GT='142 g' EXT='340 g'
  Reg: 'Mélange de salade Attitude' GT=5.99 EXT=3.99
  MISSING: 'Salade Attitude'
  MISSING: 'Très grosse papaye'
  MISSING: 'Mini melon d'eau sans pépins'
  MISSING: 'Radis en feuilles ou oignons verts'
  Origin: 'Épinards' GT='Mexique' EXT='None'
  Price: 'Épinards' GT=1.79 EXT=4.99
  Reg: 'Épinards' GT=2.49 EXT=None
  MISSING: 'Pommes Cortland ou McIntosh'
  MISSING: 'Kiwis jaunes sucrés SunGold'
  Origin: 'Carottes nantaises douces' GT='Québec ou Mexique' EXT='None'
  Qty: 'Carottes nantaises douces' GT='454g' EXT='2 lb'
  Reg: 'Carottes nantaises douces' GT=3.99 EXT=None
  MISSING: 'Mini concombres'
  Origin: 'Pêches ou nectarines' GT='Chili' EXT='None'
  Qty: 'Pêches ou nectarines' GT='2 lb' EXT='1 lb'
  Price: 'Pêches ou nectarines' GT=5.99 EXT=1.79
  Reg: 'Pêches ou nectarines' GT=7.99 EXT=None
  Origin: 'Prunes noires' GT='Chili' EXT='None'
  Qty: 'Prunes noires' GT='2 lb' EXT='1 lb'
  Reg: 'Prunes noires' GT=6.99 EXT=None
  MISSING: 'Panais'
  MISSING: 'Asperges'
  Origin: 'Céleri' GT='États-Unis ou Mexique' EXT='None'
  Price: 'Céleri' GT=3.49 EXT=3.99
  Reg: 'Céleri' GT=4.49 EXT=None
  MISSING: 'Fines herbes'
  Origin: 'Haricots français verts' GT='Mexique ou Guatemala' EXT='None'
  Qty: 'Haricots français verts' GT='400g' EXT='1 lb'
  Reg: 'Haricots français verts' GT=5.99 EXT=None
  Origin: 'Pommes de terre à chair jaune' GT='Québec' EXT='None'
  Reg: 'Pommes de terre à chair jaune' GT=6.99 EXT=None
  EXTRA: 'Framboises'
  EXTRA: 'Chopine de bleuets'
  EXTRA: 'Mélange de légumes bio Attitude'
  EXTRA: 'Papaye'
  EXTRA: 'Melon d'eau'
  EXTRA: 'Bok choy'
  EXTRA: 'Pommes Royal Gala du Québec'
  EXTRA: 'Pommes Honeycrisp du Québec'
  EXTRA: 'Céleri bio'
  EXTRA: 'Pommes McIntosh du Québec'
  EXTRA: 'Carottes nantaises'
```

## Mistral Large 3 — Detailed Results

### Accuracy by Retailer

| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Reg Prices |
|----------|------|-------------|---------|------------|-------------|------------|
| Adonis | adonis_20260212_page3 | 0.0% | N/A | N/A | N/A | N/A |
| Iga | iga_20260212_page5 | 72.7% | 100.0% | 37.5% | 81.2% | 0.0% |
| Maxi | maxi_20260212_page4 | 68.0% | 100.0% | 35.3% | 76.5% | N/A |
| Metro | metro_20260212_page6 | 89.5% | 0.0% | 47.1% | 94.1% | 5.9% |
| Provigo | provigo_20260212_page4 | 61.9% | 100.0% | 61.5% | 92.3% | N/A |
| Superc | superc_20260212_page3 | 78.3% | 18.8% | 44.4% | 88.9% | 0.0% |

### Errors

**adonis_20260212_page3** — GT: 31, Ext: 0, Matched: 0
```
  MISSING: 'Aubergines'
  MISSING: 'Courgettes baladi'
  MISSING: 'Tomates rouges en grappes'
  MISSING: 'Concombres libanais'
  MISSING: 'Avocats'
  MISSING: 'Oranges'
  MISSING: 'Citrons'
  MISSING: 'Clémentines avec feuilles'
  MISSING: 'Laitues coeurs de romaine'
  MISSING: 'Chou vert plat'
  MISSING: 'Oignons verts'
  MISSING: 'Oignons jaunes'
  MISSING: 'Kiwis en panier'
  MISSING: 'Persil italien ou frisé'
  MISSING: 'Menthe'
  MISSING: 'Pommes de terre jaunes, russets ou rouges'
  MISSING: 'Asperges'
  MISSING: 'Poivrons rouges, oranges, jaunes'
  MISSING: 'Raisins rouges, verts, noirs sans pépins'
  MISSING: 'Gourganes'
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
```

**iga_20260212_page5** — GT: 22, Ext: 24, Matched: 16
```
  Qty: 'Pommes de terre rissolées au bacon fumé' GT='1 kg' EXT='1.8 kg'
  Reg: 'Tourtière du Lac-Saint-Jean surgelée' GT=32.99 EXT=None
  MISSING: 'Soupes à l'oignon ou parmesan Bâton Rouge'
  Reg: 'Soupe Miso Udon surgelée' GT=8.99 EXT=None
  Qty: 'Boulettes de viande Stefano prêtes à cuire fraîches' GT='450 g' EXT='6 unités'
  Price: 'Boulettes de viande Stefano prêtes à cuire fraîches' GT=8.99 EXT=9.99
  Reg: 'Boulettes de viande Stefano prêtes à cuire fraîches' GT=10.99 EXT=8.99
  Reg: 'Côtes de dos de porc frais' GT=17.99 EXT=None
  Price: 'Saucisses cocktail fumées' GT=3.49 EXT=9.99
  Reg: 'Saucisses cocktail fumées' GT=5.99 EXT=None
  Qty: 'Saucisses à base de plantes Beyond Sausage' GT='400g' EXT='340 g'
  Price: 'Saucisses à base de plantes Beyond Sausage' GT=9.49 EXT=3.49
  Reg: 'Saucisses à base de plantes Beyond Sausage' GT=11.99 EXT=None
  MISSING: 'Viande Fumée Tranchées Lévitts'
  Qty: 'Bacon tranché Mère Michel' GT='375 g' EXT='225 g'
  Reg: 'Bacon tranché Mère Michel' GT=7.99 EXT=None
  Qty: 'Jambon fumé Olymel' GT='100 g' EXT='510 g'
  MISSING: 'Bologne Lafleur ou Olymel'
  MISSING: 'Combo de saucisses fraîches Lafleur'
  Qty: 'Jambon fumé Lafleur' GT='550g' EXT='500 g'
  Reg: 'Jambon fumé Lafleur' GT=13.99 EXT=None
  Qty: 'Poitrines de poulet frais désossées Maple Leaf' GT='1 lb' EXT='1.13 kg / lb'
  MISSING: 'Poulet entier Maple Leaf'
  Qty: 'Hauts de cuisse de poulet désossés frais' GT='1 lb' EXT='lb'
  Qty: 'Magret de canard frais' GT='1 lb' EXT='lb'
  MISSING: 'Terrine, Confit, Gelé ou Pâté'
  Reg: 'Demi-canard confit' GT=32.99 EXT=None
  Qty: 'Foie gras de canard' GT='100g' EXT='125 g'
  Reg: 'Foie gras de canard' GT=23.99 EXT=None
  EXTRA: 'Smoked Bacon Hash Browns'
  EXTRA: 'Beyond Sausage Saucisses à base de plantes'
  EXTRA: 'Levitts Smoked Meat Tranché'
  EXTRA: 'Bologne'
  EXTRA: 'Dinde ou poulet entier frais sans antibiotiques'
  EXTRA: 'Terrine de canard'
  EXTRA: '2 French Onion Soups'
  EXTRA: 'Bâtonnets de mozzarella panés'
```

**maxi_20260212_page4** — GT: 25, Ext: 32, Matched: 17
```
  MISSING: 'Côtes de dos de porc Olymel frais, emballage sous-vide'
  Qty: 'Ailes de poulet séparées ou hauts de cuisse désossés' GT='720 g' EXT='1.36 kg en moyenne'
  Qty: 'Agneau d'Australie haché maigre frais' GT='2x700g' EXT='1 lb'
  MISSING: 'Saucisses géantes Montpak certaines variétés surgelées'
  MISSING: 'Pâté St-Hubert certaines variétés surgelé'
  Qty: 'Filets de poissons SeaQuest ou saumon fumé coho Maski' GT='400 g' EXT='150 g'
  Price: 'Crevettes nordiques Bluefish surgelées' GT=11.88 EXT=8.99
  Qty: 'Cretons Norel ou pâté La Belle Bretagne certaines variétés' GT='150 g' EXT='470 g'
  Qty: 'Charcuteries tranchées PC Splendido ou Marcangelo' GT='150-200 g' EXT='200 g'
  Qty: 'Fromage Mini Babybel certaines variétés' GT='102-120 g' EXT='160 g'
  MISSING: 'Tranches de fromage Ziggy's ou gouda Henri Willig'
  MISSING: 'Barres de fromage PC ou brie ou camembert Agropur'
  MISSING: 'Tofu Unisoya certaines variétés'
  Qty: 'Hummus Fontaine Santé certaines variétés' GT='454 g' EXT='227 g'
  Price: 'Hummus Fontaine Santé certaines variétés' GT=5.0 EXT=3.0
  Qty: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés Jonathan Garnier' GT='350-360 g' EXT='225 g'
  Price: 'Tartinades de salade Plaisirs Gastronomiques ou plats cuisinés Jonathan Garnier' GT=8.0 EXT=5.0
  MISSING: 'Trousse solution repas O'Solo Mio certaines variétés'
  Qty: 'Pain de seigle Natural Bakery' GT='500 g' EXT='600 g'
  MISSING: 'Charcuteries tranchées ou cretons Gaspésien certaines variétés'
  Qty: 'Saucisses fumées sans nom certaines variétés' GT='900 g' EXT='12 unités'
  Price: 'Saucisses fumées sans nom certaines variétés' GT=7.5 EXT=7.0
  Qty: 'Boeuf haché extra-maigre frais' GT='450 g' EXT='1 lb'
  EXTRA: 'Côtes de dos de porc extra cyclindrique'
  EXTRA: 'Boeuf haché maigre ou mi-maigre'
  EXTRA: 'Agneau d'Australie, longe en tranches, fresh'
  EXTRA: 'Saucisses piquantes Marcangelo'
  EXTRA: 'Crevettes nordiques'
  EXTRA: 'Fromage et d'ici original'
  EXTRA: 'Tranches de fromage'
  EXTRA: 'Suisses Zigg-Zagg'
  EXTRA: 'Barres de fromage PC'
  EXTRA: 'Tofu nature Sunrise'
  EXTRA: 'Jonathan Garnier noix mélangées grillées'
  EXTRA: 'Mousse solution repas'
  EXTRA: 'Natural Bakery pain de blé entier'
  EXTRA: 'Charcuteries tranchées'
  EXTRA: 'Saucisses fumées'
```

**metro_20260212_page6** — GT: 19, Ext: 30, Matched: 17
```
  Qty: 'Bière Michelob Ultra Zero ou Corona Cero' GT='12x355ml' EXT='6x355 ml'
  Reg: 'Bière Michelob Ultra Zero ou Corona Cero' GT=25.69 EXT=None
  Reg: 'Bière Labatt, Bud Light ou Budweiser' GT=23.69 EXT=None
  Qty: 'Bière Corona Extra ou Stella Artois' GT='12x355ml' EXT='6x330 ml'
  Reg: 'Bière Corona Extra ou Stella Artois' GT=25.69 EXT=None
  Qty: 'Boisson de malt SVNS Hard' GT='12x355ml' EXT='4x473 ml'
  Reg: 'Boisson de malt SVNS Hard' GT=25.69 EXT=None
  Origin: 'Bière Archibald ou Goose Island' GT='Québec' EXT='Canada'
  Qty: 'Bière Archibald ou Goose Island' GT='12x355ml' EXT='6x341 ml'
  Reg: 'Bière Archibald ou Goose Island' GT=21.99 EXT=None
  Qty: 'Eau vitaminée Glaceau' GT='591 ml' EXT='500 ml'
  Reg: 'Eau vitaminée Glaceau' GT=3.49 EXT=None
  Qty: 'Boisson sportive Bodyarmor' GT='473ml' EXT='500 ml'
  Reg: 'Boisson sportive Bodyarmor' GT=2.49 EXT=None
  Qty: 'Boisson protéinée Core Power' GT='414ml' EXT='355 ml'
  MISSING: 'Coke ou Sprite mini canettes'
  MISSING: 'Coke ou Sprite'
  Origin: 'Yogourt grec Liberté extra crémeux ou protéines' GT='Québec' EXT='Canada'
  Reg: 'Yogourt grec Liberté extra crémeux ou protéines' GT=8.99 EXT=None
  Origin: 'Yogourt grec Liberté Nature' GT='Québec' EXT='Canada'
  Reg: 'Yogourt grec Liberté Nature' GT=9.99 EXT=None
  Origin: 'Yogourt Méditerranée Liberté' GT='Québec' EXT='Canada'
  Qty: 'Yogourt Méditerranée Liberté' GT='900 g' EXT='4x100 g'
  Reg: 'Yogourt Méditerranée Liberté' GT=8.99 EXT=None
  Origin: 'Yogourt Source 0% Yoplait' GT='Québec' EXT='Canada'
  Qty: 'Yogourt Source 0% Yoplait' GT='650 g' EXT='4x115 g'
  Reg: 'Yogourt Source 0% Yoplait' GT=6.99 EXT=None
  Reg: 'Détergent pour la vaisselle Dawn' GT=6.79 EXT=None
  Reg: 'Essuie-tout Bounty' GT=18.29 EXT=None
  Reg: 'Pastilles pour lave-vaisselle Cascade' GT=27.99 EXT=None
  Price: 'Détergent pour la lessive Tide' GT=22.99 EXT=6.99
  Reg: 'Détergent pour la lessive Tide' GT=29.99 EXT=10.99
  Reg: 'Détergent pour la lessive Gain ou assouplissant Downy' GT=10.49 EXT=14.99
  EXTRA: 'Bière Corona Cero'
  EXTRA: 'Bière Budweiser'
  EXTRA: 'Bière Corona Extra'
  EXTRA: 'Boisson énergisante Syns Hard Seltzers'
  EXTRA: 'Cidre Canada Dry Gingembre'
  EXTRA: 'Coca-Cola Original'
  EXTRA: 'Coca-Cola Zero Sucre'
  EXTRA: 'Soda Gingembre Canada Dry'
  EXTRA: 'Yogourt grec Liberté Crème Sure et Oignon'
  EXTRA: 'Papier hygiénique Charmin'
  EXTRA: 'Barres chocolatées Bounty'
  EXTRA: 'Détergent pour la lessive Tide Hygiénique'
  EXTRA: 'Détergent pour la lessive Tide Original'
```

**provigo_20260212_page4** — GT: 21, Ext: 25, Matched: 13
```
  Price: 'Boeuf haché maigre Québec' GT=16.0 EXT=5.98
  Qty: 'Boulettes de boeuf moyennes' GT='425g' EXT='454 g'
  Qty: 'Poulet haché ou haché de dinde PC' GT='454g' EXT='None'
  Qty: 'Saucisses de porc PC certaines variétés' GT='375-500g' EXT='454 g'
  MISSING: 'Saucisses fumées Hygrade certaines variétés'
  MISSING: 'Poulet Général Tao ou rouleaux de printemps Kim Lam'
  MISSING: 'Huîtres cocktail fraîches'
  Qty: 'Rondelles de calamar SeaQuest non-cuites surgelées' GT='340g' EXT='None'
  MISSING: 'Petits gâteaux Délices du Marché'
  MISSING: 'Roti Santosh nature ou blé entier'
  MISSING: 'Pain ou bagels Country Harvest certaines variétés'
  Qty: 'Roses de l'Équateur PC' GT='douzaine' EXT='10 tiges'
  MISSING: 'Tulipes'
  MISSING: 'Orchidées de la Saint-Valentin dans une boîte-cadeau'
  EXTRA: 'Fumés Hygrade'
  EXTRA: 'Poulet général Tao'
  EXTRA: 'Roulés Rouleaux impériaux'
  EXTRA: 'Saucisse à hot-dog française'
  EXTRA: 'Huîtres coquilles cultivées ou naturelles'
  EXTRA: 'Rondelles de calmar (Calamari Rings)'
  EXTRA: 'Petits pains au lait de la boulangerie'
  EXTRA: 'Roti santosha'
  EXTRA: 'Pain ou bagels assortis'
  EXTRA: 'Country Harvest tout garni'
  EXTRA: 'Tulipes plus d'une douzaine'
  EXTRA: 'Orchidée de la variété Dendrobium'
```

**superc_20260212_page3** — GT: 23, Ext: 24, Matched: 18
```
  Reg: 'Poires Rocha' GT=6.99 EXT=6.59
  Qty: 'Tomates raisins de serre' GT='283 g' EXT='1 lb'
  Reg: 'Tomates raisins de serre' GT=4.99 EXT=None
  MISSING: 'Framboises ou bleuets ou cerises de terre'
  Origin: 'Poivrons rouges, orange ou jaunes de serre' GT='Mexique, Honduras' EXT='Mexique'
  Reg: 'Poivrons rouges, orange ou jaunes de serre' GT=5.99 EXT=None
  Origin: 'Raisins rouges ou verts sans pépins' GT='Afrique du Sud' EXT='États-Unis'
  Reg: 'Raisins rouges ou verts sans pépins' GT=3.99 EXT=None
  Qty: 'Mélange de salade Attitude' GT='142 g' EXT='140 g'
  Price: 'Mélange de salade Attitude' GT=4.49 EXT=3.99
  Reg: 'Mélange de salade Attitude' GT=5.99 EXT=4.49
  Price: 'Salade Attitude' GT=3.99 EXT=4.49
  MISSING: 'Très grosse papaye'
  Origin: 'Mini melon d'eau sans pépins' GT='Guatemala ou Honduras' EXT='États-Unis'
  Reg: 'Mini melon d'eau sans pépins' GT=5.99 EXT=None
  Origin: 'Radis en feuilles ou oignons verts' GT='Mexique' EXT='Québec'
  Reg: 'Radis en feuilles ou oignons verts' GT=1.99 EXT=None
  Origin: 'Épinards' GT='Mexique' EXT='Québec'
  Reg: 'Épinards' GT=2.49 EXT=None
  Origin: 'Pommes Cortland ou McIntosh' GT='Canada' EXT='Québec'
  Qty: 'Pommes Cortland ou McIntosh' GT='4 lb' EXT='sac 4 lb'
  Reg: 'Pommes Cortland ou McIntosh' GT=6.99 EXT=None
  Origin: 'Kiwis jaunes sucrés SunGold' GT='Italie' EXT='None'
  Qty: 'Kiwis jaunes sucrés SunGold' GT='454g' EXT='1 lb'
  Reg: 'Kiwis jaunes sucrés SunGold' GT=6.99 EXT=None
  Origin: 'Carottes nantaises douces' GT='Québec ou Mexique' EXT='Canada'
  Qty: 'Carottes nantaises douces' GT='454g' EXT='sac 1 lb'
  Reg: 'Carottes nantaises douces' GT=3.99 EXT=None
  Origin: 'Mini concombres' GT='Québec' EXT='None'
  Qty: 'Mini concombres' GT='6 unités' EXT='1 lb'
  Reg: 'Mini concombres' GT=4.99 EXT=None
  Origin: 'Pêches ou nectarines' GT='Chili' EXT='États-Unis'
  Qty: 'Pêches ou nectarines' GT='2 lb' EXT='1 lb'
  Reg: 'Pêches ou nectarines' GT=7.99 EXT=None
  Qty: 'Prunes noires' GT='2 lb' EXT='1 lb'
  Reg: 'Prunes noires' GT=6.99 EXT=None
  MISSING: 'Panais'
  MISSING: 'Asperges'
  Origin: 'Céleri' GT='États-Unis ou Mexique' EXT='Québec'
  Reg: 'Céleri' GT=4.49 EXT=None
  MISSING: 'Fines herbes'
  Origin: 'Haricots français verts' GT='Mexique ou Guatemala' EXT='États-Unis'
  Qty: 'Haricots français verts' GT='400g' EXT='1 lb'
  Reg: 'Haricots français verts' GT=5.99 EXT=None
  Origin: 'Pommes de terre à chair jaune' GT='Québec' EXT='Canada'
  Qty: 'Pommes de terre à chair jaune' GT='10 lb' EXT='sac 10 lb'
  Reg: 'Pommes de terre à chair jaune' GT=6.99 EXT=None
  EXTRA: 'Framboises'
  EXTRA: 'Bleuets sauvages'
  EXTRA: 'Papaye'
  EXTRA: 'Fines herbes (Coriandre, Basilic)'
  EXTRA: 'Pommes bio'
  EXTRA: 'Kiwis Zespri SunGold bio'
```
