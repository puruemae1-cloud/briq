#!/usr/bin/env python3
"""Align outlet Conduit jackets with the current official colourways.

The outlet catalogue kept F25 Gnosis/Carmine after the official GB product
moved to Silkstone/Black, and the outlet PDP URL now 404s. Images reuse the
verified main-line axa-pdp files already on the product-images tag.
Prices stay on the outlet catalogue values.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPAREL_TS = ROOT / "src/data/ax/ax-apparel-catalog.ts"
OUTLET_TS = ROOT / "src/data/ax/ax-outlet-catalog.ts"
OUTLET_JSON = ROOT / "src/data/ax/ax-outlet-catalog.json"

PAIRS = {
    "axo-x000009960": "axa-x000009960",
    "axo-x000009962": "axa-x000009962",
}


def js_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def variant_block(variant: dict) -> str:
    lines = [
        "      {",
        f"        id: {js_str(variant['id'])},",
        f"        name: {js_str(variant['name'])},",
        f"        nameKo: {js_str(variant['nameKo'])},",
        f"        sku: {js_str(variant['sku'])},",
        f"        gbpPrice: {variant['gbpPrice']},",
        f"        price: {variant['price']},",
    ]
    if variant.get("compareAtPrice"):
        lines.append(f"        compareAtPrice: {variant['compareAtPrice']},")
    lines += [
        f"        image: {js_str(variant['image'])},",
        f"        images: {json.dumps(variant['images'], ensure_ascii=False)},",
        f"        hoverImage: {js_str(variant.get('hoverImage') or variant['image'])},",
        f"        sourceUrl: {js_str(variant.get('sourceUrl') or '')},",
        f"        inStock: {'true' if variant.get('inStock') else 'false'},",
        f"        colorKey: {js_str(variant['colorKey'])},",
        f"        colorNameKo: {js_str(variant['colorNameKo'])},",
        f"        size: {js_str(variant['size'])},",
        f"        axCollections: {json.dumps(variant.get('axCollections') or [])} as Product[\"axCollections\"],",
        "      },",
    ]
    return "\n".join(lines)


def patch_product(outlet: dict, apparel: dict) -> dict:
    price = outlet["price"]
    gbp = outlet.get("gbpPrice")
    compare = outlet.get("compareAtPrice")
    variants = []
    for src in apparel.get("variants") or []:
        colour = src["colorKey"]
        size = src["size"]
        variant = {
            **src,
            "id": f"{outlet['id']}-{colour}-{size}",
            "sku": f"{outlet['sku']}-{colour}-{size}",
            "price": price,
            "gbpPrice": gbp if gbp is not None else src.get("gbpPrice"),
            "sourceUrl": apparel.get("sourceUrl") or outlet.get("sourceUrl"),
            "axCollections": outlet.get("axCollections") or src.get("axCollections"),
        }
        if compare:
            variant["compareAtPrice"] = compare
        elif "compareAtPrice" in variant:
            variant.pop("compareAtPrice", None)
        variants.append(variant)
    images = list(apparel.get("images") or [])
    outlet.update(
        {
            "image": apparel["image"],
            "images": images,
            "hoverImage": apparel.get("hoverImage") or images[0],
            "sourceUrl": apparel.get("sourceUrl") or outlet.get("sourceUrl"),
            "inStock": any(v.get("inStock") for v in variants),
            "variants": variants,
        }
    )
    for section in outlet.get("storySections") or []:
        if images:
            section["image"] = images[0]
    return outlet


def replace_ts_product(text: str, product: dict) -> str:
    start = text.find(f'    id: "{product["id"]}"')
    if start < 0:
        raise SystemExit(f"missing {product['id']} in outlet TS")
    # include the opening brace line
    brace = text.rfind("\n  {", 0, start)
    end = text.find("\n  {", start)
    if end < 0:
        end = text.rfind("\n]")
    block = text[brace:end]
    # rewrite scalar photo fields and source
    block = re.sub(
        r'\n    image: "[^"]*"',
        f'\n    image: {js_str(product["image"])}',
        block,
        count=1,
    )
    block = re.sub(
        r"\n    images: \[[^\]]*\]",
        f'\n    images: {json.dumps(product["images"], ensure_ascii=False)}',
        block,
        count=1,
    )
    block = re.sub(
        r'\n    hoverImage: "[^"]*"',
        f'\n    hoverImage: {js_str(product["hoverImage"])}',
        block,
        count=1,
    )
    block = re.sub(
        r'\n    sourceUrl: "[^"]*"',
        f'\n    sourceUrl: {js_str(product["sourceUrl"])}',
        block,
        count=1,
    )
    if "inStock:" in block.split("variants:")[0]:
        block = re.sub(
            r"\n    inStock: (true|false)",
            f'\n    inStock: {"true" if product.get("inStock") else "false"}',
            block,
            count=1,
        )
    variants = ",\n".join(
        # variant_block already ends with comma
        variant_block(v)[:-1]
        for v in product["variants"]
    )
    block = re.sub(
        r"\n    variants: \[\n.*?\n    \],",
        "\n    variants: [\n" + variants + "\n    ],",
        block,
        count=1,
        flags=re.S,
    )
    # story images: point every story frame at the lead official colour gallery
    lead = product["images"][0]
    block = re.sub(
        r'("image": ")/products/axo-pdp/[^"]+(")',
        rf'\1{lead}\2',
        block,
    )
    return text[:brace] + block + text[end:]


def load_apparel_from_ts() -> dict[str, dict]:
    """Read the apparel TS catalogue the PDP actually serves."""
    import subprocess

    raw = subprocess.check_output(
        [
            "node",
            "--input-type=module",
            "-e",
            """
import fs from "node:fs";
import ts from "typescript";
const source = fs.readFileSync(process.argv[1], "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
});
const mod = { exports: {} };
const fn = new Function("require", "module", "exports", outputText);
fn(() => ({}), mod, mod.exports);
process.stdout.write(JSON.stringify(mod.exports.axApparelCatalogProducts));
""",
            str(APPAREL_TS),
        ],
        cwd=ROOT,
    )
    products = json.loads(raw)
    return {p["id"]: p for p in products}


def main() -> None:
    apparel = load_apparel_from_ts()
    if any(pid not in apparel for pid in PAIRS.values()):
        raise SystemExit("apparel TS missing Conduit products")

    outlet_json = json.loads(OUTLET_JSON.read_text(encoding="utf-8"))
    ts = OUTLET_TS.read_text(encoding="utf-8")
    for outlet_id, apparel_id in PAIRS.items():
        src = apparel.get(apparel_id)
        if not src:
            raise SystemExit(f"missing apparel {apparel_id}")
        for i, product in enumerate(outlet_json):
            if product["id"] == outlet_id:
                outlet_json[i] = patch_product(dict(product), src)
                break
        else:
            raise SystemExit(f"missing outlet {outlet_id}")
        # Keep the TS catalogue price the PDP currently serves.
        ts_price = re.search(
            rf'id: "{outlet_id}",[\s\S]*?\n    price: ([0-9]+)',
            ts,
        )
        ts_gbp = re.search(
            rf'id: "{outlet_id}",[\s\S]*?\n    gbpPrice: ([0-9.]+)',
            ts,
        )
        ts_product = next(p for p in outlet_json if p["id"] == outlet_id)
        ts_view = dict(ts_product)
        if ts_price:
            ts_view["price"] = int(ts_price.group(1))
        if ts_gbp:
            ts_view["gbpPrice"] = float(ts_gbp.group(1))
        ts_view["variants"] = [
            {**v, "price": ts_view["price"], "gbpPrice": ts_view.get("gbpPrice", v.get("gbpPrice"))}
            for v in ts_product["variants"]
        ]
        ts = replace_ts_product(ts, ts_view)
        print(
            outlet_id,
            "colours",
            sorted({v["colorKey"] for v in ts_view["variants"]}),
            "images",
            len(ts_view["images"]),
            "tsPrice",
            ts_view["price"],
        )
    OUTLET_JSON.write_text(
        json.dumps(outlet_json, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    OUTLET_TS.write_text(ts, encoding="utf-8")


if __name__ == "__main__":
    main()
