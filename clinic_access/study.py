"""Build reproducible scenario comparisons, intervention results and map data."""
import argparse
import base64
import gzip
import csv
import json
import math
from pathlib import Path
from collections import defaultdict
from shapely.geometry import Point,mapping
from .network import Site,evaluate,compare,summarize,optimize
from . import fixture

SCENARIOS={
 "baseline":{"label":"Baseline","minimum":None,"bridges":False,"connectors":False},
 "exposure":{"label":"All intersecting segments","minimum":0,"bridges":False,"connectors":False},
 "partial":{"label":"At least 25% exposed","minimum":.25,"bridges":False,"connectors":False},
 "bridges":{"label":"Bridge exemption sensitivity","minimum":0,"bridges":True,"connectors":False},
 "compound":{"label":"Roads and site connectors","minimum":0,"bridges":False,"connectors":True}}
THRESHOLDS=(3,5,10,20,30)

def scenario(network,key):
    spec=SCENARIOS[key]
    blocked={k for k,v in network["segments"].items() if spec["minimum"] is not None and v["fraction"]>0 and v["fraction"]>=spec["minimum"] and not(spec["bridges"] and v["bridge"])}
    return blocked,network["site_exposed"] if spec["connectors"] else set(),network["origin_exposed"] if spec["connectors"] else set()

def candidates(network,base,threshold,blocked,excluded,limit=20):
    """Sample distinct safe candidate nodes, prioritized by underserved population.

    Rank origin-associated nodes by the population outside the threshold.
    Exclude hazard points, existing facility nodes and duplicate nodes.
    """
    demand=defaultdict(int)
    occupied={s.node for s in network["sites"]}
    for o in network["origins"]:
        if o.node and o.id not in excluded and o.node not in occupied and (base[o.id]["minutes"] is None or base[o.id]["minutes"]>threshold):
            if not network["hazard"].covers(Point(network["nodes"][o.node])):
                demand[o.node]+=o.population
    connected={n for a in network["arcs"] if a.segment not in blocked for n in (a.u,a.v)}
    ranked=sorted((n for n in demand if n in connected),key=lambda n:(-demand[n],n))
    return [Site("candidate/"+n,n) for n in ranked[:limit]]

def build(network,registry_root=None):
    nodes,arcs,sites,origins=[network[k] for k in ("nodes","arcs","sites","origins")]
    results={};baseline,_=evaluate(nodes,arcs,sites,origins)
    for key,spec in SCENARIOS.items():
        blocked,closed,excluded=scenario(network,key)
        rows,routes=evaluate(nodes,arcs,sites,origins,blocked,closed,excluded)
        for o in origins:
            b,s=baseline[o.id]["minutes"],rows[o.id]["minutes"]
            if s is not None and (b is None or s<b-1e-8):
                raise ValueError("Disruption improved baseline travel")
        thresholds={}
        for t in THRESHOLDS:
            matched,groups=compare(baseline,rows,t)
            before,after=summarize(baseline,t),summarize(rows,t)
            thresholds[str(t)]={"before":before,"after":after,"population_lost_within":before["within"]-after["within"],"groups":groups,"rows":matched}
        results[key]={"label":spec["label"],"blocked":sorted(blocked),"closed_sites":sorted(closed),"excluded_origins":sorted(excluded),
                     "blocked_length_m":math.fsum(network["segments"][s]["length_m"] for s in blocked),"thresholds":thresholds,"routes":routes}
    blocked,closed,excluded=scenario(network,"compound")
    base,_=evaluate(nodes,arcs,sites,origins,blocked,closed,excluded)
    interventions={}
    for t in THRESHOLDS:
        c=candidates(network,base,t,blocked,excluded)
        result=optimize(nodes,arcs,sites,origins,c,blocked,closed,excluded,t)
        result["candidates"]=[{"id":s.id,"node":s.node,"xy":nodes[s.node]} for s in c]
        gained=[o for o in origins if result["rows"][o.id]["minutes"] is not None and result["rows"][o.id]["minutes"]<=t and (base[o.id]["minutes"] is None or base[o.id]["minutes"]>t)]
        recovered=sum(o.population for o in gained if baseline[o.id]["minutes"] is not None and baseline[o.id]["minutes"]<=t)
        result["recovered_disruption_loss"]=recovered
        result["gain_preexisting_gap"]=sum(o.population for o in gained)-recovered
        interventions[str(t)]=result
    from .research import build as research_build
    research=research_build(network,scenario,registry_root,candidates)
    return {"research":research,"study":network["provenance"]["study"],"quality":network["quality"],"provenance":network["provenance"],
            "nodes":nodes,"segments":network["segments"],"arcs":{a.id:{"u":a.u,"v":a.v,"minutes":a.minutes,"segment":a.segment} for a in arcs},
            "origins":network["origin_meta"],"sites":network["site_meta"],"hazard":mapping(network["hazard"]),
            "boundary":mapping(network["study"]),"scenarios":results,"interventions":interventions,"thresholds":THRESHOLDS}

def export(report,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(report,allow_nan=False,separators=(",",":")).encode("utf-8")
    (out/"study.json").write_bytes(raw)
    with (out/"accessibility.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.writer(f);writer.writerow(["facility_population","scenario","threshold_minutes","origin","population","baseline_minutes","scenario_minutes","baseline_site","scenario_site","status","category"])
        cohorts={"reference":report["scenarios"],**{k:v["scenarios"] for k,v in report["research"]["profiles"].items()}}
        for profile,scenarios in cohorts.items():
            for key,s in scenarios.items():
                for t,res in s["thresholds"].items():
                    for oid,r in res["rows"].items():
                        writer.writerow([profile,key,t,oid,r["population"],r["baseline_minutes"],r["minutes"],r["baseline_site"],r["site"],r["status"],r["category"]])
    template=(Path(__file__).resolve().parents[1]/"web"/"index.html").read_text(encoding="utf-8")
    encoded=base64.b64encode(gzip.compress(raw,compresslevel=9,mtime=0)).decode("ascii")
    (out/"index.html").write_text(template.replace("__DATA__",encoded),encoding="utf-8")
    print("Study quality:",json.dumps(report["quality"]))
    for key,s in report["scenarios"].items():
        print(key,json.dumps({t:{"within":r["after"]["within"],"lost":r["population_lost_within"],"unreachable":r["after"]["unreachable"],"unknown":r["after"]["unknown"]} for t,r in s["thresholds"].items()}))
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture",action="store_true")
    p.add_argument("--registry",type=Path)
    p.add_argument("--data",type=Path,default=Path("data/raw"))
    p.add_argument("--output",type=Path,default=Path("results"))
    a=p.parse_args()
    if a.fixture:network=fixture.load()
    else:
        from .spatial import load
        network=load(a.data)
    export(build(network,a.registry),a.output)

if __name__=="__main__":main()
