import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "../..");
const modisPath = path.join(root, "outputs/landcover_harmonisation/modis_feasibility_points_20261129_complete.csv");
const dwPath = path.join(root, "outputs/dynamic_world_sensitivity/point_method_results.csv");
const outDir = path.join(root, "outputs/landcover_harmonisation");

function parseCsv(text) {
  const rows = [];
  let row = [], field = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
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
  if (!rows.length) return "";
  const headers = Object.keys(rows[0]);
  const esc = v => { const s = String(v ?? ""); return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s; };
  return [headers.join(','), ...rows.map(r => headers.map(h => esc(r[h])).join(','))].join('\n') + '\n';
}

const broadIgbp = value => {
  const v = Number(value);
  if (!Number.isFinite(v) || v < 0) return null;
  if (v >= 1 && v <= 5) return "tree_cover";
  if (v === 6 || v === 7) return "shrub_scrub";
  if (v === 8 || v === 9) return "ambiguous_woody";
  return ({10:"grassland",11:"wetland",12:"cropland",13:"built",14:"ambiguous_agriculture",15:"snow_ice",16:"bare",17:"water"})[v] ?? "other_unmapped";
};

const broadLccs2 = value => ({
  1:"bare",2:"snow_ice",3:"water",9:"built",10:"tree_cover",20:"tree_cover",
  25:"ambiguous_woody_agriculture",30:"grassland",35:"ambiguous_herbaceous_agriculture",
  36:"cropland",40:"shrub_scrub"
})[Number(value)] ?? null;

const modis = parseCsv(fs.readFileSync(modisPath, "utf8"));
const selectedDw = parseCsv(fs.readFileSync(dwPath, "utf8")).filter(r => r.method === "monthly_t60_m2");
const dwIndex = new Map(selectedDw.map(r => {
  const baseKey = r.population === "national_grid" ? r.sample_key.replace(new RegExp(`:${r.dw_year}$`), "") : r.sample_key;
  return [`${baseKey}|${r.dw_year}`, r];
}));
const observations = [];

for (const r of modis) {
  const years = r.population === "national_grid" ? [2022, 2023, 2024, 2025] : [Number(r.dw_year)];
  for (const year of years) {
    const raw = Number(r[`LC_Type1_${year}`]);
    const available = Number.isFinite(raw) && raw !== -9999;
    const modisGroup = available ? broadIgbp(raw) : null;
    const prop2Raw = Number(r[`LC_Prop2_${year}`]);
    const prop2Group = Number.isFinite(prop2Raw) && prop2Raw !== -9999 ? broadLccs2(prop2Raw) : null;
    const dw = dwIndex.get(`${r.sample_key}|${year}`);
    const dwGroup = dw?.dw_group_method || null;
    const glc = r.glc_group || null;
    const assessment = Number(r[`LC_Prop1_Assessment_${year}`]);
    const assessment2 = Number(r[`LC_Prop2_Assessment_${year}`]);
    const assessment3 = Number(r[`LC_Prop3_Assessment_${year}`]);
    const qc = Number(r[`QC_${year}`]);
    observations.push({
      sample_key:r.sample_key, population:r.population, state:r.state || "Unknown", year,
      glc_group:glc, modis_group:modisGroup, modis_prop2_group:prop2Group, dw_group:dwGroup,
      modis_available:available, assessment:Number.isFinite(assessment) && assessment !== -9999 ? assessment : null,
      assessment2:Number.isFinite(assessment2) && assessment2 !== -9999 ? assessment2 : null,
      assessment3:Number.isFinite(assessment3) && assessment3 !== -9999 ? assessment3 : null,
      qc:Number.isFinite(qc) && qc !== -9999 ? qc : null
    });
  }
}

function aggregate(groupFields) {
  const groups = new Map();
  for (const r of observations) {
    const key = groupFields.map(f => r[f]).join("|");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(r);
  }
  return [...groups.values()].map(g => {
    const first = g[0], valid = g.filter(r => r.modis_available);
    const gd = valid.filter(r => r.glc_group && r.dw_group);
    const gm = valid.filter(r => r.glc_group && r.modis_group);
    const md = valid.filter(r => r.modis_group && r.dw_group);
    const all = valid.filter(r => r.glc_group && r.modis_group && r.dw_group);
    const meanAssessment = valid.filter(r => r.assessment != null).reduce((s,r)=>s+r.assessment,0) / (valid.filter(r=>r.assessment!=null).length || 1);
    const meanAssessment2 = valid.filter(r => r.assessment2 != null).reduce((s,r)=>s+r.assessment2,0) / (valid.filter(r=>r.assessment2!=null).length || 1);
    const meanAssessment3 = valid.filter(r => r.assessment3 != null).reduce((s,r)=>s+r.assessment3,0) / (valid.filter(r=>r.assessment3!=null).length || 1);
    const propPair = valid.filter(r => r.modis_group && r.modis_prop2_group && !r.modis_prop2_group.startsWith("ambiguous_"));
    return Object.fromEntries([
      ...groupFields.map(f => [f, first[f]]),
      ["denominator",g.length],["modis_classified",valid.length],["modis_coverage",valid.length/g.length],
      ["mean_lc_type1_assessment",meanAssessment],
      ["mean_lc_prop2_assessment",meanAssessment2],["mean_lc_prop3_assessment",meanAssessment3],
      ["lc_type1_prop2_n",propPair.length],["lc_type1_prop2_agreement",propPair.length ? propPair.filter(r=>r.modis_group===r.modis_prop2_group).length/propPair.length : ""],
      ["glc_modis_n",gm.length],["glc_modis_agreement",gm.length ? gm.filter(r=>r.glc_group===r.modis_group).length/gm.length : ""],
      ["modis_dw_n",md.length],["modis_dw_agreement",md.length ? md.filter(r=>r.modis_group===r.dw_group).length/md.length : ""],
      ["glc_dw_n",gd.length],["glc_dw_agreement",gd.length ? gd.filter(r=>r.glc_group===r.dw_group).length/gd.length : ""],
      ["three_product_n",all.length],["three_product_unanimous",all.length ? all.filter(r=>r.glc_group===r.modis_group && r.modis_group===r.dw_group).length/all.length : ""]
    ]);
  }).sort((a,b)=>String(a.population).localeCompare(String(b.population)) || Number(a.year)-Number(b.year) || String(a.state||'').localeCompare(String(b.state||'')));
}

const summary = aggregate(["population","year"]);
const byState = aggregate(["population","year","state"]);
const critical = [];
for (const population of [...new Set(observations.map(r=>r.population))]) {
  for (const glcClass of ["cropland","shrub_scrub"]) {
    const subset = observations.filter(r=>r.population===population && r.glc_group===glcClass);
    const modisEligible = subset.filter(r=>r.modis_group);
    const dwEligible = subset.filter(r=>r.dw_group);
    critical.push({population,glc_class:glcClass,
      modis_n:modisEligible.length,modis_tree_rate:modisEligible.length ? modisEligible.filter(r=>r.modis_group==="tree_cover").length/modisEligible.length : "",
      dynamic_world_n:dwEligible.length,dynamic_world_tree_rate:dwEligible.length ? dwEligible.filter(r=>r.dw_group==="tree_cover").length/dwEligible.length : ""});
  }
}

const qcCounts = {};
for (const r of observations.filter(r=>r.qc != null)) qcCounts[r.qc] = (qcCounts[r.qc] || 0) + 1;
const result = {
  generated_at:"2026-11-29T19:00:00+08:00", source:"MODIS/061/MCD12Q1", scale_metres:500,
  input_points:modis.length, selected_dynamic_world_method:"monthly_t60_m2",
  note:"Agreement between products is consistency, not ground-truth accuracy.",
  acceptance_criteria:{essential:{national_point_coverage_each_year:0.85,state_coverage_if_n_ge_20:0.70,critical_crop_or_shrub_to_tree_max:0.25},desirable:{national_point_coverage_each_year:0.90,state_coverage_if_n_ge_20:0.80}},
  summary, critical_disagreements:critical, qc_counts:qcCounts
};

fs.writeFileSync(path.join(outDir,"modis_feasibility_summary.csv"), csv(summary));
fs.writeFileSync(path.join(outDir,"modis_feasibility_by_state.csv"), csv(byState));
fs.writeFileSync(path.join(outDir,"modis_three_product_agreement.csv"), csv(critical));
fs.writeFileSync(path.join(outDir,"modis_feasibility_summary.json"), JSON.stringify(result,null,2)+"\n");
console.log(JSON.stringify(result,null,2));
