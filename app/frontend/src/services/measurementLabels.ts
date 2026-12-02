// Units follow pilot_environment, temporal_national and the frozen feature contract.
export const measurements: Record<string, {label:string; group:string}> = {
  elevation_m:{label:'Elevation (m)',group:'Terrain'},
  slope_deg:{label:'Slope (°)',group:'Terrain'},
  aspect_sin:{label:'Aspect Sine',group:'Terrain'},
  aspect_cos:{label:'Aspect Cosine',group:'Terrain'},
  profile_curvature_m_inv:{label:'Profile Curvature (m⁻¹)',group:'Terrain'},
  plan_curvature_m_inv:{label:'Plan Curvature (m⁻¹)',group:'Terrain'},
  topographic_wetness_index:{label:'Topographic Wetness Index (TWI)',group:'Hydrological'},
  soil_clay_surface:{label:'Surface Soil Clay (%)',group:'Soil'},
  soil_sand_surface:{label:'Surface Soil Sand (%)',group:'Soil'},
  soil_silt_surface:{label:'Surface Soil Silt (%)',group:'Soil'},
  soil_bdod_surface:{label:'Surface Soil Bulk Density (g/cm³)',group:'Soil'},
  road_distance_m:{label:'Road Distance (m)',group:'Proximity'},
  waterway_distance_m:{label:'Waterway Distance (m)',group:'Proximity'},
  landcover_pre_event_class:{label:'Pre-event Land Cover',group:'Vegetation'},
  ndvi_pre_event:{label:'Pre-event NDVI',group:'Vegetation'},
  ndvi_change_2y:{label:'Two-Year NDVI Change',group:'Vegetation'},
  forest_loss_5y_250m_pct:{label:'Five-Year Forest Loss, 250 m Radius (%)',group:'Vegetation'},
  merit_upstream_area_km2:{label:'Upstream Drainage Area (km²)',group:'Hydrological'},
  merit_hand_m:{label:'Height Above Nearest Drainage (m)',group:'Hydrological'},
  soil_moisture_7d_m3m3:{label:'7-Day Soil Moisture (m³/m³)',group:'Meteorological'},
  ...Object.fromEntries([1,3,7,14,30].map(d=>['rain_'+d+'d_mm',{label:d+'-Day Rainfall (mm)',group:'Meteorological'}])),
  runoff_7d_mm:{label:'7-Day Surface Runoff (mm)',group:'Meteorological'},
  runoff_30d_mm:{label:'30-Day Surface Runoff (mm)',group:'Meteorological'},
};
export const measurementGroups=['Terrain','Soil','Proximity','Vegetation','Hydrological','Meteorological'];
export function measurementLabel(name:string){return measurements[name]?.label ?? name.replaceAll('_',' ');}
export function measurementValue(value:unknown){
  if(typeof value!=='number')return value == null ? 'Unavailable' : String(value);
  if(!Number.isFinite(value))return 'Unavailable';
  return value!==0 && Math.abs(value)<0.001 ? value.toExponential(3) : value.toLocaleString('en-MY',{maximumSignificantDigits:5});
}
export function evidenceLabel(value:string){
  return ({no_candidate_match_under_screening_rules:'No duplicate candidate identified by screening',
    candidate_match_requires_review:'Possible duplicate — manual review required',
    PARTIALLY_VERIFIED:'Partially verified',PENDING_REVIEW:'Pending review',VERIFIED:'Source corroborated; inventory review required',
    confirmed_point:'Confirmed point',approximate_locality:'Approximate locality',reported_point:'Source-reported point',
    severe_ood:'Outside development support limits',incomplete:'Incomplete predictors',supported:'Within development support limits'} as Record<string,string>)[value] ?? value.replaceAll('_',' ');
}
