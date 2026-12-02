"""Date-range analytics and a durable, single-worker queue for Earth Engine requests."""
import asyncio
import calendar
import json
import logging
import os
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, timedelta
from statistics import mean

from fastapi import APIRouter, HTTPException

import environmental_analytics as env

router = APIRouter(prefix="/api/environmental-analytics")
DAY = timedelta(days=1)
INTERVAL = timedelta(hours=6)
PROJECT = os.getenv("EARTH_ENGINE_PROJECT", "fyplandslide")


@contextmanager
def queue():
    env.OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(env.OUTPUT.with_name("retrieval.sqlite"), timeout=15)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            factor TEXT, start TEXT, end TEXT, cursor TEXT, state TEXT, detail TEXT,
            updated TEXT, PRIMARY KEY(factor,start,end))""")
        yield db


def now():
    return datetime.now(UTC).isoformat()


def source_bounds(factor):
    if factor not in env.SOURCES:
        raise HTTPException(422,"Unknown environmental factor.")
    path = env.OUTPUT.with_name("source-availability.json")
    if not path.exists():
        raise HTTPException(503,"Checking source availability.")
    info=json.loads(path.read_text())["products"][env.SOURCES[factor][0]]
    last=datetime.fromisoformat(info["last"])
    end=last.date()
    if factor=="rainfall" and (last.hour,last.minute)<(23,30):
        end-=DAY
    if factor.endswith("_hourly"):
        anchor = last - (timedelta(hours=1) if factor=="runoff_hourly" else timedelta())
        end = anchor.date() - (DAY if anchor.hour<23 else timedelta())
    first = date.fromisoformat(info["first"][:10])
    if factor=="moisture_hourly" and datetime.fromisoformat(info["first"]).hour:
        first += DAY
    return first.isoformat(), min(end,datetime.now(UTC).date()-DAY).isoformat(),info["last"]


def validate(factor,start,end):
    low,high,_=source_bounds(factor)
    if start>end or start.isoformat()<low or end.isoformat()>high:
        raise HTTPException(422,f"Choose UTC dates between {low} and {high}.")


def eligible(row):
    return row is not None and row["value"] is not None and row["coverage"]>=.95


def update(db,key,cursor,state,detail=""):
    db.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?,?)",(*key,cursor,state,detail,now()))


@router.post("/retrieve")
def retrieve(factor:str,start:date,end:date):
    validate(factor,start,end)
    key=(factor,start.isoformat(),end.isoformat())
    with queue() as db:
        db.execute("BEGIN IMMEDIATE")
        job=db.execute("SELECT * FROM jobs WHERE factor=? AND start=? AND end=?",key).fetchone()
        if job and (job["state"] in ("queued","running") or
                    (job["state"]=="complete" and datetime.now(UTC)-datetime.fromisoformat(job["updated"])<INTERVAL)):
            return {"state":job["state"]}
        data=env.observations()
        rows=[r for r in data["rows"] if r["factor"]==factor and len(r["date"])==10 and key[1]<=r["date"]<=key[2] and r.get("samples")==env.SOURCES[factor][3]]
        complete=len(rows)==((end-start).days+1)*len(data["regions"])
        state="complete" if complete else "queued"
        cursor=job["cursor"] if job and job["state"]=="error" else key[1]
        update(db,key,cursor,state)
    return {"state":state}


def worker_step():
    # A separate SQLite write lease prevents duplicate EE work across uvicorn workers.
    env.OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(env.OUTPUT.with_name("retrieval-worker.sqlite"),timeout=0)) as lease:
        try:
            lease.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            return
        with queue() as db:
            refresh=db.execute("SELECT * FROM jobs WHERE factor='refresh'").fetchone()
            due=not refresh or refresh["state"]=="running" or datetime.now(UTC)-datetime.fromisoformat(refresh["updated"])>(timedelta(minutes=15) if refresh["state"]=="error" else INTERVAL)
            job=db.execute("SELECT * FROM jobs WHERE state IN ('queued','running') AND factor!='refresh' ORDER BY updated LIMIT 1").fetchone()
        if due and not os.getenv("CLOUD_REFRESH_URL"):
            key=("refresh","","")
            with queue() as db: update(db,key,"","running")
            try:
                env.refresh_latest(PROJECT,list(env.SOURCES))
                logging.getLogger("uvicorn.error").info("Environmental refresh completed at %s",now())
                with queue() as db:
                    update(db,key,"","complete")
                    update(db,("refresh-success","",""),"","complete")
            except Exception:
                logging.exception("Environmental refresh")
                with queue() as db: update(db,key,"","error","Source check failed; retry in 15 minutes.")
            return
        if not job: return
        key=tuple(job[k] for k in ("factor","start","end"))
        cursor=date.fromisoformat(job["cursor"])
        stop=min(cursor+7*DAY,date.fromisoformat(job["end"])+DAY)
        with queue() as db: update(db,key,cursor.isoformat(),"running")
        try:
            env.backfill(PROJECT,cursor,stop,[key[0]])
            logging.getLogger("uvicorn.error").info("Environmental %s batch processed: %s to %s (exclusive)",key[0],cursor,stop)
            state="complete" if stop>date.fromisoformat(key[2]) else "queued"
            with queue() as db: update(db,key,stop.isoformat(),state)
        except Exception:
            logging.exception("Historical environmental retrieval")
            with queue() as db: update(db,key,cursor.isoformat(),"error","Earth Engine retrieval failed. Previously processed days are saved.")


async def schedule():
    while True:
        try:
            await asyncio.to_thread(worker_step)
        except Exception:
            logging.exception("Environmental queue")
        await asyncio.sleep(3)


@router.get("/catalog")
def catalog():
    data=env.observations()
    with queue() as db:
        row=db.execute("SELECT state,detail,updated FROM jobs WHERE factor='refresh'").fetchone()
        success=db.execute("SELECT updated FROM jobs WHERE factor='refresh-success'").fetchone()
    sources={}
    availability=json.loads(env.OUTPUT.with_name("source-availability.json").read_text())["products"]
    for factor,meta in data["sources"].items():
        low,high,stamp=source_bounds(factor)
        latest={}
        for r in data["rows"]:
            if r["factor"]==factor and len(r["date"])==10 and eligible(r):
                latest[r["region"]]=max(latest.get(r["region"],""),r["date"])
        sources[factor]={**meta,"first":low,"last":high,"sourceTimestamp":stamp,"latest":latest}
        if factor=="rainfall" or factor.endswith("_hourly"):
            field="intervalEndDays" if factor=="runoff_hourly" else "recentDays"
            sources[factor]["recentDays"]=availability[env.SOURCES[factor][0]].get(field,{})
    stamp=success["updated"] if success else row["updated"] if row and row["state"]=="complete" else None
    refresh=dict(row) if row else None
    mode="local"
    if os.getenv("CLOUD_REFRESH_URL"):
        mode="cloud"
        marker=env.OUTPUT.with_name("cloud-publication.json")
        stamp=json.loads(marker.read_text())["published"] if marker.exists() else None
        refresh={"state":"synced","updated":stamp,"detail":"Published snapshot"} if stamp else None
        from cloud_publication import SYNC_STATUS
        if SYNC_STATUS is not None:
            refresh=dict(SYNC_STATUS)
    return {"sources":sources,"regions":data["regions"],"refreshedAt":data["refreshedAt"],"lastRefresh":stamp,"refresh":refresh,"refreshMode":mode}


def summarize(rows,expected,factor):
    valid=[r for r in rows if eligible(r)]
    values=[r["value"] for r in valid]
    return {"value":(mean(values) if factor.startswith("moisture") else sum(values)) if len(values)==expected else None,
            "count":len(values),"expected":expected,"coverage":min((r["coverage"] for r in rows),default=None),
            "min":min(values,default=None),"max":max(values,default=None),
            "peakDate":max(valid,key=lambda row:row["value"])["date"] if valid else None}


@router.get("/range")
def range_view(factor:str,region:str,start:date,end:date):
    validate(factor,start,end)
    data=env.observations()
    if region not in data["regions"]: raise HTTPException(422,"Unknown geography.")
    days=(end-start).days+1
    history=defaultdict(dict)
    for r in data["rows"]:
        if r["factor"]==factor and len(r["date"])==10: history[r["region"]][r["date"]]=r
    def between(name,a,b):
        low,high=str(a),str(b)
        return [r for d,r in history[name].items() if low<=d<=high]
    rows=between(region,start,end)
    totals=summarize(rows,days,factor)
    resolution="Daily" if days<=45 else "Weekly" if days<=180 else "Monthly"
    if days>=730 and start.month==1 and start.day==1 and end.month==12 and end.day==31 and totals["value"] is not None:
        resolution="Yearly"
    chart=[]
    cursor=start
    while cursor<=end:
        stop=cursor
        if resolution=="Weekly": stop=cursor+6*DAY
        elif resolution=="Monthly": stop=cursor.replace(day=calendar.monthrange(cursor.year,cursor.month)[1])
        elif resolution=="Yearly": stop=cursor.replace(month=12,day=31)
        stop=min(stop,end)
        chunk=[history[region][d] for d in (str(cursor+i*DAY) for i in range((stop-cursor).days+1)) if d in history[region]]
        expected=(stop-cursor).days+1
        if resolution=="Monthly":
            expected=calendar.monthrange(cursor.year,cursor.month)[1]
        chart.append({"date":str(cursor),"through":str(stop),**summarize(chunk,expected,factor)})
        cursor=stop+DAY
    if totals["count"] and not any(item["value"] is not None for item in chart):
        # Expose measured days when none of the larger intervals is complete.
        resolution="Daily (available observations)"
        chart=[]
        prior=None
        for row in sorted((r for r in rows if eligible(r)),key=lambda r:r["date"]):
            day=date.fromisoformat(row["date"])
            if prior and day>prior+DAY:
                chart.append({"date":str(prior+DAY),"through":str(day-DAY),"value":None})
            chart.append({"date":str(day),"through":str(day),**summarize([row],1,factor)})
            prior=day
    comparison=[{"name":s,**summarize(between(s,start,end),days,factor)} for s in data["regions"] if s!="Whole Malaysia"]
    missing=[str(start+i*DAY) for i in range(days) if not eligible(history[region].get(str(start+i*DAY)))]
    with queue() as db:
        job=db.execute("SELECT state,detail,cursor FROM jobs WHERE factor=? AND start=? AND end=?",(factor,str(start),str(end))).fetchone()
    return {"chart":chart,"resolution":resolution,"summary":totals,"missing":missing,
            "belowCoverage":sum(r["coverage"]<.95 for r in rows),"uncached":days-len(rows),
            "comparison":sorted(comparison,key=lambda x:x["value"] if x["value"] is not None else -1,reverse=True),
            "previous":summarize(between(region,start-days*DAY,start-DAY),days,factor)["value"],
            "stages":sorted({s for r in rows for s in r.get("processingStatus",[])}),
            "job":dict(job) if job else None,"refreshedAt":data["refreshedAt"]}

@router.get("/reference-summary")
def reference_summary(factor:str,region:str):
    """Distributions of measured reference points, each counted once."""
    import math
    from shapely.geometry import shape, Point
    fields={"elevation":"elevation_m","slope":"slope_deg","curvature":"profile_curvature_m_inv",
            "plan_curvature":"plan_curvature_m_inv","wetness":"topographic_wetness_index",
            "hand":"merit_hand_m","upstream":"merit_upstream_area_km2",
            "clay":"soil_clay_surface","sand":"soil_sand_surface","silt":"soil_silt_surface",
            "density":"soil_bdod_surface","road":"road_distance_m","waterway":"waterway_distance_m",
            "ndvi":"ndvi_pre_event","ndvi_change":"ndvi_change_2y","forest_loss":"forest_loss_5y_250m_pct",
            "landcover":"landcover_pre_event_class",'geology':'geological_display_unit','fault':'fault_display_distance_m'}
    if factor not in {*fields,"soil","aspect"}: raise HTTPException(422,"Unknown reference variable.")
    boundary=None
    if region!="Whole Malaysia":
        states=json.loads((env.REFERENCE_DIR/"gaul-2015-states.geojson").read_text())
        state=next((f for f in states["features"] if f["properties"]["name"]==region),None)
        if not state: raise HTTPException(422,"Unknown reference region.")
        boundary=shape(state["geometry"])
    exported=env.reference_map()
    props=[f["properties"] for f in exported["features"] if boundary is None or boundary.covers(Point(f["geometry"]["coordinates"]))]
    slow=factor in {'soil','clay','sand','silt','density','road','waterway','ndvi','ndvi_change','forest_loss','landcover'}
    group=('geology' if factor in {'geology','fault'} else 'soil' if factor in {'soil','clay','sand','silt','density'} else 'network' if factor in {'road','waterway'}
           else 'landcover' if factor=='landcover' else 'vegetation' if factor in {'ndvi','ndvi_change','forest_loss'} else 'terrain')
    meta={'date':exported['referenceDate'],'total':len(props), 'category':'Slowly changing reference' if slow else 'Static reference',
          'source':exported.get('sources',{}).get(group, 'See reference sample provenance'),
          'processedAt':exported.get('processedAt'), 'sampling':'Unweighted point samples on a 10 km grid; not area coverage',
          'nativeResolution':{'terrain':'SRTM 30 m / MERIT 90 m; derivatives use 5 x 5 UTM windows',
            'soil':'250 m surface samples','network':'Vector nearest-line distance in EPSG:3857',
            'landcover':'30 m categorical samples','vegetation':'30 m NDVI; 250 m radius forest-loss area ratio',
            'geology':'Source vector scale not recorded; simplified display polygons/lines. EPSG:3857 fault distance is approximate display context only.'}[group],
          'referencePeriod':{'terrain':'SRTM February 2000 / MERIT v1.0.1','soil':'OpenLandMap v02 surface b0',
            'network':'January 2022 frozen model reference','landcover':'2022',
            'vegetation':'NDVI 2022 versus 2020; forest loss 2018-2022','geology':'Reference year unavailable; existing JMG display export'}[group]}
    if factor in {'ndvi','ndvi_change','forest_loss'}:
        meta['referencePeriod']={'ndvi':'Annual NDVI 2022','ndvi_change':'Annual NDVI 2022 versus 2020','forest_loss':'Forest loss 2018?2022'}[factor]
    def result(values, chart, stats=None):
        return {**meta,'n':len(values),'missing':len(props)-len(values),'coverage':len(values)/len(props) if props else None,
                'chart':chart,'statistics':stats}
    if factor=="soil":
        names=["clay","silt","sand"]
        triples=[[p.get("soil_"+n+"_surface") for n in names] for p in props]
        valid=[t for t in triples if all(isinstance(x,(float,int)) and math.isfinite(x) for x in t) and abs(sum(t)-100)<1]
        return result(valid,[{n:mean(x[i] for x in valid) for i,n in enumerate(names)}] if valid else [])
    if factor=='aspect':
        values=[math.degrees(math.atan2(p['aspect_sin'],p['aspect_cos']))%360 for p in props
                if all(isinstance(p.get(n),(int,float)) and math.isfinite(p[n]) for n in ('aspect_sin','aspect_cos'))
                and p.get('slope_deg',0)>=0.5]
        labels=['N','NE','E','SE','S','SW','W','NW']; counts=[0]*8
        for v in values: counts[int((v+22.5)%360//45)]+=1
        return result(values,[{'label':n,'count':c} for n,c in zip(labels,counts)])
    if factor=='geology':
        from collections import Counter
        values=[p[fields[factor]] for p in props if p.get(fields[factor])]
        return result(values,[{'label':k,'count':v} for k,v in sorted(Counter(values).items())])
    values=[p[fields[factor]] for p in props if isinstance(p.get(fields[factor]),(int,float)) and math.isfinite(p[fields[factor]])]
    if not values: return result([],[])
    if factor=='landcover':
        from collections import Counter
        return result(values,[{'label':str(int(k)),'count':v} for k,v in sorted(Counter(values).items())])
    import numpy as np
    stats=dict(zip(['min','p05','p25','median','p75','p95','max'],map(float,np.percentile(values,[0,5,25,50,75,95,100]))))
    stats['mean']=mean(values)
    lo,hi=min(values),max(values)
    if factor in {'slope','road','waterway'}:
        # Shared distance bands and ordered slope bands; open tails retain every observation.
        breaks=([0,5,15,25,35,45,60,90] if factor=='slope'
                else [0,100,250,500,1000,2500,5000,10000])
        edges=[-np.inf,*breaks,np.inf]
        counts,_=np.histogram(values,bins=edges)
        chart=[]
        for i,count in enumerate(counts):
            if i==0 and not count:continue
            row={'count':int(count),'label':''}
            if math.isfinite(edges[i]):row['lower']=edges[i]
            if math.isfinite(edges[i+1]):row['upper']=edges[i+1]
            chart.append(row)
        meta['sampling']+='; intervals include the lower bound and exclude the upper bound; open-ended bands retain extreme values'
        return result(values,chart,stats)
    if factor in {'elevation','wetness','ndvi'}:
        counts,edges=np.histogram(values,bins=10 if hi>lo else 1)
        meta['sampling']+='; histogram intervals include the lower bound and exclude the upper bound, except the final interval includes its maximum'
        return result(values,[{'label':'','lower':float(edges[i]),'upper':float(edges[i+1]),'count':int(n)}
                              for i,n in enumerate(counts)],stats)
    if factor in {'upstream','road','waterway','fault'} and lo>=0 and hi>lo:
        edges=np.expm1(np.linspace(np.log1p(lo),np.log1p(hi),11));edges[0]=lo;edges[-1]=hi
        counts,_=np.histogram(values,bins=edges)
        meta['sampling']+='; counts use log-spaced display intervals; values and model inputs are unchanged'
        return result(values,[{'label':f'{edges[i]:.3g}–{edges[i+1]:.3g}','count':int(n)} for i,n in enumerate(counts)],stats)
    width=(hi-lo)/10 if hi>lo else 1
    counts=[0]*(10 if hi>lo else 1)
    for v in values: counts[min(len(counts)-1,int((v-lo)/width))]+=1
    return result(values,[{"label":f"{lo+i*width:.3g}–{lo+(i+1)*width:.3g}","count":n} for i,n in enumerate(counts)],stats)

@router.get("/cover-preview/{product}/{year}/{kind}")
def preview_cover(product:str,year:int,kind:str,region:str="Whole Malaysia"):
    from cover_preview import cover_preview
    return cover_preview(product,year,kind,region)

@router.get("/dynamic-world")
def dynamic_world():
    folder=env.OUTPUT.parent/"dynamic-world"
    years=[]
    for path in sorted(folder.glob("[0-9][0-9][0-9][0-9].json")):
        item=json.loads(path.read_text())
        item.pop("images",None)
        check=folder/f"source-{item['year']}.json"
        item["sourceThrough"]=json.loads(check.read_text())["latest"] if check.exists() else item["through"]
        years.append(item)
    status=folder/"refresh.json"
    return {"years":years,"refresh":json.loads(status.read_text()) if status.exists() else {}}

@router.get("/dynamic-world/{year}/map")
def dynamic_world_map(year:int):
    from fastapi.responses import FileResponse
    folder=env.OUTPUT.parent/"dynamic-world"
    path=folder/f"{year}.json"
    if not path.exists(): raise HTTPException(404,"Year unavailable")
    raster=folder/json.loads(path.read_text())["raster"]
    return FileResponse(raster,filename=raster.name,media_type="image/tiff")

async def cover_schedule():
    while True:
        try:
            from dynamic_cover import refresh_dynamic_world
            await asyncio.to_thread(refresh_dynamic_world)
        except Exception:
            logging.exception("Dynamic World export")
        await asyncio.sleep(900)
