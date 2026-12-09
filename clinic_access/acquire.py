"""Acquire distinct, inspectable source snapshots; never substitute synthetic data.

Run once for a study snapshot, then reuse the saved raw files offline.
"""
import argparse
import csv
import io
import hashlib
import json
import time
import zipfile
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen

CORE=(-1.13,53.93,-1.04,53.99)
BUFFER=(-1.18,53.90,-0.99,54.02)
CENTROIDS="https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/OA_December_2021_EW_PWC_V4/FeatureServer/0"
FLOOD="https://environment.data.gov.uk/KB6uNVj5ZcJr7jUP/ArcGIS/rest/services/Flood_Map_for_Planning/FeatureServer/1"
CENTROID_ITEM="558170d37ab04f34845034db91a86914"
CENTROID_V3_MIRROR="https://raw.githubusercontent.com/JessArkesden/EV_charging/68d38f0b4eb6d03e75575dcb390013b1335d270e/Data/Output_Areas_2021_PWC_V3_-1981902074309169314/PopCentroids_EW_2021_V3"
CENTROID_CSV=("https://geoportal.statistics.gov.uk/api/download/v1/items/"+CENTROID_ITEM+"/csv?layers=0","https://opendata.arcgis.com/api/v3/datasets/"+CENTROID_ITEM+"_0/downloads/data?format=csv&spatialRefId=4326")
CENSUS="https://www.nomisweb.co.uk/output/census/2021/census2021-ts001.zip"
OVERPASS=("https://overpass.private.coffee/api/interpreter","https://overpass-api.de/api/interpreter")
ROADS="motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential|living_street|service"

def request(url,params=None,post=False):
    encoded=urlencode(params or {})
    target=url if post or not encoded else url+("&" if "?" in url else "?")+encoded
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

def centroid_csv(raw,bounds):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    names={n.strip().upper():n for n in reader.fieldnames or []}
    if "OA21CD" not in names:raise ValueError("Centroid CSV lacks OA21CD")
    pair=next(((names[x],names[y]) for x,y in (("LONG","LAT"),("LONGITUDE","LATITUDE"),("LON","LAT"),("X","Y")) if x in names and y in names),None)
    if not pair:raise ValueError("Centroid CSV lacks longitude/latitude: "+str(names))
    features=[];seen=set()
    for row in reader:
        code=row[names["OA21CD"]].strip()
        if code in seen or not code:raise ValueError("Duplicate or empty centroid code")
        seen.add(code)
        lon,lat=float(row[pair[0]]),float(row[pair[1]])
        if not(-8<lon<3 and 49<lat<57):raise ValueError("Centroid CSV coordinates are not WGS84 England/Wales")
        if bounds[0]<=lon<=bounds[2] and bounds[1]<=lat<=bounds[3]:
            features.append({"type":"Feature","properties":{"OA21CD":code},"geometry":{"type":"Point","coordinates":[lon,lat]}})
    if len(seen)!=188880 or not features:raise ValueError("Incomplete centroid CSV: "+str(len(seen)))
    return {"type":"FeatureCollection","features":features,"national_rows":len(seen)}

def centroid_shapefile(parts,census_path,bounds):
    """Validate the archived ONS V3 point geometry against the complete Census code set."""
    import shapefile
    from pyproj import CRS,Transformer
    crs=CRS.from_wkt(parts["prj"].decode("utf-8"))
    if crs.to_epsg()!=27700:raise ValueError("Centroid shapefile CRS is not British National Grid")
    trans=Transformer.from_crs(crs,4326,always_xy=True)
    reader=shapefile.Reader(shp=io.BytesIO(parts["shp"]),dbf=io.BytesIO(parts["dbf"]))
    if reader.shapeType!=shapefile.POINT:raise ValueError("Centroid geometry is not point data")
    with zipfile.ZipFile(census_path) as z:
        name=next(n for n in z.namelist() if n.lower().endswith("census2021-ts001-oa.csv"))
        rows=csv.DictReader(io.TextIOWrapper(z.open(name),encoding="utf-8-sig"))
        census={r["geography code"] for r in rows}
    seen=set();features=[]
    for sr in reader.iterShapeRecords():
        code=str(sr.record.as_dict()["OA21CD"]).strip()
        if code in seen or len(sr.shape.points)!=1:raise ValueError("Duplicate or invalid centroid")
        seen.add(code)
        lon,lat=trans.transform(*sr.shape.points[0])
        if not(-8<lon<3 and 49<lat<57):raise ValueError("Centroid outside national geography")
        if bounds[0]<=lon<=bounds[2] and bounds[1]<=lat<=bounds[3]:
            features.append({"type":"Feature","properties":{"OA21CD":code},"geometry":{"type":"Point","coordinates":[lon,lat]}})
    if seen!=census or len(seen)!=188880 or not features:
        raise ValueError("V3 centroid and Census code populations differ: "+str((len(seen),len(census),len(seen-census),len(census-seen))))
    return {"type":"FeatureCollection","features":features,"national_rows":len(seen),"version":"ONS V3 archive",
            "source_catalogue":"https://geoportal.statistics.gov.uk/datasets/b9b2b2440af240ce9d30a1d39a7507c2_0/explore"}

def acquire(root,resume=False):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    manifest={"study":"York bounding-box study","core":CORE,"buffer":BUFFER,"retrieved_utc":datetime.now(timezone.utc).isoformat(),"sources":{},"failures":{}}
    if resume and (root/"manifest.json").exists():
        previous=json.loads((root/"manifest.json").read_text())
        if previous["core"]!=list(CORE) or previous["buffer"]!=list(BUFFER):raise ValueError("Cannot resume a different study area")
        for name,meta in previous["sources"].items():
            raw=(root/name).read_bytes()
            if len(raw)!=meta["bytes"] or hashlib.sha256(raw).hexdigest()!=meta["sha256"]:raise ValueError("Cannot resume corrupt source "+name)
            manifest["sources"][name]=meta
        manifest["previous_retrieved_utc"]=previous["retrieved_utc"]
        for key in ("osm_base_timestamp","centroid_version","centroid_v4_failures"):
            if key in previous: manifest[key]=previous[key]
    def checkpoint():
        (root/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    def fail(name,error):
        manifest["failures"][name]=str(error)
        print("Source unavailable:",name,str(error),flush=True)
        checkpoint()
    def save(name,raw,url,query=None):
        (root/name).write_bytes(raw)
        manifest["sources"][name]={"url":url,"query":query,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"retrieved_utc":datetime.now(timezone.utc).isoformat()}
        print(name,len(raw),flush=True)
        checkpoint()
    south,west,north,east=BUFFER[1],BUFFER[0],BUFFER[3],BUFFER[2]
    bbox=f"{south},{west},{north},{east}"
    query=f'[out:json][timeout:120];(way["highway"~"^({ROADS})$"]({bbox});nwr["amenity"~"^(clinic|doctors)$"]({bbox});nwr["healthcare"~"^(clinic|doctor)$"]({bbox}););out body center;>;out skel qt;'
    # Independent providers are attempted even if one is unavailable.
    if "centroids.geojson" not in manifest["sources"]:
        errors=[]
        try:
            save("centroids.geojson",json.dumps(arcgis(CENTROIDS,CORE),separators=(",",":")).encode(),CENTROIDS,CORE)
        except (OSError,ValueError,KeyError) as e:
            errors.append(str(e))
            for url in CENTROID_CSV:
                try:
                    raw=request(url)
                    doc=centroid_csv(raw,CORE)
                    save("centroids-national.csv",raw,url)
                    save("centroids.geojson",json.dumps(doc,separators=(",",":")).encode(),url,{"bounds":CORE,"derived_from":"centroids-national.csv"})
                    break
                except (OSError,ValueError,KeyError) as e:
                    errors.append(url+": "+str(e))
            else:
                # V3 is a separately identified fallback, not assumed identical to V4.
                try:
                    if "ts001.zip" not in manifest["sources"]:
                        census=request(CENSUS)
                        if not census.startswith(b"PK"):raise ValueError("Census download is not ZIP")
                        save("ts001.zip",census,CENSUS)
                    parts={}
                    for ext in ("shp","dbf","prj"):
                        url=CENTROID_V3_MIRROR+"."+ext
                        name="centroids-v3."+ext
                        parts[ext]=(root/name).read_bytes() if name in manifest["sources"] else request(url)
                        if name not in manifest["sources"]:save(name,parts[ext],url)
                    doc=centroid_shapefile(parts,root/"ts001.zip",CORE)
                    save("centroids.geojson",json.dumps(doc,separators=(",",":")).encode(),CENTROID_V3_MIRROR,{"bounds":CORE,"version":"ONS V3 archive","derived_from":["centroids-v3.shp","centroids-v3.dbf","centroids-v3.prj"]})
                    manifest["centroid_version"]="V3 archive"
                    manifest["centroid_v4_failures"]=errors
                except (OSError,ValueError,KeyError,StopIteration) as e:fail("centroids.geojson","; ".join(errors+[str(e)]))
    if "flood.geojson" not in manifest["sources"]:
        try:save("flood.geojson",json.dumps(arcgis(FLOOD,BUFFER),separators=(",",":")).encode(),FLOOD,BUFFER)
        except (OSError,ValueError,KeyError) as e:fail("flood.geojson",e)
    if "ts001.zip" not in manifest["sources"]:
        try:
            census=request(CENSUS)
            if not census.startswith(b"PK"):raise ValueError("Census download is not ZIP")
            save("ts001.zip",census,CENSUS)
        except (OSError,ValueError) as e:fail("ts001.zip",e)
    if "osm.json" not in manifest["sources"]:
        errors=[]
        for endpoint in OVERPASS:
            try:
                osm=request(endpoint,{"data":query})
                doc=parse_json(osm)
                if not doc.get("elements"):raise ValueError("Empty OSM extract")
                save("osm.json",osm,endpoint,query)
                manifest["osm_base_timestamp"]=doc.get("osm3s",{}).get("timestamp_osm_base")
                break
            except (OSError,ValueError) as e:
                errors.append(endpoint+": "+str(e))
        else:fail("osm.json","; ".join(errors))
    checkpoint()
    if manifest["failures"]:
        raise RuntimeError("Incomplete source snapshot: "+str(manifest["failures"]))
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("data/raw"))
    p.add_argument("--resume",action="store_true")
    args=p.parse_args()
    acquire(args.output,args.resume)
