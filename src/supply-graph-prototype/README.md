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
   - The random seed is fixed, so every run produces the same graph.
3. `index.html` takes an OS ID or name and draws every chain through it, from
   brand (left) to raw material (right). Clicking a node shows its details in
   the side panel and highlights its paths without moving the graph; the
   panel's **Create Graph for this Facility** button redraws the graph around
   it. Hover a node to highlight its paths; click the background to go back
   to the central facility. The panel counts suppliers, buyers and complete
   brand-to-raw-material paths across the whole graph, and links to the
   location in the local OS Hub.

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
