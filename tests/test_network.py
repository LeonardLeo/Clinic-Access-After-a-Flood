import math
import random
import unittest
import networkx as nx
from clinic_access.network import Arc,Site,Origin,validate,nearest,evaluate,compare,summarize,optimize
from clinic_access.fixture import load
from clinic_access.study import build,scenario

class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.n=load()
        self.args=[self.n[k] for k in ("nodes","arcs","sites","origins")]

    def test_known_fixture_baseline(self):
        rows,routes=evaluate(*self.args)
        self.assertEqual(rows["west"]["minutes"],12)
        self.assertEqual(rows["island"]["minutes"],11)
        self.assertEqual(summarize(rows,20)["within"],1000)
        self.assertEqual(summarize(rows,20)["unknown"],50)
        self.assertEqual(routes["west"],["0:f","1:f","2:f"])

    def test_known_disruption(self):
        blocked,closed,excluded=scenario(self.n,"exposure")
        rows,_=evaluate(*self.args,blocked,closed,excluded)
        self.assertEqual(rows["west"]["minutes"],28)
        self.assertEqual(rows["northwest"]["minutes"],23)
        self.assertIsNone(rows["island"]["minutes"])
        self.assertEqual(summarize(rows,20)["within"],250)
        self.assertEqual(summarize(rows,20)["unreachable"],250)

    def test_matched_population(self):
        r=build(self.n)
        result=r["scenarios"]["exposure"]["thresholds"]["20"]
        self.assertEqual(result["population_lost_within"],750)
        self.assertEqual(sum(result["groups"].values()),1050)
        self.assertEqual(result["groups"]["lost_threshold"],500)
        self.assertEqual(result["groups"]["disconnected"],250)

    def test_greedy_recovery(self):
        r=build(self.n)["interventions"]["20"]
        self.assertEqual(r["after"]["within"],1000)
        self.assertEqual([s["additional_within"] for s in r["selected"]],[500,250])

    def test_directed_road_not_reversed(self):
        nodes={"a":(0,0),"b":(1,0)}
        arcs=[Arc("f","s","a","b",2)]
        best,_=nearest(nodes,arcs,[Site("clinic","a")])
        self.assertNotIn("b",best)
        best,_=nearest(nodes,arcs,[Site("clinic","b")])
        self.assertEqual(best["a"],(2,"clinic"))

    def test_tie_uses_site_id(self):
        nodes={"a":(0,0),"b":(1,0),"c":(2,0)}
        arcs=[Arc("1","1","a","b",2),Arc("2","2","a","c",2)]
        best,_=nearest(nodes,arcs,[Site("z","b"),Site("a","c")])
        self.assertEqual(best["a"],(2,"a"))

    def test_empty_active_sites(self):
        rows,_=evaluate(*self.args,closed_sites={"clinic-east"})
        self.assertEqual(summarize(rows,20)["reachable"],0)
        self.assertEqual(summarize(rows,20)["unreachable"],1000)

    def test_connector_cost(self):
        nodes={"a":(0,0),"b":(1,0)}
        a=[Arc("f","s","a","b",2)]
        rows,_=evaluate(nodes,a,[Site("s","b",1)],[Origin("o","a",10,3)])
        self.assertEqual(rows["o"]["minutes"],6)

    def test_connector_exclusion(self):
        rows,_=evaluate(*self.args,excluded_origins={"west"})
        self.assertEqual(rows["west"]["status"],"origin_connector_exposed")
        self.assertIsNone(rows["west"]["minutes"])

    def test_unknown_segment_rejected(self):
        with self.assertRaises(ValueError):nearest(*self.args[:3],{"absent"})

    def test_invalid_graph(self):
        with self.assertRaises(ValueError):validate(self.n["nodes"],[Arc("x","x","a","b",-1)],[],[])
        with self.assertRaises(ValueError):validate(self.n["nodes"],self.n["arcs"],[],[Origin("x","a",-1)])

    def test_parallel_arcs(self):
        n={"a":(0,0),"b":(1,0)}
        a=[Arc("1","1","a","b",3),Arc("2","2","a","b",1)]
        self.assertEqual(nearest(n,a,[Site("s","b")])[0]["a"][0],1)
        self.assertEqual(nearest(n,a,[Site("s","b")],{"2"})[0]["a"][0],3)

    def test_random_independent_forward_routes(self):
        rng=random.Random(91)
        for trial in range(30):
            nodes={str(i):(i,0) for i in range(16)}
            arcs=[]
            for i in range(80):
                u,v=rng.sample(list(nodes),2)
                arcs.append(Arc(str(i),str(i),u,v,rng.randint(1,12)))
            sites=[Site("p","1",2),Site("q","3",3)]
            blocked={a.segment for a in rng.sample(arcs,15)}
            origins=[Origin(k,k,1,1) for k in nodes]
            actual,routes=evaluate(nodes,arcs,sites,origins,blocked)
            graph=nx.MultiDiGraph()
            graph.add_nodes_from(nodes)
            for a in arcs:
                if a.segment not in blocked:graph.add_edge(a.u,a.v,key=a.id,weight=a.minutes)
            for s in sites:graph.add_edge(s.node,"end",weight=s.minutes)
            by_id={a.id:a for a in arcs}
            for o in origins:
                try:expected=nx.shortest_path_length(graph,o.node,"end",weight="weight")+o.minutes
                except nx.NetworkXNoPath:expected=None
                self.assertEqual(actual[o.id]["minutes"],expected)
                if expected is not None:
                    chain=[by_id[x] for x in routes[o.id]]
                    node=o.node
                    for a in chain:
                        self.assertEqual(a.u,node)
                        self.assertNotIn(a.segment,blocked)
                        node=a.v
                    s=next(s for s in sites if s.id==actual[o.id]["site"])
                    self.assertEqual(node,s.node)
                    self.assertEqual(sum(a.minutes for a in chain)+s.minutes+o.minutes,expected)

if __name__=="__main__":unittest.main()
