"""An invented network with known detours and isolated communities."""
from shapely.geometry import box,LineString
from .network import Arc,Site,Origin,validate

def load():
    nodes={"a":(0,0),"b":(1000,0),"c":(2000,0),"d":(3000,0),
           "e":(0,2000),"f":(1000,2000),"g":(2000,2000),"h":(3000,2000),
           "i":(4000,0),"j":(4000,2000),"k":(5000,2000)}
    hazard=box(1200,-400,1700,400).union(box(3850,300,4150,1800)).union(box(3500,1850,3700,2050))
    roads=[("a","b",4,0),("b","c",4,1),("c","d",4,0),("a","e",5,0),
           ("e","f",6,0),("f","g",6,0),("g","h",6,0),("h","d",5,0),
           ("d","i",4,0),("i","j",4,1),("j","k",3,0),("g","j",5,1)]
    segments={};arcs=[]
    for i,(u,v,t,fraction) in enumerate(roads):
        line=LineString([nodes[u],nodes[v]])
        sid=str(i);segments[sid]={"u":u,"v":v,"length_m":line.length,"minutes":t,"fraction":line.intersection(hazard).length/line.length,"bridge":i==1,"name":"Example road "+sid,"class":"residential"}
        arcs.extend([Arc(sid+":f",sid,u,v,t),Arc(sid+":r",sid,v,u,t)])
    sites=[Site("clinic-east","d")]
    origins=[Origin("west","a",300),Origin("northwest","e",200),Origin("northeast","g",150),Origin("island","k",250),Origin("east","i",100),Origin("unknown",None,50)]
    validate(nodes,arcs,sites,origins)
    return dict(nodes=nodes,arcs=arcs,segments=segments,origins=origins,sites=sites,
      origin_meta={o.id:{"xy":nodes[o.node] if o.node else (0,2700),"population":o.population,"node":o.node,"snap_m":0 if o.node else 600} for o in origins},
      site_meta={s.id:{"xy":nodes[s.node],"name":"Example clinic","node":s.node,"snap_m":0} for s in sites},
      origin_exposed=set(),site_exposed=set(),hazard=hazard,
      study=box(-500,-500,5500,3000),provenance={"study":"Invented validation network","sources":{}},
      quality={"origin_count":6,"site_count":1,"population":1050,"unsnapped_population":50,"road_segments":12,"directed_arcs":24})
