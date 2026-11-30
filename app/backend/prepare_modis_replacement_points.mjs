import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "../..");

function parseCsv(text) {
  const rows = []; let row = [], field = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false; else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(field); field = ""; }
    else if (c === '\n') { row.push(field.replace(/\r$/, "")); rows.push(row); row = []; field = ""; }
    else field += c;
  }
  if (field || row.length) { row.push(field.replace(/\r$/, "")); rows.push(row); }
  const headers = rows.shift();
  return rows.filter(r => r.some(Boolean)).map(r => Object.fromEntries(headers.map((h, i) => [h, r[i] ?? ""])));
}

function csv(rows) {
  const headers = Object.keys(rows[0]);
  const esc = v => { const s = String(v ?? ""); return /[",\n]/.test(s) ? `"${s.replaceAll('"','""')}"` : s; };
  return [headers.join(','), ...rows.map(r => headers.map(h => esc(r[h])).join(','))].join('\n') + '\n';
}

const read = relative => parseCsv(fs.readFileSync(path.join(root, relative), "utf8"));
const model = read("data/processed/modelling/temporal_model_dataset.csv");
const manifest = read("outputs/model_evaluation/spatial_partition_manifest.csv");
const inventory = read("data/processed/inventory/event_candidates.csv");
const selected = new Set(manifest.filter(r => r.branch === "temporal" && r.partition === "train").map(r => r.sample_id));
const heldout = new Set(manifest.filter(r => r.branch === "temporal" && r.partition === "heldout").map(r => r.sample_id));
const stateByEvent = new Map(inventory.map(r => [r.event_candidate_id, r.state_standard || r.state_raw || "Unassigned"]));

const rows = model.filter(r => selected.has(r.sample_id)).map(r => {
  const eventYear = Number(r.reference_date.slice(0,4));
  return {
    sample_id:r.sample_id, matched_event_id:r.matched_event_id, target:r.target,
    inventory_source:r.source, state:stateByEvent.get(r.matched_event_id) || "Unassigned",
    reference_date:r.reference_date, required_modis_year:eventYear - 1,
    longitude:r.longitude, latitude:r.latitude
  };
}).sort((a,b)=>a.sample_id.localeCompare(b.sample_id));

if (rows.length !== 1287 || rows.some(r => heldout.has(r.sample_id))) throw new Error("Frozen development partition check failed.");
if (new Set(rows.map(r=>r.sample_id)).size !== rows.length) throw new Error("Duplicate sample ID.");
if (rows.some(r => r.required_modis_year < 2001 || r.required_modis_year > 2025)) throw new Error("Unsupported MODIS year.");

const out = path.join(root,"outputs/landcover_harmonisation/modis_temporal_development_points_20261129.csv");
fs.writeFileSync(out,csv(rows));
const uploadRows = rows.map(({sample_id, longitude, latitude, required_modis_year}) => ({
  sample_id, longitude, latitude, required_modis_year
}));
fs.writeFileSync(
  path.join(root,"outputs/landcover_harmonisation/modis_temporal_development_upload_minimal_20261129.csv"),
  csv(uploadRows)
);
const audit = {
  generated_at:"2026-11-29T19:30:00+08:00", input_rows:rows.length,
  cases:rows.filter(r=>r.target === "1").length, controls:rows.filter(r=>r.target === "0").length,
  heldout_rows:0, earliest_required_year:Math.min(...rows.map(r=>r.required_modis_year)),
  latest_required_year:Math.max(...rows.map(r=>r.required_modis_year)),
  years:Object.fromEntries([...new Set(rows.map(r=>r.required_modis_year))].sort().map(y=>[y,rows.filter(r=>r.required_modis_year===y).length])),
  sources:Object.fromEntries([...new Set(rows.map(r=>r.inventory_source))].sort().map(s=>[s,rows.filter(r=>r.inventory_source===s).length])),
  states:Object.fromEntries([...new Set(rows.map(r=>r.state))].sort().map(s=>[s,rows.filter(r=>r.state===s).length]))
};
fs.writeFileSync(path.join(root,"outputs/landcover_harmonisation/modis_temporal_development_preflight.json"),JSON.stringify(audit,null,2)+"\n");
console.log(JSON.stringify(audit,null,2));
