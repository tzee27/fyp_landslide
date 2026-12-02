"""Publish immutable, validated environmental snapshots; restore them for dashboard reads."""
import gzip
import hashlib
import json
import os
import re
import sys
import uuid
import time
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import requests
import environmental_analytics as env

FRONT=env.REFERENCE_DIR.parents[2]/"app/frontend/public/data"
ALLOWED=re.compile(r"(observations\.json|source-availability\.json|dynamic-world/(?:[0-9]{4}\.json|source-[0-9]{4}\.json|[0-9]{4}-[0-9]{8}\.tif)|maps/(?:environmental-map-dates\.json|(?:rainfall|moisture|runoff)-\d{4}-\d{2}-\d{2}-(?:east|west)\.png))")
BASE=os.getenv("CLOUD_REFRESH_URL","").rstrip("/")
SYNC_STATUS=None

def local_path(key):
    if not ALLOWED.fullmatch(key):
        raise ValueError("Unexpected snapshot artifact")
    return FRONT/key[5:] if key.startswith("maps/") else env.OUTPUT.parent/key

def request(method,path,**kwargs):
    for attempt in range(3):
        try:
            result=requests.request(method,BASE+path,timeout=(5,60),**kwargs)
            result.raise_for_status()
            return result
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as error:
            status = getattr(getattr(error, 'response', None), 'status_code', None)
            dns_failure=any(text in str(error).lower() for text in ('getaddrinfo failed','failed to resolve','nameresolutionerror'))
            if dns_failure or attempt == 2 or (status is not None and status != 429 and status < 500):
                raise
            time.sleep(2 ** attempt)


def refresh_optional_cover(project, year, refresh):
    """Rollback this optional component on failure, retaining actual source dates."""
    folder = env.OUTPUT.parent / 'dynamic-world'
    with TemporaryDirectory(prefix='cover-refresh-') as temp:
        backup = Path(temp)/'previous'
        if folder.exists():
            shutil.copytree(folder, backup)
        try:
            for ref in range(2023, year+1):
                path=folder/f'{ref}.json'
                if ref==year or not path.exists() or json.loads(path.read_text())['ytd']:
                    refresh(project,ref)
            return {'state':'completed','attemptedAt':datetime.now(UTC).isoformat()}
        except Exception as error:
            # Only generated component files are rolled back; other observations survive.
            if folder.exists():
                for file in folder.iterdir():
                    if file.is_file(): file.unlink()
            if backup.exists():
                shutil.copytree(backup,folder,dirs_exist_ok=True)
            return {'state':'stale' if backup.exists() else 'failed',
                    'attemptedAt':datetime.now(UTC).isoformat(),
                    'error':type(error).__name__+': '+str(error)[:180]}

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
    map_keys=[key for key in release['manifest'] if key.startswith('maps/')]
    if map_keys:
        # Download and validate the whole public raster release before replacing anything.
        with TemporaryDirectory(prefix='display-restore-') as temporary:
            staged={}
            for key in map_keys:
                destination=local_path(key);digest=release['manifest'][key]
                if destination.exists() and hashlib.sha256(pack(destination)).hexdigest()==digest:
                    content=destination.read_bytes()
                else:
                    encoded=request('GET','/api/blob/'+digest).content
                    if hashlib.sha256(encoded).hexdigest()!=digest:raise ValueError('Raster artifact digest mismatch')
                    content=gzip.decompress(encoded)
                path=Path(temporary)/destination.name;path.write_bytes(content);staged[key]=path
            registry=json.loads(staged['maps/environmental-map-dates.json'].read_text())
            from PIL import Image
            for factor,days in registry.items():
                for day,meta in days.items():
                    for part in ('west','east'):
                        image=staged[f'maps/{factor}-{day}-{part}.png']
                        with Image.open(image) as png:
                            png.load()
                            if png.mode!='RGBA' or min(png.size)<2 or png.getchannel('A').getbbox() is None:
                                raise ValueError('Invalid restored raster pair')
                        if meta.get('imageSha256',{}).get(part) not in (None,hashlib.sha256(image.read_bytes()).hexdigest()):
                            raise ValueError('Restored raster metadata mismatch')
            with env.DISPLAY_LOCK:
                backups={key:local_path(key).read_bytes() if local_path(key).exists() else None for key in map_keys}
                try:
                    for key in sorted(map_keys,key=lambda k:k.endswith('.json')):
                        path=local_path(key);path.parent.mkdir(parents=True,exist_ok=True)
                        if backups[key]!=staged[key].read_bytes():os.replace(staged[key],path)
                except Exception:
                    for key,content in backups.items():
                        path=local_path(key)
                        if content is None:path.unlink(missing_ok=True)
                        else:path.write_bytes(content)
                    raise
    # Publish maps before their manifests and the observation cache last.
    keys=sorted(release["manifest"],key=lambda k:(k=="observations.json",k.endswith(".json")))
    for key in keys:
        if key.startswith('maps/'):continue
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
    from export_daily_map import refresh_display_factor
    slot=os.environ["CLOUD_SLOT"]
    headers={"Authorization":"Bearer "+os.environ["PUBLISH_TOKEN"],"X-Run":str(uuid.uuid4()),"X-Slot":slot}
    if not request("POST","/internal/claim",headers=headers).json()["claimed"]:
        print("Slot already claimed or completed");return
    try:
        previous=request("GET","/api/publication").json()
        if seed and previous:raise ValueError("Bootstrap requires an empty publication history")
        if not seed and not previous:raise ValueError("Seed the validated history before running an incremental refresh")
        restore(previous)
        components = {}
        if not seed:
            project=os.environ["EARTH_ENGINE_PROJECT"]
            env.refresh_latest(project,list(env.SOURCES))
            year=datetime.now(UTC).year
            components['dynamicWorld'] = refresh_optional_cover(project,year,refresh)
        catalog=ranges.catalog()
        for factor in ("rainfall","moisture","runoff"):
            day=catalog["sources"][factor]["latest"].get("Whole Malaysia")
            if not seed:
                components[factor] = refresh_display_factor(os.environ["EARTH_ENGINE_PROJECT"],factor,day)
        manifest={}
        known=set((previous or {}).get("manifest",{}).values())
        for key in artifact_keys():
            body=pack(local_path(key))
            digest=hashlib.sha256(body).hexdigest()
            if digest not in known:
                request("PUT","/internal/blob/"+digest,data=body,headers=headers)
                known.add(digest)
            manifest[key]=digest
        request("POST","/internal/finish",json={"manifest":manifest,"parent":(previous or {}).get("slot"),"seed":seed,"components":components},headers=headers)
        print("Published",len(manifest),"verified artifacts")
    except Exception as exc:
        message=type(exc).__name__+": "+str(exc)[:180]
        if any(word in message.lower() for word in ('permission','credential','unauthorized','forbidden')):
            message='configuration-blocked: '+message
        request("POST","/internal/finish",json={"error":message},headers=headers)
        raise

def research_paths():
    """Minimal bootstrap and complete dated history; no held-out predictor tables."""
    from temporal_national import ROOT, STATIC_ROOT, TEMPORAL_ROOT
    from validate_modis_replacement import OUT
    from incident_updates import export_private_incidents
    yield export_private_incidents()
    for name in ('metadata.json','temporal_linear_svm_candidate.joblib','development_support.json'):
        yield OUT/name
    if (TEMPORAL_ROOT/'refresh.json').exists():
        yield TEMPORAL_ROOT/'refresh.json'
    for directory in [STATIC_ROOT/'2023-01-01-10000', *sorted(TEMPORAL_ROOT.glob('????-??-??-10000'))]:
        for path in sorted(directory.rglob('*')):
            if path.is_file() and path.name in {'coverage.json','static_features.csv','static_grid.geojson',
                                               'temporal_features.csv','temporal_assessment.geojson'}:
                yield path


def research_path(key):
    from temporal_national import ROOT
    pattern = (r'outputs/model_evaluation/modis_replacement_candidate/(?:metadata\.json|temporal_linear_svm_candidate\.joblib|development_support\.json)'
        r'|app/backend/collector_data/incident_state\.json'
        r'|app/backend/national_data/2023-01-01-10000/(?:coverage\.json|\d+_\d+/(?:static_features\.csv|static_grid\.geojson))'
        r'|app/backend/temporal_data/refresh\.json'
        r'|app/backend/temporal_data/\d{4}-\d{2}-\d{2}-10000/(?:coverage\.json|temporal_features\.csv|\d+_\d+/temporal_assessment\.geojson)')
    if not re.fullmatch(pattern,key):
        raise ValueError('Unexpected private research path')
    return ROOT/key


def research_request(method, path, **kwargs):
    token = os.environ['RESEARCH_TOKEN']
    return request(method, '/research/'+path, headers={'Authorization':'Bearer '+token}, **kwargs)


def restore_research():
    """Restore verified private state before an ephemeral runner performs inference."""
    from temporal_national import ROOT, TEMPORAL_ROOT, validate_assessment
    from validate_modis_replacement import OUT
    release=research_request('GET','latest').json()
    if not release:
        raise ValueError('Private research storage is unseeded; bootstrap existing verified local history first')
    with TemporaryDirectory(prefix='.research-restore-',dir=ROOT) as tmp:
        stage=Path(tmp)
        for key,hashes in release['manifest'].items():
            research_path(key)
            blocks=[]
            for digest in hashes:
                block=research_request('GET','blob/'+digest).content
                if hashlib.sha256(block).hexdigest()!=digest: raise ValueError('Private artifact digest mismatch')
                blocks.append(block)
            target=stage/key; target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(gzip.decompress(b''.join(blocks)))
        # Bootstrap inputs are immutable and must never silently replace local differences.
        for key in release['manifest']:
            if key.startswith('app/backend/temporal_data/'): continue
            source=stage/key; target=research_path(key)
            if key=='app/backend/collector_data/incident_state.json':
                from incident_updates import merge_private_incidents
                merge_private_incidents(json.loads(source.read_text(encoding='utf-8')))
                continue
            if target.exists() and target.read_bytes()!=source.read_bytes():
                raise ValueError('Local frozen research input differs from private state: '+key)
            target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists(): os.replace(source,target)
        metadata=json.loads((OUT/'metadata.json').read_text())
        temporal_stage=stage/'app/backend/temporal_data'
        TEMPORAL_ROOT.mkdir(parents=True,exist_ok=True)
        for folder in sorted(temporal_stage.glob('????-??-??-10000')):
            validate_assessment(folder,metadata['artifact_sha256'])
            target=TEMPORAL_ROOT/folder.name
            if target.exists():
                validate_assessment(target,metadata['artifact_sha256'])
            else:
                folder.rename(target)
        if (temporal_stage/'refresh.json').exists():
            os.replace(temporal_stage/'refresh.json',TEMPORAL_ROOT/'refresh.json')
    return release


def publish_research():
    from temporal_national import ROOT, TEMPORAL_ROOT, validate_assessment
    from validate_modis_replacement import verify
    metadata=verify()
    for folder in TEMPORAL_ROOT.glob('????-??-??-10000'):
        validate_assessment(folder,metadata['artifact_sha256'])
    previous=research_request('GET','latest').json()
    known={h for chunks in (previous or {}).get('manifest',{}).values() for h in chunks}
    manifest={}
    for path in research_paths():
        key=path.relative_to(ROOT).as_posix(); research_path(key)
        body=pack(path); chunks=[]
        for start in range(0,len(body),850000):
            block=body[start:start+850000]; digest=hashlib.sha256(block).hexdigest()
            if digest not in known:
                research_request('PUT','blob/'+digest,data=block); known.add(digest)
            chunks.append(digest)
        manifest[key]=chunks
    version=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
    if previous and previous['version']==version:
        print('Private research state unchanged'); return
    research_request('POST','finish',json={'version':version,'parent':(previous or {}).get('version'),'manifest':manifest})
    print('Published restricted research state:',version,'files:',len(manifest))


if __name__=="__main__":
    if '--research-restore' in sys.argv: restore_research()
    elif '--research-publish' in sys.argv: publish_research()
    else: publish("--seed" in sys.argv)

async def follow_publications():
    global SYNC_STATUS
    import asyncio
    import logging
    last_slot=None
    research_version=None
    failures=0
    while True:
        stage='Environmental snapshot'
        try:
            release=await asyncio.to_thread(lambda:request("GET","/api/publication").json())
            if release and last_slot!=release["slot"]:
                await asyncio.to_thread(restore,release,True)
                last_slot=release["slot"]
                marker=env.OUTPUT.with_name("cloud-publication.json")
                with NamedTemporaryFile(mode="w",dir=marker.parent,delete=False) as tmp:
                    json.dump({"slot":last_slot,"published":release["published"]},tmp)
                os.replace(tmp.name,marker)
            from incident_updates import sync_cloud_leads
            stage='Incident feed'
            reports=await asyncio.to_thread(lambda:request('GET','/api/reports').json())
            await asyncio.to_thread(sync_cloud_leads,reports)
            if os.getenv('RESEARCH_TOKEN'):
                stage='Private research snapshot'
                private=await asyncio.to_thread(lambda:research_request('GET','latest').json())
                if private and private['version']!=research_version:
                    await asyncio.to_thread(restore_research)
                    research_version=private['version']
            failures=0
            SYNC_STATUS={'state':'synced' if release else 'waiting','updated':datetime.now(UTC).isoformat(),
                         'detail':'Published snapshot' if release else 'No cloud snapshot has been published; retaining local data.'}
        except (requests.ConnectionError,requests.Timeout,requests.HTTPError) as error:
            failures+=1
            dns_failure=any(text in str(error).lower() for text in ('getaddrinfo failed','failed to resolve','nameresolutionerror'))
            reason=('Cloud hostname could not be resolved (DNS).' if dns_failure else
                    'Cloud request timed out.' if isinstance(error,requests.Timeout) else
                    'Cloud service returned HTTP '+str(error.response.status_code)+'.' if isinstance(error,requests.HTTPError) and error.response is not None else
                    'Could not connect to the cloud service.')
            detail=stage+': '+reason+' Cached data is retained; automatic retry is pending.'
            SYNC_STATUS={'state':'sync unavailable' if stage=='Environmental snapshot' else 'partial sync',
                         'updated':datetime.now(UTC).isoformat(),'detail':detail}
            logging.warning('%s Retrying in %s seconds.',detail,min(300,60*2**min(failures-1,3)))
        except Exception:
            failures+=1
            SYNC_STATUS={'state':'sync failed','updated':datetime.now(UTC).isoformat(),
                         'detail':stage+' could not be synchronized. Cached data is retained; see the backend log.'}
            logging.exception("Cloud snapshot sync failed; retrying")
        await asyncio.sleep(min(300,60*2**min(max(failures-1,0),3)))
