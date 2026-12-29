import datetime as dt
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_data as build
from editor import anchored_sections, complete_section
from session import plan
from economy import economic_rows, marketwatch, official_releases

DAY="2026-12-23"
NOW=dt.datetime(2026,12,23,16,45,tzinfo=build.NY)


class RecoveryTests(unittest.TestCase):
    def test_naver_requires_a_completed_date_and_consistent_prices(self):
        rows=[dict(localTradedAt=DAY+"T16:00:00-05:00", closePrice="25,028.96",
                   lowPrice="24,659.30", highPrice="25,039.29", compareToPreviousClosePrice="282.98",
                   worldIndexSymbol=".IXIC"),
              dict(localTradedAt="2026-12-22T16:00:00-05:00", closePrice="24,745.98")]
        with patch.object(build,"now",NOW), patch.object(build,"fetch",return_value=rows):
            self.addCleanup(build.naver_close.cache_clear)
            build.naver_close.cache_clear()
            day,quote=build.naver_close("^IXIC")
            self.assertEqual((day,quote["close"],quote["pct"]),(DAY,25028.96,1.14))
            for field,value in (("worldIndexSymbol",".INX"),("closePrice","25,028.11"),
                                ("localTradedAt",DAY+"T15:59:58-05:00")):
                with patch.dict(rows[0],{field:value}):
                    build.naver_close.cache_clear()
                    self.assertEqual(build.naver_close("^IXIC"),(None,{}))

    def test_christmas_eve_and_post_thanksgiving_bell(self):
        self.assertEqual(build.closing_hour(dt.date(2026,12,23)),16)
        self.assertEqual(build.closing_hour(dt.date(2026,12,24)),13)
        self.assertEqual(build.closing_hour(dt.date(2026,11,27)),13)
        self.assertEqual(build.closing_hour(dt.date(2026,11,20)),16)

    def test_conflicting_quotes(self):
        stock=dict(t="AMZN",close=272.50,chg=-.33)
        final=dict(h=273.50,l=270.01,c=273.24,pc=272.83,t=NOW.replace(minute=0).timestamp())
        verified=dict(close=273.24,chg=.41,pct=.15,low=270.01,high=273.50)
        with patch.object(build,"now",NOW), patch.object(build,"naver_close",return_value=(DAY,verified)):
            build.check_close(stock,{**final,"t":final["t"]-1},DAY)
            self.assertEqual(stock["close"],272.50)
            build.check_close(stock,final,DAY)
            self.assertEqual(stock,dict(t="AMZN",**verified))
            build.check_close(stock,{**final,"c":272.50},DAY)
            self.assertEqual(stock["close"],273.24)

    def test_ratio_must_match_session_and_ticker(self):
        text="NVIDIA (NVDA) options traded 5.44M contracts on Dec 23, 2026, with a put-call ratio of 0.69 ."
        self.assertEqual(build.option_ratio("NVDA",DAY,text),.69)
        self.assertIsNone(build.option_ratio("NVDA","2026-12-22",text))
        self.assertIsNone(build.option_ratio("GOOGL",DAY,text))

    def test_dated_releases_when_other_sources_fail(self):
        claims=dict(report="Weekly Jobless Claims",date=DAY,dateGMT=DAY+"T13:30:00Z",
                    actual="181K",forecast="190K",previous="181K")
        events=[claims,dict(claims,report="New Home Sales",actual=None),
                dict(claims,report="Durable Goods",dateGMT="2026-12-22T15:00:00Z"),
                dict(claims,report="3rd estimate GDP",date="2026-12-22")]
        data={"props":{"pageProps":{"calendarData":[dict(id=DAY,events=events)]}}}
        def fetch(url,**kwargs):
            if "marketwatch.com" in url:
                return '<script id="__NEXT_DATA__">'+json.dumps(data)+'</script>'
        self.assertEqual(economic_rows(DAY,fetch),
                         [dict(name="신규 실업수당",act="181K",fc="190K",prev="181K",dir=-1)])
        self.assertEqual(marketwatch("2026-12-22",fetch),[])
        self.assertEqual(marketwatch(DAY,lambda *args,**kw:"<html>blocked</html>"),[])

    def test_agency_release_dates_monthly_units_and_revisions(self):
        events={"Final GDP q/q":dict(forecast="4.3%"),"Core PCE Price Index m/m":{},
                "Core Durable Goods Orders m/m":dict(forecast="0.4%"),
                "Durable Goods Orders m/m":dict(forecast="-0.7%")}
        def fetch(url,**kw):
            if url.endswith("current-releases"):
                return '<a href="/news/2026/personal-income-and-outlays-november-2026">Release</a>'
            if "personal-income" in url:
                return ("December 23, 2026 BEA 26—57 Personal Income and Outlays "
                        "From the preceding month, the PCE price index increased 0.1 percent. "
                        "Excluding food and energy, the PCE price index increased 0.2 percent. "
                        "From the same month one year ago, it increased 3.4 percent.")
            if "gross-domestic" in url:
                return "Q3 2026 (3rd) +4.3% Q2 2026 +2.2% Real gross domestic product Current release: December 23, 2026"
            if "census.gov" in url:
                return ("FOR IMMEDIATE RELEASE: Wednesday, December 23, 2026 Monthly Advance Report on Durable Goods "
                        "New orders for manufactured durable goods in November decreased $5.7 billion or 1.6 percent. "
                        "This followed a 0.1 percent October increase.")
        data=official_releases(DAY,fetch,events)
        self.assertEqual([x["act"] for x in data],["0.2%","4.3%","-1.6%"])
        self.assertEqual([x["prev"] for x in data],["–","2.2%","0.1%"])
        self.assertEqual(data[2]["fc"],"-0.7%")
        self.assertEqual(official_releases("2026-12-22",fetch,events),[])

    def test_negative_evidence_when_watchlist_is_green(self):
        brief=["양자컴퓨터: 최근 급등에 따른 차익실현 매물 지속 아이온큐(-4.56%), 리게티컴퓨팅(-6.41%), 브로드컴(+2.75%)."]
        down=anchored_sections(brief,[],[dict(t="AMZN",close=273.24,pct=.15)],[])["down"]
        self.assertFalse(complete_section(down))
        self.assertIn("차익 실현",down)
        self.assertNotIn("4.56%",down)
        self.assertNotIn("브로드컴",down)
        self.assertNotIn("아마존",down)

    def test_short_copy_publishes_current_observations_and_schedules_retry(self):
        line="일부 종목은 투자 비용이 늘어날 수 있다는 우려로 하락했다."
        def collect(t):
            stock=dict(t=t,close=120,low=119,high=121,chg=1,pct=.84,pc=.57,
                       event="",short="수요 증가",why="수요 증가에 주가가 올랐다.")
            return stock,[]
        with TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREVIEW":"false","GITHUB_EVENT_NAME":"schedule"}), \
             patch.object(build,"target",Path(tmp)/"dashboard.json"), patch.multiple(build,now=NOW,chart=lambda t:(DAY,dict(close=120,pct=.84)),
                            telegram=lambda c:[],collect=collect,fin=lambda p:None,find_stories=lambda *a:{},
                            analyze=lambda *a,**kw:(dict(head="증시 마감",sum="",up="",down=line),[])), \
             patch("economy.economic_rows",return_value=[dict(name="GDP 성장률",act="4.3%")]):
            build.target.write_text(json.dumps(dict(day="2026-12-22",news=[dict(title="전날 기사")])))
            build.main()
            report=json.loads(build.target.read_text())
            self.assertEqual(report["day"],DAY)
            self.assertEqual(report["mood"]["down"],line)
            self.assertIn("하락 요인",report["notice"])
            self.assertEqual(report["news"],[])
            self.assertEqual([s["pc"] for s in report["stocks"]],[.57]*4)
            self.assertEqual(plan(NOW,report),"build")
