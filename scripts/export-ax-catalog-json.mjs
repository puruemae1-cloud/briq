#!/usr/bin/env node
/**
 * Write JSON snapshots of the Arc'teryx TS catalogues the PDP loads.
 *
 * Bags PLPs read *-bags-catalog.json, which is extracted from these JSON
 * files. When JSON drifts from the TS catalogue, shop cards link to product
 * ids that getProduct() cannot open.
 *
 *   node scripts/export-ax-catalog-json.mjs
 */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(import.meta.url);

const CATALOGS = [
  {
    ts: "src/data/ax/ax-gear-catalog.ts",
    json: "src/data/ax/ax-gear-catalog.json",
    exportName: "axGearCatalogProducts",
  },
  {
    ts: "src/data/ax/ax-apparel-catalog.ts",
    json: "src/data/ax/ax-apparel-catalog.json",
    exportName: "axApparelCatalogProducts",
  },
  {
    ts: "src/data/ax/ax-outlet-catalog.ts",
    json: "src/data/ax/ax-outlet-catalog.json",
    exportName: "axOutletCatalogProducts",
  },
  {
    ts: "src/data/ax/ax-catalog.ts",
    json: "src/data/ax/ax-catalog.json",
    exportName: "axCatalogProducts",
  },
];

function loadTsExport(rel, exportName) {
  const file = path.join(ROOT, rel);
  const source = fs.readFileSync(file, "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
    },
    fileName: file,
  });
  const module = { exports: {} };
  const localRequire = (id) => {
    if (id === "@/data/products" || id === "@/data/product-types") {
      return {};
    }
    return require(id);
  };
  const fn = new Function("require", "module", "exports", outputText);
  fn(localRequire, module, module.exports);
  const products = module.exports[exportName];
  if (!Array.isArray(products)) {
    throw new Error(`${rel} did not export ${exportName}[]`);
  }
  return products;
}

const only = new Set(process.argv.slice(2));
for (const cat of CATALOGS) {
  if (only.size && !only.has(cat.exportName) && !only.has(path.basename(cat.json))) {
    continue;
  }
  const products = loadTsExport(cat.ts, cat.exportName);
  const dest = path.join(ROOT, cat.json);
  fs.writeFileSync(dest, JSON.stringify(products, null, 2) + "\n");
  console.log(`${cat.json}: ${products.length} products`);
}
