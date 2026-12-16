# Vendored PMTiles reader

One bundled file, `atlas-tiles.js` (about 29 kB minified), so no page loads a script from another host. It exposes
`window.AtlasTiles = { PMTiles, FetchSource, VectorTile, PbfReader }`, used by `src/atlas/web/map/places.js` to read the
"all places" tiles (`data/map/tiles/<region>_places.pmtiles`) with HTTP range requests.

| Package | Version | Licence |
|---|---|---|
| `pmtiles` (Protomaps) | 4.5.0 | BSD-3-Clause |
| `@mapbox/vector-tile` | 3.0.0 | BSD-3-Clause (`LICENSE-vector-tile.txt`) |
| `pbf` | 5.2.1 | BSD-3-Clause (`LICENSE-pbf.txt`) |
| `@mapbox/point-geometry` | 1.1.0 | ISC |

Rebuild: in an empty folder `npm i pmtiles @mapbox/vector-tile pbf esbuild`, then bundle this entry file:

```js
import { PMTiles, FetchSource } from "pmtiles";
import { VectorTile } from "@mapbox/vector-tile";
import { PbfReader } from "pbf";
window.AtlasTiles = { PMTiles, FetchSource, VectorTile, PbfReader };
```

`npx esbuild entry.js --bundle --minify --format=iife --target=es2019 --outfile=atlas-tiles.js`
