# SSENSE import

Briq lists SSENSE UK (`en-gb`) products under **Luxury → SSENSE**. The sample
drop is 10 in-stock SKUs. The importer is resumable and can walk the full
catalogue later. Stock and price syncs are **not** scheduled.

## Category tree

The shop tree mirrors SSENSE navigation:

- Women / Men
  - Clothing, Shoes, Bags, Accessories
  - Leaf PLPs such as jackets & coats, knitwear (`sweaters`), sneakers
- Everything Else
  - Activity, Home, Kids, Pets, Technology and their leaves

Empty leaves stay in `src/data/categories.ts` so a later full import does not
need a restructure. The shop page hides SSENSE chips that currently have no
products.

Stable product ids are `ss-{ssenseProductId}`. Re-running skips ids already in
`src/data/ss/ss-catalog.json` unless `--refresh` is set.

## Pricing and duty

KRW uses the default Briq formula (`gbpToBriqKrw`):  
`applySitePrice(round_만원(GBP × 1800 × 1.05 + 200,000))`.  
Catalogue load then applies the extra site 5%. Every SSENSE PDP includes
`관부가세가 포함된 제품입니다.`

## Images

PDP photos are downloaded from `img.ssensemedia.com`, resized to 1000px wide,
and saved as progressive JPEG under `public/products/ss-pdp/` (gitignored).
Publish with:

```bash
python3 scripts/push-product-images-tag.py --dirs ss-pdp
python3 scripts/verify-product-images.py --brand ss --remote --all-images
```

The push script overlays `ss-pdp` and leaves every other folder on the
`product-images` tag untouched.

## Commands

```bash
# Sample (already imported)
python3 scripts/import-ssense.py --sample 10

# Resume a full walk of every SSENSE leaf PLP
python3 scripts/import-ssense.py --all --resume

# Cap a long run
python3 scripts/import-ssense.py --all --limit 200

# Rebuild specific PDPs
python3 scripts/import-ssense.py --refresh --urls 'https://www.ssense.com/en-gb/women/product/.../123'
```

Progress lives in `src/data/ss/import-state.json`. Curated Korean copy for the
sample SKUs is in `src/data/ss/ss-ko-copy.json` (used when the translate APIs
are rate-limited). After a rebuild:

```bash
python3 scripts/check-catalog-korean.py --brand ss --fail
python3 scripts/check-ssense-catalog.py
python3 scripts/check-duty-notes.py --fail
```

Do not add a weekly SSENSE stock/price workflow unless the owner asks.
