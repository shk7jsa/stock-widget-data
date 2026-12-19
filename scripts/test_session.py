from datetime import datetime, timezone
import unittest
from session import plan

class Gate(unittest.TestCase):
    def test_schedule(self):
        for month,day,hour in [(1,12,21),(7,13,20)]:
            at=lambda h,m: datetime(2026,month,day,h,m,tzinfo=timezone.utc)
            self.assertEqual(plan(at(hour-1,29),{}),"skip")
            self.assertEqual(plan(at(hour,7),{}),"build")
            report=dict(day=str(at(hour,7).date()),mood={"sum":"test"},stocks=[dict(close=10,why="test")]*4,news=[1]*20)
            self.assertEqual(plan(at(hour,29),report),"economy")
            report["econ"]=[{"act":"0%"}]
            self.assertEqual(plan(at(hour,29),report),"skip")
            report["news"]=[]
            self.assertEqual(plan(at(hour,29),report),"build")
    def test_manual(self):
        self.assertEqual(plan(datetime(2026,12,19,tzinfo=timezone.utc),{},False),"build")
if __name__=="__main__":
    unittest.main()
