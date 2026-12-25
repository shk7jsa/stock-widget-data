import json
import time
import unittest
from datetime import datetime
from unittest.mock import patch

import build_data
from editor import analyze, anchored_sections, complete_section, headline, supplement, translate, translated_news


class CopyTests(unittest.TestCase):
    def test_market_paragraphs(self):
        line = "주요 반도체 장비 업체들이 중국 수출 규제 여파로 약세를 보였다."
        self.assertFalse(complete_section(line))
        self.assertFalse(complete_section("\n".join([line]*3)))
        self.assertFalse(complete_section("알파벳 상승\n아마존 상승\n메타 상승"))
        stock = dict(t="SPCX",close=151.77,pct=-1.45,high=156.76,low=150.83)
        section = supplement("down",line,[],[stock],[])
        self.assertEqual(section,line)
        self.assertNotIn("1.45%",section)
        self.assertNotIn("151.77",section)
        self.assertEqual(supplement("up","",[],[stock],[]),"")
        self.assertEqual(supplement("down",section,[],[stock],[]),section)

    def test_retry_only_missing_ids(self):
        news = [dict(t="GOOGL",title="Google fixes a major weakness in its $899 laptop bet",
                     url="https://example.org/laptop",src="A",context="Linux apps"),
                dict(t="AMZN",title="Amazon signs power deal",url="https://example.org/power",src="B")]
        ko1 = "구글, 노트북에서 리눅스 앱 설치 지원"
        ko2 = "아마존, 데이터센터에 원전 전력 구매 계약"
        requests = []
        def respond(url,headers,payload,timeout):
            data = json.loads(payload["messages"][1]["content"])
            requests.append(data)
            self.assertEqual(len(data),1)
            result = {"기사01":ko2} if "기사01" in data else {"기사00":news[0]["title"] if len(requests)==1 else ko1}
            return {"message":{"content":json.dumps(result)}}
        titles = translate(respond,news,time.monotonic()+30)
        self.assertEqual(titles,[ko1,ko2])
        self.assertEqual([list(r)[0] for r in requests],["기사00","기사01","기사00"])
        self.assertIn("Linux apps",requests[2]["기사00"])
        result = translated_news(news,titles,[])
        self.assertEqual([n["url"] for n in result],[n["url"] for n in news])
        self.assertNotIn("context",result[0])
        self.assertEqual(translated_news(news,["",""],[]),[])
        self.assertEqual(translated_news(news,["",""],result),result)
        self.assertFalse(headline("한국어 Google fixes a major weakness in its laptop bet"))
        self.assertFalse(headline("미국 반도체 수출 규제에 따라…"))

    def test_conflicting_closing_direction(self):
        stocks=[dict(t="SPCX",pct=-1.45,close=151.77)]
        news=[dict(t="SPCX",title="스페이스X가 스타십 시험비행을 위한 발사에 성공",src="A",url="https://example.org/space")]
        text={"SPCX":"발사 소식에 상승",
              "SPCX_why":"스페이스X가 스타십의 16번째 시험비행에 나섰다는 보도와 함께 주가가 상승했다."}
        with patch("editor.generate",return_value=text):
            analyze(None,"2026-12-21",stocks,[],[],news)
        self.assertNotIn("1.45%",stocks[0]["why"])
        self.assertNotIn("151.77",stocks[0]["why"])
        self.assertIn("확인",stocks[0]["why"])
        self.assertNotIn("상승",stocks[0]["why"])
        self.assertNotIn("상승",stocks[0]["short"])

    def test_directional_evidence(self):
        brief=["미 증시는 장 초반 기술주 주도로 상승 출발했다. 국채 금리가 오르자 나스닥은 상승 폭을 줄였다.",
               "장비업체들은 수출 허가 절차가 길어진다는 우려에 하락. 자동차 업체는 판매 실적이 전년보다 개선되며 상승.",
               "에너지 기업들은 공급 계약이 늘면서 실적 기대감에 강세. 유통업체들은 연말 소비 수요가 예상에 못 미치자 약세."]
        idx=[dict(name="S&P500",pct=.66),dict(name="나스닥",pct=.52)]
        stocks=[dict(t="GOOGL",pct=2.72,close=290.16,short="클라우드 수요 개선",why="클라우드 수요가 늘어나며 실적 기대가 커졌다."),
                dict(t="SPCX",pct=-1.45,close=151.77,short="위성 발사 일정 지연",why="위성 발사 일정이 지연되면서 비용 부담이 커졌다.")]
        sections=anchored_sections(brief,idx,stocks,[])
        self.assertTrue(all(complete_section(v) for v in sections.values()))
        self.assertIn("수출 허가",sections["down"])
        self.assertNotIn("수출 허가",sections["up"])
        self.assertIn("에너지",sections["up"])
        self.assertIn("국채 금리",sections["sum"])

    def test_cent_differences_do_not_change_published_copy(self):
        old=dict(close=290.16,pct=2.72,chg=7.67)
        quote=dict(close=290.15,pct=2.71,chg=7.66)
        build_data.keep_consistent_close(quote,old)
        self.assertEqual(quote,old)
        changed=dict(close=292.11,pct=3.41)
        build_data.keep_consistent_close(changed,old)
        self.assertEqual(changed["close"],292.11)

    def test_close_after_market_only(self):
        today = datetime(2026,12,21,17,tzinfo=build_data.NY)
        end = today.replace(hour=16).timestamp()
        meta = dict(symbol="GOOGL",regularMarketTime=end,regularMarketPrice=290.16,
                    previousClose=282.49,chartPreviousClose=266.59,
                    regularMarketDayLow=288.48,regularMarketDayHigh=296.69,
                    currentTradingPeriod={"regular":{"end":end}})
        with patch.object(build_data,"now",today), patch.object(build_data,"daily",return_value=("2026-12-18",{})), \
             patch.object(build_data,"fetch",return_value={"chart":{"result":[{"meta":meta}]}}):
            day,q = build_data.chart("GOOGL")
            self.assertEqual((day,q["pct"]),("2026-12-21",2.72))
            meta["regularMarketTime"]=end-60
            self.assertEqual(build_data.chart("GOOGL"),("2026-12-18",{}))


if __name__=="__main__":
    unittest.main()
