"""Directed road accessibility, population-weighted evaluation and intervention scenarios.

Weights are modelled travel minutes, not measured journey times. A road segment
may have two directed arcs; disruptions operate on the physical segment ID.
"""
from dataclasses import dataclass
import heapq
import math
from collections import defaultdict

@dataclass(frozen=True)
class Arc:
    id: str
    segment: str
    u: str
    v: str
    minutes: float

@dataclass(frozen=True)
class Site:
    id: str
    node: str
    minutes: float = 0.0

@dataclass(frozen=True)
class Origin:
    id: str
    node: str | None
    population: int
    minutes: float = 0.0

def validate(nodes, arcs, sites, origins):
    if not nodes or not arcs:
        raise ValueError("Empty network")
    ids=set()
    segments={}
    for a in arcs:
        if a.id in ids or a.u not in nodes or a.v not in nodes or a.u==a.v or not math.isfinite(a.minutes) or a.minutes<=0:
            raise ValueError(f"Invalid arc {a}")
        ids.add(a.id)
        endpoints=frozenset((a.u,a.v))
        if segments.setdefault(a.segment,endpoints)!=endpoints:
            raise ValueError("Segment spans different endpoint pairs")
    for records in (sites,origins):
        seen=set()
        for r in records:
            if r.id in seen or (r.node is not None and r.node not in nodes) or not math.isfinite(r.minutes) or r.minutes<0:
                raise ValueError(f"Invalid point {r}")
            if isinstance(r,Site) and r.node is None:
                raise ValueError("Unsnapped facility")
            if isinstance(r,Origin) and (type(r.population) is not int or r.population<0):
                raise ValueError("Invalid population")
            seen.add(r.id)

def nearest(nodes, arcs, sites, blocked=frozenset()):
    """One reverse Dijkstra traversal; next arc pointers lead towards a site.

    Lexicographic site ID resolves exact equal-cost alternatives. This does not
    assume a road is reversible. Unreachable nodes are absent from the result.
    """
    rev=defaultdict(list)
    known={a.segment for a in arcs}
    if not set(blocked)<=known:
        raise ValueError("Unknown blocked segment")
    for a in arcs:
        if a.segment not in blocked:
            rev[a.v].append(a)
    best={}
    next_arc={}
    heap=[]
    for s in sorted(sites,key=lambda x:x.id):
        candidate=(s.minutes,s.id)
        if s.node not in best or candidate<best[s.node]:
            best[s.node]=candidate
            next_arc[s.node]=None
            heapq.heappush(heap,(*candidate,s.node))
    while heap:
        minutes,site,v=heapq.heappop(heap)
        if best.get(v)!=(minutes,site):
            continue
        for a in rev[v]:
            candidate=(minutes+a.minutes,site)
            if a.u not in best or candidate<best[a.u]:
                best[a.u]=candidate
                next_arc[a.u]=a
                heapq.heappush(heap,(*candidate,a.u))
    return best,next_arc

def access(origins, best, excluded=frozenset()):
    result={}
    for o in origins:
        hit=best.get(o.node) if o.id not in excluded else None
        result[o.id]={"minutes":hit[0]+o.minutes if hit else None,"site":hit[1] if hit else None,
                      "population":o.population,"status":"unsnapped" if o.node is None else "origin_connector_exposed" if o.id in excluded else "reachable" if hit else "unreachable"}
    return result

def route(node, next_arc):
    result=[]
    seen=set()
    while next_arc.get(node) is not None:
        if node in seen:
            raise ValueError("Cyclic route")
        seen.add(node)
        a=next_arc[node]
        result.append(a.id)
        node=a.v
    return result

def summarize(rows, threshold):
    if not math.isfinite(threshold) or threshold<=0:
        raise ValueError("Invalid threshold")
    total=sum(r["population"] for r in rows.values())
    reachable=sum(r["population"] for r in rows.values() if r["minutes"] is not None)
    within=sum(r["population"] for r in rows.values() if r["minutes"] is not None and r["minutes"]<=threshold)
    unknown=sum(r["population"] for r in rows.values() if r["status"]=="unsnapped")
    weighted=sum(r["population"]*r["minutes"] for r in rows.values() if r["minutes"] is not None)
    return {"population":total,"within":within,"reachable":reachable,"unreachable":total-reachable-unknown,
            "unknown":unknown,"within_pct":100*within/total if total else None,
            "reachable_mean_minutes":weighted/reachable if reachable else None}

def compare(baseline, scenario, threshold):
    if baseline.keys()!=scenario.keys():
        raise ValueError("Comparison population changed")
    rows={}
    for k,b in baseline.items():
        s=scenario[k]
        if b["population"]!=s["population"]:
            raise ValueError("Population weight changed")
        before,after=b["minutes"],s["minutes"]
        if before is None:
            category="unknown" if b["status"]=="unsnapped" else "baseline_unreachable"
        elif after is None:
            category="disconnected"
        elif before<=threshold<after:
            category="lost_threshold"
        elif after>before+1e-9:
            category="slower"
        elif after<before-1e-9:
            category="improved"
        else:
            category="unchanged"
        rows[k]={**s,"baseline_minutes":before,"baseline_site":b["site"],"change":None if before is None or after is None else after-before,"category":category}
    groups=defaultdict(int)
    for r in rows.values():
        groups[r["category"]]+=r["population"]
    return rows,dict(sorted(groups.items()))

def evaluate(nodes,arcs,sites,origins,blocked=frozenset(),closed_sites=frozenset(),excluded_origins=frozenset()):
    active=[s for s in sites if s.id not in closed_sites]
    best,pointers=nearest(nodes,arcs,active,blocked)
    rows=access(origins,best,excluded_origins)
    return rows,{o.id:route(o.node,pointers) for o in origins if rows[o.id]["minutes"] is not None}

def optimize(nodes,arcs,sites,origins,candidates,blocked,closed_sites,excluded_origins,threshold,k=2):
    """Greedy maximum coverage, with capped travel-minute reduction as tie-break.

    Candidates are hypothetical points, not validated buildings. Each stage
    considers every supplied remaining candidate; no claim of global optimality.
    """
    if k<0 or threshold<=0:
        raise ValueError("Invalid intervention specification")
    base,_=evaluate(nodes,arcs,sites,origins,blocked,closed_sites,excluded_origins)
    by_id={o.id:o for o in origins}
    active=[s for s in sites if s.id not in closed_sites]
    ids={s.id for s in sites}
    if len({c.id for c in candidates})!=len(candidates) or any(c.id in ids for c in candidates):
        raise ValueError("Duplicate candidate ID")
    coverage={c.id:access(origins,nearest(nodes,arcs,[c],blocked)[0],excluded_origins) for c in candidates}
    def merge(a,b):
        return {oid:(b[oid] if b[oid]["minutes"] is not None and (row["minutes"] is None or b[oid]["minutes"]<row["minutes"]) else row) for oid,row in a.items()}
    def cost(rows):
        return sum(by_id[oid].population*min(threshold*2,row["minutes"] if row["minutes"] is not None else threshold*2) for oid,row in rows.items())
    selected=[]
    remaining=sorted(candidates,key=lambda c:c.id)
    current=base
    initial=summarize(base,threshold)["within"]
    while remaining and len(selected)<k:
        ranked=[]
        for c in remaining:
            merged=merge(current,coverage[c.id])
            gain=summarize(merged,threshold)["within"]-summarize(current,threshold)["within"]
            ranked.append((gain,cost(current)-cost(merged),c.id,merged))
        gain,saved,cid,merged=min(ranked,key=lambda x:(-x[0],-x[1],x[2]))
        if gain<=0 and saved<=1e-9:
            break
        selected.append({"id":cid,"additional_within":gain,"capped_weighted_minutes_saved":saved,
                         "total_additional_within":summarize(merged,threshold)["within"]-initial})
        current=merged
        remaining=[c for c in remaining if c.id!=cid]
    return {"selected":selected,"before":summarize(base,threshold),"after":summarize(current,threshold),"rows":current}
