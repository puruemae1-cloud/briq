#!/usr/bin/env python3
"""Insert the SSENSE nav tree, subcategory ids, and group map into categories.ts."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ssense_taxonomy import (  # noqa: E402
    EE_ACTIVITY,
    EE_HOME,
    EE_KIDS,
    EE_PETS,
    EE_TECH,
    LABEL_KO,
    MEN_ACC,
    MEN_BAGS,
    MEN_CLOTHING,
    MEN_SHOES,
    WOMEN_ACC,
    WOMEN_BAGS,
    WOMEN_CLOTHING,
    WOMEN_SHOES,
    all_subcategory_ids,
    group_map,
    href,
    leaf_id,
)

CAT = ROOT / "src/data/categories.ts"


def nav_leaf(sub_id: str, label: str) -> str:
    return (
        "            {\n"
        f'              id: "{sub_id}",\n'
        f'              labelKo: "{label}",\n'
        f'              href: "{href(sub_id)}",\n'
        "            }"
    )


def nav_group(sub_id: str, label: str, children: list[tuple[str, str]], indent: str) -> str:
    kids = ",\n".join(
        (
            f"{indent}  {{\n"
            f'{indent}    id: "{cid}",\n'
            f'{indent}    labelKo: "{clabel}",\n'
            f'{indent}    href: "{href(cid)}",\n'
            f"{indent}  }}"
        )
        for cid, clabel in children
    )
    return (
        f"{indent}{{\n"
        f'{indent}  id: "{sub_id}",\n'
        f'{indent}  labelKo: "{label}",\n'
        f'{indent}  href: "{href(sub_id)}",\n'
        f"{indent}  children: [\n"
        f"{kids},\n"
        f"{indent}  ],\n"
        f"{indent}}}"
    )


def gender_block(gender: str) -> str:
    prefix = "ss-women" if gender == "women" else "ss-men"
    clothing = WOMEN_CLOTHING if gender == "women" else MEN_CLOTHING
    shoes = WOMEN_SHOES if gender == "women" else MEN_SHOES
    bags = WOMEN_BAGS if gender == "women" else MEN_BAGS
    acc = WOMEN_ACC if gender == "women" else MEN_ACC
    groups = [
        (f"{prefix}-clothing", "의류", [(leaf_id(gender, x), LABEL_KO[x]) for x in clothing]),
        (f"{prefix}-shoes", "슈즈", [(leaf_id(gender, x), LABEL_KO[x]) for x in shoes]),
        (f"{prefix}-bags", "가방", [(leaf_id(gender, x), LABEL_KO[x]) for x in bags]),
        (f"{prefix}-accessories", "액세서리", [(leaf_id(gender, x), LABEL_KO[x]) for x in acc]),
    ]
    inner = ",\n".join(nav_group(gid, glabel, kids, "            ") for gid, glabel, kids in groups)
    return (
        "          {\n"
        f'            id: "{prefix}",\n'
        f'            labelKo: "{"여성용" if gender == "women" else "남성용"}",\n'
        f'            href: "{href(prefix)}",\n'
        "            children: [\n"
        f"{inner},\n"
        "            ],\n"
        "          }"
    )


def ee_block() -> str:
    groups = [
        ("ss-ee-activity", "액티비티", EE_ACTIVITY),
        ("ss-ee-home", "홈", EE_HOME),
        ("ss-ee-kids", "키즈", EE_KIDS),
        ("ss-ee-pets", "펫", EE_PETS),
        ("ss-ee-technology", "테크", EE_TECH),
    ]
    inner = ",\n".join(
        nav_group(
            gid,
            glabel,
            [(leaf_id("everything-else", x), LABEL_KO[x]) for x in leaves],
            "            ",
        )
        for gid, glabel, leaves in groups
    )
    return (
        "          {\n"
        '            id: "ss-everything-else",\n'
        '            labelKo: "Everything Else",\n'
        f'            href: "{href("ss-everything-else")}",\n'
        "            children: [\n"
        f"{inner},\n"
        "            ],\n"
        "          }"
    )


def ssense_nav() -> str:
    return (
        "      {\n"
        '        id: "ssense",\n'
        '        labelKo: "SSENSE",\n'
        f'        href: "{href("ssense")}",\n'
        "        children: [\n"
        f"{gender_block('women')},\n"
        f"{gender_block('men')},\n"
        f"{ee_block()},\n"
        "        ],\n"
        "      },\n"
    )


def main() -> int:
    text = CAT.read_text(encoding="utf-8")
    if '| "ssense"' in text and 'id: "ssense"' in text:
        print("categories.ts already has SSENSE")
        return 0

    ids = all_subcategory_ids()
    union = "".join(f'  | "{i}"\n' for i in ids)
    needle = '  | "fl-men"\n'
    if needle not in text:
        raise SystemExit("fl-men union marker missing")
    text = text.replace(needle, needle + union, 1)

    groups = group_map()
    group_src = []
    for key, vals in groups.items():
        rendered = ", ".join(f'"{v}"' for v in vals)
        group_src.append(f'  "{key}": [{rendered}],')
    group_block = "\n".join(group_src) + "\n"
    marker = '  "fl-men": ["fl-men"],\n'
    if marker not in text:
        raise SystemExit("fl-men group marker missing")
    text = text.replace(marker, marker + group_block, 1)

    nav_marker = '        id: "flannels",\n'
    idx = text.find(nav_marker)
    if idx < 0:
        raise SystemExit("flannels nav marker missing")
    # Insert SSENSE after the Flannels block.
    end = text.find('        id: "hugo-boss",', idx)
    if end < 0:
        raise SystemExit("hugo-boss nav marker missing")
    # Walk back to the start of the hugo-boss object.
    insert_at = text.rfind("      {\n", idx, end)
    text = text[:insert_at] + ssense_nav() + text[insert_at:]

    CAT.write_text(text, encoding="utf-8")
    print(f"patched categories.ts with {len(ids)} SSENSE ids")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
