# Academic Critique: Product Name Normalization Pipeline for Cross-Retailer Grocery Price Comparison

## 1. Executive Summary

The normalization pipeline processes 17,349 products from 60 Quebec grocery flyers across 6 retailers. It achieves 457 cross-retailer matches at 4+ retailers and 133 at all 6 retailers via a two-phase approach: LLM-based normalization (GPT-5.2) followed by deterministic local post-processing (`make_comparable()` + fuzzy grouping). While the engineering is competent, the pipeline suffers from **seven critical quality issues** that undermine the reliability of the price comparison system. Each is documented with specific evidence from the data.

---

## 2. Critical Issue #1: Semantically Destructive Descriptor Stripping

**Severity: CRITICAL — Directly corrupts price comparisons**

The `STRIP_RE` regex list in `make_comparable()` (normalize_outputs.py) strips descriptors that are **product-defining**, not merely cosmetic.

### 1a. The `haché` stripping problem

The pattern `r'\bhach[ée]e?s?\b'` strips "haché" from all products. This collapses **ground meat products into their base animal name**:

| normalized_name | comparable_name | Problem |
|---|---|---|
| `Poulet haché` | `poulet` | Collapsed with whole chicken ($1.97–$25.00) |
| `Dinde hachée` | `dinde` | Collapsed with deli turkey ($3.89) |
| `Boeuf haché` | `boeuf` | Collapsed with smoked beef deli ($2.49) |
| `Veau haché maigre` | `veau maigre` | "Maigre" kept but "haché" stripped |
| `Ail haché` | `ail` | Chopped garlic collapsed with garlic bulbs |
| `Salade hachée` | `salade` | Chopped salad kits collapsed with lettuce |

The `comparable_name = "poulet"` bucket contains 38 products spanning: `Poulet entier` ($1.97), `Poulet haché` ($3.50), `Poulet pané` ($8.99), and `Poulet grillé` ($25.00). A consumer comparing "poulet haché" prices across retailers would see a median distorted by rotisserie chickens and frozen breaded products.

### 1b. The `cru`/`cuit`/`surgelé`/`pané` stripping problem

These strips collapse fundamentally different product forms:

| normalized_name | comparable_name | Effect |
|---|---|---|
| `Crevette crue surgelée` | `crevette` | Raw frozen shrimp |
| `Crevette cuite surgelée` | `crevette` | Cooked frozen shrimp |
| `Crevette panée` | `crevette` | Breaded shrimp |
| `Crevette` | `crevette` | Fresh shrimp |

The `crevette` bucket has 35 products with a 100x price ratio ($0.34 to $34.00). The `crevette blanche` bucket has 29 products with 8 different normalized_names and a 67.6x price ratio. These are not comparable products.

### 1c. The `frit`/`surgelé` confusion

`Légume surgelé` and `Légume en conserve` both map to `légume` — a frozen vegetable bag and a can of vegetables are not substitutable products. `Fruit surgelé` maps to `fruit` alongside fresh fruit platters.

**Academic critique**: The fundamental error is treating preparation method and product form as "non-essential descriptors." In grocery product ontologies (GS1 Global Product Classification, USDA GTIN standards), preparation method (raw/cooked/frozen/canned) is a **first-class attribute** that defines the product category, not a modifier to strip. The approach confuses *brand-level* normalization (removing "Saputo" from "Fromage mozzarella Saputo") with *product-level* collapsing (removing "haché" from "Boeuf haché").

---

## 3. Critical Issue #2: Catastrophic Fuzzy Grouping Merges

**Severity: CRITICAL — Merges semantically distinct products**

The `build_fuzzy_groups()` function uses `SequenceMatcher >= 0.85` within each category to merge similar names. While the `CONFUSABLE_BLACKLIST` catches 6 known bad pairs, the analysis reveals **at least 12 additional false merges** that corrupt the data:

| Raw comparable | Merged into | Sim | Impact |
|---|---|---|---|
| `nourriture pour chien` | `nourriture pour chat` | 0.878 | **Dog food merged with cat food** |
| `pomme de terre rouge` | `pomme de terre russet` | 0.878 | Red potatoes merged with Russet |
| `pomme de terre grelot` | `pomme de terre russet` | 0.857 | Baby potatoes merged with Russet |
| `concombre libanais` | `concombre anglais` | 0.857 | Lebanese cucumber merged with English |
| `filet de poulet` | `aile de poulet` | 0.897 | **Chicken fillet merged with chicken wing** |
| `boeuf mi-maigre` | `boeuf maigre` | 0.889 | Medium-lean merged with lean ground beef |
| `pomme delicieuse jaune` | `pomme delicieuse rouge` | 0.864 | Yellow Delicious merged with Red Delicious |
| `pamplemousse rose` | `pamplemousse rouge` | 0.914 | Pink grapefruit merged with red |
| `salade de chou` | `salade de thon` | 0.857 | **Coleslaw merged with tuna salad** |
| `radis rouge` | `raisin rouge` | 0.870 | **Radish merged with red grape** |
| `côte levée de porc` | `côtelette de porc` | 0.857 | Pork ribs merged with pork chops |
| `rôti de palette de veau` | `rôti de palette de boeuf` | 0.894 | Veal roast merged with beef roast |
| `croustille tostitos` | `croustille doritos` | 0.865 | Tostitos merged with Doritos |
| `fromage fondu` | `fromage à fondue` | 0.897 | Processed cheese merged with fondue cheese |

**Academic critique**: SequenceMatcher is an edit-distance proxy that treats character rearrangements uniformly. It has no semantic awareness. In the product name domain, single-word differences frequently distinguish entirely different products ("chat" vs "chien", "rouge" vs "russet", "filet" vs "aile"). The 0.85 threshold is too permissive for short product names — for a 20-character string, 3 character differences exceed the threshold, but those 3 characters might be the *only* semantically meaningful ones. The literature on product matching (e.g., Kannan et al., 2011; Petrovski & Bizer, 2017) consistently shows that character-level similarity alone is insufficient for product matching and must be combined with attribute-level comparison or embedding-based similarity.

---

## 4. Critical Issue #3: Category Taxonomy Ambiguity and Inconsistency

**Severity: HIGH — Undermines within-category fuzzy grouping**

337 of 4,177 comparable_names (8.1%) have **category inconsistencies** — the same product receives different categories from different flyers or retailers. Since fuzzy grouping operates *within* categories, this means products that should match are separated by category boundaries.

| comparable_name | Categories assigned | Problem |
|---|---|---|
| `pâté` (78 products) | Pâtes, riz et céréales; Charcuterie et fromages; Surgelés; Conserves et prêt-à-manger | "Pâte" (pasta) vs "Pâté" (liver) vs "Pâte farcie surgelée" |
| `aile de poulet` (73 products) | Viandes et volailles; Surgelés; Conserves et prêt-à-manger | Fresh wings vs frozen wings vs prepared wings |
| `saucisse` (69 products) | Charcuterie et fromages; Viandes et volailles; Surgelés | Hot dogs vs fresh sausages vs frozen sausages |
| `beurre d'arachide` (44 products) | Condiments et sauces; Collations et confiseries; Autre; Pâtes, riz et céréales | 4 different categories for peanut butter |
| `bacon` (39 products) | Charcuterie et fromages; Viandes et volailles | Deli bacon vs meat section bacon |
| `fromage à la crème` (39 products) | Produits laitiers et oeufs; Charcuterie et fromages | Cream cheese in 2 categories |

**Academic critique**: The 15-category taxonomy is too coarse and fails to handle the fundamental fresh/frozen/canned/prepared dimension. In established grocery taxonomies (GS1 GPC has 4 hierarchy levels with ~40,000 leaf categories; Nielsen/IRI use ~700 categories), the physical form of the product is a primary classification axis. A faceted classification (e.g., `{protein: "poulet", cut: "aile", preparation: "pané", storage: "surgelé"}`) would be more appropriate than a single category label.

Furthermore, the category inconsistency directly sabotages the fuzzy grouping step. If "Aile de poulet panée" is categorized as "Surgelés" in one flyer and "Viandes et volailles" in another, they will never be compared by `build_fuzzy_groups()`, which only matches within the same category.

---

## 5. Critical Issue #4: Inconsistent Singularization

**Severity: MODERATE — Creates near-miss non-matches**

The LLM prompt explicitly instructs "SINGULIER français: 'Avocat' pas 'Avocats'", yet 573 unique normalized_names still end with a plural 's'. The most frequent:

| Plural normalized_name | Count |
|---|---|
| `Sauce pour pâtes` | 59 |
| `Raisin rouge sans pépins` | 28 |
| `Raisin vert sans pépins` | 27 |
| `Céréales` | 20 |
| `Croustille Ruffles` | 18 |
| `Café en grains` | 17 |
| `Pâtes alimentaires` | 14 |
| `Fromage en tranches` | 13 |

**Academic critique**: Relying on LLM instruction following for a deterministic linguistic operation (singularization) is architecturally unsound. French singularization is a well-solved rule-based problem (e.g., simple regex rules for standard -s/-es/-aux patterns). This should be a deterministic post-processing step, not an LLM responsibility.

---

## 6. Critical Issue #5: GPT vs Mistral Normalization Divergence

**Severity: HIGH for Mistral pipeline — undermines model substitutability claim**

The Mistral pipeline shows 36% name divergence with GPT. Key systematic differences:

### 5a. Accent stripping in Mistral normalized_names

Mistral's brand-stripping post-processing strips French accents: `Crème glacée` → `Creme glacee`. While `make_comparable()` strips accents anyway, this degrades the display quality of `normalized_name` used in the UI.

### 5b. Semantic normalization differences

| Original | GPT normalized | Mistral normalized | Issue |
|---|---|---|---|
| `Crevettes sauvages crues d'Argentine surgelées` | `Crevette crue surgelée` | `Crevettes sauvages surgelées` | Mistral keeps "sauvages", plural |
| `Duo de porc et boeuf haché maigre` | Split: `Boeuf haché` + `Porc haché` | `Viande hachée mixte` | Different splitting decision |
| `Pain Villaggio ou pain POM` | Split: `Pain Villaggio` + `Pain POM` | `Pain` | Mistral loses brand distinction |
| `Côtelettes de longe de porc frais` | `Côtelette de longe de porc` | `Côtelettes de porc` | Mistral drops "longe" |

### 5c. Cross-retailer matching impact

| Metric | GPT-5.2 | Mistral |
|---|---|---|
| At 4+ retailers | 457 | 434 (-5.0%) |
| At 6 retailers | 133 | 136 (+2.3%) |

**Academic critique**: The claim that "Mistral is a near-equivalent cheaper alternative" requires rigorous evaluation. A proper evaluation would measure precision and recall of the matching itself against a gold standard of known product equivalences, not just aggregate counts.

---

## 7. Critical Issue #6: Evaluation Methodology is Circular

**Severity: HIGH (methodological)**

The primary evaluation metric is "cross-retailer matches at 4+/6 retailers." This metric is **intrinsically unable to detect false positives** (products incorrectly merged). The metric only goes up when more products match; it never penalizes incorrect merges:

- `nourriture pour chat` matches at 5 retailers — but includes dog food
- `pomme de terre russet` matches at 6 retailers — but includes red and baby potatoes
- `aile de poulet` matches at 6 retailers — but includes chicken fillets

These false merges **inflate the match count** while **corrupting the price comparison**.

**Academic critique**: Any product matching system requires evaluation on both precision (are matches correct?) and recall (are true matches found?). The current evaluation measures a proxy for recall only. Without a manually annotated gold standard of true cross-retailer product equivalences, it is impossible to assess whether improvements are genuine or merely trading recall for precision. The literature on record linkage and entity resolution (Fellegi & Sunter, 1969; Christen, 2012) unanimously emphasizes the necessity of precision-recall evaluation.

---

## 8. Critical Issue #7: Architectural Design Flaw in Two-Phase Pipeline

**Severity: HIGH (architectural)**

The pipeline's two-phase design creates an information loss bottleneck:

1. **Phase 1 (LLM)**: Produces `normalized_name` with semantic understanding (knows "Poulet haché" and "Poulet entier" are different)
2. **Phase 2 (Local)**: Applies regex stripping that **destroys the semantic distinctions** the LLM preserved

| Phase 1 output (distinction preserved) | Phase 2 output (distinction lost) |
|---|---|
| `Boeuf haché maigre` vs `Boeuf haché mi-maigre` | Both → `boeuf maigre` |
| `Crevette crue surgelée` vs `Crevette cuite surgelée` | Both → `crevette` |
| `Pomme de terre rouge` vs `Pomme de terre Russet` | Both → `pomme de terre russet` (fuzzy) |
| `Nourriture pour chien` vs `Nourriture pour chat` | Both → `nourriture pour chat` (fuzzy) |

**Academic critique**: The architecture assumes that the coarser `comparable_name` is "better for matching" than `normalized_name`, but this assumption is never validated. A superior approach would use the LLM's semantic output directly for matching (e.g., embedding-based similarity of `normalized_name` values) rather than applying a destructive regex pipeline that discards semantic information.

---

## 9. Additional Issues

### 9a. Split product price inheritance

When "Avocats ou oranges" at $2.99 is split, both `Avocat` and `Orange` inherit $2.99. But the original flyer price likely applied to each individually or as a bundle — this ambiguity is never resolved.

### 9b. Quantity normalization absent from matching

Two products with `comparable_name = "poulet"` might be priced per pound vs per kilogram vs per unit. The `parse_quantity()` function in `viz_service.py` handles this at display time, but the normalization pipeline does not incorporate quantity into matching.

### 9c. Frequency-biased canonical selection

In `build_fuzzy_groups()`, canonical names are chosen by frequency — the most common name becomes canonical. This means if Metro lists "pomme de terre russet" more often than other retailers list "pomme de terre rouge", the russet name absorbs the red potato. Canonical choice should be based on semantic generality, not corpus frequency.

---

## 10. Actionable Recommendations (by effort/value)

1. **Remove product-defining descriptors from STRIP_RE** (~30 min): `haché`, `cru`, `cuit`, `surgelé`, `pané`, `frit` should NOT be stripped. Only strip cosmetic descriptors (bio, premium, artisanal).

2. **Expand CONFUSABLE_BLACKLIST** (~15 min): Add the ~12 false merge pairs identified above (chat/chien, rouge/russet, filet/aile, radis/raisin, etc.).

3. **Add deterministic French singularization** (~1 hour): Rule-based post-processing step for -s/-es/-aux patterns after LLM normalization.

4. **Create a gold standard for precision evaluation** (~2-3 hours): Manually annotate 100+ true cross-retailer pairs and 100+ non-pairs. Report precision AND recall.

5. **Raise fuzzy threshold to 0.90+** (~5 min): Reduces false merges at the cost of some legitimate matches.

6. **Validate fuzzy merges with LLM** (~2 hours): Before accepting a merge, verify a sample with a cheap LLM call: "Are 'pomme de terre rouge' and 'pomme de terre russet' the same product?"

7. **Switch to embedding-based matching** (~1 day): Use CamemBERT or similar French model embeddings for semantic similarity instead of character-level SequenceMatcher.
