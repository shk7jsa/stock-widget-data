import unittest
from build_data import same_us_brief
from drivers import apply_reason, ready
from editor import translated_news

URL="https://example.org/closing-brief"
NOTE=("알파벳(+1.21%)은 클라우드 사업 성장과 TPU 외부 판매 확대가 실적 성장 동력이 될 수 있다는 분석에 상승. "
      "애플(+0.95%), 아마존(+0.35%)도 강세. 기관들의 포트폴리오 관련 수급 유입이 대형 기술주에 집중. "
      "엔비디아(+0.72%)는 미중 무역휴전 연장과 수출 허용 발언에 상승. 대중 수출 규제 법안에 서명할 것이라는 발언에 상승폭을 축소. "
      "스페이스X(+0.15%)는 스타십 완전 회수에 성공한 가운데 윌리엄 블레어가 긍정적인 투자의견을 유지하자 상승했으나 장 후반 상승폭을 대부분 반납.")


class Drivers(unittest.TestCase):
    def test_reposted_headings_use_the_named_us_session(self):
        for title in ("12/29 미 증시", "[12/29] 미국 증시", "12월 29일 뉴욕 증시",
                      "12/29(화) 미 증시", "2025-12-30 특징 종목"):
            self.assertFalse(same_us_brief(title,"2026-12-30"))
        for title in ("12/30 미 증시", "특징 종목", "12/29 계약 관련 추가 공시"):
            self.assertTrue(same_us_brief(title,"2026-12-30"))

    def test_signed_close_and_causal_predicate(self):
        for note,pct,expected in (
                ("아마존（−1.10 ％）은 물류 비용 증가 우려가 확산되면서 약세로 마감했다.",-1.10,"물류 비용 증가 우려"),
                ("아마존（＋1.10％）은 클라우드 수요 회복 기대가 커지며 상승 마감.",1.10,"클라우드 수요 회복 기대")):
            stock=dict(t="AMZN",pct=pct)
            apply_reason(stock,[(note,URL)],[])
            self.assertTrue(ready(stock))
            self.assertEqual(stock["short"],expected)
            for wrong in (-pct,pct*2):
                s=dict(t="AMZN",pct=wrong)
                apply_reason(s,[(note,URL)],[])
                self.assertFalse(ready(s))
            other=dict(t="AMZN",pct=pct)
            apply_reason(other,[(note.replace("약세로","강세로").replace("상승 마감","하락 마감"),URL)],[])
            self.assertFalse(ready(other))

    def test_near_flat_reversal_keeps_the_explanation_and_final_trend(self):
        note=("알파벳(+0.05%)은 장중 제한적인 하락. 이런 가운데 보안 시스템 공개와 AI 비서 개발 협력, "
              "검색 서비스 계약 연장 소식에 결국 상승 전환 후 보합권 등락.")
        stock=dict(t="GOOGL",pct=.05)
        apply_reason(stock,[(note,URL)],[])
        self.assertTrue(ready(stock))
        self.assertIn("계약 연장",stock["short"])
        self.assertIn("보합권",stock["why"])
        for conflict in ("하락 전환 후","상승 전환 시도 후","상승 전환 실패 후"):
            s=dict(t="GOOGL",pct=.05)
            apply_reason(s,[(note.replace("상승 전환 후",conflict),URL)],[])
            self.assertFalse(ready(s))

    def test_four_reasons_with_group_and_late_giveback(self):
        for t,pct,kind,keyword in (("GOOGL",1.21,"company","클라우드"),
                                   ("AMZN",.35,"market","기관"),
                                   ("NVDA",.72,"company","수출"),
                                   ("SPCX",.15,"company","스타십")):
            with self.subTest(ticker=t):
                s=dict(t=t,pct=pct,close=155.15)
                apply_reason(s,[(NOTE,URL)],[])
                self.assertTrue(ready(s))
                self.assertEqual(s["whySources"],[URL])
                self.assertEqual(s["whyKind"],kind)
                for key in ("short","why"):
                    self.assertIn(keyword,s[key])
                    self.assertNotIn("155.15",s[key])
                    self.assertNotIn("%",s[key])
                if t=="SPCX":
                    self.assertIn("윌리엄 블레어",s["why"])
                if t=="NVDA":
                    self.assertIn("장 막판",s["why"])
                if t=="AMZN":
                    self.assertNotIn("클라우드",s["why"])

    def test_bounds_direction_and_generic_causes(self):
        note=("아마존(+1.10%)은 클라우드 수요 개선에 상승했지만 장 후반 상승폭을 일부 반납. "
              "엔비디아(-1.00%)는 반도체 수출 규제 우려에 하락.")
        s=dict(t="AMZN",pct=1.10)
        apply_reason(s,[(note,URL)],[])
        self.assertTrue(ready(s))
        self.assertEqual(s["short"],"클라우드 수요 개선")
        self.assertNotIn("규제",s["why"])
        for pct in (-1.10, 0, None, 2.1):
            s=dict(t="AMZN",pct=pct)
            apply_reason(s,[(note,URL)],[])
            self.assertFalse(ready(s))
            self.assertEqual(s["whyKind"],"unconfirmed")
        s=dict(t="NVDA",pct=-1)
        apply_reason(s,[(note,URL)],[])
        self.assertEqual(s["short"],"반도체 수출 규제 우려")
        self.assertNotIn("클라우드",s["why"])

    def test_distinguish_event_from_attribution(self):
        s=dict(t="AMZN",pct=1)
        item=dict(title="아마존, 데이터센터 전력 공급 계약 체결",url=URL)
        apply_reason(s,[],[item])
        self.assertEqual(s["whyKind"],"context")
        self.assertIn("확인되지 않았다",s["why"])
        self.assertFalse(ready(s))
        item["title"]="아마존, 데이터센터 전력 공급 계약에 주가 상승"
        apply_reason(s,[],[item])
        self.assertTrue(ready(s))
        self.assertEqual(s["why"],"아마존 주가는 데이터센터 전력 공급 계약에 상승했다.")
        item["title"]="아마존과의 계약 소식에 한국 부품주 상승"
        apply_reason(s,[],[item])
        self.assertFalse(ready(s))

    def test_concession_is_not_the_driver(self):
        s=dict(t="SPCX",pct=-1.45)
        note=("스페이스X(-1.45%)는 증권사의 매수 의견에도 위성통신 경쟁 심화 우려와 "
              "발사대 연료 누출 문제에 따른 스타십 시험 발사 연기에 하락.")
        apply_reason(s,[(note,URL)],[])
        self.assertTrue(ready(s))
        self.assertIn("시험 발사 연기",s["short"])
        self.assertIn("연료 누출",s["why"])
        self.assertNotIn("매수",s["why"])
        apply_reason(s,[("스페이스X(-1.45%)는 시험비행 성공에도 하락.",URL)],[])
        self.assertFalse(ready(s))
        s=dict(t="AMZN",pct=1.98)
        apply_reason(s,[("아마존(+1.98%)은 외부 접근을 제한해 왔으나 AI 비서 인스팅트와 협력해 "
                         "메시지로 상품을 추천받고 직접 결제할 수 있도록 서비스를 제공한다는 소식에 상승.",URL)],[])
        self.assertTrue(ready(s))
        self.assertEqual(s["short"],"AI 비서 인스팅트와 협력")
        self.assertNotIn("제한",s["why"])

    def test_same_close_retry_keeps_only_verified_cause(self):
        s=dict(t="SPCX",pct=.15,close=155.15)
        prior=dict(s,short="전일 대비 0.15% 상승",why="전일보다 0.15% 올라 155.15달러로 마감했다.")
        self.assertFalse(ready(prior))
        apply_reason(s,[],[],prior)
        self.assertEqual((s["whyKind"],s["short"],s["why"]),("unconfirmed","",""))
        self.assertFalse(ready(s))
        self.assertNotIn("155.15",s["why"])
        apply_reason(s,[(NOTE,URL)],[],prior)
        self.assertTrue(ready(s))
        fresh=dict(t="SPCX",pct=.15,close=155.15)
        apply_reason(fresh,[],[],s)
        self.assertEqual(fresh,s)
        self.assertFalse(ready(dict(fresh,whySources=[])))
        self.assertFalse(ready(dict(fresh,whySources=None)))
        fresh["close"]=100
        apply_reason(fresh,[],[],s)
        self.assertFalse(ready(fresh))

    def test_different_links_do_not_make_three_drone_events(self):
        titles=["스페이스X, 스타링크로 우크라 드론 억제 인정",
                "스페이스X, 우크라 드론 속도 제한은 군용 등급 스타실드 사용 허가 없기 때문",
                "스페이스X, 스타실드 서비스 사용 허가 없어 우크라이나 드론 속도 제한",
                "소프트뱅크, 스타링크 V2 계약으로 일본서 고속 통신 추진",
                "스페이스X, 스타십 시험비행에서 기체 회수 성공"]
        items=[dict(t="SPCX",url=URL+str(i),src="A",title=title) for i,title in enumerate(titles)]
        result=translated_news(items[:2],titles[:2],items[2:])
        self.assertEqual([n["title"] for n in result],[titles[0],titles[3],titles[4]])
