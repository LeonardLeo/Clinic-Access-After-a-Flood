"""Independently reconcile the frozen York study to the original source bytes.

This is a release audit, not a replacement for the ingestion pipeline.
"""
import argparse,csv,hashlib,io,json,math,re,zipfile
from pathlib import Path
from collections import defaultdict
import shapefile
from pyproj import CRS,Transformer

def require(ok,message):
    if not ok:raise ValueError(message)

def lock_files(root,lock):
    hashes={}
    for name,expected in lock["sha256"].items():
        file=root/name
        require(file.is_file(),"Missing locked source: "+name)
        actual=hashlib.sha256(file.read_bytes()).hexdigest()
        require(actual==expected,"Snapshot drift: "+name)
        hashes[name]=actual
    return hashes

def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:return list(csv.reader(stream))

def postcode(s):return "".join(s.upper().split())

def audit(root,report,lock):
    hashes=lock_files(root,lock); raw=root/"data/raw"; registry=root/"results/registry"
    # Reconcile the national point set to the national census table, then
    # compare the local subset directly with the report and derived GeoJSON.
    census={}
    with zipfile.ZipFile(raw/"ts001.zip") as z:
        name=[n for n in z.namelist() if n.lower().endswith("census2021-ts001-oa.csv")]
        require(len(name)==1,"Unexpected Census member")
        rows=csv.DictReader(io.TextIOWrapper(z.open(name[0]),encoding="utf-8-sig"))
        for row in rows:
            k=row["geography code"]
            require(k not in census,"Duplicate Census code")
            census[k]=int(row["Residence type: Total; measures: Value"])
    crs=CRS.from_wkt((raw/"centroids-v3.prj").read_text())
    require(crs.to_epsg()==27700,"Centroid CRS drift")
    to_ll=Transformer.from_crs(crs,4326,always_xy=True)
    w,s,e,n=report["provenance"]["core"];national=set();local={}
    reader=shapefile.Reader(shp=str(raw/"centroids-v3.shp"),dbf=str(raw/"centroids-v3.dbf"))
    for rec in reader.iterShapeRecords():
        k=rec.record.as_dict()["OA21CD"].strip()
        require(k not in national and len(rec.shape.points)==1,"Invalid national centroid")
        national.add(k);x,y=rec.shape.points[0];lon,lat=to_ll.transform(x,y)
        if w<=lon<=e and s<=lat<=n:local[k]=(x,y,lon,lat)
    require(national==set(census) and len(national)==188880,"National OA code sets differ")
    derived={f["properties"]["OA21CD"]:f["geometry"]["coordinates"] for f in json.loads((raw/"centroids.geojson").read_text())["features"]}
    require(set(local)==set(derived)==set(report["origins"]),"Local OA membership differs")
    for k,(x,y,lon,lat) in local.items():
        o=report["origins"][k]
        require(o["population"]==census[k],"Census population mismatch "+k)
        require(math.dist(derived[k],(lon,lat))<1e-7 and math.dist(o["xy"],(x,y))<.01,"Centroid coordinate mismatch "+k)
    # Reconcile every retained OSM arc with consecutive source way nodes.
    osm=json.loads((raw/"osm.json").read_text())["elements"]
    elements={f'{v["type"]}/{v["id"]}':v for v in osm}
    require(len(elements)==len(osm),"Duplicate OSM element identity")
    raw_nodes={str(v["id"]):v for v in osm if v["type"]=="node"}
    ways={str(v["id"]):v for v in osm if v["type"]=="way"}
    project=Transformer.from_crs(4326,27700,always_xy=True)
    for k,p in report["nodes"].items():
        node=raw_nodes[k]
        require(math.dist(project.transform(node["lon"],node["lat"]),p)<1e-6,"Projected road node mismatch "+k)
    arc_by_segment=defaultdict(list)
    for key,a in report["arcs"].items():arc_by_segment[a["segment"]].append((key,a))
    for sid,seg in report["segments"].items():
        way,i=sid.split(":"); i=int(i);source=ways[way];tags=source["tags"]
        u,v=map(str,source["nodes"][i:i+2])
        require((u,v)==(seg["u"],seg["v"]),"Road node order mismatch "+sid)
        require(seg["class"]==tags["highway"],"Road class mismatch")
        value=tags.get("oneway","").lower()
        if value in ("yes","true","1"):expected={(u,v)}
        elif value=="-1":expected={(v,u)}
        elif value in ("no","false","0"):expected={(u,v),(v,u)}
        elif not value and (tags.get("junction")=="roundabout" or tags["highway"] in ("motorway","motorway_link")):expected={(u,v)}
        elif not value:expected={(u,v),(v,u)}
        else:raise ValueError("Ambiguous direction retained "+sid)
        found=arc_by_segment.pop(sid)
        require({(a["u"],a["v"]) for _,a in found}==expected and len(found)==len(expected),"Directed arc mismatch "+sid)
        require(all(math.isclose(a["minutes"],seg["minutes"],abs_tol=1e-10) for _,a in found),"Arc weight mismatch")
    require(not arc_by_segment,"Orphan road arcs")
    for key,site in report["sites"].items():
        record=elements[key]; point=record if record["type"]=="node" else record["center"]
        require(math.dist(project.transform(point["lon"],point["lat"]),site["xy"])<1e-6,"Site coordinate mismatch")
        require(all(record["tags"].get(k)==v for k,v in site["tags"].items()),"Site tag mismatch")
    # Parse the actual headerless NHS files independently. Exact postcode
    # matches are corroboration only; no name or current operational claim.
    main,branches=(read_csv(registry/name) for name in ("epraccur.csv","ebranchs.csv"))
    require(all(len(row)==27 for row in main+branches),"ODS column drift")
    practices={r[0]:r for r in main if r[12]=="ACTIVE" and r[25]=="RO76"}
    index=defaultdict(set)
    for v in practices.values():index[postcode(v[9])].add(v[0])
    for v in branches:
        if not v[11] and v[14] in practices and not re.search("VACCIN|COVID",v[1],re.I):index[postcode(v[9])].add(v[0])
    facility=report["research"]["facility_audit"];linked=set()
    for key,s in report["sites"].items():
        a=facility["sites"][key];pc=postcode(s["tags"].get("addr:postcode",""))
        expected=index[pc] if pc else set()
        require(expected=={m["code"] for m in a["registry_matches"]},"ODS match set differs "+key)
        if a["doctor_tag"] and len(expected)==1:linked.add(key)
    require(linked==set(report["research"]["profiles"]["registry"]["site_ids"]),"Registry population mismatch")
    require(facility["row_counts"]=={"epraccur.csv":len(main),"ebranchs.csv":len(branches)},"ODS row count differs")
    return {"locked_files":len(hashes),"national_oa_codes":len(national),"local_origins":len(local),
            "local_population":sum(census[k] for k in local),"road_nodes_checked":len(report["nodes"]),
            "physical_segments_checked":len(report["segments"]),"directional_arcs_checked":len(report["arcs"]),
            "mapped_sites_checked":len(report["sites"]),"ods_rows_checked":len(main)+len(branches),
            "active_gp_practices":len(practices),"unique_postcode_doctors":len(linked),"sha256":hashes}

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--study",type=Path,default=Path("results/york"));a=p.parse_args()
    lock=json.loads((a.root/"data/snapshot-lock.json").read_text());report=json.loads((a.study/"study.json").read_text())
    result=audit(a.root,report,lock)
    (a.study/"source-verification.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print("Locked source reconciliation:",json.dumps({k:v for k,v in result.items() if k!="sha256"}))
if __name__=="__main__":main()
