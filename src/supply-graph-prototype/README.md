# Supply graph prototype

A throwaway prototype that asks: if OS Hub knew which production location
supplies which, what would the production line behind one OS ID look like?

OS Hub does not store supplier relationships today. It records which
contributors report each production location, not which location supplies
another. This prototype invents those relationships on top of the local
development data so the idea can be seen and discussed.

> **Everything about the chain is fictional.** The OS IDs, names and addresses
> come from the local development fixtures. The tiers and every
> buyer → supplier edge are generated at random. The tier-0 brands are made up.

## What it does

1. `export_facilities.sh` reads the production locations of the local
   database (`./scripts/start_local_dev` must have run) into
   `data/facilities.csv`.
2. `generate_graph.py` builds the graph and writes `data/graph.json` and a
   self-contained `index.html`:
   - **Tiers.** Each location gets a tier from keywords in its name
     (`GARMENT`, `SHOE` → 1 finished goods; `PRINT`, `DYE` → 2 processing;
     `TEXTILE`, `KNIT`, `LEATHER` → 3 materials). Names with no keyword get a
     random tier. The fixtures hold no farms, so every tier-4 (raw material)
     location is assigned at random.
   - **Edges.** Each location buys from a few locations of the next tiers
     (1 → 2/3, 2 → 3, 3 → 4), chosen at random but weighted toward the same
     country and shorter distances. Six fictional brands each buy from 15–40
     tier-1 locations.
   - **Statuses.** About 16% of locations get a fictional status modelled
     on how OS Hub marks a location: `closed` (`Facility.is_closed`),
     `moved` (`Facility.new_os_id`, pointed at an active location of the
     same tier), `retired` (a `NOT_A_FACILITY` alias; the API answers
     410 Gone) or `candidate` (`Facility.is_candidate`). The first three
     make a location unavailable as a supplier; moved ones are redirected
     in the page rather than shown as broken.
   - **Similar facilities nearby.** For every unavailable location,
     `similarity.py` ranks the available locations of the same tier. It
     uses the fields of the dedupe-hub matcher (country, name, address)
     plus distance: cosine similarity of TF-IDF character 3-gram vectors
     for name and address, exact match for country and a distance decay
     for location, combined with fixed weights (name 35%, address 25%,
     distance 25%, country 15%). dedupe asks "is this the same
     location?", this asks "which location is most like it?", so a
     near-perfect name score is flagged as a likely active duplicate.
   - The random seed is fixed, so every run produces the same graph.
3. `index.html` takes an OS ID or name and draws every chain through it, from
   brand (left) to raw material (right). Clicking a node shows its details in
   the side panel and highlights its paths without moving the graph; the
   panel's **Create Graph for this Facility** button redraws the graph around
   it. Hover a node to highlight its paths; click the background to go back
   to the central facility. The panel counts suppliers, buyers and complete
   brand-to-raw-material paths across the whole graph, and links to the
   location in the local OS Hub.
4. Unavailable locations are drawn in red. Each line takes the colour of
   its supplier's status: green active, amber candidate, red closed, grey
   retired. Moved locations are redirected automatically, the way the API
   redirects an old OS ID: their buyers' lines go to the new OS ID (drawn
   cyan, "Redirected"), their own suppliers move to it too, searching the
   old OS ID opens the new one with a notice, and the new one lists its
   previous OS IDs. Moved locations get no similar-facility list.
   A line whose supplier is available but whose every complete path,
   within the drawn graph, runs into an unavailable location is dashed. A legend box in the graph (in English, with a count
   per line type, and a Hide button) explains the colours. Selecting an
   unavailable location lists **Similar facilities nearby** with the
   per-field scores. The list is named for what it measures (resemblance
   and distance, not ability to make the same product), so it does not
   read as OS Hub endorsing a supplier; **Usar como reemplazo** simulates the swap in the
   browser (whoever bought from it buys from the replacement) so the
   blocked paths turn green. **Deshacer todo** reverts every swap.
5. The graph has its own viewport. A new graph opens fitted to the
   component and centred. Drag the background or scroll (vertically and
   horizontally) to move; Ctrl/⌘ + wheel or a trackpad pinch zooms at the
   cursor. The floating controls fit and centre (`0`), zoom in and out
   (`+` / `-`, 10%–300%) and lock the view (`L`), which disables moving,
   zooming and the scrollbars. A simulated replacement keeps the current
   zoom and position.

## Run it

```bash
./src/supply-graph-prototype/export_facilities.sh
python3 src/supply-graph-prototype/generate_graph.py
xdg-open src/supply-graph-prototype/index.html   # or open it in any browser
```

The page needs no server and no network: the graph is embedded in it.
Generated files (`data/`, `index.html`) are git-ignored.

## Scale

With 927 locations the graph has about 2,200 edges. Supply chains are
sparse, so at the full ~2.5 million locations and 5–20 suppliers each, the
graph would hold roughly 13–50 million edges (a few GB), which fits in
PostgreSQL. A chain of a few tiers can be walked with a recursive CTE on an
indexed `(buyer_os_id, supplier_os_id)` table. The hard part is getting
real relationship data, not storing it.
