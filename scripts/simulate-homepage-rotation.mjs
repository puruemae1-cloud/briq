#!/usr/bin/env node
/**
 * Print homepage rail picks for two consecutive Seoul rotation days.
 * Usage: npx tsx scripts/simulate-homepage-rotation.mjs [dayA] [dayB]
 */
import { buildHomepageData } from "../src/lib/homepage-data.ts";
import { isExcludedFromSignatureRail } from "../src/lib/signature-rail-exclude.ts";
import {
  previousSeoulRotationDay,
  seoulRotationDay,
} from "../src/lib/homepage-rails.ts";

const dayB = process.argv[3] || seoulRotationDay();
const dayA = process.argv[2] || previousSeoulRotationDay(dayB);

function ids(list) {
  return (list || []).map((p) => p.id);
}

function summarize(day) {
  const data = buildHomepageData(day);
  const rails = Object.fromEntries(
    Object.entries(data.rails).map(([id, list]) => [id, ids(list)]),
  );
  return {
    day,
    rails,
    bicester: ids(data.bicester),
    bicesterHead: ids(data.bicester).slice(0, 8),
    flannels: ids(data.flannels),
    flannelsHead: ids(data.flannels).slice(0, 8),
    signature: ids(data.signature).slice(0, 8),
    counts: {
      ...Object.fromEntries(
        Object.entries(data.rails).map(([id, list]) => [id, list.length]),
      ),
      bicester: data.bicester.length,
      flannels: data.flannels.length,
      signature: data.signature.length,
      newItems: data.newItems.length,
    },
    luxuryExcludedLeak: (data.rails.luxury || []).filter((p) =>
      isExcludedFromSignatureRail(p),
    ).map((p) => p.id),
    watchesBrands: [
      ...new Set((data.rails.watches || []).map((p) => p.brand)),
    ],
  };
}

const a = summarize(dayA);
const b = summarize(dayB);

function changed(left, right) {
  return JSON.stringify(left) !== JSON.stringify(right);
}

const report = {
  dayA: a,
  dayB: b,
  changed: {
    luxury: changed(a.rails.luxury, b.rails.luxury),
    watches: changed(a.rails.watches, b.rails.watches),
    bags: changed(a.rails.bags, b.rails.bags),
    shoes: changed(a.rails.shoes, b.rails.shoes),
    accessories: changed(a.rails.accessories, b.rails.accessories),
    sports: changed(a.rails.sports, b.rails.sports),
    bicester: changed(a.bicester, b.bicester),
    bicesterHead: changed(a.bicesterHead, b.bicesterHead),
    flannels: changed(a.flannels, b.flannels),
    flannelsHead: changed(a.flannelsHead, b.flannelsHead),
  },
};

console.log(JSON.stringify(report, null, 2));

const failed = [];
for (const [rail, n] of Object.entries(b.counts)) {
  if (rail === "flannels") {
    if (n < 4) failed.push(`${rail} underfilled (${n})`);
  } else if (rail === "bicester" || rail === "signature" || rail === "newItems") {
    if (n < 4) failed.push(`${rail} underfilled (${n})`);
  } else if (n !== 4) {
    failed.push(`${rail} expected 4 products, got ${n}`);
  }
}
if (b.luxuryExcludedLeak.length) {
  failed.push(`signature rail leak: ${b.luxuryExcludedLeak.join(",")}`);
}
for (const rail of ["luxury", "watches", "bags", "shoes", "accessories", "sports"]) {
  if (!report.changed[rail]) failed.push(`${rail} did not change between ${dayA} and ${dayB}`);
}
if (!report.changed.bicesterHead) {
  failed.push(`bicester first row did not change between ${dayA} and ${dayB}`);
}
if (!report.changed.flannelsHead) {
  failed.push(`flannels first row did not change between ${dayA} and ${dayB}`);
}
if (failed.length) {
  console.error(failed.join("\n"));
  process.exit(1);
}
