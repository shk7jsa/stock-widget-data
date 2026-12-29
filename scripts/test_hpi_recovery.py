"""Require the right release date and frequency for similarly named US housing events."""
import json
import unittest

from economy import CASE_SHILLER, CS_LABEL, FHFA, FHFA_LABEL, economic_rows


DAY = "2026-12-29"


def calendar_page(event_id, actual, previous, forecast, stamp=DAY+"T14:00:00Z", unit="%"):
    release = dict(event_id=event_id, occurrence_time=stamp, actual=actual,
                   precision=1, previous=previous, forecast=forecast, unit=unit)
    return "<title>United States Housing</title>"+json.dumps({"latest_release":release})


class HousingReleases(unittest.TestCase):
    def setUp(self):
        self.events = [
            dict(title="HPI m/m", country="USD", date=DAY+"T09:00:00-05:00", forecast="0.1%", previous="0.0%"),
            dict(title="S&P/CS Composite-20 HPI y/y", country="USD", date=DAY+"T09:00:00-05:00",
                 forecast="2.4%", previous="2.6%"),
        ]
        self.pages = {}

    def fetch(self,url,**kwargs):
        if "faireconomy.media" in url:
            return self.events
        if "nasdaq.com" in url and url not in self.pages:
            raise TimeoutError
        return self.pages.get(url.rsplit("/",1)[-1])

    def test_dated_results_with_nasdaq_unavailable(self):
        self.pages["house-price-index-327"] = calendar_page(327,-.6,.1,.1)
        self.pages["s-p-cs-hpi-composite-20-nsa-329"] = calendar_page(329,2.4,2.6,2.4)
        self.assertEqual(economic_rows(DAY,self.fetch),[
            dict(name=FHFA_LABEL,act="-0.6%",fc="0.1%",prev="0.1%",dir=-1),
            dict(name=CS_LABEL,act="2.4%",fc="2.4%",prev="2.6%",dir=0)])

    def test_fhfa_fallback_uses_the_monthly_rate_and_prior_revision(self):
        self.pages["news-release"] = ('<time datetime="'+DAY+'T12:00:00Z">Date</time>'
                                      '<a href="/news/news-release/fhfa-house-price-index-down">Release</a>')
        self.pages["fhfa-house-price-index-down"] = (
            "for immediate release 12/29/2026 Washington, D.C. – U.S. house prices declined nationwide in October, "
            "down 0.6 percent from the previous month. House prices rose 1.5 percent from October 2025 to October 2026. "
            "The previously reported 0.0 percent price change in September was revised upward to 0.1 percent.")
        result = economic_rows(DAY,self.fetch)
        self.assertEqual(result[0],dict(name=FHFA_LABEL,act="-0.6%",fc="0.1%",prev="0.1%",dir=-1))
        self.assertEqual(result[1]["act"],"–")
        self.pages["fhfa-house-price-index-down"] = self.pages["fhfa-house-price-index-down"].replace("12/29/", "12/28/")
        self.assertEqual([r["act"] for r in economic_rows(DAY,self.fetch)],["–","–"])

    def test_ambiguous_or_stale_results_remain_schedule_only(self):
        def adjacent(url,**kwargs):
            if "nasdaq.com" in url and url.endswith("2026-12-30"):
                rows = [dict(country="United States",eventName=name,actual=value,consensus="0.1%")
                        for name,value in ((FHFA,"1.5%"),(CASE_SHILLER,"-0.4%"))]
                return {"data":{"rows":rows}}
            return self.fetch(url,**kwargs)
        self.pages["house-price-index-327"] = calendar_page(897,1.5,2.6,None)
        self.pages["s-p-cs-hpi-composite-20-nsa-329"] = calendar_page(329,1.1,2.0,1.1,"2026-12-29T01:00:00Z")
        self.assertEqual([r["act"] for r in economic_rows(DAY,adjacent)],["–","–"])
        self.pages["house-price-index-327"] = calendar_page(327,456.5,451.6,None,unit="")
        self.pages["s-p-cs-hpi-composite-20-nsa-329"] = calendar_page(329,1.1,2.0,1.1,DAY)
        self.assertEqual([r["act"] for r in economic_rows(DAY,adjacent)],["–","–"])
        self.assertEqual(economic_rows("2026-12-30",adjacent),[])
