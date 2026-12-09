"""Pack frozen inputs, restore the published subset and verify release bytes."""
import argparse,base64,csv,gzip,hashlib,json,shutil,struct,zipfile
from pathlib import Path
from .verify_sources import lock_files
from .acquire import CENTROID_V3_MIRROR,request

MIRROR_FILES={f"data/raw/centroids-v3.{ext}":ext for ext in ("shp","dbf","prj")}
MANIFESTS=("data/raw/manifest.json","results/registry/manifest.json")
VIEWS={"desktop":(1440,1000),"tablet":(768,1024),"mobile":(390,844),"narrow":(320,800)}
SCREENSHOTS=("desktop-viewport.png","tablet-viewport.png","mobile-viewport.png","desktop-research.png","mobile-research-cohorts.png","mobile-research-roads.png")

def digest(raw):return hashlib.sha256(raw).hexdigest()

def load_lock(root):return json.loads((root/"data/snapshot-lock.json").read_text(encoding="utf-8"))

def public_members(lock):return set(lock["sha256"])-set(MIRROR_FILES)|set(MANIFESTS)

def pack(root,destination,full=False):
    lock=load_lock(root);lock_files(root,lock)
    members=(set(lock["sha256"])|set(MANIFESTS)) if full else public_members(lock)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name in sorted(members):
            info=zipfile.ZipInfo(name,date_time=(2026,12,9,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,(root/name).read_bytes(),compresslevel=9)
    with zipfile.ZipFile(destination) as z:
        if z.testzip() is not None or set(z.namelist())!=members:raise ValueError("Snapshot ZIP validation failed")
        for name in members & set(lock["sha256"]):
            if digest(z.read(name))!=lock["sha256"][name]:raise ValueError("Snapshot member changed")
    return destination

def restore(root,source):
    lock=load_lock(root)
    with zipfile.ZipFile(source) as z:
        names=z.namelist();expected=public_members(lock)
        full=set(lock["sha256"])|set(MANIFESTS)
        if len(names)!=len(set(names)) or set(names) not in (expected,full):raise ValueError("Unexpected snapshot members")
        # No extractall: only explicitly locked and known relative paths.
        for name in names:
            raw=z.read(name)
            if name in lock["sha256"] and digest(raw)!=lock["sha256"][name]:raise ValueError("Snapshot hash mismatch: "+name)
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    for name,ext in MIRROR_FILES.items():
        target=root/name;expected_hash=lock["sha256"][name]
        if target.exists() and digest(target.read_bytes())==expected_hash:continue
        raw=request(CENTROID_V3_MIRROR+"."+ext)
        if digest(raw)!=expected_hash:raise ValueError("Pinned centroid mirror differs: "+name)
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    lock_files(root,lock)
    print("Frozen snapshot restored; nine exact source hashes verified")

def png_size(path):
    head=path.read_bytes()[:24]
    if len(head)!=24 or head[:8]!=b"\x89PNG\r\n\x1a\n" or head[12:16]!=b"IHDR":raise ValueError("Invalid screenshot "+path.name)
    return struct.unpack(">II",head[16:24])

def release(root,study):
    lock=load_lock(root);lock_files(root,lock)
    raw=(study/"study.json").read_bytes()
    html=(study/"index.html").read_text(encoding="utf-8")
    encoded=html.split('const PACKED="',1)[1].split('"',1)[0]
    if gzip.decompress(base64.b64decode(encoded,validate=True))!=raw:raise ValueError("Lossless application payload differs")
    report=json.loads(raw)
    v=json.loads((study/"verification.json").read_text());r=json.loads((study/"research-verification.json").read_text());s=json.loads((study/"source-verification.json").read_text())
    if v["csv_rows_verified"]!=32100 or r["cohort_origin_threshold_comparisons"]!=21400 or s["locked_files"]!=9 or s["eligible_segments_reconciled"]!=49761:raise ValueError("Release gates not satisfied")
    shots=study/"screenshots"
    expected={f"{device}-{view}.png" for device in VIEWS for view in ("exposure","compound","viewport","research")}
    expected|={f"{device}-research-{section}.png" for device in ("mobile","narrow") for section in ("cohorts","speeds","roads","connections")}
    if set(p.name for p in shots.glob("*.png"))!=expected:raise ValueError("Unexpected screenshot set")
    for name in expected:
        w,h=png_size(shots/name);device=name.split("-")[0]
        if name.endswith("-viewport.png") and (w,h)!=VIEWS[device]:raise ValueError("Viewport size differs "+name)
        if w<=0 or h<=0:raise ValueError("Invalid image dimensions")
    pack(root,study/"frozen-inputs.zip",full=True)
    pack(root,study/"public-inputs.zip",full=False)
    # Preserve the OSM-derived road database separately under ODbL.
    graph={k:report[k] for k in ("nodes","segments","arcs","sites")}
    graph["licence"]="ODbL 1.0: https://opendatacommons.org/licenses/odbl/1-0/"
    graph["attribution"]="© OpenStreetMap contributors; flood-derived exposure values use Environment Agency Flood Map for Planning (OGL v3)"
    (study/"osm-derived.json.gz").write_bytes(gzip.compress(json.dumps(graph,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    files={p.relative_to(study).as_posix():{"bytes":p.stat().st_size,"sha256":digest(p.read_bytes())} for p in sorted(study.rglob("*")) if p.is_file() and p.name!="release-manifest.json"}
    manifest={"input_sha256":lock["sha256"],"source_manifest_sha256":lock.get("manifest_sha256",{}),"study_sha256":digest(raw),"application_bytes":len(html.encode()),"screenshot_count":len(expected),"files":files}
    (study/"release-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print("Release archive verified:",len(files),"files;",len(expected),"screenshots;",v["csv_rows_verified"],"CSV rows")

def publish(root,study,source_sha,run_id):
    manifest=json.loads((study/"release-manifest.json").read_text())
    for name,meta in manifest["files"].items():
        raw=(study/name).read_bytes()
        if len(raw)!=meta["bytes"] or digest(raw)!=meta["sha256"]:raise ValueError("Publication input drift: "+name)
    dest=root/"data/frozen";dest.mkdir(parents=True,exist_ok=True)
    for name,target in (("public-inputs.zip","york-public-inputs.zip"),("osm-derived.json.gz","york-osm-derived.json.gz")):
        shutil.copyfile(study/name,dest/target)
    shutil.copyfile(study/"release-manifest.json",dest/"release-manifest.json")
    captures=root/"docs/screenshots";captures.mkdir(parents=True,exist_ok=True)
    for name in SCREENSHOTS:shutil.copyfile(study/"screenshots"/name,captures/name)
    provenance={"source_commit":source_sha,"validation_run":run_id,"sha256":{name:digest((captures/name).read_bytes()) for name in SCREENSHOTS}}
    (captures/"manifest.json").write_text(json.dumps(provenance,indent=2)+"\n")
    readme=root/"README.md";text=readme.read_text(encoding="utf-8")
    start,end="<!-- SCREENSHOTS_START -->","<!-- SCREENSHOTS_END -->"
    if text.count(start)!=1 or text.count(end)!=1:raise ValueError("README screenshot markers missing")
    block="\n\n".join([start,"![York workbench desktop map](docs/screenshots/desktop-viewport.png)","Map data © OpenStreetMap contributors ([ODbL](https://www.openstreetmap.org/copyright)); Environment Agency, ONS and Ordnance Survey.","![Sensitivity and infrastructure experiments](docs/screenshots/desktop-research.png)","[Tablet](docs/screenshots/tablet-viewport.png) · [Mobile map](docs/screenshots/mobile-viewport.png) · [Mobile facility comparison](docs/screenshots/mobile-research-cohorts.png) · [Mobile roads](docs/screenshots/mobile-research-roads.png) · [Capture provenance](docs/screenshots/manifest.json)",end])
    readme.write_text(text[:text.index(start)]+block+text[text.index(end)+len(end):],encoding="utf-8")

def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=("restore","release","publish"));p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--study",type=Path,default=Path("results/york"));p.add_argument("--source",type=Path);p.add_argument("--source-sha");p.add_argument("--run-id");a=p.parse_args()
    if a.action=="restore":restore(a.root,a.source or a.root/"data/frozen/york-public-inputs.zip")
    elif a.action=="release":release(a.root,a.study)
    else:publish(a.root,a.study,a.source_sha,a.run_id)
if __name__=="__main__":main()
