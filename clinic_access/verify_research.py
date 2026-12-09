"""Independent audit of alternate facility cohorts, speed assumptions and restoration.

Uses SciPy sparse shortest paths, not the production graph implementation.
"""
import argparse,json,math
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra,connected_components
from scipy.spatial import cKDTree
from shapely.geometry import Point,LineString,shape
from pyproj import Transformer

def require(ok,message):
    if not ok:raise ValueError(message)
def equal(a,b,where):
    require((a is None and b is None) or (a is not None and b is not None and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8)),f"{where}: {a} != {b}")

class Audit:
    def __init__(self,report):
        self.r=report;self.ids=list(report["nodes"]);self.idx={k:i for i,k in enumerate(self.ids)}
        self.o=report["origins"];self.s=report["sites"];self.pop=sum(v["population"] for v in self.o.values())
        self.edges=list(report["arcs"].values());self.n=len(self.ids)
    def graph(self,blocked,road_factor=1):
        # Coalesce parallel directed arcs by minimum, not CSR summation.
        edges={}
        for a in self.edges:
            if a["segment"] in blocked:continue
            k=(self.idx[a["u"]],self.idx[a["v"]]);v=a["minutes"]/road_factor
            edges[k]=min(edges.get(k,float("inf")),v)
        rr,cc,ww=[],[],[]
        for (u,v),w in edges.items():rr.append(u);cc.append(v);ww.append(w)
        return csr_matrix((ww,(rr,cc)),shape=(self.n,self.n))
    def costs(self,site_ids,blocked,closed,excluded,road_factor=1,connector_factor=1):
        g=self.graph(blocked,road_factor)
        active=[self.s[k] for k in site_ids if k not in closed]
        if not active:values=np.full(self.n,np.inf)
        else:
            # Compute each site independently, then add its access connector.
            distances=dijkstra(g.T.tocsr(),directed=True,indices=[self.idx[s["node"]] for s in active])
            values=np.min(distances+np.array([s["snap_m"]*.06/4/connector_factor for s in active])[:,None],axis=0)
        out={}
        for oid,o in self.o.items():
            cost=values[self.idx[o["node"]]]+o["snap_m"]*.06/4/connector_factor if o["node"] is not None and oid not in excluded else np.inf
            out[oid]=float(cost) if np.isfinite(cost) else None
        return out
    def within(self,rows,t):
        return sum(self.o[k]["population"] for k,v in rows.items() if v is not None and v<=t)
    def stats(self,rows,summary,t):
        require(summary["population"]==self.pop,"Changed denominator")
        require(summary["within"]==self.within(rows,t),"Coverage mismatch")
        reachable=sum(self.o[k]["population"] for k,v in rows.items() if v is not None)
        unknown=sum(o["population"] for o in self.o.values() if o["node"] is None)
        require(summary["reachable"]==reachable and summary["unknown"]==unknown and summary["unreachable"]==self.pop-reachable-unknown,"Reachability mismatch")
        equal(summary["within_pct"],100*self.within(rows,t)/self.pop if self.pop else None,"Coverage percentage")
        equal(summary["reachable_mean_minutes"],sum(self.o[k]["population"]*v for k,v in rows.items() if v is not None)/reachable if reachable else None,"Reachable-only average")
    def scenario(self,s,ids,extra=(),road_factor=1,connector_factor=1):
        return self.costs(ids,set(s["blocked"])|set(extra),set(s["closed_sites"]),set(s["excluded_origins"]),road_factor,connector_factor)

def verify(report):
    a=Audit(report);r=report["research"];profiles=r["profiles"];counts=Counter()
    expected_doctors={k for k,v in r["facility_audit"]["sites"].items() if v["doctor_tag"]}
    expected_registry={k for k,v in r["facility_audit"]["sites"].items() if v["doctor_tag"] and len(v["registry_matches"])==1}
    for key,expected in (("doctors",expected_doctors),("registry",expected_registry)):
        if expected:require(set(profiles[key]["site_ids"])==expected,"Cohort membership mismatch")
        else:require(key not in profiles,"Unexpected empty cohort")
    for name,p in profiles.items():
        ids=p["site_ids"];base=a.scenario(p["scenarios"]["baseline"],ids)
        for key,s in p["scenarios"].items():
            ref=report["scenarios"][key]
            require(s["blocked"]==ref["blocked"] and set(s["closed_sites"])==set(ref["closed_sites"])&set(ids),"Changed physical scenario")
            calculated=a.scenario(s,ids)
            for t,v in s["thresholds"].items():
                t=int(t);a.stats(base,v["before"],t);a.stats(calculated,v["after"],t)
                require(v["population_lost_within"]==a.within(base,t)-a.within(calculated,t),"Matched cohort loss mismatch")
                require(set(v["rows"])==set(a.o),"Origin cohort mismatch")
                for oid,row in v["rows"].items():
                    equal(row["baseline_minutes"],base[oid],"Baseline "+oid);equal(row["minutes"],calculated[oid],"Scenario "+oid)
                    require(row["population"]==a.o[oid]["population"],"Origin population changed")
                    counts["cohort_origin_threshold_comparisons"]+=1
            for oid,v in calculated.items():
                if v is None:require(oid not in s["routes"],"Route without estimate");continue
                require(oid in s["routes"],"Missing route")
                node=a.o[oid]["node"];minutes=a.o[oid]["snap_m"]*.06/4
                target=s["thresholds"]["20"]["rows"][oid]["site"];require(target in ids and target not in s["closed_sites"],"Invalid route site")
                for aid in s["routes"][oid]:
                    arc=report["arcs"][aid];require(arc["u"]==node and arc["segment"] not in s["blocked"],"Invalid route chain")
                    node=arc["v"];minutes+=arc["minutes"]
                require(node==a.s[target]["node"],"Incorrect route endpoint")
                equal(minutes+a.s[target]["snap_m"]*.06/4,v,"Route cost")
                counts["cohort_route_chains"]+=1
        # Enumerate every shortlisted candidate subset of size zero, one or two.
        from itertools import combinations
        scenario=p["scenarios"]["compound"]
        disrupted=a.scenario(scenario,ids)
        graph=a.graph(set(scenario["blocked"]))
        excluded=set(scenario["excluded_origins"])
        for t,iv in p.get("interventions",{}).items():
            threshold=int(t);coverage={}
            for c in iv["candidates"]:
                distances=dijkstra(graph.T.tocsr(),directed=True,indices=[a.idx[c["node"]]])[0]
                coverage[c["id"]]={k for k,o in a.o.items() if o["node"] is not None and k not in excluded and (disrupted[k] is None or disrupted[k]>threshold) and distances[a.idx[o["node"]]]+o["snap_m"]*.06/4<=threshold}
            keys=sorted(coverage)
            choices=[()]+[(k,) for k in keys]+list(combinations(keys,2))
            def gain(choice):
                return sum(a.o[k]["population"] for k in set().union(*(coverage[x] for x in choice)))
            chosen=tuple(x["id"] for x in iv["selected"]);achieved=gain(chosen)
            reached=set().union(*(coverage[x] for x in chosen))
            require(achieved==iv["after"]["within"]-iv["before"]["within"],"Intervention coverage mismatch")
            recovered=sum(a.o[k]["population"] for k in reached if base[k] is not None and base[k]<=threshold)
            require(recovered==iv["recovered_disruption_loss"] and achieved-recovered==iv["gain_preexisting_gap"],"Recovery accounting mismatch")
            counts["candidate_subsets_compared"]+=len(choices)
            counts["greedy_gap_population"]+=max(gain(c) for c in choices)-achieved
    selected=profiles.get("registry",profiles.get("doctors"))
    ids=selected["site_ids"] if selected else list(a.s)
    base=report["scenarios"]["baseline"];compound=report["scenarios"]["compound"]
    for v in r["speed_sensitivity"]:
        before=a.scenario(base,ids,road_factor=v["road_speed_factor"],connector_factor=v["connector_speed_factor"])
        after=a.scenario(compound,ids,road_factor=v["road_speed_factor"],connector_factor=v["connector_speed_factor"])
        for t,s in v["thresholds"].items():
            t=int(t);a.stats(before,s["baseline"],t);a.stats(after,s["compound"],t)
            require(s["lost"]==a.within(before,t)-a.within(after,t),"Speed loss mismatch");counts["speed_threshold_checks"]+=1
    baseline=a.scenario(base,ids);disrupted=a.scenario(compound,ids)
    rr=r["restoration"]
    if rr:
        for row in rr["rows"]:
            restored=set(row["segments"])
            require(restored and restored<=set(compound["blocked"]),"Invalid restored segments")
            require(restored=={s for s in compound["blocked"] if s.split(":")[0]==row["way"]},"Incomplete restored way")
            changed=dict(compound);changed["blocked"]=sorted(set(compound["blocked"])-restored)
            after=a.scenario(changed,ids)
            for t,gain in row["additional_within"].items():
                require(gain==a.within(after,int(t))-a.within(disrupted,int(t)),"Restoration gain mismatch")
                counts["restoration_threshold_checks"]+=1
            require(row["newly_reachable"]==sum(a.o[k]["population"] for k,v in after.items() if v is not None and disrupted[k] is None),"Restoration reachability mismatch")
        from itertools import combinations
        expected={str(t):None for t in report["thresholds"]}
        pairs=0
        for first,second in combinations(rr["rows"],2):
            pairs+=1
            restored=set(first["segments"])|set(second["segments"])
            changed=dict(compound);changed["blocked"]=sorted(set(compound["blocked"])-restored)
            after=a.scenario(changed,ids)
            for t in expected:
                gain=a.within(after,int(t))-a.within(disrupted,int(t))
                ways=sorted([first["way"],second["way"]]);length=first["length_m"]+second["length_m"]
                ranking=(-gain,length,ways)
                if expected[t] is None or ranking<expected[t]:expected[t]=ranking
                counts["restoration_pair_threshold_checks"]+=1
        require(pairs==rr["pair_count"],"Pair count mismatch")
        for t,best in expected.items():
            actual=rr["best_pairs"][t]
            if best is None:require(actual is None,"Unexpected road pair")
            else:require((-actual["additional_within"],actual["length_m"],actual["ways"])==best,"Road pair optimum mismatch")
    nc,labels=connected_components(a.graph(set()),directed=False)
    cc=r["connectivity"]
    require(nc==cc["component_count"],"Component count mismatch")
    sizes=Counter(labels);largest=max(sizes,key=sizes.get)
    require(sizes[largest]==cc["largest_nodes"],"Largest component mismatch")
    site_counts=Counter(labels[a.idx[a.s[k]["node"]]] for k in ids)
    expected={k for k,v in baseline.items() if v is None and a.o[k]["node"] is not None}
    require(expected=={v["origin"] for v in cc["baseline_unreachable"]},"Baseline isolated origins differ")
    points=np.asarray([report["nodes"][k] for k in a.ids]);large=points[labels==largest]
    tree=cKDTree(large)
    for v in cc["baseline_unreachable"]:
        o=a.o[v["origin"]];label=labels[a.idx[o["node"]]]
        require(v["component_nodes"]==sizes[label] and v["component_sites"]==site_counts[label],"Component membership mismatch")
        distance,_=tree.query(o["xy"]);equal(float(distance),v["alternative_snap_m"],"Alternative connector distance")
        counts["connectivity_origin_checks"]+=1
    boundary=r["boundary_sensitivity"]
    if boundary["status"]=="evaluated":
        w,s,e,n=report["provenance"]["buffer"];inv=Transformer.from_crs(27700,4326,always_xy=True)
        lon,lat=inv.transform(points[:,0],points[:,1]);outside={k for k,x,y in zip(a.ids,lon,lat) if not(w<=x<=e and s<=y<=n)}
        removed={k for k,v in report["segments"].items() if v["u"] in outside or v["v"] in outside}
        require(len(removed)==boundary["excluded_segments"],"Boundary segment count mismatch")
        for key,v in boundary["scenarios"].items():
            original=a.scenario(report["scenarios"][key],ids)
            restricted=a.scenario(report["scenarios"][key],ids,removed)
            changed=[k for k,x in original.items() if (x is None)!=(restricted[k] is None) or (x is not None and restricted[k] is not None and abs(x-restricted[k])>1e-8)]
            require(v["changed_origins"]==len(changed),"Boundary origin count mismatch")
            for t,s in v["thresholds"].items():
                a.stats(original,s["reference"],int(t));a.stats(restricted,s["restricted"],int(t));counts["boundary_threshold_checks"]+=1
    return dict(counts)

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);root=p.parse_args().root
    report=json.loads((root/"study.json").read_text(encoding="utf-8"))
    result=verify(report)
    (root/"research-verification.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print("Independent sparse graph research verification:",json.dumps(result))
if __name__=="__main__":main()
