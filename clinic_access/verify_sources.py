"""Independently reconcile the frozen York study to the original source bytes.

This is a release audit, not a replacement for the ingestion pipeline.
"""
import argparse,csv,hashlib,io,json,math,re,zipfile
from pathlib import Path
from collections import defaultdict,Counter
from scipy.spatial import cKDTree
from shapely.geometry import Point,LineString,shape,box
from shapely.ops import transform,unary_union
from shapely import make_valid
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
    for name,expected in lock.get("manifest_sha256",{}).items():
        path=root/name
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==expected,"Source manifest drift: "+name)
    return hashes

def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:return list(csv.reader(stream))

def postcode(s):return "".join(s.upper().split())

# Independently enumerate all eligible segments and verify modeled weights.
SPEEDS={"motorway":90,"motorway_link":40,"trunk":65,"trunk_link":35,"primary":50,"primary_link":30,"secondary":40,"secondary_link":25,"tertiary":35,"tertiary_link":25,"unclassified":30,"residential":25,"living_street":10,"service":15}

def geometry_and_weights(raw,report,ways,raw_nodes,project):
    positions={k:project.transform(v["lon"],v["lat"]) for k,v in raw_nodes.items()}
    segments=report["segments"];expected=set();excluded=Counter()
    for way,record in ways.items():
        tags=record.get("tags",{})
        if "highway" not in tags:continue
        cls=tags["highway"]
        access=next((tags[k] for k in ("motorcar","motor_vehicle","vehicle","access") if k in tags),"yes")
        if cls not in SPEEDS or tags.get("area")=="yes" or tags.get("construction") or tags.get("service") in ("parking_aisle","driveway","drive-through") or access not in ("yes","permissive","designated"):
            excluded["restricted_or_nonroad"]+=1;continue
        if tags.get("oneway","").lower() not in ("","yes","1","true","no","0","false","-1"):
            excluded["ambiguous_direction"]+=1;continue
        cap=SPEEDS[cls];m=re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(mph|km/h|kph)?",tags.get("maxspeed","").strip())
        speed=min(cap,float(m[1])*(1.609344 if m[2]=="mph" else 1)) if m and float(m[1])>0 else cap
        for i,(u,v) in enumerate(zip(record["nodes"],record["nodes"][1:])):
            u,v=str(u),str(v)
            if u==v:continue
            length=math.dist(positions[u],positions[v])
            if length<=0:continue
            sid=f"{way}:{i}";expected.add(sid);seg=segments[sid]
            require(math.isclose(seg["length_m"],length,rel_tol=1e-9,abs_tol=1e-8),"Road length mismatch "+sid)
            require(math.isclose(seg["minutes"],length*.06/speed,rel_tol=1e-9,abs_tol=1e-8),"Road weight mismatch "+sid)
    require(expected==set(segments),"Eligible segment population differs")
    require(dict(excluded)==report["quality"]["excluded_ways"],"Excluded way accounting differs")
    source=json.loads((raw/"flood.geojson").read_text())
    bounds=transform(project.transform,box(*report["provenance"]["buffer"]))
    geom=unary_union([transform(project.transform,make_valid(shape(f["geometry"]))).intersection(bounds) for f in source["features"]])
    require(geom.symmetric_difference(shape(report["hazard"])).area<1e-6,"Flood geometry differs from raw source")
    ids=list(report["nodes"]);tree=cKDTree([report["nodes"][k] for k in ids])
    exposed={}
    for group,limit in (("origins",500),("sites",300)):
        exposed[group]=set()
        for key,row in report[group].items():
            dist,_=tree.query(row["xy"])
            require(math.isclose(float(dist),row["snap_m"],rel_tol=1e-9,abs_tol=1e-7),"Snap distance differs "+key)
            if row["node"] is None:
                require(dist>limit,"Unjustified unsnapped point "+key);continue
            require(dist<=limit and math.isclose(math.dist(row["xy"],report["nodes"][row["node"]]),float(dist),abs_tol=1e-7),"Not nearest eligible road node "+key)
            line=LineString([row["xy"],report["nodes"][row["node"]]])
            if geom.covers(Point(row["xy"])) or (dist>0 and line.intersection(geom).length>0):exposed[group].add(key)
    require(exposed["origins"]==set(report["scenarios"]["compound"]["excluded_origins"]),"Exposed origin connector set differs")
    require(exposed["sites"]==set(report["scenarios"]["compound"]["closed_sites"]),"Exposed site connector set differs")
    return {"eligible_segments_reconciled":len(expected),"source_flood_features":len(source["features"]),
            "flood_area_m2":geom.area,"snap_checks":len(report["sites"])+len(report["origins"]),
            "exposed_origin_connectors":len(exposed["origins"]),"exposed_site_connectors":len(exposed["sites"])}

def street_corroboration(report,elements,ods_records,linked):
    """Address-string comparison and sensitivity, not a new premises register."""
    norm=lambda s:re.sub(r"[^A-Z0-9]","",s.upper())
    site_rows=[];strict=set()
    audit=report["research"]["facility_audit"]["sites"]
    for key in sorted(linked):
        m=audit[key]["registry_matches"][0]
        raw=ods_records[m["code"]]
        street=elements[key].get("tags",{}).get("addr:street","")
        address=" ".join(x for x in raw[4:9] if x)
        matched=bool(street and norm(street) in norm(address))
        if matched:strict.add(key)
        site_rows.append({"site":key,"name":audit[key]["name"],"osm_street":street,"ods_code":raw[0],
                          "ods_name":raw[1],"ods_address":address,"street_corroborated":matched})
    from .verify import costs,origin_cost
    result={}
    reference=report["research"]["profiles"]["registry"]["scenarios"]
    for key,s in report["scenarios"].items():
        _,distances=costs(report,set(s["blocked"]),strict-set(s["closed_sites"]))
        estimates={oid:origin_cost(report,distances,oid,set(s["excluded_origins"])) for oid in report["origins"]}
        by_threshold={}
        for t in report["thresholds"]:
            count=sum(row["population"] for oid,row in report["origins"].items() if estimates[oid] is not None and estimates[oid]<=t)
            original=reference[key]["thresholds"][str(t)]["after"]["within"]
            require(count<=original,"Removing a facility improved threshold coverage")
            by_threshold[str(t)]={"within":count,"difference_from_postcode_cohort":count-original}
        result[key]=by_threshold
    return {"postcode_corroborated":len(linked),"street_corroborated":len(strict),"sites":site_rows,
            "coverage_sensitivity":result,"note":"Normalized OSM street occurs in ODS address lines. This is string corroboration, not proof of current operation, access, ownership or address equivalence."}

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
    geometry=geometry_and_weights(raw,report,ways,raw_nodes,project)
    unique_codes={facility["sites"][k]["registry_matches"][0]["code"] for k in linked}
    require(len(unique_codes)==len(linked),"Multiple mapped locations share one corroborated ODS code")
    address=street_corroboration(report,elements,{v[0]:v for v in main+branches},linked)
    return {**geometry,"street_corroborated":address["street_corroborated"],"address_review":address,"distinct_corroborated_ods_codes":len(unique_codes),"locked_files":len(hashes),"national_oa_codes":len(national),"local_origins":len(local),
            "local_population":sum(census[k] for k in local),"road_nodes_checked":len(report["nodes"]),
            "physical_segments_checked":len(report["segments"]),"directional_arcs_checked":len(report["arcs"]),
            "mapped_sites_checked":len(report["sites"]),"ods_rows_checked":len(main)+len(branches),
            "active_gp_practices":len(practices),"unique_postcode_doctors":len(linked),"sha256":hashes}

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--study",type=Path,default=Path("results/york"));a=p.parse_args()
    lock=json.loads((a.root/"data/snapshot-lock.json").read_text());report=json.loads((a.study/"study.json").read_text())
    result=audit(a.root,report,lock)
    (a.study/"source-verification.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print("Locked source reconciliation:",json.dumps({k:v for k,v in result.items() if k not in ("sha256","address_review")}))
if __name__=="__main__":main()
