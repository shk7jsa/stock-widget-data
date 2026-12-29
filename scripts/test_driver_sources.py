import datetime as dt
import json
import unittest
from unittest.mock import patch

import build_data as build
from driver_sources import (SITEMAP, Story, english_event, enrich, find_stories,
                            in_session, korean_closes, leads, read_story)
from drivers import apply_reason, ready
from newsroom import feed_query, similar


DAY="2026-12-28"
NOW=dt.datetime.fromisoformat(DAY+"T16:35:00-05:00")
URL="https://www.benzinga.com/markets/tech/26/12/1234/stock-slips"
NOTE_URL="https://example.org/closing"
REPORT=("알파벳(-1.19%)은 제미나이 성장 기대에도 대중국 반도체 규제 강화 및 AI 투자 부담이 부각되자 하락. "
        "아마존(-0.06%)은 로켓 발사 차질에 따른 위성 인터넷 경쟁력 약화 우려에도 "
        "전자상거래와 클라우드 시장 지배력에 대한 긍정적인 평가로 보합권 등락. "
        "엔비디아(+0.01%)는 반도체 수출 규제 우려로 장중 하락. "
        "다만 콜옵션 거래가 우위를 보인 가운데 장 마감 앞두고 결국 상승 전환. "
        "테마(우주, 양자, 드론): 기술주 투자심리 위축에 하락 "
        "로켓랩(-3.96%)은 시험 발사 성공에도 하락. 스페이스X(-0.44%)는 상대적으로 견조한 모습.")
NOTES=[(REPORT,NOTE_URL)]
STAMP=DAY+"T15:59:30Z"
SPCX="Space Exploration Technologies Corp. (NASDAQ:SPCX) shares are down Monday. Short seller James Chanos disclosed his bet against SpaceX and said it was worth under the market price."


def listing(symbol="SPCX",title="SpaceX Stock Slips",date=STAMP,url=URL):
    return f'''<urlset xmlns="urn:map" xmlns:news="urn:news"><url><loc>{url}</loc>
        <news:news><news:title>{title}</news:title><news:publication_date>{date}</news:publication_date>
        <news:stock_tickers>NASDAQ:{symbol}, NASDAQ:AMZN</news:stock_tickers></news:news></url></urlset>'''


def page(**overrides):
    fields={"@type":"NewsArticle","url":URL,"isAccessibleForFree":True,"datePublished":STAMP,
            "articleBody":SPCX,"headline":"SpaceX Stock Slips: What's Going On?"}
    return '<script type="application/ld+json">'+json.dumps({**fields,**overrides})+'</script>'


def explained(t,pct,notes=NOTES):
    s=dict(t=t,close=150,pct=pct)
    apply_reason(s,notes,[])
    return s


class ClosingEvidence(unittest.TestCase):
    def test_replay_without_inference_or_watchlist_articles(self):
        stocks=[explained(t,p) for t,p in zip(build.tickers,[-.94,-.06,.01,-.44])]
        self.assertFalse(ready(stocks[0]))
        def fetch(url,**kwargs):
            return {SITEMAP:listing(),URL:page()}.get(url)
        with patch.multiple(build,now=NOW,day=DAY,fetch=fetch,create=True,
                            quote_for=lambda t:(DAY,dict(close=285.76,pct=-1.19))):
            links=build.fill_drivers(stocks,NOTES,[(s,[]) for s in stocks])
        self.assertEqual([a["url"] for a in links],[URL])
        for s,keyword in zip(stocks,("AI 투자","클라우드","콜옵션","공매도")):
            self.assertTrue(ready(s),s)
            self.assertIn(keyword,s["short"])
            self.assertIn(keyword,s["why"])
            self.assertNotIn("%",s["why"])
            self.assertEqual(s["close"],150)
        self.assertEqual(stocks[0]["pct"],-.94)
        self.assertIn("발사",stocks[1]["why"])
        self.assertIn("수출",stocks[2]["why"])
        self.assertIn("장 막판",stocks[2]["why"])
        self.assertEqual(stocks[3]["whyKind"],"market")
        self.assertIn("우주 관련주",stocks[3]["why"])
        self.assertNotIn("로켓랩",stocks[3]["why"])
        self.assertEqual(stocks[3]["whySources"],[NOTE_URL,URL])

    def test_other_share_class_requires_same_day_and_direction(self):
        for day,pct in (("2026-12-24",-1.19),(DAY,1.19),(DAY,-1.53),(None,None)):
            s=explained("GOOGL",-.94)
            with patch.multiple(build,day=DAY,now=NOW,create=True,find_stories=lambda *a:{},
                                quote_for=lambda t:(day,dict(close=285.76,pct=pct))):
                build.fill_drivers([s],NOTES,[(s,[])])
            self.assertFalse(ready(s))
        for name,reason in (("GOOGL","AI 투자 부담"),("알파벳","C주 배당 관련 우려와 AI 투자 부담")):
            notes=[(f"{name}(-1.19%)은 {reason}에 하락.",NOTE_URL)]
            s=explained("GOOGL",-.94,notes)
            enrich(s,notes,[],-1.19)
            self.assertFalse(ready(s))

    def test_flat_requires_balanced_evidence(self):
        for pct in (-.06,0):
            note=REPORT.replace("-0.06%",f"{pct:.2f}%")
            self.assertTrue(ready(explained("AMZN",pct,[(note,NOTE_URL)])))
        for body in ("클라우드 투자 소식에 보합권 등락.","매출 우려에도 실적 악화 부담에 보합권 등락.",
                     "주가가 전일과 같은 수준에서 보합 마감."):
            self.assertFalse(ready(explained("AMZN",0,[("아마존(0.00%)은 "+body,NOTE_URL)])))
        self.assertFalse(ready(explained("AMZN",-.68,[(REPORT.replace("-0.06","-0.68"),NOTE_URL)])))

    def test_reversal_requires_a_real_driver_and_confirmed_final_direction(self):
        note="아마존(-0.23%)은 클라우드 수요 기대로 장 초반 상승. 오후 기관 매도세가 유입되며 하락 전환."
        s=explained("AMZN",-.23,[(note,NOTE_URL)])
        self.assertTrue(ready(s))
        self.assertIn("기관 매도",s["why"])
        for swap in ("하락 전환 실패","상승 전환","하락 전환 가능성","시간 외 하락 전환"):
            self.assertFalse(ready(explained("AMZN",-.23,[(note.replace("하락 전환",swap),NOTE_URL)])))
        self.assertFalse(ready(explained("NVDA",.01,[(REPORT.replace("콜옵션","풋옵션"),NOTE_URL)])))

    def test_market_requires_correct_section_and_symbol(self):
        for note in (REPORT.replace("우주, ",""),REPORT.replace("위축에 하락","개선에 상승"),
                     REPORT.replace("스페이스X","테슬라"),REPORT.replace("스페이스X","은행: 스페이스X")):
            self.assertFalse(ready(explained("SPCX",-.44,[(note,NOTE_URL)])))
        s=explained("SPCX",-.44,[])
        enrich(s,[],[Story("SpaceX Stock Slips",SPCX,URL,"Benzinga")])
        self.assertFalse(ready(s))
        self.assertEqual(s["whyKind"],"context")
        self.assertIn("장중",s["why"])
        self.assertIn("확인되지 않았다",s["why"])

    def test_direct_english_evidence_is_bound_to_subject_and_direction(self):
        body="Alphabet Inc. (NASDAQ:GOOGL) (NASDAQ:GOOG) stock fell Monday as US chip export restrictions and concerns about returns on AI spending weighed on tech."
        story=Story("What's going on with Alphabet stock?",body,URL,"Benzinga")
        s=explained("GOOGL",-.94,[])
        item=enrich(s,[],[story])
        self.assertTrue(ready(s))
        self.assertIn("AI 투자",s["why"])
        self.assertEqual(item["url"],s["whySources"][0])
        self.assertIsNone(english_event("GOOGL",story,.94))
        self.assertIsNone(english_event("NVDA",story,-.94))
        for bad in ("Alphabet could fall after an analyst downgrade",
                    "Alphabet shares fell yesterday after an analyst downgrade",
                    "Alphabet shares fell after Nvidia cut its profit outlook",
                    "Alphabet shares fell after hours after an analyst downgrade",
                    "Alphabet shares fell. Amazon cut its profit outlook.",
                    "Alphabet shares fell despite an analyst upgrade"):
            self.assertIsNone(english_event("GOOGL",Story(bad,"",URL,"Yahoo Finance"),-1))
        up=Story("Amazon shares rose after revenue beat expectations","",URL,"Yahoo Finance")
        self.assertIsNotNone(english_event("AMZN",up,2))
        self.assertIsNone(english_event("AMZN",up,-2))

    def test_both_listing_and_article_must_be_dated_and_public(self):
        self.assertEqual(leads(listing(),["SPCX"],DAY,NOW,16),{"SPCX":[URL]})
        for feed in (listing(symbol="AMZN"),listing(date="2026-12-24T17:00:00Z"),
                     listing(url="https://example.org/movers/123/name"),listing(title="SpaceX stock after-hours slip"),"blocked"):
            self.assertEqual(leads(feed,["SPCX"],DAY,NOW,16),{})
        self.assertIsNotNone(read_story(page(),"SPCX",URL,DAY,NOW,16))
        for bad in (page(datePublished="2026-12-28T13:00:00Z"),page(isAccessibleForFree=False),
                    page(url="https://example.org/other"),page(articleBody="Apple shares dropped."),
                    "<script type='application/ld+json'>{bad}</script>"):
            self.assertIsNone(read_story(bad,"SPCX",URL,DAY,NOW,16))
        self.assertFalse(in_session("2026-12-28T20:01:00Z",DAY,NOW,13))
        self.assertFalse(in_session(STAMP,DAY,NOW.replace(hour=9),16))

    def test_reject_previous_session_and_unrelated_or_retracted_ratings(self):
        def article(title,move=1):
            return english_event("AMZN",Story(title,"",URL,"Yahoo Finance",DAY),move)
        self.assertIsNotNone(article("Amazon shares rose on Monday after revenue beat expectations"))
        for stale in ("last Monday","Friday","on Friday","in 2025","during Q2","since 2024"):
            self.assertIsNone(article(f"Amazon shares rose {stale} after revenue beat expectations"))
        self.assertIsNone(article("Amazon shares rose after an analyst upgrade of Walmart"))
        self.assertIsNone(article("Amazon shares fell after an analyst downgrade was withdrawn",-1))

    def test_other_business_events_require_explicit_attribution(self):
        for text,pct,label in (
            ("Amazon shares rose after it won a major cloud contract",1,"계약"),
            ("Amazon rallied as the company announced a new share buyback program",1,"자사주"),
            ("Amazon fell on profit-taking",-1,"차익 실현"),
            ("Amazon fell after a new antitrust probe",-1,"반독점"),
        ):
            story=Story(text,"",URL,"Yahoo Finance",DAY)
            self.assertIn(label,english_event("AMZN",story,pct)[0])
            self.assertIsNone(english_event("AMZN",story,-pct))
        self.assertIsNone(english_event("AMZN",Story("Amazon fell after an antitrust probe into Walmart","",URL,"Yahoo Finance",DAY),-1))

    def test_party_and_published_time_in_original_feed(self):
        for subject in ("협력사","경쟁사","입점사","공급사","관련주"):
            for phrase in ("매출 개선에 주가 상승","클라우드 공급 계약 체결"):
                stock={"t":"AMZN","pct":1}
                apply_reason(stock,[],[dict(title=f"아마존 {subject}, {phrase}",url=URL)])
                self.assertEqual(stock["whyKind"],"unconfirmed")
        xml="""<rss><item><title>아마존, 클라우드 매출 개선에 주가 상승</title>
            <pubDate>Mon, 28 Dec 2026 08:15:00 GMT</pubDate>
            <link>https://example.org/amzn</link></item></rss>"""
        for hour,accepted in [("08",False),("15",True),("21",True),("23",False)]:
            raw=xml.replace("08:15",hour+":15")
            item=feed_query("AMZN",DAY,lambda *a,**kw:raw,"아마존")[0]
            eligible=in_session(item[4],DAY,NOW,close_hour=None)
            stock={"t":"AMZN","pct":1}
            apply_reason(stock,[],[dict(title=item[0],url=item[2],driver_eligible=eligible)])
            self.assertEqual(ready(stock),accepted)

    def test_korean_closing_article_must_match_session_and_return(self):
        xml="""<rss><item><title>엔비디아, 반도체 수요 우려에 1.31% 하락 마감 - 경제지</title>
            <pubDate>Mon, 28 Dec 2026 21:15:00 GMT</pubDate><source>경제지</source>
            <link>https://example.org/nvda</link></item></rss>"""
        def search(s):
            return korean_closes("NVDA",-1.31,DAY,NOW,16,lambda *a,**kw:s)
        stories=search(xml)
        self.assertEqual(len(stories),1)
        s=explained("NVDA",-1.31,[])
        enrich(s,[],stories)
        self.assertEqual(s["short"],"반도체 수요 우려")
        for bad in (xml.replace("1.31","4.00"),xml.replace("하락","상승"),xml.replace("21:15","15:01"),
                    xml.replace("21:15","22:15"),xml.replace("28 Dec","27 Dec"),xml.replace("마감","시간 외")):
            self.assertFalse(search(bad))

    def test_provider_outage_preserves_other_sources_and_prior(self):
        def fetch(url,**kw):
            if url==SITEMAP:
                return listing()
            if url==URL:
                return page()
            raise TimeoutError
        stories=find_stories({"SPCX":-.44},DAY,NOW,16,fetch)
        self.assertEqual(len(stories["SPCX"]),1)
        old=explained("AMZN",-.06)
        fresh=dict(t="AMZN",pct=-.06,close=150)
        apply_reason(fresh,[],[],old)
        with patch.object(build,"find_stories",side_effect=AssertionError("redundant call")):
            self.assertEqual(build.fill_drivers([fresh],[],[]),[])
        self.assertEqual(fresh,old)

    def test_duplicate_events_from_last_report(self):
        self.assertTrue(similar("GOOGL","제미나이에 안전장치 적용","구글 딥마인드, 암호 해독 제한 조치"))
        self.assertTrue(similar("AMZN","웅진, AWS의 AI 인증 획득","웅진, AWS 기술 전문성 인정"))
        self.assertTrue(similar("AMZN","우리기업, 미국 아마존 매출 두 배 성장…신상품으로 북미 공략",
                                "우리기업 미국 아마존 매출 2배 성장…봄 신상품이 견인"))

    def test_rebound_and_program_spending(self):
        for ticker,lead,trigger in [
            ("NVDA","실적 발표 여파로 하락 출발. 숏커버링과 콜옵션 관련 수급이 유입되며 상승 전환한 것으로 추정.","공매도"),
            ("SPCX","시장 강세에도 하락. 장 마감 앞두고 시장의 강세에 힘입어 상승 전환에 성공.","장 막판"),
            ("GOOGL","클라우드 개발 비용 절감 기대가 부각되며 상승.","비용 절감"),
            ("AMZN","드론 서비스의 배송 효율화 기대가 높아지자 상승.","배송"),
        ]:
            note=f"{ticker}(+1.10%)는 "+lead
            stock=explained(ticker,1.1,[(note,NOTE_URL)])
            self.assertTrue(ready(stock),stock)
            self.assertIn(trigger,stock["short"])
            self.assertFalse(ready(explained(ticker,-1.1,[(note,NOTE_URL)])))

    def test_raw_feed_used_before_filtering_and_outage_is_local(self):
        stocks=[explained("AMZN",1,[]),explained("GOOGL",-1,[])]
        def items(i,body):
            return stocks[i],[("What moved this stock?","Yahoo Finance",URL+str(i),body,STAMP)]
        packs=[items(0,"Amazon shares rose after its revenue topped expectations."),
               items(1,"Alphabet shares fell after an analyst downgrade.")]
        with patch.multiple(build,day=DAY,now=NOW,create=True),patch.object(build,"find_stories",side_effect=TimeoutError):
            result=build.fill_drivers(stocks,[],packs)
        self.assertEqual(len(result),2)
        self.assertTrue(all(ready(s) for s in stocks))
        self.assertIn("실적",stocks[0]["short"])
        self.assertIn("투자의견",stocks[1]["short"])
