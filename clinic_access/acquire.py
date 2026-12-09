"""Acquire distinct, inspectable source snapshots; never substitute synthetic data.

Run once for a study snapshot, then reuse the saved raw files offline.
"""
import argparse
import hashlib
import json
import time
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen

CORE=(-1.13,53.93,-1.04,53.99)
BUFFER=(-1.18,53.90,-0.99,54.02)
CENTROIDS="https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/OA_December_2021_EW_PWC_V4/FeatureServer/0"
FLOOD="https://environment.data.gov.uk/KB6uNVj5ZcJr7jUP/ArcGIS/rest/services/Flood_Map_for_Planning/FeatureServer/1"
CENSUS="https://www.nomisweb.co.uk/output/census/2021/census2021-ts001.zip"
OVERPASS="https://overpass-api.de/api/interpreter"
ROADS="motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential|living_street|service"

def request(url,params=None,post=False):
    encoded=urlencode(params or {})
    target=url if post or not encoded else url+"?"+encoded
    req=Request(target,data=encoded.encode() if post else None,headers={"User-Agent":"ClinicAccessResearch/0.1 (public reproducibility study)"})
    for attempt in range(2):
        try:
            with urlopen(req,timeout=180) as r:
                return r.read()
        except OSError:
            if attempt:
                raise
            time.sleep(4)

def parse_json(raw):
    doc=json.loads(raw)
    if "error" in doc or "remark" in doc:
        raise ValueError(str(doc.get("error",doc.get("remark"))))
    return doc

def arcgis(url,bounds):
    params={"where":"1=1","geometry":",".join(map(str,bounds)),"geometryType":"esriGeometryEnvelope",
            "inSR":4326,"spatialRel":"esriSpatialRelIntersects","returnIdsOnly":"true","f":"json"}
    ids=parse_json(request(url+"/query",params))
    object_ids=ids.get("objectIds")
    if not object_ids or len(object_ids)!=len(set(object_ids)):
        raise ValueError("Empty or duplicate spatial object IDs")
    features=[]
    for start in range(0,len(object_ids),100):
        batch=sorted(object_ids)[start:start+100]
        doc=parse_json(request(url+"/query",{"objectIds":",".join(map(str,batch)),"outFields":"*","returnGeometry":"true","outSR":4326,"f":"geojson"},post=True))
        if doc.get("type")!="FeatureCollection" or len(doc["features"])!=len(batch) or doc.get("exceededTransferLimit"):
            raise ValueError("Incomplete spatial response")
        features.extend(doc["features"])
    return {"type":"FeatureCollection","features":features,"source_object_ids":sorted(object_ids)}

def acquire(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    manifest={"study":"York bounding-box study","core":CORE,"buffer":BUFFER,"retrieved_utc":datetime.now(timezone.utc).isoformat(),"sources":{}}
    def save(name,raw,url,query=None):
        (root/name).write_bytes(raw)
        manifest["sources"][name]={"url":url,"query":query,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
        print(name,len(raw),flush=True)
    south,west,north,east=BUFFER[1],BUFFER[0],BUFFER[3],BUFFER[2]
    bbox=f"{south},{west},{north},{east}"
    query=f'[out:json][timeout:120];(way["highway"~"^({ROADS})$"]({bbox});nwr["amenity"~"^(clinic|doctors)$"]({bbox});nwr["healthcare"~"^(clinic|doctor)$"]({bbox}););out body center;>;out skel qt;'
    osm=request(OVERPASS,{"data":query},post=True)
    if not parse_json(osm).get("elements"):
        raise ValueError("Empty OSM extract")
    save("osm.json",osm,OVERPASS,query)
    for name,url,bounds in (("centroids.geojson",CENTROIDS,CORE),("flood.geojson",FLOOD,BUFFER)):
        save(name,json.dumps(arcgis(url,bounds),separators=(",",":")).encode(),url,bounds)
    census=request(CENSUS)
    if not census.startswith(b"PK"):
        raise ValueError("Census download is not ZIP")
    save("ts001.zip",census,CENSUS)
    (root/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("data/raw"))
    acquire(p.parse_args().output)
