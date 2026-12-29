"""Close reports with long causal clauses or a late, nearly flat finish."""
import unittest

from drivers import apply_reason, ready


SOURCE = "https://t.me/ehdwl/11445"
TECH = ("엔비디아(-1.23%)는 로이터가 주요 고객사들이 과거와 달리 구글의 TPU와 AMD의 AI 반도체를 "
        "대안으로 검토하는 데 적극적이라고 보도하자 하락. 특히 구글이 내년 TSMC(-1.56%) 등 기업과 협력. "
        "알파벳(-1.59%)은 자체 AI 반도체 생산 확대 소식에도 해킹 소식에 하락. 구글은 지난 24~25일 "
        "별도의 클라우드 테스트 환경에 대한 사이버 공격으로 제미나이4 하이드로젠과 카본 등 2개 모델의 "
        "코드가 유출됐다고 발표. 메타(-0.97%)는 주식 매각 소식에 하락. ")
SHOPPING = "아마존(-0.02%)도 약세를 보였으나 연말 온라인 쇼핑 기대도 유입되며 제한적인 등락. "
SPACE = ("스페이스X(+0.02%)는 미 연방통신위원회(FCC)에 달 궤도 위성 288기와 지구와 달 사이의 위성 "
         "317기 등 총 605기로 구성된 루나링크 구축 승인을 신청하자 상승. 기존 스타링크 기술을 활용해 달 탐사 "
         "및 장기 거주에 필요한 통신 인프라 사업으로 확대한다는 점이 긍정적. 다만, 기술주 중심 매물 출회에 상승 반납.")
NOTE = TECH + SHOPPING + SPACE


def explain(t, pct, text):
    stock = dict(t=t, pct=pct)
    apply_reason(stock, [(text, SOURCE)], [])
    return stock


class CloseDetails(unittest.TestCase):
    def check_driver(self, ticker, pct, note, keyword):
        s = explain(ticker, pct, note)
        self.assertTrue(ready(s), s)
        self.assertEqual(s["whySources"], [SOURCE])
        self.assertEqual(s["whyKind"], "company")
        self.assertIn(keyword, s["short"])
        self.assertIn(keyword, s["why"])
        self.assertLessEqual(len(s["short"]), 28)
        self.assertNotIn("%", s["why"])
        self.assertFalse(ready(explain(ticker, -pct, note)))
        self.assertFalse(ready(explain(ticker, pct * 10 + 1, note)))
        return s

    def test_models_and_competing_products_belong_to_the_right_issuer(self):
        google = self.check_driver("GOOGL", -1.59, NOTE, "제미나이")
        self.assertIn("2종", google["why"])
        self.assertIn("코드", google["why"])
        self.assertNotIn("반도체", google["why"])
        nvda = self.check_driver("NVDA", -1.23, NOTE, "TPU")
        self.assertIn("AMD", nvda["why"])
        self.assertIn("검토", nvda["why"])
        self.assertNotIn("교체", nvda["why"])
        self.assertNotIn("유출", nvda["why"])

    def test_confirmed_disclosure_only(self):
        for old,new in [("유출됐다고 발표","유출을 부인"), ("구글은","다른 회사는"),
                        ("해킹 소식에 하락","해킹 소식에도 상승")]:
            self.assertFalse(ready(explain("GOOGL", -1.59, TECH.replace(old,new))))
        self.assertFalse(ready(explain("NVDA", -1.23, TECH.replace("적극적이라고","소극적이라고"))))
        other = TECH.replace("제미나이4", "제미나이5").replace("2개", "3개")
        self.assertIn("제미나이 5 모델 3종", explain("GOOGL", -1.59, other)["why"])

    def test_the_offset_does_not_explain_the_initial_decline(self):
        stock = self.check_driver("AMZN", -.02, NOTE, "연말 온라인 쇼핑")
        self.assertIn("낙폭을 제한", stock["why"])
        self.assertIn("확인되지 않았다", stock["why"])
        self.assertNotIn("실적", stock["why"])
        self.assertFalse(ready(explain("AMZN", -.85, SHOPPING.replace("0.02", "0.85"))))
        self.assertFalse(ready(explain("AMZN", -.02, SHOPPING.replace("제한적인 등락", "낙폭 확대"))))
        alt = SHOPPING.replace("연말 온라인 쇼핑", "클라우드 매출 개선")
        self.assertIn("클라우드 매출 개선", explain("AMZN", -.02, alt)["short"])

    def test_filing_and_giveback_are_both_preserved(self):
        stock = self.check_driver("SPCX", .02, NOTE, "루나링크")
        self.assertIn("승인 신청", stock["short"])
        self.assertIn("승인을 신청", stock["why"])
        self.assertNotIn("승인을 받", stock["why"])
        self.assertIn("매도 물량", stock["why"])
        alt = "스페이스X(+0.31%)는 미국 연방통신위원회에 스타링크 운영 승인을 신청하자 강세."
        other = self.check_driver("SPCX", .31, alt, "스타링크")
        self.assertNotIn("달 통신망", other["why"])
        self.assertNotIn("매도 물량", other["why"])
        self.assertFalse(ready(explain("SPCX", .02, SPACE.replace("신청하자 상승", "신청할 예정"))))
