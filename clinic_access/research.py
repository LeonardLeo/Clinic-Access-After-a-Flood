"""Facility eligibility, short-threshold sensitivity and restoration experiments.

The previous broad facility result remains unchanged. Alternative cohorts use
the same population and physical graph, with their own matched baselines.
"""
import csv,hashlib,io,json,re,math
from pathlib import Path
from dataclasses import replace
from collections import defaultdict,Counter
import networkx as nx
from scipy.spatial import cKDTree
from shapely.geometry import LineString,Point
from .network import evaluate,compare,summarize,nearest,access,optimize

THRESHOLDS=(3,5,10,20,30)
def postcode(value):
    return re.sub(r"\s+","",value.upper())
def registry_rows(root):
    root=Path(root)
    manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    if manifest.get("failures"):raise ValueError("Incomplete official registry")
    rows={}
    for name in ("epraccur.csv","ebranchs.csv"):
        raw=(root/name).read_bytes();meta=manifest["sources"][name]
        if len(raw)!=meta["bytes"] or hashlib.sha256(raw).hexdigest()!=meta["sha256"]:raise ValueError("Registry hash mismatch")
        records=list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        if not records or any(len(row)!=27 for row in records) or len({row[0] for row in records})!=len(records):raise ValueError("Invalid headerless ODS 27-column report")
        rows[name]=records
    # epraccur includes other prescribing settings. RO76 plus ACTIVE is required.
    practices={v[0]:v for v in rows["epraccur.csv"] if v[12].upper()=="ACTIVE" and v[25]=="RO76"}
    result=[]
    for v in practices.values():
        result.append({"code":v[0],"name":v[1],"postcode":postcode(v[9]),"kind":"active GP practice","parent":None})
    # The branch report has no status column. Exclude legal-end dates, records
    # without an active GP parent and vaccination-labelled names; the report
    # cannot prove that every remaining branch delivers ordinary GP services.
    for v in rows["ebranchs.csv"]:
        if not v[11] and v[14] in practices and not re.search(r"VACCIN|COVID",v[1],re.I):
            result.append({"code":v[0],"name":v[1],"postcode":postcode(v[9]),"kind":"open-date branch with active GP parent","parent":v[14]})
    return result,{"source_manifest":manifest,"row_counts":{k:len(v) for k,v in rows.items()},"active_gp_practices":len(practices),"eligible_records":len(result)}

def facility_audit(network,registry_root=None):
    meta=network["site_meta"]; records=[];audit={"status":"not supplied"}
    if registry_root is not None:
        records,audit=registry_rows(registry_root)
        audit["status"]="official reports checked"
    by_pc=defaultdict(list)
    for r in records:
        if r["postcode"]:by_pc[r["postcode"]].append(r)
    doctor_ids=[];linked_ids=[];details={}
    for sid,s in meta.items():
        tags=s.get("tags",{})
        doctor=tags.get("amenity")=="doctors" or tags.get("healthcare")=="doctor"
        speciality=tags.get("healthcare:speciality","")
        if speciality and not set(speciality.split(";")) & {"general","general_practice","family_medicine"}:doctor=False
        if not network["provenance"].get("sources"):doctor=True
        pc=postcode(tags.get("addr:postcode",""))
        matches=by_pc.get(pc,[]) if pc else []
        if doctor:doctor_ids.append(sid)
        if doctor and len(matches)==1:linked_ids.append(sid)
        details[sid]={"name":s["name"],"postcode":pc,"doctor_tag":doctor,"registry_matches":matches,
                      "classification":"postcode-corroborated" if doctor and len(matches)==1 else "doctor-tagged only" if doctor else "other mapped care"}
    audit.update({"all_mapped":len(meta),"doctor_tagged":len(doctor_ids),"postcode_corroborated":len(linked_ids),
                  "sites":details,"definition":"Unique matching postcode in eligible ODS GP/branch records plus doctor tag. Not proof of identical premises, operating hours or treatment eligibility."})
    return audit,doctor_ids,linked_ids

def profile(network,ids,scenario_fn):
    nodes,arcs,origins=network["nodes"],network["arcs"],network["origins"]
    sites=[s for s in network["sites"] if s.id in ids]
    if not sites:return None
    baseline,_=evaluate(nodes,arcs,sites,origins)
    scenarios={}
    for key in ("baseline","exposure","partial","bridges","compound"):
        blocked,closed,excluded=scenario_fn(network,key)
        rows,routes=evaluate(nodes,arcs,sites,origins,blocked,closed,excluded)
        thresholds={}
        for t in THRESHOLDS:
            b,a=summarize(baseline,t),summarize(rows,t)
            matched,groups=compare(baseline,rows,t)
            if any(v["minutes"] is not None and (baseline[k]["minutes"] is None or v["minutes"]<baseline[k]["minutes"]-1e-8) for k,v in rows.items()):raise ValueError("Disruption improved travel")
            thresholds[str(t)]={"before":b,"after":a,"population_lost_within":b["within"]-a["within"],"rows":matched,"groups":groups}
        scenarios[key]={"blocked":sorted(blocked),"closed_sites":sorted(set(closed)&set(ids)),"excluded_origins":sorted(excluded),"blocked_length_m":math.fsum(network["segments"][k]["length_m"] for k in blocked),"thresholds":thresholds,"routes":routes}
    return {"site_ids":sorted(ids),"scenarios":scenarios}

def cohort_interventions(network,ids,scenario_fn,candidate_fn):
    """Use the same facility cohort for disrupted baseline and recovery."""
    nodes,arcs,origins=[network[k] for k in ("nodes","arcs","origins")]
    sites=[s for s in network["sites"] if s.id in ids]
    blocked,closed,excluded=scenario_fn(network,"compound")
    base,_=evaluate(nodes,arcs,sites,origins,blocked,closed,excluded)
    original,_=evaluate(nodes,arcs,sites,origins)
    result={}
    for t in THRESHOLDS:
        c=candidate_fn({**network,"sites":sites},base,t,blocked,excluded)
        iv=optimize(nodes,arcs,sites,origins,c,blocked,closed,excluded,t)
        iv["candidates"]=[{"id":s.id,"node":s.node,"xy":nodes[s.node]} for s in c]
        new=[o for o in origins if iv["rows"][o.id]["minutes"] is not None and iv["rows"][o.id]["minutes"]<=t and (base[o.id]["minutes"] is None or base[o.id]["minutes"]>t)]
        recovered=sum(o.population for o in new if original[o.id]["minutes"] is not None and original[o.id]["minutes"]<=t)
        iv["gain_preexisting_gap"]=sum(o.population for o in new)-recovered
        iv["recovered_disruption_loss"]=recovered
        result[str(t)]=iv
    return result

def speed_sensitivity(network,ids,scenario_fn):
    nodes,origins=network["nodes"],network["origins"]
    sites=[s for s in network["sites"] if s.id in ids]
    if not sites:return []
    blocked,closed,excluded=scenario_fn(network,"compound")
    results=[]
    for label,road_factor,connector_factor in (("Reference",1,1),("Road speeds 75%",.75,1),("Road speeds 50%",.5,1),("Road speeds 50%; connectors 2 km/h",.5,.5)):
        arcs=[replace(a,minutes=a.minutes/road_factor) for a in network["arcs"]]
        os=[replace(o,minutes=o.minutes/connector_factor) for o in origins]
        ss=[replace(s,minutes=s.minutes/connector_factor) for s in sites]
        before,_=evaluate(nodes,arcs,ss,os)
        after,_=evaluate(nodes,arcs,ss,os,blocked,closed,excluded)
        results.append({"label":label,"road_speed_factor":road_factor,"connector_speed_factor":connector_factor,
                        "thresholds":{str(t):{"baseline":summarize(before,t),"compound":summarize(after,t),"lost":summarize(before,t)["within"]-summarize(after,t)["within"]} for t in THRESHOLDS}})
    return results

def connectivity(network,scenario_fn,ids):
    nodes,arcs,origins=network["nodes"],network["arcs"],network["origins"]
    sites=[s for s in network["sites"] if s.id in ids]
    graph=nx.Graph();graph.add_nodes_from(nodes);graph.add_edges_from((a.u,a.v) for a in arcs)
    comps=sorted((sorted(c) for c in nx.connected_components(graph)),key=lambda c:(-len(c),c[0]))
    membership={n:i for i,c in enumerate(comps) for n in c}
    counts=Counter(membership[s.node] for s in sites)
    before,_=evaluate(nodes,arcs,sites,origins)
    largest=comps[0];tree=cKDTree([nodes[n] for n in largest])
    best,_=nearest(nodes,arcs,sites);rows=[]
    for o in origins:
        if before[o.id]["minutes"] is not None or o.node is None:continue
        xy=network["origin_meta"][o.id]["xy"]
        dist,idx=tree.query(xy);target=largest[idx]
        line=LineString([xy,nodes[target]])
        exposed=network["hazard"].covers(Point(xy)) or (dist>0 and line.intersection(network["hazard"]).length>0)
        estimate=best[target][0]+float(dist)*.06/4 if target in best else None
        rows.append({"origin":o.id,"population":o.population,"component_nodes":len(comps[membership[o.node]]),
                     "component_sites":counts[membership[o.node]],"alternative_node":target,"alternative_snap_m":float(dist),
                     "alternative_exposed":bool(exposed),"alternative_baseline_minutes":estimate if dist<=100 else None,
                     "status":"hypothetical connector only" if dist<=100 and estimate is not None else "no <=100 m reachable alternative"})
    return {"component_count":len(comps),"largest_nodes":len(largest),"baseline_unreachable":rows,
            "note":"Nearest largest-component node is a diagnostic counterfactual, not an asserted traversable connection. Original graph and outcomes are unchanged."}

def restoration(network,ids,scenario_fn,limit=16):
    nodes,arcs,origins=network["nodes"],network["arcs"],network["origins"]
    sites=[s for s in network["sites"] if s.id in ids]
    if not sites:return None
    blocked,closed,excluded=scenario_fn(network,"compound")
    base,_=evaluate(nodes,arcs,sites,origins,blocked,closed,excluded)
    graph=nx.Graph();graph.add_nodes_from(nodes);graph.add_edges_from((a.u,a.v) for a in arcs if a.segment not in blocked)
    components=list(nx.connected_components(graph));membership={n:i for i,c in enumerate(components) for n in c}
    disconnected=Counter()
    for o in origins:
        if o.node is not None and o.id not in excluded and base[o.id]["minutes"] is None:disconnected[membership[o.node]]+=o.population
    groups=defaultdict(list)
    for sid in sorted(blocked):groups[sid.split(":")[0]].append(sid)
    ranked=[]
    for way,segments in groups.items():
        touched={membership[network["segments"][s][end]] for s in segments for end in ("u","v")}
        potential=sum(disconnected[c] for c in touched)
        length=sum(network["segments"][s]["length_m"] for s in segments)
        ranked.append((way,segments,potential,length))
    # Structural shortlist only: disconnected population touching removed ways,
    # then exposed length. Does not assert which repairs are feasible.
    ranked=sorted(ranked,key=lambda x:(-x[2],-x[3],x[0]))[:limit]
    results=[]
    for way,segments,potential,length in ranked:
        restored=set(segments)
        rows,_=evaluate(nodes,arcs,sites,origins,set(blocked)-restored,closed,excluded)
        gain={str(t):summarize(rows,t)["within"]-summarize(base,t)["within"] for t in THRESHOLDS}
        if any(v<0 for v in gain.values()):raise ValueError("Restoration reduced coverage")
        results.append({"way":way,"name":network["segments"][segments[0]]["name"],"segments":segments,"length_m":length,
                        "adjacent_disconnected_population":potential,"additional_within":gain,
                        "newly_reachable":sum(o.population for o in origins if base[o.id]["minutes"] is None and rows[o.id]["minutes"] is not None)})
    from itertools import combinations
    pair_count=0;best={str(t):None for t in THRESHOLDS}
    base_within={str(t):summarize(base,t)["within"] for t in THRESHOLDS}
    for first,second in combinations(results,2):
        pair_count+=1
        restored=set(first["segments"])|set(second["segments"])
        rows,_=evaluate(nodes,arcs,sites,origins,set(blocked)-restored,closed,excluded)
        length=first["length_m"]+second["length_m"]
        for t in THRESHOLDS:
            key=str(t);gain=summarize(rows,t)["within"]-base_within[key]
            standalone=first["additional_within"][key]+second["additional_within"][key]
            pair={"ways":sorted([first["way"],second["way"]]),"names":[first["name"],second["name"]],
                  "length_m":length,"additional_within":gain,"sum_standalone_gains":standalone,
                  "interaction":gain-standalone}
            if best[key] is None or (-gain,length,pair["ways"])<(-best[key]["additional_within"],best[key]["length_m"],best[key]["ways"]):best[key]=pair
    return {"shortlist_count":len(results),"all_blocked_ways":len(groups),"rows":results,"pair_count":pair_count,"best_pairs":best,
            "definition":"Reopen all blocked physical segments on one shortlisted OSM way. Other road and connector closures remain. No costs or real repair feasibility are assumed."}

def boundary_sensitivity(network,ids,scenario_fn):
    """Exclude whole segments with either endpoint outside the requested buffer.

    Preserve original snapped origins and sites; never silently resnap them.
    This checks leakage through returned full OSM ways, not a wider buffer.
    """
    if not network["provenance"].get("sources"):return {"status":"not applicable to fixture"}
    from pyproj import Transformer
    from .acquire import BUFFER
    inverse=Transformer.from_crs(27700,4326,always_xy=True)
    nodes=network["nodes"];origins=network["origins"]
    sites=[s for s in network["sites"] if s.id in ids]
    if not sites:return {"status":"empty facility cohort"}
    w,s,e,n=BUFFER
    outside=set()
    for key,p in nodes.items():
        lon,lat=inverse.transform(*p)
        if not (w<=lon<=e and s<=lat<=n):outside.add(key)
    removed={key for key,seg in network["segments"].items() if seg["u"] in outside or seg["v"] in outside}
    results={}
    for key in ("baseline","compound"):
        blocked,closed,excluded=scenario_fn(network,key)
        ref,_=evaluate(nodes,network["arcs"],sites,origins,blocked,closed,excluded)
        restricted,_=evaluate(nodes,network["arcs"],sites,origins,set(blocked)|removed,closed,excluded)
        changed=[oid for oid,v in ref.items() if (v["minutes"] is None)!=(restricted[oid]["minutes"] is None) or (v["minutes"] is not None and restricted[oid]["minutes"] is not None and abs(v["minutes"]-restricted[oid]["minutes"])>1e-8)]
        results[key]={"changed_origins":len(changed),"changed_population":sum(ref[o]["population"] for o in changed),
                      "thresholds":{str(t):{"reference":summarize(ref,t),"restricted":summarize(restricted,t)} for t in THRESHOLDS}}
    return {"status":"evaluated","excluded_segments":len(removed),"outside_nodes":len(outside),"scenarios":results,
            "note":"Truncation sensitivity only. A wider routing buffer requires an independent larger-area source extract."}

def build(network,scenario_fn,registry_root=None,candidate_fn=None):
    audit,doctor,linked=facility_audit(network,registry_root)
    profiles={}
    for key,label,ids in (("doctors","Doctor-tagged features",doctor),("registry","ODS postcode-corroborated doctors",linked)):
        p=profile(network,ids,scenario_fn)
        if p:
            profiles[key]={**p,"label":label,"interventions":cohort_interventions(network,ids,scenario_fn,candidate_fn) if candidate_fn else {}}
    selected=linked or doctor or list(network["site_meta"])
    selected_label="ODS postcode-corroborated doctors" if linked else "Doctor-tagged features" if doctor else "All mapped features"
    return {"facility_audit":audit,"profiles":profiles,"sensitivity_cohort":selected_label,
            "speed_sensitivity":speed_sensitivity(network,selected,scenario_fn),
            "connectivity":connectivity(network,scenario_fn,selected),
            "boundary_sensitivity":boundary_sensitivity(network,selected,scenario_fn),
            "restoration":restoration(network,selected,scenario_fn)}
