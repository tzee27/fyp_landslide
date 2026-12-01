"""Export one processed UTC day of environmental context for the Explorer."""
import json
import hashlib
import os
import time
from tempfile import TemporaryDirectory
from datetime import UTC, datetime, timedelta
from datetime import date
from pathlib import Path

import ee
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.warp import transform_bounds, transform_geom

from environmental_analytics import SOURCES, observations, period_image, initialize_earth_engine, DISPLAY_LOCK

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "app/frontend/public/data"
SCALES = {"rainfall": (100,"#dcebef","#255793"), "moisture": (1,"#efdbc1","#34736a"), "runoff": (50,"#dcebf5","#325c89")}


def export_daily_map(project, factor, day):
    key = day.isoformat()
    rows = observations()["rows"]
    if not any(r["factor"]==factor and r["date"]==key and r["region"]=="Whole Malaysia" and r["coverage"]>=.95 for r in rows):
        raise ValueError("A complete national observation must be exported first.")
    OUT.mkdir(parents=True,exist_ok=True)
    initialize_earth_engine(ee,project)
    product = period_image(ee, factor, day)
    if product is None:
        raise ValueError("Incomplete source timestamps.")
    value, projection, _, status = product
    manifest=OUT/"environmental-map-dates.json"
    registry=json.loads(manifest.read_text()) if manifest.exists() else {}
    national=[r for r in rows if r['factor']==factor and r['date']==key and r['region']=='Whole Malaysia']
    fingerprint=hashlib.sha256(json.dumps({'observations':national,'status':status,'source':SOURCES[factor],
        'scale':SCALES[factor]},sort_keys=True).encode()).hexdigest()
    previous=registry.get(factor,{}).get(key,{})
    if previous.get('sourceFingerprint')==fingerprint and all(
        (OUT/f'{factor}-{key}-{part}.png').exists() and hashlib.sha256((OUT/f'{factor}-{key}-{part}.png').read_bytes()).hexdigest()==previous.get('imageSha256',{}).get(part)
        for part in ('west','east')):
        return {'state':'no-change','date':key,'version':previous['version']}
    with TemporaryDirectory(prefix='.raster-',dir=OUT) as temporary:
        stage=Path(temporary)
        render_pair(value,projection,factor,key,stage)
        hashes={}
        for part in ('west','east'):
            path=stage/f'{factor}-{key}-{part}.png'
            with rasterio.open(path) as image:
                if image.count!=4 or image.width<2 or image.height<2 or not image.read(4).any():
                    raise ValueError('Invalid or empty raster pair')
            hashes[part]=hashlib.sha256(path.read_bytes()).hexdigest()
        maximum,low,high=SCALES[factor]
        metadata={'source':SOURCES[factor][0],'status':status,'unit':SOURCES[factor][2],
            'maximum':maximum,'colors':[low,high],'sourceFingerprint':fingerprint,'imageSha256':hashes,
            'version':hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest(),
            'observationDate':key,'windowStart':key+'T00:00:00Z',
            'windowEndExclusive':(day+timedelta(days=1)).isoformat()+'T00:00:00Z',
            'generatedAt':datetime.now(UTC).isoformat()}
        registry.setdefault(factor,{})[key]=metadata
        commit_pair(stage,OUT,factor,key,registry)
    return {'state':'updated','date':key,'version':metadata['version']}


def commit_pair(stage,destination,factor,key,registry):
    with DISPLAY_LOCK:
        _commit_pair(stage,destination,factor,key,registry)


def _commit_pair(stage,destination,factor,key,registry):
    names=[f'{factor}-{key}-{part}.png' for part in ('west','east')]+['environmental-map-dates.json']
    (stage/names[-1]).write_text(json.dumps(registry,indent=2))
    previous={name:(destination/name).read_bytes() if (destination/name).exists() else None for name in names}
    try:
        for name in names:os.replace(stage/name,destination/name)
    except Exception:
        for name,content in previous.items():
            path=destination/name
            if content is None:path.unlink(missing_ok=True)
            else:path.write_bytes(content)
        raise


def refresh_display_factor(project,factor,day):
    result=_refresh_display_factor(project,factor,day)
    registry_path=OUT/'environmental-map-dates.json'
    if registry_path.exists():
        registry=json.loads(registry_path.read_text())
        dates=registry.get(factor,{})
        if dates:
            dates[max(dates)]['refresh']={**result,'attemptedAt':datetime.now(UTC).isoformat()}
            temp=registry_path.with_suffix('.tmp');temp.write_text(json.dumps(registry,indent=2));temp.replace(registry_path)
    return result


def _refresh_display_factor(project,factor,day):
    registry=OUT/'environmental-map-dates.json'
    old=json.loads(registry.read_text()).get(factor,{}) if registry.exists() else {}
    if not day:return {'state':'source-unavailable','retainedDate':max(old,default=None)}
    for attempt in range(3):
        try:return export_daily_map(project,factor,date.fromisoformat(day))
        except Exception as error:
            message=str(error)
            transient=any(word in message.lower() for word in ('429','503','502','timeout','timed out','connection reset'))
            if transient and attempt<2:time.sleep(2**attempt);continue
            return {'state':'stale' if old else 'failed','requestedDate':day,
                'retainedDate':max(old,default=None),'error':type(error).__name__+': '+message[:180]}


def render_pair(value,projection,factor,key,stage):
    boundary = json.loads((ROOT/"data/raw/references/boundary/mys_admin0.geojson").read_text())
    land = [transform_geom("EPSG:4326","EPSG:3857",f["geometry"]) for f in boundary["features"]]
    maximum,low,high=SCALES[factor]
    for region,bounds in [("west",(99,0,105,8)),("east",(109,0,120,8))]:
        extent=transform_bounds("EPSG:4326","EPSG:3857",*bounds)
        w,h=[round((extent[i+2]-extent[i])/10000) for i in (0,1)]
        tr=from_bounds(*extent,w,h)
        result=ee.data.computePixels({"expression":value.setDefaultProjection(projection).unmask(-9999),
            "fileFormat":"GEO_TIFF","grid":{"dimensions":{"width":w,"height":h},"crsCode":"EPSG:3857",
            "affineTransform":{"scaleX":tr.a,"translateX":tr.c,"scaleY":tr.e,"translateY":tr.f}}})
        with MemoryFile(result) as mem, mem.open() as src:
            z=src.read(1)
        land_mask=geometry_mask(land,(h,w),tr,invert=True)
        mask=land_mask&np.isfinite(z)&(z>=0)
        if not mask.any(): raise ValueError("Empty region")
        if mask.sum()/max(1,land_mask.sum())<.95:raise ValueError('Incomplete regional raster coverage')
        scale=np.clip(np.where(mask,z,0)/maximum,0,1)
        with rasterio.open(stage/f"{factor}-{key}-{region}.png","w",driver="PNG",width=w,height=h,count=4,dtype="uint8",crs="EPSG:3857",transform=tr) as dst:
            for i in range(3):
                a,b=[int(c[1+i*2:3+i*2],16) for c in (low,high)]
                dst.write((a+(b-a)*scale).astype("uint8"),i+1)
            dst.write(mask.astype("uint8")*255,4)
