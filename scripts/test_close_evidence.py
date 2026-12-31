"""Regression cases for adjacent sector titles and reported events in Korean."""
import unittest

from drivers import add_background, apply_reason, ready
from editor import anchored_sections, complete_section, translated_news
from newsroom import similar

URL="https://example.org/markets/close"
TOP="12/30 미 증시, AI 산업 내 경쟁 심화와 스페이스X 논란에 하락 후 옵션 수급에 낙폭 축소 미 증시는 혼조세로 출발."
NOTE=("반도체: 엔비디아, 맞춤형 AI 반도체 시장 확대에 따른 경쟁 심화 우려에 하락 "
      "엔비디아(-2.46%)는 오라클이 OpenAI의 맞춤형 AI 반도체 구매 자금을 조달한다는 보도에 하락. "
      "알파벳(-1.19%)은 전일 제미나이 4 하이드로젠과 카본의 AI 모델 코드가 탈취됐다고 발표한 여파로 하락 지속. "
      "아마존(-0.78%)는 클라우드 서비스 수요 확대 기대에도 AI 관련 설비투자 부담에 약세 "
      "소프트웨어: 오라클 하락 Vs. 기업용 AI, 데이터 관리 관련주 강세 오라클(-1.60%)은 차입 부담에 하락. "
      "우주개발: 스페이스X, 앤트로픽과의 관계 악화 우려에 하락 "
      "스페이스X(-2.27%)는 뉴욕타임스가 앤트로픽의 AI 모델인 클로드를 자사 AI 모델인 그록의 학습에 무단으로 활용했다고 보도하자 하락 전환. "
      "컴퓨팅 공급계약의 해지 조건에 따라 매출에 대한 불확실성도 부각.")


def stock(t,pct,note=NOTE):
    s=dict(t=t,pct=pct)
    apply_reason(s,[(note,URL)],[])
    return s


class CloseEvidence(unittest.TestCase):
    def test_report_only_no_quotes_or_generated_titles(self):
        for ticker,pct,word in [("GOOGL",-1.23,"코드 유출"),("AMZN",-.78,"설비투자"),
                                ("NVDA",-2.46,"맞춤형"),("SPCX",-2.27,"앤트로픽")]:
            with self.subTest(t=ticker):
                s=stock(ticker,pct)
                self.assertTrue(ready(s),s)
                self.assertEqual((s["whyKind"],s["whySources"]),("company",[URL]))
                self.assertLessEqual(len(s["short"]),28)
                for k in ("short","why"):
                    self.assertIn(word,s[k])
                    self.assertNotIn("%",s[k])
                self.assertFalse(ready(stock(ticker,-pct)))
                self.assertFalse(ready(stock(ticker,pct-1)))
        shop=stock("AMZN",-.78)
        self.assertNotIn("오라클",shop["why"])
        self.assertNotIn("수요 확대",shop["short"])
        space=stock("SPCX",-2.27)
        self.assertIn("뉴욕타임스",space["why"])
        self.assertIn("보도",space["why"])
        self.assertNotIn("해지됐다",space["why"])

    def test_not_a_template_for_a_single_date_or_name(self):
        alt=("유통: 아마존, 물류 인프라 투자 부담에 하락 아마존(-1.35%)은 "
             "물류센터 착공에 필요한 자금을 조달한다는 보도에 하락.")
        s=stock("AMZN",-1.35,alt)
        self.assertTrue(ready(s))
        self.assertIn("물류 인프라",s["short"])
        self.assertIn("물류센터",s["why"])
        self.assertNotIn("반도체",s["why"])

    def test_refuse_another_issuer_denials_and_reversals_that_did_not_happen(self):
        for old,new in [("스페이스X,","로켓랩,"),("악화 우려에 하락","악화 우려에 상승"),
                        ("하락 전환.","하락 전환 실패."),("보도하자","오보로 드러나자"),
                        ("보도하자","부인하자"),("뉴욕타임스가","시간 외 뉴욕타임스가")]:
            self.assertFalse(ready(stock("SPCX",-2.27,NOTE.replace(old,new))),new)
        self.assertFalse(ready(stock("GOOGL",-1.23,NOTE.replace("발표한 여파로","부인했지만"))))

    def test_broader_context_is_not_an_individual_driver_and_remains_retryable(self):
        missing=stock("AMZN",-.78,"")
        group=[missing,stock("GOOGL",-1.23),stock("NVDA",1.0,"")]
        add_background(group,"2026-12-29",[(TOP,URL)])
        self.assertEqual(missing["whyKind"],"unconfirmed")
        add_background(group,"2026-12-30",[(TOP,URL)])
        self.assertEqual([s["whyKind"] for s in group],["context","company","unconfirmed"])
        self.assertTrue(missing["short"].startswith("시장 배경"))
        self.assertEqual(missing["whySources"],[URL])
        self.assertFalse(ready(missing))
        apply_reason(missing,[(NOTE,URL)],[])
        self.assertTrue(ready(missing))
        self.assertIn("설비투자",missing["short"])

    def test_three_lines_without_model_and_repeat_coverage(self):
        remarks="데이터독은 데이터 보안 서비스 수요 증가 기대에 상승. 옥타는 사용자 인증 수요 확대 기대에 강세. 아이온큐는 중형주 지수에 편입된다는 소식에 전일에 이어 상승 지속."
        mood=anchored_sections([TOP,remarks],[dict(pct=-.84),dict(pct=-.83)],[],[])
        self.assertTrue(complete_section(mood["sum"]),mood)
        self.assertTrue(complete_section(mood["up"]),mood)
        self.assertIn("낙폭이 줄었다",mood["sum"])
        titles=["구글, 내년 AI 칩 생산량 엔비디아 수준 예상","엔비디아 최대 고객 구글, AI 칩 생산량 맞먹어"]
        items=[dict(t=t,title=s,url=URL+str(i),src="뉴스") for i,(t,s) in enumerate(zip(("GOOGL","NVDA"),titles))]
        self.assertEqual(len(translated_news(items,titles,[])),1)
        self.assertTrue(similar("GOOGL","구글, 제미나이 모델 코드 도난","구글, 제미니 4 코드 무단 복제 확인"))
        self.assertTrue(similar("AMZN","아마존, 엔비디아 칩 대여료 인상","아마존, 엔비디아 B200 예약 가격 인상"))
        self.assertTrue(similar("SPCX","스페이스X, 클로드 무단 활용 논란","앤트로픽과 스페이스X의 계약에 증류 갈등"))
