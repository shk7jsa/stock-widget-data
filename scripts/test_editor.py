import json
import time
import unittest
from datetime import datetime
from unittest.mock import patch

import build_data
from editor import analyze, complete_section, headline, supplement, translate, translated_news


class CopyTests(unittest.TestCase):
    def test_market_paragraphs(self):
        line = "주요 반도체 장비 업체들이 중국 수출 규제 여파로 약세를 보였다."
        self.assertFalse(complete_section(line))
        self.assertFalse(complete_section("\n".join([line]*3)))
        self.assertFalse(complete_section("알파벳 상승\n아마존 상승\n메타 상승"))
        stock = dict(t="SPCX",close=151.77,pct=-1.45,high=156.76,low=150.83)
        section = supplement("down",line,[],[stock],[])
        self.assertTrue(complete_section(section))
        self.assertIn("1.45% 내려",section)
        self.assertIn(line,section)
        self.assertEqual(supplement("up","",[],[stock],[]),"")
        self.assertEqual(supplement("down",section,[],[stock],[]),section)

    def test_retry_only_missing_ids(self):
        news = [dict(t="GOOGL",title="Google fixes a major weakness in its $899 laptop bet",
                     url="https://example.org/laptop",src="A",context="Linux apps"),
                dict(t="AMZN",title="Amazon signs power deal",url="https://example.org/power",src="B")]
        ko1 = "구글, 899달러 노트북에서 리눅스 앱 설치 지원"
        ko2 = "아마존, 데이터센터에 원전 전력 구매 계약"
        requests = []
        def respond(url,headers,payload,timeout):
            data = json.loads(payload["messages"][1]["content"])
            requests.append(data)
            result = {"기사01":ko2, "기사00":news[0]["title"]} if len(requests)==1 else {"기사00":ko1}
            return {"message":{"content":json.dumps(result)}}
        titles = translate(respond,news,time.monotonic()+30)
        self.assertEqual(titles,[ko1,ko2])
        self.assertEqual(list(requests[1]),["기사00"])
        self.assertIn("Linux apps",requests[1]["기사00"])
        result = translated_news(news,titles,[])
        self.assertEqual([n["url"] for n in result],[n["url"] for n in news])
        self.assertNotIn("context",result[0])
        self.assertEqual(translated_news(news,["",""],[]),[])
        self.assertEqual(translated_news(news,["",""],result),result)
        self.assertFalse(headline("한국어 Google fixes a major weakness in its laptop bet"))
        self.assertFalse(headline("미국 반도체 수출 규제에 따라…"))

    def test_conflicting_closing_direction(self):
        stocks=[dict(t="SPCX",pct=-1.45)]
        text={"SPCX_short":"발사 소식에 상승",
              "SPCX_why":"스페이스X가 스타십의 16번째 시험비행에 나섰다는 보도와 함께 주가가 상승했다."}
        with patch("editor.generate",return_value=text):
            analyze(None,"2026-12-21",stocks,[],[],[])
        self.assertFalse(stocks[0]["why"])
        self.assertNotIn("상승",stocks[0]["short"])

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
