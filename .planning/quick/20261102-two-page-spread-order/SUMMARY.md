# Two-page recipes on an even + odd spread — analysis and suggested index order

*Recorded 2026-11-02 from a build of the current corpus (`.build/book/book.pptx`, 215 pages).*

## Context

The book's page convention (current `docbuilder`):

- Odd pages = **right-hand**, even pages = **left-hand**.
- Cover and the book-opening blank are unnumbered; the opening blank is page 0
  (even, left); the first front-matter page is **page 1** (odd, right).
- Printed page number = 0-based slide index in the deck.
- Section dividers open on an **odd** (right-hand) page, padded with a blank
  when needed; every divider is followed by an unnumbered blank verso.
- In index mode the DEsserts-order and the recipe order inside each section
  come from the INDEX `.docx` (`data/Recettes/Extra/INDEX RECETTES 1.docx`).

## Why "even + odd" matters physically

A recipe whose first page lands on an **even (left)** page spans
`(even left, odd right)` = **one facing spread** — the whole recipe is visible
with the book lying open.

A recipe starting on an **odd** page spans `(odd, even)` = the **two sides of
the same printed sheet** — the reader must flip a page to see page 2.

## The ordering rule

The first recipe after a section divider always starts on an **odd** page.
From there parity accumulates: a 2-slide recipe starts on an **even (left)**
page iff the recipes **before it in its section use up an odd number of
slides**. So each broken one is fixed by moving **one single-page recipe** to
immediately before it.

## Current result — 19 two-page recipes found

### Already spread-aligned (no action)

| Recipe | Pages |
|---|---|
| Salade verte aux pommes, noix, bacon et érable | 36–37 ✔ |
| Filet de porc au miel et au vinaigre balsamique | 102–103 ✔ |
| Carré à l'érable et aux pacanes | 130–131 ✔ |
| Moka de Noël | 134–135 ✔ |
| Gâteau aux pommes renversé | 146–147 ✔ |
| Pouding chômeur au sirop d'érable | 168–169 ✔ |

### Broken (start on an odd/right page → split across two spreads)

| Recipe | Pages |
|---|---|
| Sauce spaghetti Enfant | 63–64 ✗ |
| Bavettes braisées à la bière et aux oignons pour mijoteuse | 75–76 ✗ |
| Chaudrée de fruits de mer suprême | 87–88 ✗ |
| Pâté au saumon | 91–92 ✗ |
| Porc à la vietnamienne | 105–106 ✗ |
| Ragoût de pattes de cochon et boulettes | 107–108 ✗ |
| Pâté au poulet (le meilleur) | 117–118 ✗ |
| Gâteau au fromage facile et coulis de framboise | 139–140 ✗ |
| Gâteau aux carottes et ananas | 143–144 ✗ |
| Gâteau Watergate | 157–158 ✗ |
| Beignes | 187–188 ✗ |
| Pain blanc maison | 201–202 ✗ |
| Sauce pour fondue | 207–208 ✗ |

## Suggested index order (8 sections need changes)

Section **totals** are unchanged, so every divider keeps its current page and
the rest of the book is untouched — only the TOC numbers shift. Reorder the
entries inside `INDEX RECETTES 1.docx` as follows (✱ = the recipe that must
open on a left/even page):

### PÂTES — move *Sauce spaghetti* ahead of *Enfant*

1. Sauce spaghetti
2. ✱ Sauce spaghetti Enfant
3. Sauce spaghetti de Marie-France

### PLAT PRINCIPAL BOEUF — move *Bifteck suisse* ahead of *Bavettes*

1. Bifteck suisse
2. ✱ Bavettes braisées à la bière et aux oignons pour mijoteuse
3. Boeuf bourguignon
4. Bouillabaisse Minçavi
5. Boulettes aux carottes et aux tomates
6. Pâté chinois version tomaté
7. Pain de viande
8. Rouleau au chou
9. Steak aux champignons

### PLAT PRINCIPAL POISSON ET FRUITS DE MER — *Croquettes* to the front, *Panure* after *Pâté au saumon*

1. Croquettes au saumon
2. ✱ Chaudrée de fruits de mer suprême
3. ✱ Pâté au saumon
4. Panure pour poisson blanc
5. Pétoncles en cocotte
6. Riz au thon à la florentine

### PLAT PRINCIPAL PORC — move *Spare-ribs chinois* just after *Médaillons*

1. Brochettes de porc souvlaki
2. Chili au porc et haricots blancs
3. Côtelettes de porc marinées
4. Côtes levées de mon amie Sandra
5. Cubes de porc à la mijoteuse
6. ✱ Filet de porc au miel et au vinaigre balsamique (stays fixed)
7. Médaillons de porc à la crème d'érable
8. Spare-ribs chinois *(moved)*
9. ✱ Porc à la vietnamienne
10. ✱ Ragoût de pattes de cochon et boulettes
11. Steak de lard farci
12. Tourtière ou pâté à la viande

### PLAT PRINCIPAL POULET — move *Pâté à la dinde de Florence* after *Pâté au poulet*

1. Burger au poulet sur le BBQ
2. ✱ Pâté au poulet (le meilleur)
3. Pâté à la dinde de Florence *(moved)*
4. Poulet en croûte parmesan
5. Poulet miel et dijon

### GÂTEAU — align *fromage*, *carottes*, *Watergate*; *pommes renversé* must stay fixed

1. Gâteau sucre à la crème
2. ✱ Gâteau au fromage facile et coulis de framboise
3. ✱ Gâteau aux carottes et ananas
4. Gâteau aux ananas
5. Gâteau aux épices
6. ✱ Gâteau aux pommes renversé (stays fixed)
7. Gâteau blanc au beurre
8. Gâteau meringué
9. Gâteau moelleux au chocolat dans une tasse
10. Gâteau 4 oeufs
11. Gâteau Reine Elisabeth
12. Gâteau renversé aux ananas
13. Gâteau roulé
14. Gâteau salade de fruits
15. Gâteau triple chocolat
16. Glaçage sucre à la crème *(moved before Watergate)*
17. ✱ Gâteau Watergate

### AUTRES — move *Blanc-manger et Bagatelle* ahead of *Beignes*

1. Blanc-manger et Bagatelle
2. ✱ Beignes
3. Crème au café
4. Croissants Pillsbury au sucre à la crème
5. Croustade aux pommes
6. Grand-père au sirop d'érable
7. Shortcake aux fraises

### BONUS — move *Slush* just before *Pain blanc maison* (one move fixes both 2-pagers)

1. Aspic aux tomates
2. Coco de Pâques
3. Gelée de piments
4. Limonade maison
5. Slush *(moved)*
6. ✱ Pain blanc maison
7. Petits pains fourrés à la viande
8. Pina Colada
9. Popsicle au Jello
10. Sauce aux canneberges
11. ✱ Sauce pour fondue
12. Sucre à la crème RECETTE MARGUERITE
13. Stérilisation des pots
14. Tourtière du Lac St-Jean

No changes needed: BRUNCH -DÉJEUNER, ENTRÉE ET BOUCHÉE, SALADE ET SANDWICH,
LÉGUMES ET MARINADES, POTAGES ET SOUPES, SANS VIANDE, BISCUIT, POUDING, TARTE.

## Verification step after reordering

1. Apply the reorder inside `INDEX RECETTES 1.docx`.
2. `uv run docbuilder build --config docbuilder.toml`
3. Re-run the parity scan (slide index = printed page; every `(suite)`
   continuation slide must follow a slide with an even index).

## Alternative considered

If the preferred index order must never change, the tool could instead
**auto-pad**: insert a blank page before any 2-page recipe that would start on
an odd page (same mechanism as the divider parity pads). Cost: one blank page
per broken recipe; no ordering constraints. Not implemented — reorder route
was preferred.

## Side note

`Porc à la vietnamienne`'s continuation slide (today page 106) shows its
continuation header as `RECETTE DE VANESSA (suite)` rather than the
`<title> (suite)` pattern used by every other split recipe. Harmless for
parity, but worth normalizing at some point.
