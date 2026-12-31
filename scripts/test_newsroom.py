import unittest
from drivers import apply_reason, ready
from newsroom import similar, faithful, canonical, close_driver, sourced_sentence, cause_label
from editor import translated_news


class NewsroomTests(unittest.TestCase):
    def test_distinct_events(self):
        headlines = ["S&P, 엔비디아 신용등급 한 단계 하향","엔비디아 강등에 반도체주 약세",
                  "엔비디아, 임시 경영진 구성 계획 공개"]
        items=[dict(t="NVDA",url="https://example.org/"+str(i),title=n,src="A") for i,n in enumerate(headlines)]
        self.assertEqual(len(translated_news(items,headlines[:],[])),2)
        self.assertTrue(similar("SPCX","스타십 더블 캐치","로켓 1·2단 모두 회수"))
        self.assertEqual(canonical("https://x.test/a?utm_source=test&id=4"),"https://x.test/a?id=4")

    def test_misleading_numbers(self):
        self.assertFalse(faithful("엔비디아 주가 41% 하락","Down 41% since October"))
        self.assertFalse(faithful("구글 AI 투자비 200억 달러","Google $200 billion AI bill"))
        self.assertFalse(faithful("엔비디아 반락 시도 진행 중","Nvidia shares rebound"))

    def test_stock_boundaries_and_missing_price(self):
        notes=["엔비디아(-4.60%)는 수출통제 부담에 하락. 장중 신용등급 하향으로 낙폭 확대. 아마존(+1.19%)은 온라인 소매판매가 전년 대비 13.7% 증가하자 상승."]
        self.assertNotIn("13.7",close_driver("NVDA",notes)[0])
        self.assertIn("13.7",close_driver("AMZN",notes)[0])
        stock=dict(t="NVDA",pct=-1)
        apply_reason(stock,[],[dict(title="엔비디아, 임시 경영진 구성 계획 공개")])
        self.assertEqual((stock["short"],stock["why"],stock["whySources"]),("","",[]))
        self.assertFalse(ready(stock))


    def test_other_session_and_attribution(self):
        notes=["아마존(+1.11%)은 클라우드 매출 증가와 실적 개선 기대에 상승. 엔비디아(-2.0%)는 수출 규제 우려에 하락."]
        self.assertEqual("클라우드 매출 증가와 실적 개선 기대",cause_label("AMZN",sourced_sentence("AMZN",notes,1.11)))
        self.assertEqual("수출 규제 우려",cause_label("NVDA",sourced_sentence("NVDA",notes,-2.0)))
        self.assertNotIn("수출 규제",sourced_sentence("AMZN",notes,1.11))
        self.assertEqual("",sourced_sentence("AMZN",notes,-1.11))
        self.assertIsNone(close_driver("NVDA",notes))
        self.assertTrue(similar("NVDA","엔비디아, AI 칩 임대사업 확대","엔비디아, 반도체 판매에서 임대로 전환"))
        self.assertFalse(similar("NVDA","엔비디아 주주, 이사 해임 요건 완화 촉구","엔비디아 신용등급 한 단계 하향"))
