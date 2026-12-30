"""Dated releases, previous-day data and a delayed second reading."""
import datetime as dt
import json
import unittest

from economy import CHICAGO, CRUDE, economic_rows, eia_inventories, row
from unittest.mock import patch
from refresh_economy import update
from report_store import GOOD, read
from session import NY, plan


DAY="2026-12-30"
OIL="""Release_Date,Date,Region,Sourcekey,Value,Suppression_Flag
2026-12-23,2026-12-18,U.S.,WCESTUS1,423309.0,
2026-12-23,2026-12-18,U.S.,WCSSTUS1,100000.0,
2026-12-23,2026-12-18,PADD 1,WCESTUS1,12345.0,
2026-12-23,2026-12-04,U.S.,WCESTUS1,424555.0,
2026-12-23,2026-12-11,U.S.,WCESTUS1,422481.0,
"""


def chicago(stamp):
    item=dict(event_id=38,occurrence_time=stamp+"T14:45:00Z",actual=57.4,
              previous=55.3,forecast=54.2,precision=1)
    return "<title>United States Chicago PMI</title>"+json.dumps(dict(
        latest_release=item,next_release=dict(item,occurrence_time=DAY+"T14:45:00Z")))


class ClosingCalendar(unittest.TestCase):
    def setUp(self):
        self.pages={"ff_calendar_thisweek.json":[
            dict(country="USD",title=event,date=DAY+stamp+"-05:00")
            for event,stamp in [(CHICAGO,"T09:45:00"),(CRUDE,"T10:30:00"),("FOMC Meeting Minutes","T14:00:00")]],
            "chicago-pmi-38":chicago("2026-11-30"),"psw00.csv":OIL}

    def fetch(self,url,**kw):
        if "nasdaq.com" in url and url.endswith(DAY):
            return {"data":{"rows":[dict(country="United States",eventName=name,actual=val)
                             for name,val in [(CHICAGO,"57.4"),(CRUDE,"0.828M"),("GDP","3.1%")]]}}
        page=self.pages.get(url.rsplit("/",1)[-1])
        if page is None:
            raise TimeoutError
        return page

    def test_prior_next_and_undated_are_not_actuals(self):
        out=economic_rows(DAY,self.fetch)
        self.assertEqual([(r["name"],r["act"]) for r in out],[("시카고 PMI","–"),("원유 재고","–")])
        self.pages["ff_calendar_thisweek.json"]=[dict(country="USD",title="API Weekly Crude Oil Inventories",
                                                      date=DAY+"T16:30:00-05:00")]
        self.assertEqual(economic_rows(DAY,self.fetch),[])

    def test_commercial_inventory_changes_in_millions(self):
        self.assertEqual(eia_inventories("2026-12-23",self.fetch,dict(forecast="-0.1M")),
            dict(name="원유 재고",act="0.828M",prev="-2.074M",fc="-0.1M",dir=1))
        for bad in (OIL.replace("423309.0,","423309.0,S"),OIL.replace("12-11","12-10"),
                    OIL.replace("422481.0","-"),OIL+OIL.splitlines()[1].replace("423309","444444")):
            self.pages["psw00.csv"]=bad
            self.assertIsNone(eia_inventories("2026-12-23",self.fetch,{}))

    def test_independent_sources_without_weekly_schedule(self):
        del self.pages["ff_calendar_thisweek.json"]
        self.assertEqual(economic_rows("2026-11-30",self.fetch),
                         [dict(name="시카고 PMI",act="57.4",prev="55.3",fc="54.2",dir=1)])
        self.assertEqual(economic_rows("2026-12-23",self.fetch)[0]["act"],"0.828M")
        self.assertEqual(economic_rows(DAY,self.fetch),[])

    def test_date_and_released_verb_required_for_secondary_pmi(self):
        del self.pages["chicago-pmi-38"]
        page=('<div class="te-stream-repeater">The Chicago Business Barometer rose by 2.1 points '
              'to 57.4 in November 2026.<span class="te-stream-date">2026-11-30</span></div>')
        self.pages["chicago-pmi"]=page
        self.assertEqual(economic_rows("2026-11-30",self.fetch)[0]["act"],"57.4")
        for bad in (page.replace("November","October"),page.replace("rose","is expected to rise"),
                    page.replace("11-30","11-29")):
            self.pages["chicago-pmi"]=bad
            self.assertEqual(economic_rows("2026-11-30",self.fetch),[])

    def test_wrong_units(self):
        for value in ("54%","45M","123","-3"):
            self.assertIsNone(row("시카고 PMI",value,None,None))
        self.assertIsNone(row("원유 재고","1234",None,None))

    def test_other_rows_cannot_hide_a_missing_release_or_its_backup(self):
        extra=[dict(name="추가 지표 "+str(i),act="1") for i in range(4)]
        with patch("economy.tradingview",return_value=extra), \
                patch("economy.marketwatch",return_value=[dict(name="시카고 PMI",act="50")]):
            rows=economic_rows(DAY,self.fetch)
        self.assertEqual([r["name"] for r in rows[:2]],["시카고 PMI","원유 재고"])
        self.assertEqual([r["act"] for r in rows[:2]],["50","–"])
        report=dict(econ=extra)
        self.assertTrue(update(report,rows))
        self.assertIn("원유 재고",[r["name"] for r in report["econ"]])
        self.assertIn("일부 경제지표",report["notice"])

    def test_retry_until_both_are_released_without_overwriting_other_fields(self):
        # Simulate staggered arrivals with fixture values only, in memory.
        report=read(GOOD)
        report.update(day=DAY,at="2000-01-01T00:00:00Z",econ=[],notice="기타 · 경제지표 미수신")
        at=dt.datetime(2026,12,30,16,36,tzinfo=NY)
        self.assertEqual(plan(at.replace(hour=15),report),"skip")
        self.assertEqual(plan(at.replace(minute=3),dict(day="2026-12-29")),"build")
        self.pages["chicago-pmi-38"]=chicago(DAY)
        self.assertTrue(update(report,economic_rows(DAY,self.fetch)))
        self.assertIn("일부 경제지표 발표치 미수신",report["notice"])
        self.assertNotEqual(report["at"],"2000-01-01T00:00:00Z")
        self.assertEqual(plan(at,report),"economy")
        stamp=report["at"]
        self.assertFalse(update(report,[]))
        self.assertEqual(report["at"],stamp)
        del self.pages["chicago-pmi-38"]
        self.pages["psw00.csv"]=OIL.replace("12-23","12-30").replace("12-18","12-25").replace(
            "12-11","12-18").replace("12-04","12-11")
        self.assertTrue(update(report,economic_rows(DAY,self.fetch)))
        self.assertEqual(report["notice"],"기타")
        self.assertEqual([r["act"] for r in report["econ"]],["57.4","0.828M"])
        self.assertEqual(plan(at.replace(minute=50),report),"skip")
