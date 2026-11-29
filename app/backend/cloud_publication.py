"""Publish immutable, validated environmental snapshots; restore them for dashboard reads."""
import gzip
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests
import environmental_analytics as env

FRONT=env.REFERENCE_DIR.parents[2]/"app/frontend/public/data"
ALLOWED=re.compile(r"(observations\.json|source-availability\.json|dynamic-world/(?:[0-9]{4}\.json|source-[0-9]{4}\.json|[0-9]{4}-[0-9]{8}\.tif)|maps/(?:environmental-map-dates\.json|(?:rainfall|moisture|runoff)-\d{4}-\d{2}-\d{2}-(?:east|west)\.png))")
BASE=os.getenv("CLOUD_REFRESH_URL","").rstrip("/")

def local_path(key):
    if not ALLOWED.fullmatch(key):
        raise ValueError("Unexpected snapshot artifact")
    return FRONT/key[5:] if key.startswith("maps/") else env.OUTPUT.parent/key

def request(method,path,**kwargs):
    result=requests.request(method,BASE+path,timeout=90,**kwargs)
    result.raise_for_status()
    return result

def artifact_keys():
    folder=env.OUTPUT.parent
    yield "observations.json"
    yield "source-availability.json"
    for file in sorted((folder/"dynamic-world").glob("*.json")):
        key="dynamic-world/"+file.name
        if ALLOWED.fullmatch(key):
            yield key
            if file.stem.isdigit():
                yield "dynamic-world/"+json.loads(file.read_text())["raster"]
    yield "maps/environmental-map-dates.json"
    for factor,days in json.loads((FRONT/"environmental-map-dates.json").read_text()).items():
        for day in days:
            for part in ("west","east"):
                yield f"maps/{factor}-{day}-{part}.png"

def pack(path):
    return gzip.compress(path.read_bytes(),compresslevel=6,mtime=0)

def restore(release,merge=False):
    if not release:return
    # Publish maps before their manifests and the observation cache last.
    keys=sorted(release["manifest"],key=lambda k:(k=="observations.json",k.endswith(".json")))
    for key in keys:
        path=local_path(key)
        digest=release["manifest"][key]
        if path.exists() and hashlib.sha256(pack(path)).hexdigest()==digest:continue
        encoded=request("GET","/api/blob/"+digest).content
        if hashlib.sha256(encoded).hexdigest()!=digest:raise ValueError("Artifact digest mismatch")
        content=gzip.decompress(encoded)
        if merge and key=="observations.json" and path.exists():
            data=json.loads(content)
            env.publish(data["rows"],set(data["regions"]))
            continue
        path.parent.mkdir(parents=True,exist_ok=True)
        with NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
            tmp.write(content)
        os.replace(tmp.name,path)

def publish(seed=False):
    import environmental_ranges as ranges
    from dynamic_cover import refresh
    from export_daily_map import export_daily_map
    slot=os.environ["CLOUD_SLOT"]
    headers={"Authorization":"Bearer "+os.environ["PUBLISH_TOKEN"],"X-Run":str(uuid.uuid4()),"X-Slot":slot}
    if not request("POST","/internal/claim",headers=headers).json()["claimed"]:
        print("Slot already claimed or completed");return
    try:
        previous=request("GET","/api/publication").json()
        if seed and previous:raise ValueError("Bootstrap requires an empty publication history")
        if not seed and not previous:raise ValueError("Seed the validated history before running an incremental refresh")
        restore(previous)
        if not seed:
            project=os.environ["EARTH_ENGINE_PROJECT"]
            env.refresh_latest(project,list(env.SOURCES))
            year=datetime.now(UTC).year
            for ref in range(2023,year+1):
                path=env.OUTPUT.parent/"dynamic-world"/f"{ref}.json"
                if ref==year or not path.exists() or json.loads(path.read_text())["ytd"]:refresh(project,ref)
        catalog=ranges.catalog()
        for factor in ("rainfall","moisture","runoff"):
            day=catalog["sources"][factor]["latest"].get("Whole Malaysia")
            if day and not seed:export_daily_map(os.environ["EARTH_ENGINE_PROJECT"],factor,date.fromisoformat(day))
        manifest={}
        known=set((previous or {}).get("manifest",{}).values())
        for key in artifact_keys():
            body=pack(local_path(key))
            digest=hashlib.sha256(body).hexdigest()
            if digest not in known:
                request("PUT","/internal/blob/"+digest,data=body,headers=headers)
                known.add(digest)
            manifest[key]=digest
        request("POST","/internal/finish",json={"manifest":manifest,"parent":(previous or {}).get("slot"),"seed":seed},headers=headers)
        print("Published",len(manifest),"verified artifacts")
    except Exception as exc:
        request("POST","/internal/finish",json={"error":type(exc).__name__+": "+str(exc)[:180]},headers=headers)
        raise

if __name__=="__main__":publish("--seed" in sys.argv)

async def follow_publications():
    import asyncio
    import logging
    last_slot=None
    while True:
        try:
            release=await asyncio.to_thread(lambda:request("GET","/api/publication").json())
            if release and last_slot!=release["slot"]:
                await asyncio.to_thread(restore,release,True)
                last_slot=release["slot"]
                marker=env.OUTPUT.with_name("cloud-publication.json")
                with NamedTemporaryFile(mode="w",dir=marker.parent,delete=False) as tmp:
                    json.dump({"slot":last_slot,"published":release["published"]},tmp)
                os.replace(tmp.name,marker)
        except Exception:
            logging.exception("Cloud snapshot sync failed; retrying")
        await asyncio.sleep(60)
