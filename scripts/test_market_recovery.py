"""Regression checks for incomplete quotes, captions and repeated coverage."""
from copy import deepcopy
import datetime as dt
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_data as build
import run_dashboard as runner
from report_store import GOOD, read, save
from editor import anchored_sections, complete_section, include_closing_notes, translated_news
from newsroom import similar


NOW = dt.datetime(2026,12,29,16,35,tzinfo=build.NY)
COMP = {
    "symbol":"COMP", "assetClass":"INDEX", "marketStatus":"Global Trading Session",
    "primaryData":{"lastTradeTimestamp":"Dec 29, 2026", "lastSalePrice":"24,936.33",
                   "netChange":"-154.30", "percentageChange":"-0.61%"},
    "keyStats":{"previousclose":{"value":"25,090.63"},"dayrange":{"value":"24,882.17 - 25,114.65"}}
}


class MarketRecovery(unittest.TestCase):
    def test_fast_collection_only_just_before_seven_seoul(self):
        for when,expected in (("2026-12-30T06:52:59+09:00",False),("2026-12-30T06:53:00+09:00",True),
                              ("2026-07-09T21:56:00+00:00",True),("2026-12-29T22:01:00+00:00",False)):
            self.assertEqual(runner.near_deadline(dt.datetime.fromisoformat(when)),expected)

    def test_late_collector_leaves_checkout_clean_when_corrected_live(self):
        complete=read(GOOD)
        complete["day"]=dt.datetime.now(build.NY).date().isoformat()
        complete["at"]=dt.datetime.now(dt.timezone.utc).isoformat()
        partial=deepcopy(complete)
        partial["idx"][1].update(close=None,pct=None)
        env=dict(GITHUB_ACTIONS="true",GITHUB_EVENT_NAME="schedule",PREVIEW="false",
                 GITHUB_REPOSITORY="shk7jsa/stock-widget-data")
        with TemporaryDirectory() as folder, patch.dict(os.environ,env):
            live,backup=Path(folder)/"live",Path(folder)/"backup"
            save(live,partial)
            def response(report):
                return io.BytesIO(json.dumps(report).encode())
            with patch.object(runner,"urlopen",return_value=response(complete)), \
                 patch.object(runner,"collect",side_effect=lambda task,path,fast:save(path,dict(partial,notice="late"))):
                runner.run("build",live,backup)
            self.assertEqual(read(live),partial)
            self.assertFalse(backup.exists())
            with patch.object(runner,"urlopen",return_value=response(dict(partial,notice="other"))):
                self.assertFalse(runner.superseded(complete["day"],partial))
            with patch.object(runner,"urlopen",side_effect=TimeoutError):
                self.assertFalse(runner.superseded(complete["day"],partial))

    def test_official_close_when_other_sources_lag(self):
        old=("2026-12-28",dict(close=25090.63))
        with patch.multiple(build, now=NOW, daily=lambda t:old, naver_close=lambda t:old,
                            fetch=lambda url,**kw:{"data":COMP} if "/COMP/" in url else None):
            day,quote=build.chart("^IXIC")
            self.assertEqual((day,quote["close"],quote["pct"]),("2026-12-29",24936.33,-.61))
            self.assertEqual(build.chart("^GSPC"),old)

    def test_no_intraday_wrong_index_or_inconsistent_close(self):
        for key,value in (("symbol","NDX"),("marketStatus","Market Open"),
                          ("lastTradeTimestamp","Dec 28, 2026"),("lastTradeTimestamp","Dec 30, 2026"),
                          ("lastSalePrice","24,925.00"),("netChange","154.30"),("percentageChange","4.50%")):
            data=deepcopy(COMP)
            (data if key in data else data["primaryData"])[key]=value
            with patch.multiple(build,now=NOW,fetch=lambda *a,**kw:{"data":data}):
                self.assertEqual(build.nasdaq_composite(),(None,{}))
        with patch.multiple(build,now=NOW.replace(hour=15),fetch=lambda *a,**kw:{"data":COMP}):
            self.assertEqual(build.nasdaq_composite(),(None,{}))

    def test_one_event_across_different_rewrites(self):
        for ticker,a,b in [
            ("GOOGL","구글, 최신 AI 모델 2종 코드 도난","알파벳, Gemini AI 모델 코드 해킹 피해 공개"),
            ("GOOGL","성탄절 구글 AI 테스트 환경 침입","구글 제미나이가 뚫렸다…AI 해킹 일파만파"),
            ("GOOGL","구글플레이, 인하 수수료 적용","과징금 받은 구글, 수수료율 기존 계획 유지"),
            ("NVDA","엔비디아 GPU 독주에 균열…AI 반도체 경쟁 본격화","엔비디아 중심 시장에 변화…구글·AMD 추격 가속"),
            ("SPCX","스페이스X, 달까지 위성통신 사업 확장 추진","스페이스X, 루나링크 FCC 승인 신청"),
            ("SPCX","스페이스X도 엔비디아 칩 같은 가격","머스크, 스페이스X 엔비디아 칩 할인설 반박")
        ]:
            self.assertTrue(similar(ticker,a,b),(a,b))
        a="엔비디아 중심 AI 반도체 시장에 변화…구글·AMD 추격 가속"
        b="엔비디아 GPU 독주에 균열…AI 반도체 경쟁 본격화"
        items=[dict(t=t,url="https://example.org/"+t,title=s,src="뉴스") for t,s in (("GOOGL",a),("NVDA",b))]
        self.assertEqual(len(translated_news(items,[a,b],[])),1)
        self.assertFalse(similar("GOOGL",a,"구글, 최신 AI 모델 2종 코드 도난"))

    def test_only_current_cited_closing_note_can_fill_one_missing_slot(self):
        url="https://t.me/ehdwl/11445"
        stock=dict(t="AMZN",short="연말 온라인 쇼핑 기대에 낙폭 제한",
                   why="연말 온라인 쇼핑 기대가 낙폭을 제한했다는 분석이다.",
                   whyKind="company",whySources=[url])
        items=[dict(t="AMZN",title="아마존, 계단 오르는 배달 로봇 시험 재개",
                    url="https://example.org/a",src="뉴스")]
        notes=[("마감 보고",url)]
        self.assertEqual(include_closing_notes([stock],items,[]),items)
        added=include_closing_notes([stock],items,notes)
        self.assertEqual(added[0]["url"],url)
        self.assertEqual(include_closing_notes([stock],added,notes),added)
        self.assertEqual(include_closing_notes([dict(stock,whyKind="context")],items,notes),items)

    def test_market_copy_includes_causes_with_only_one_positive_watchlist_stock(self):
        brief=["12/29 미 증시, 국채금리 상승과 수요 둔화 우려 등에 부진 미 증시는 반발 매수세가 유입되며 보합권 출발.",
               "보안: 투자 확대 기대에 보안주 강세 옥타(+1.20%)는 상승. "
               "소프트웨어 업종은 반도체 매물 확대에도 순환매가 유입되며 강세. "
               "아이온큐는 내년 중형주 지수에 편입된다는 소식에 급등."]
        idx=[dict(name="S&P500",close=7393.40,pct=-.34),dict(name="나스닥",close=24936.33,pct=-.61)]
        sections=anchored_sections(brief,idx,[],[])
        self.assertTrue(complete_section(sections["up"]),sections)
        self.assertTrue(complete_section(sections["sum"]),sections)
        self.assertIn("금리",sections["sum"])
        self.assertIn("보안주",sections["up"])
