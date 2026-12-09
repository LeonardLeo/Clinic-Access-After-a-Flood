import unittest
from clinic_access.fixture import load
from clinic_access.study import build
from clinic_access.verify import verify

class VerificationTests(unittest.TestCase):
    def test_independent_fixture_audit(self):
        report=build(load())
        audit=verify(report)
        self.assertEqual(audit["geometry_segments_checked"],12)
        self.assertEqual(audit["matched_origin_threshold_comparisons"],150)
        self.assertEqual(audit["population_accounting_checks"],25)
        self.assertEqual(audit["candidate_coverage_audit"]["20"]["greedy_recovered"],750)
        self.assertEqual(audit["candidate_coverage_audit"]["20"]["gap"],0)

    def test_route_tampering_rejected(self):
        report=build(load())
        report["scenarios"]["exposure"]["routes"]["west"]=["1:f"]
        with self.assertRaises(ValueError):verify(report)

    def test_population_tampering_rejected(self):
        report=build(load())
        report["scenarios"]["exposure"]["thresholds"]["20"]["rows"]["west"]["population"]+=1
        with self.assertRaises(ValueError):verify(report)
