import tempfile
import unittest
import zipfile
from pathlib import Path
from shapely.geometry import box
from clinic_access.spatial import speed,direction,eligible,census_populations,road_network,PROJECT

class SpatialTests(unittest.TestCase):
    def test_speed_mph_and_default(self):
        self.assertAlmostEqual(speed({"highway":"primary","maxspeed":"20 mph"}),32.18688)
        self.assertEqual(speed({"highway":"residential","maxspeed":"signals"}),25)
        self.assertEqual(speed({"highway":"residential","maxspeed":"60 mph"}),25)
    def test_direction(self):
        self.assertEqual(direction({"highway":"residential","oneway":"-1"}),(False,True))
        self.assertEqual(direction({"highway":"residential","oneway":"no","junction":"roundabout"}),(True,True))
        self.assertEqual(direction({"highway":"motorway"}),(True,False))
        self.assertEqual(direction({"highway":"residential","oneway":"reversible"}),(False,False))
    def test_access_precedence(self):
        self.assertFalse(eligible({"highway":"service","access":"private"}))
        self.assertTrue(eligible({"highway":"residential","access":"private","motorcar":"yes"}))
        self.assertFalse(eligible({"highway":"service","service":"driveway"}))
    def test_source_population_columns(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("census2021-ts001-oa.csv","geography code,Residence type: Total: All usual residents,Residence type: Lives in a household\nE001,30,27\nE002,50,45\n")
            self.assertEqual(census_populations(p),{"E001":30,"E002":50})
    def test_bad_population_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("census2021-ts001-oa.csv","geography code,Total: All usual residents\nE001,30\nE001,27\n")
            with self.assertRaises(ValueError):census_populations(p)
    def test_segment_intersection_and_direction(self):
        a=PROJECT(-1.10,53.95);b=PROJECT(-1.09,53.95)
        x=(a[0]+b[0])/2
        flood=box(x-20,min(a[1],b[1])-20,x+20,max(a[1],b[1])+20)
        doc={"elements":[{"type":"node","id":1,"lon":-1.10,"lat":53.95},{"type":"node","id":2,"lon":-1.09,"lat":53.95},{"type":"way","id":7,"nodes":[1,2],"tags":{"highway":"residential","oneway":"yes"}}]}
        n,arcs,s,_=road_network(doc,flood)
        self.assertEqual(len(arcs),1)
        self.assertEqual((arcs[0].u,arcs[0].v),("1","2"))
        self.assertGreater(s["7:0"]["fraction"],0)
        self.assertLess(s["7:0"]["fraction"],.25)
