import unittest
from unittest.mock import patch
import scanner as s


class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.db = s.sqlite3.connect(":memory:")
        s.init(self.db)
        self.addCleanup(self.db.close)

    def test_minimum_and_costs(self):
        with patch("scanner.quote", side_effect=[(50000000,100),(10019000,101)]) as q:
            self.assertEqual(s.scan("Orca","Raydium"),(-1000,101))
            q.assert_called_with(s.SOL,s.USDC,50000000,"Raydium")

    def test_skew(self):
        with patch("scanner.quote", side_effect=[(50000000,100),(10100000,120)]):
            with self.assertRaises(ValueError):
                s.scan("Orca","Raydium")

    def test_counts(self):
        for i, net in enumerate([1,2,3,0,1,None,1,2]):
            s.record(self.db,100+i*25,0,net,i+1)
        report = s.report(self.db)
        self.assertEqual(report["days"][-1][1:],(7,8,2,3,1))
        self.assertEqual(len(report["events"]),2)

    def test_stale_and_gap(self):
        for t,slot in [(1,10),(20,10),(50,30),(200,70)]:
            s.record(self.db,t,0,100,slot)
        self.assertFalse(s.report(self.db)["events"])

    def test_midnight(self):
        for i in range(3):
            s.record(self.db,86380+i*25,0,50,i+1)
        self.assertEqual([r[3] for r in s.report(self.db)["days"][-2:]],[1,0])
