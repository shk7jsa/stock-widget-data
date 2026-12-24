from datetime import datetime, timezone
import unittest
from session import plan

class Gate(unittest.TestCase):
    def test_schedule(self):
        for month,day,hour in [(1,12,21),(7,13,20)]:
            at=lambda h,m: datetime(2026,month,day,h,m,tzinfo=timezone.utc)
            self.assertEqual(plan(at(hour-1,29),{}),"skip")
            self.assertEqual(plan(at(hour,7),{}),"build")
            report=dict(day=str(at(hour,7).date()),mood=dict.fromkeys(("sum","up","down"),"미국 증시는 대형 기술주가 상승세를 이끌었다.\n장중에는 국채 금리가 올라 일시적으로 밀렸다.\n오후에 매수세가 다시 유입되면서 상승 마감했다."),idx=[dict(close=10,pct=1)]*2,stocks=[dict(close=10,low=9,high=11,chg=0,pct=0,pc=.5,short="test",why="test")]*4,news=[dict(t=t,title=t+" "+["장기 원전 전력 공급 계약 체결","영업이익 전망치 상향 조정","이사회에 신규 사외이사 선임","신규 인공지능 서비스 공개","광고 부문 매출 성장세 둔화"][i],url="https://example.org/"+t+str(i))
                      for t in ("GOOGL","AMZN","NVDA","SPCX") for i in range(5)])
            report["mood"]["head"]="마감 시황"
            self.assertEqual(plan(at(hour,29),report),"economy")
            report["econ"]=[{"act":"0%"}]
            self.assertEqual(plan(at(hour,29),report),"skip")
            report["news"][1]["title"]="Google fixes a major weakness"
            self.assertEqual(plan(at(hour,29),report),"build")
            report["news"]=[]
            self.assertEqual(plan(at(hour,29),report),"build")
    def test_manual(self):
        self.assertEqual(plan(datetime(2026,12,19,tzinfo=timezone.utc),{},False),"build")
if __name__=="__main__":
    unittest.main()
