import unittest
from clinic_access.fixture import load
from clinic_access.study import build
from clinic_access.verify_research import verify

class ResearchVerificationTests(unittest.TestCase):
    def test_sparse_graph_audit(self):
        result=verify(build(load()))
        self.assertEqual(result["cohort_origin_threshold_comparisons"],150)
        self.assertEqual(result["speed_threshold_checks"],20)
    def test_cohort_tamper(self):
        r=build(load())
        r["research"]["profiles"]["doctors"]["scenarios"]["baseline"]["thresholds"]["5"]["after"]["within"]+=1
        with self.assertRaises(ValueError):verify(r)
