import unittest
from clinic_access.fixture import load
from clinic_access.study import scenario
from clinic_access.research import build,postcode,facility_audit
class ResearchTests(unittest.TestCase):
    def test_postcode_normalization(self):
        self.assertEqual(postcode(" yo1 7np "),"YO17NP")
    def test_reference_fixture_sensitivity(self):
        n=load();r=build(n,scenario)
        self.assertEqual(r["facility_audit"]["doctor_tagged"],1)
        self.assertEqual(r["profiles"]["doctors"]["scenarios"]["exposure"]["thresholds"]["20"]["population_lost_within"],750)
        self.assertEqual(len(r["speed_sensitivity"]),4)
        for s in r["speed_sensitivity"]:
            for t,x in s["thresholds"].items():self.assertGreaterEqual(x["lost"],0)
        self.assertTrue(all(all(g>=0 for g in x["additional_within"].values()) for x in r["restoration"]["rows"]))
    def test_speciality_excluded(self):
        n=load();n["provenance"]["sources"]={"x":{}}
        n["site_meta"]["clinic-east"]["tags"]={"amenity":"doctors","healthcare:speciality":"radiology"}
        self.assertEqual(facility_audit(n)[1],[])
