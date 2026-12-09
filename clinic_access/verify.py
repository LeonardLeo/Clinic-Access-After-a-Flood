"""Independent verification of exported scenario results, routes and candidate coverage.

The verifier consumes the exported report, not the production routing engine.
"""
import argparse
import base64
import gzip
import csv
import itertools
import json
import math
from pathlib import Path
import networkx as nx
import numpy as np
import shapely
from shapely.geometry import shape
from shapely import linestrings,intersection,length,intersects

def require(value,message):
    if not value:raise ValueError(message)

def equal(a,b,where):
    require((a is None and b is None) or (a is not None and b is not None and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8)),f"{where}: {a} != {b}")

def costs(report,blocked,sites):
    graph=nx.DiGraph()
    graph.add_nodes_from(report["nodes"])
    for a in report["arcs"].values():
        if a["segment"] in blocked:continue
        old=graph.get_edge_data(a["u"],a["v"],{}).get("weight",float("inf"))
        graph.add_edge(a["u"],a["v"],weight=min(old,a["minutes"]))
    for site in sites:
        s=report["sites"][site]
        cost=s["snap_m"]*.06/4
        old=graph.get_edge_data(s["node"],"__care__",{}).get("weight",float("inf"))
        graph.add_edge(s["node"],"__care__",weight=min(old,cost))
    graph.add_node("__care__")
    return graph,nx.single_source_dijkstra_path_length(graph.reverse(copy=False),"__care__",weight="weight")

def origin_cost(report,distances,oid,excluded):
    o=report["origins"][oid]
    if o["node"] is None or oid in excluded or o["node"] not in distances:return None
    return distances[o["node"]]+o["snap_m"]*.06/4

def verify(report):
    origins=report["origins"]
    segments=report["segments"]
    geometry=shape(report["hazard"])
    ids=list(segments)
    lines=linestrings(np.asarray([[report["nodes"][segments[k]["u"]],report["nodes"][segments[k]["v"]]] for k in ids]))
    lengths=length(lines);shapely.prepare(geometry)
    hits=intersects(geometry,lines)
    overlaps=np.zeros(len(lines));overlaps[hits]=length(intersection(lines[hits],geometry))
    fractions=overlaps/lengths
    for i,k in enumerate(ids):
        equal(lengths[i],segments[k]["length_m"],"Segment length "+k)
        equal(fractions[i],segments[k]["fraction"],"Hazard intersection "+k)
    expected={
        "baseline":set(),
        "exposure":{k for i,k in enumerate(ids) if fractions[i]>0},
        "partial":{k for i,k in enumerate(ids) if fractions[i]>=.25},
        "bridges":{k for i,k in enumerate(ids) if fractions[i]>0 and not segments[k]["bridge"]},
        "compound":{k for i,k in enumerate(ids) if fractions[i]>0}}
    require(set(report["scenarios"])==set(expected),"Scenario keys changed")
    total=sum(o["population"] for o in origins.values())
    baseline=None;checks=0;paths=0;comparisons=0
    summary={}
    graphs={}
    for name,blocked in expected.items():
        s=report["scenarios"][name]
        require(set(s["blocked"])==blocked,"Closure set mismatch: "+name)
        equal(s["blocked_length_m"],sum(segments[k]["length_m"] for k in blocked),"Blocked length")
        closed=set(s["closed_sites"]);excluded=set(s["excluded_origins"])
        active=set(report["sites"])-closed
        graph,dist=costs(report,blocked,active)
        graphs[name]=graph
        calculated={oid:origin_cost(report,dist,oid,excluded) for oid in origins}
        if name=="baseline":baseline=calculated
        require(baseline is not None,"Missing baseline")
        for oid,o in origins.items():
            v=calculated[oid]
            if v is None:
                require(oid not in s["routes"],"Route issued without estimate")
                continue
            require(oid in s["routes"],"Missing route")
            rows=s["thresholds"]["20"]["rows"]
            selected=rows[oid]["site"]
            require(selected in active,"Route uses closed or missing facility")
            node=o["node"];minutes=o["snap_m"]*.06/4
            for aid in s["routes"][oid]:
                a=report["arcs"][aid]
                require(a["u"]==node and a["segment"] not in blocked,"Illegal path")
                node=a["v"];minutes+=a["minutes"]
            site=report["sites"][selected]
            require(node==site["node"],"Route endpoint differs from selected facility")
            minutes+=site["snap_m"]*.06/4
            equal(minutes,v,"Route total "+oid)
            paths+=1
        for t,result in s["thresholds"].items():
            threshold=int(t)
            rows=result["rows"];require(set(rows)==set(origins),"Changed origin cohort")
            before=after=unknown=unreachable=0
            for oid,o in origins.items():
                b,v=baseline[oid],calculated[oid]
                pop=o["population"];r=rows[oid]
                require(r["population"]==pop,"Population changed")
                equal(r["baseline_minutes"],b,"Baseline cost "+oid)
                equal(r["minutes"],v,"Scenario cost "+oid)
                before+=pop if b is not None and b<=threshold else 0
                after+=pop if v is not None and v<=threshold else 0
                unknown+=pop if o["node"] is None else 0
                unreachable+=pop if o["node"] is not None and v is None else 0
                require(v is None or (b is not None and v>=b-1e-8),"Scenario improves baseline")
                comparisons+=1
            require(result["before"]["within"]==before and result["after"]["within"]==after and result["population_lost_within"]==before-after,"Threshold accounting mismatch")
            require(result["after"]["population"]==total and result["after"]["unknown"]==unknown and result["after"]["unreachable"]==unreachable,"Population denominator mismatch")
            require(sum(result["groups"].values())==total,"Outcome groups do not reconcile")
            checks+=1
        summary[name]={"blocked":len(blocked),"reachable_origins":sum(v is not None for v in calculated.values())}
    # Exhaustively evaluate all zero/one/two-site subsets of the candidate shortlist.
    # Candidate coverage sets suffice because nearest-site access is their union.
    graph=graphs["compound"];s=report["scenarios"]["compound"];excluded=set(s["excluded_origins"])
    optimization={}
    for t,iv in report["interventions"].items():
        threshold=int(t);base=s["thresholds"][t]["rows"]
        weights={oid:o["population"] for oid,o in origins.items()}
        coverage={}
        for c in iv["candidates"]:
            require(c["node"] in report["nodes"],"Candidate missing from graph")
            dist=nx.single_source_dijkstra_path_length(graph.reverse(copy=False),c["node"],weight="weight")
            coverage[c["id"]]={oid for oid in origins if (base[oid]["minutes"] is None or base[oid]["minutes"]>threshold) and (cost:=origin_cost(report,dist,oid,excluded)) is not None and cost<=threshold}
        def gain(ids):return sum(weights[oid] for oid in set().union(*(coverage[k] for k in ids)))
        candidate_ids=sorted(coverage)
        pairs=[()] + [(k,) for k in candidate_ids]+list(itertools.combinations(candidate_ids,2))
        optimum=max(gain(p) for p in pairs)
        chosen=tuple(v["id"] for v in iv["selected"]);achieved=gain(chosen)
        require(achieved==iv["after"]["within"]-iv["before"]["within"],"Candidate gain mismatch")
        require(achieved<=optimum,"Greedy exceeds exact shortlist optimum")
        gained=set().union(*(coverage[k] for k in chosen))
        recovered=sum(weights[k] for k in gained if baseline[k] is not None and baseline[k]<=threshold)
        require(iv["recovered_disruption_loss"]==recovered and iv["gain_preexisting_gap"]==achieved-recovered,"Recovery attribution mismatch")
        optimization[t]={"candidate_count":len(coverage),"subsets_compared":len(pairs),"greedy_recovered":achieved,"exact_shortlist_optimum":optimum,"gap":optimum-achieved}
    return {"geometry_segments_checked":len(ids),"matched_origin_threshold_comparisons":comparisons,
            "verified_route_chains":paths,"population_accounting_checks":checks,"population":total,
            "scenario_checks":summary,"candidate_coverage_audit":optimization}

def verify_csv(path,report):
    """Check each cohort/scenario/threshold/origin key and every exported field."""
    cohorts={"reference":report["scenarios"],**{k:v["scenarios"] for k,v in report["research"]["profiles"].items()}}
    columns=("facility_population","scenario","threshold_minutes","origin","population","baseline_minutes","scenario_minutes","baseline_site","scenario_site","status","category")
    seen=set()
    with path.open(encoding="utf-8",newline="") as f:
        reader=csv.DictReader(f)
        require(tuple(reader.fieldnames)==columns,"CSV schema changed")
        for row in reader:
            k=tuple(row[c] for c in columns[:4])
            require(k not in seen,"Duplicate exported cohort key")
            seen.add(k)
            profile,scenario,t,oid=k
            r=cohorts[profile][scenario]["thresholds"][t]["rows"][oid]
            values=[r[x] for x in ("population","baseline_minutes","minutes","baseline_site","site","status","category")]
            require([row[c] for c in columns[4:]]==["" if x is None else str(x) for x in values],"CSV row differs: "+str(k))
    expected=sum(len(t["rows"]) for cohort in cohorts.values() for s in cohort.values() for t in s["thresholds"].values())
    require(len(seen)==expected,"CSV cohort incomplete")
    return len(seen)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("results"))
    root=p.parse_args().root
    report=json.loads((root/"study.json").read_text(encoding="utf-8"))
    html=(root/"index.html").read_text(encoding="utf-8")
    encoded=html.split('const PACKED="',1)[1].split('"',1)[0]
    raw=gzip.decompress(base64.b64decode(encoded,validate=True))
    require(raw==(root/"study.json").read_bytes(),"Compressed payload bytes differ from study export")
    embedded=json.loads(raw)
    require(report==embedded,"Standalone application payload differs from export")
    audited=verify(report)
    audited["csv_rows_verified"]=verify_csv(root/"accessibility.csv",report)
    (root/"verification.json").write_text(json.dumps(audited,indent=2),encoding="utf-8")
    print("Independent study verification:",json.dumps(audited))

if __name__=="__main__":main()
