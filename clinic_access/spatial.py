"""Transform source snapshots into a metric, directed accessibility network."""
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from pathlib import Path
from collections import Counter
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import Point,LineString,box,shape
from shapely.ops import transform,unary_union
from shapely import make_valid,prepare
from .acquire import CORE,BUFFER
from .network import Arc,Site,Origin,validate

PROJECT=Transformer.from_crs(4326,27700,always_xy=True).transform
SPEEDS={"motorway":90,"motorway_link":40,"trunk":65,"trunk_link":35,"primary":50,"primary_link":30,
        "secondary":40,"secondary_link":25,"tertiary":35,"tertiary_link":25,"unclassified":30,
        "residential":25,"living_street":10,"service":15}

def speed(tags):
    raw=tags.get("maxspeed","")
    m=re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(mph|km/h|kph)?",raw.strip())
    if m and float(m[1])>0:
        value=float(m[1])*(1.609344 if m[2]=="mph" else 1)
        return min(SPEEDS[tags["highway"]],value)
    return SPEEDS[tags["highway"]]

def direction(tags):
    value=tags.get("oneway","").lower()
    if value in ("yes","1","true"):return (True,False)
    if value=="-1":return (False,True)
    if value in ("no","0","false"):return (True,True)
    if value or tags.get("junction")=="roundabout" or tags["highway"] in ("motorway","motorway_link"):
        return (True,False) if not value else (False,False)
    return (True,True)

def eligible(tags):
    if tags.get("highway") not in SPEEDS or tags.get("area")=="yes" or tags.get("construction") or tags.get("service") in ("parking_aisle","driveway","drive-through"):
        return False
    mode=next((tags[k] for k in ("motorcar","motor_vehicle","vehicle","access") if k in tags),"yes")
    return mode in ("yes","permissive","designated")

def road_network(doc,hazard):
    raw={str(e["id"]):(e["lon"],e["lat"]) for e in doc["elements"] if e["type"]=="node" and "lon" in e}
    projected={k:PROJECT(*p) for k,p in raw.items()}
    prepare(hazard)
    nodes={};arcs=[];segments={};skips=Counter()
    for e in doc["elements"]:
        tags=e.get("tags",{})
        if e["type"]!="way" or "highway" not in tags:continue
        if not eligible(tags):
            skips["restricted_or_nonroad"]+=1;continue
        forward,backward=direction(tags)
        if not forward and not backward:
            skips["ambiguous_direction"]+=1;continue
        for i,(u,v) in enumerate(zip(e["nodes"],e["nodes"][1:])):
            u,v=str(u),str(v)
            if u not in raw or v not in raw:raise ValueError("Missing road node")
            if u==v:continue
            a,b=projected[u],projected[v]
            line=LineString([a,b]);length=line.length
            if length<=0:continue
            sid=f'{e["id"]}:{i}'
            if sid in segments:raise ValueError("Duplicate road segment")
            frac=line.intersection(hazard).length/length if line.intersects(hazard) else 0
            minutes=length/speed(tags)*.06
            nodes[u]=a;nodes[v]=b
            segments[sid]={"u":u,"v":v,"length_m":length,"minutes":minutes,"fraction":min(1,frac),
                           "bridge":tags.get("bridge","no")!="no","name":tags.get("name","Unnamed road"),"class":tags["highway"]}
            if forward:arcs.append(Arc(sid+":f",sid,u,v,minutes))
            if backward:arcs.append(Arc(sid+":r",sid,v,u,minutes))
    if not segments:raise ValueError("No eligible road network")
    return nodes,arcs,segments,dict(skips)

def census_populations(path):
    with zipfile.ZipFile(path) as z:
        files=[n for n in z.namelist() if n.lower().endswith("census2021-ts001-oa.csv")]
        if len(files)!=1:raise ValueError("Expected one TS001 OA file")
        with z.open(files[0]) as f:
            reader=csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig"))
            keys=reader.fieldnames or []
            code=[k for k in keys if k.strip().lower()=="geography code"]
            total=[k for k in keys if k.strip().lower() in ("residence type: total; measures: value","residence type: total: all usual residents","total: all usual residents")]
            if len(code)!=1 or len(total)!=1:raise ValueError(f"Unrecognized census columns: {keys}")
            rows={}
            for r in reader:
                k=r[code[0]].strip()
                if k in rows:raise ValueError("Duplicate census OA")
                v=int(r[total[0]])
                if v<0:raise ValueError("Negative population")
                rows[k]=v
            return rows

def load(root):
    root=Path(root);manifest=json.loads((root/"manifest.json").read_text())
    required={"osm.json","flood.geojson","centroids.geojson","ts001.zip"}
    if manifest.get("failures") or not required<=set(manifest["sources"]):raise ValueError("Incomplete source snapshot")
    for name,meta in manifest["sources"].items():
        raw=(root/name).read_bytes()
        if len(raw)!=meta["bytes"] or hashlib.sha256(raw).hexdigest()!=meta["sha256"]:raise ValueError("Source hash mismatch: "+name)
    osm=json.loads((root/"osm.json").read_text())
    floods=json.loads((root/"flood.geojson").read_text())
    boundary=transform(PROJECT,box(*BUFFER))
    polys=[transform(PROJECT,make_valid(shape(f["geometry"]))).intersection(boundary) for f in floods["features"]]
    hazard=unary_union(polys)
    if hazard.is_empty or hazard.area<=0:raise ValueError("Empty hazard footprint")
    nodes,arcs,segments,skips=road_network(osm,hazard)
    ids=sorted(nodes);tree=cKDTree([nodes[k] for k in ids])
    def snap(xy,max_m):
        dist,index=tree.query(xy)
        n=ids[index]
        if dist>max_m:return None,float(dist),False
        line=LineString([xy,nodes[n]])
        return n,float(dist),bool(hazard.covers(Point(xy)) or (dist>0 and line.intersection(hazard).length>0))
    populations=census_populations(root/"ts001.zip")
    origins=[];origin_meta={};origin_exposed=set()
    centroids=json.loads((root/"centroids.geojson").read_text())
    for f in centroids["features"]:
        props=f["properties"]
        codes=[v for k,v in props.items() if k.upper()=="OA21CD"]
        if len(codes)!=1 or codes[0] not in populations:raise ValueError("Unmatched centroid")
        oid=codes[0]
        if oid in origin_meta:raise ValueError("Duplicate centroid")
        lon,lat=f["geometry"]["coordinates"][:2]
        if not box(*CORE).covers(Point(lon,lat)):raise ValueError("Centroid outside core")
        xy=PROJECT(lon,lat);node,dist,exposed=snap(xy,500)
        origins.append(Origin(oid,node,populations[oid],dist*.06/4 if node else 0))
        origin_meta[oid]={"xy":xy,"population":populations[oid],"snap_m":dist,"node":node}
        if exposed:origin_exposed.add(oid)
    if not origins or not sum(o.population for o in origins):raise ValueError("No residential demand")
    sites=[];site_meta={};site_exposed=set();rejected=[];seen_names=set()
    for e in sorted(osm["elements"],key=lambda e:(e["type"]!="node",e["id"])):
        t=e.get("tags",{})
        if t.get("amenity") not in ("clinic","doctors") and t.get("healthcare") not in ("clinic","doctor"):continue
        if t.get("access") in ("private","no"):continue
        point=e if e["type"]=="node" else e.get("center",{})
        if "lon" not in point:continue
        lon,lat=point["lon"],point["lat"]
        if not box(*BUFFER).covers(Point(lon,lat)):continue
        xy=PROJECT(lon,lat);sid=f'{e["type"]}/{e["id"]}'
        name=t.get("name","Unnamed mapped clinic")
        norm=re.sub(r"\W","",name.lower())
        # Same named feature within 100 m: prefer original node over footprint centroid.
        if norm!="unnamedmappedclinic" and any(n==norm and math.dist(xy,p)<100 for n,p in seen_names):
            rejected.append({"id":sid,"reason":"nearby same-name facility"});continue
        node,dist,exposed=snap(xy,300)
        if node is None:
            rejected.append({"id":sid,"reason":"facility snap >300 m","snap_m":dist});continue
        seen_names.add((norm,xy))
        sites.append(Site(sid,node,dist*.06/4))
        site_meta[sid]={"xy":xy,"name":name,"snap_m":dist,"node":node,"tags":{k:t[k] for k in ("amenity","healthcare","healthcare:speciality","addr:postcode","operator") if k in t}}
        if exposed:site_exposed.add(sid)
    if not sites:raise ValueError("No snapped primary care sites")
    validate(nodes,arcs,sites,origins)
    return dict(nodes=nodes,arcs=arcs,segments=segments,origins=origins,sites=sites,origin_meta=origin_meta,site_meta=site_meta,
                origin_exposed=origin_exposed,site_exposed=site_exposed,hazard=hazard,study=transform(PROJECT,box(*CORE)),
                provenance=manifest,quality={"excluded_ways":skips,"rejected_sites":rejected,
                "origin_count":len(origins),"site_count":len(sites),"population":sum(o.population for o in origins),
                "unsnapped_population":sum(o.population for o in origins if o.node is None),"road_segments":len(segments),"directed_arcs":len(arcs)})
