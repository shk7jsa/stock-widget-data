"""Look up dated stock-move coverage separately from the five reading slots."""
import datetime as dt
import html
import json
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

from drivers import ISSUERS, SECTOR_CAVEAT, article_reason, ready, sibling_reason
from newsroom import NY, canonical, tidy


SITEMAP = "https://www.benzinga.com/sitemap-benzinga.com/www/googlenews.xml"
NAMES = {
    "GOOGL": r"Alphabet|Google|GOOGL",
    "AMZN": r"Amazon(?:\.com)?|AMZN",
    "NVDA": r"Nvidia|NVDA",
    "SPCX": r"SpaceX|Space Exploration Technologies|SPCX",
}
UP = r"rose|rises?|rising|gained|gains|rallied|rallies|surges?|surged|jump(?:s|ed)?|climbed|higher|up"
DOWN = r"fell|falls?|falling|slipped|slips?|dips?|dipped|slid|drop(?:s|ped)?|sank|declined|lost|lower|down"
WEEKDAYS = ("monday","tuesday","wednesday","thursday","friday","saturday","sunday")
WEEKDAY = r"\b(?:"+"|".join(WEEKDAYS)+r")\b"
OUTSIDE = re.compile(r"after[ -]hours|premarket|pre-market|before the (?:open|bell)|extended trading|"
                     r"ahead of the (?:open|bell)|last (?:week|month|year|quarter|"+WEEKDAY+r")|"
                     r"\b(?:in|during|since) (?:20\d\d|q[1-4]|the past)\b|year.to.date|yesterday|"
                     r"could |might |would |expected to |forecast to |rumou?r|unconfirmed", re.I)


@dataclass(frozen=True)
class Story:
    title: str
    text: str
    url: str
    source: str
    day: str = ""


def in_session(stamp, day, now, close_hour):
    try:
        stamp = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not stamp.tzinfo or stamp > now:
            return False
        stamp = stamp.astimezone(NY)
        return (stamp.date().isoformat() == day and stamp.time() >= dt.time(9, 30)
                and (close_hour is None or stamp.time() <= dt.time(close_hour)))
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False


def leads(feed, tickers, day, now, close_hour):
    """Only follow public Benzinga stock reports, never a URL from a news blurb."""
    try:
        root = ET.fromstring(feed or "")
    except ET.ParseError:
        return {}
    selected = {}
    for row in root.findall("{*}url"):
        url = row.findtext("{*}loc", "")
        if not re.fullmatch(r"https://www\.benzinga\.com/(?:[\w-]+/)+\d+/[\w-]+", url):
            continue
        stamp = row.findtext(".//{*}publication_date", "")
        if not in_session(stamp, day, now, close_hour):
            continue
        title = row.findtext(".//{*}title", "")
        symbols = row.findtext(".//{*}stock_tickers", "").split(",")
        # The issuer in the headline must match the article's primary symbol.
        t = symbols[0].strip().removeprefix("NASDAQ:")
        if t not in tickers or not re.search(r"\b(?:"+NAMES[t]+r")\b", title, re.I):
            continue
        if OUTSIDE.search(title) or not re.search(r"\b(?:stock|shares)\b", title, re.I):
            continue
        if not re.search(r"why|what.s going on|\b(?:"+UP+"|"+DOWN+r")\b", title, re.I):
            continue
        selected.setdefault(t, []).append((stamp, url))
    # Limit network cost even when several publishers cover the same move.
    return {t: [url for _, url in sorted(rows, reverse=True)[:2]] for t, rows in selected.items()}


def read_story(page, t, url, day, now, close_hour):
    for raw in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',page or "",re.S|re.I):
        try:
            obj = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if not isinstance(obj, dict) or obj.get("@type") != "NewsArticle" or obj.get("url") != url:
            continue
        if obj.get("isAccessibleForFree") is not True or not in_session(obj.get("datePublished"),day,now,close_hour):
            continue
        body, title = obj.get("articleBody"), obj.get("headline")
        if not isinstance(body,str) or not isinstance(title,str) or not re.search(r"\bNASDAQ:"+t+r"\b",body[:140]):
            continue
        return Story(html.unescape(title.split(" - ")[0]), " ".join(html.unescape(body[:1100]).split()), url, "Benzinga",day)
    return None


def korean_closes(t, pct, day, now, close_hour, fetch):
    """Search explicitly for closing stories missed by the general news feed."""
    direction="상승" if pct>0 else "하락"
    date=dt.date.fromisoformat(day)
    query=f'{ISSUERS[t][0]} 주가 {direction} after:{date-dt.timedelta(days=1)} before:{date+dt.timedelta(days=2)}'
    params=urlencode(dict(q=query,hl="ko",gl="KR",ceid="KR:ko"))
    xml=fetch("https://news.google.com/rss/search?"+params,raw=True,timeout=5)
    results=[]
    try:
        items=ET.fromstring(xml or "").iter("item")
    except ET.ParseError:
        return results
    for item in items:
        try:
            stamp=parsedate_to_datetime(item.findtext("pubDate"))
            if not stamp.tzinfo or stamp>now:
                continue
            stamp=stamp.astimezone(NY)
        except (ValueError,TypeError,AttributeError,OverflowError):
            continue
        if stamp.date()!=date or stamp.hour<close_hour:
            continue
        url=item.findtext("link","")
        source=item.findtext("source") or "뉴스"
        title=tidy(item.findtext("title","").removesuffix(" - "+source))
        if not canonical(url) or re.search(r"전일|아시아|수혜주|관련주|협력사|공급사|시간 ?외|장중|장후|장전|다음 날",title):
            continue
        # Ignore only a matching stock change immediately before the price verb.
        rate=re.search(r"([+-]?)(\d+(?:\.\d+)?)%\s*(?=(?:상승|하락|급등|급락))",title)
        if rate:
            if abs(float(rate[2])-abs(pct))>.011 or rate[1]==("+" if pct<0 else "-"):
                continue
            title=(title[:rate.start()]+title[rate.end():]).strip()
        title=re.sub(r"\s+마감$","",title)
        if not re.search(r"[가-힣]",title) or len(title)>85:
            continue
        if article_reason({"t":t,"pct":pct},[{"title":title,"url":url}]):
            results.append(Story(title,"",url,source[:17],day))
    return results[:2]


def find_stories(moves, day, now, close_hour, fetch):
    """Search only unresolved tickers, with a shared index and bounded requests."""
    if not moves:
        return {}
    found = {t:[] for t in moves}
    def read(pair):
        t,url = pair
        try:
            if not url:
                return t,korean_closes(t,moves[t],day,now,close_hour,fetch)
            story=read_story(fetch(url,raw=True,timeout=5),t,url,day,now,close_hour)
            return t,[story] if story else []
        except (ValueError, TypeError, OSError, AttributeError):
            return t,[]
    with ThreadPoolExecutor(4) as pool:
        local=[pool.submit(read,(t,None)) for t in moves]
        try:
            index = leads(fetch(SITEMAP,raw=True,timeout=5),moves,day,now,close_hour)
        except (OSError,ValueError,TypeError,AttributeError):
            index={}
        wire=[pool.submit(read,(t,url)) for t in index for url in index[t]]
        for f in local+wire:
            t,stories=f.result()
            found[t].extend(stories)
    return found


def move_sentence(t, text, pct, day):
    """Reject forecasts and another company's price action even in the same article."""
    if not text or not pct:
        return None
    # Normalize common abbreviations before locating the sentence end.
    lead = re.sub(r",?\s+\b(?:Inc|Corp|Ltd)\.", "", text[:420])
    lead = re.sub(r"\(NASDAQ:[A-Z]+\)", "", lead).replace("U.S.","US")
    lead = " ".join(re.split(r"[!?]|\.(?!\d|com\b)",lead,1)[0].split())
    if OUTSIDE.search(lead) or re.search(r"\b(?:not|failed to|denies|rumors?|unrelated)\b",lead,re.I):
        return None
    if day and any(d!=WEEKDAYS[dt.date.fromisoformat(day).weekday()] for d in re.findall(WEEKDAY,lead.lower())):
        return None
    lead = re.sub(r"\bon "+WEEKDAY, "", lead, flags=re.I)
    direction = UP if pct>0 else DOWN
    m = re.match(r"^(?:shares of |stock of )?(?:"+NAMES[t]+r")\b(?: stock| shares)? "
                 r"(?:(?:are |is |were |was )?(?:trading )?(?:slightly |sharply |edging )?)"
                 r"(?:"+direction+r")\b(.+)",lead,re.I)
    return m[1] if m else None


def english_event(t, story, pct):
    """Require the issuer and direction in the original. No translated-title inference.

    Return a label, a Korean explanation, a reading-list title and whether
    the source actually links the event to the move in the same sentence.
    """
    if not canonical(story.url):
        return None
    for text in (story.text, story.title):
        motion = move_sentence(t,text,pct,story.day)
        if not motion:
            continue
        link = re.search(r"\b(?:as|after|on|because of|due to|following|driven by|weighed down by)\s+(.+)",motion,re.I)
        if link:
            clause=link[1].lower()
            if re.search(r"\b(?:despite|but|not|denied|dismissed|without|unrelated|easing|reversed|withdrawn|rescinded|revoked|retracted|canceled|cancelled|abandoned)\b",clause):
                continue
            if any(re.search(r"\b(?:"+name+r")\b",clause,re.I) for other,name in NAMES.items() if other!=t):
                continue
            result=linked_event(clause,pct)
            if result:
                return (*result,True)
        # Separate paragraphs are useful context, never proof of causation.
        if story.source!="Benzinga" or pct>=0 or not story.url.startswith("https://www.benzinga.com/"):
            continue
        lead=story.text[:700]
        if (re.search(r"short seller .{2,45} (?:disclosed|revealed|confirmed) .{0,30}(?:short position in|bet against) (?:"+NAMES[t]+r")\b",lead,re.I)
                and re.search(r"worth (?:well )?under|overvalued|overvaluation|inflated valuation",lead,re.I)
                and not re.search("denied|untrue|covered|closed (?:his|its|her) short",lead,re.I)):
            who="짐 차노스" if re.search(r"(?:James|Jim) Chanos",lead) else "공매도 투자자"
            return ("공매도 공개",
                    f"{who}가 공매도 사실을 공개하고 기업가치에 의문을 제기한 점이 장중 보도에서 거론됐다.",
                    f"{who}, 공매도 사실 공개하며 기업가치에 의문 제기",False)
    return None


def linked_event(clause,pct):
    """Translate only the specific event in an attributed clause."""
    if (pct<0 and re.search(r"(?:chip|semiconductor) export (?:curbs|restrictions|limits|controls|ban)",clause)
            and not re.search(r"lifted|eased|relaxed|roll.?back|suspend|remove",clause)):
        if re.search(r"(?:concerns|worries|fears).{0,45}(?:ai|artificial intelligence) spending",clause):
            return ("반도체 수출 규제와 AI 투자비 부담",
                    "반도체 수출 규제가 강화될 가능성과 AI 투자비에 대한 우려가 겹치며 매도세가 나타났다.",
                    "반도체 수출 제한과 AI 투자비 우려가 주가에 부담")
        return ("반도체 수출 규제 우려","반도체 수출이 제한될 수 있다는 우려가 주가에 부담으로 작용했다.",
                "반도체 수출 제한 가능성에 투자 심리 위축")
    events = (
        (1,r"^(?:(?:it|the company|the firm) )?(?:raised|lifted|boosted|raising) (?:its )?(?:annual |full.year )?(?:revenue |profit |sales )?(?:outlook|guidance)\b",
         "실적 전망 상향","회사가 실적 전망을 높이면서 매수세가 유입됐다.","실적 전망 상향에 따른 성장 기대 부각"),
        (-1,r"^(?:(?:it|the company|the firm) )?(?:cut|lowered|slashed|cutting) (?:its )?(?:annual |full.year )?(?:revenue |profit |sales )?(?:outlook|guidance)\b",
         "실적 전망 하향","회사가 실적 전망을 낮추면서 실적 둔화 우려가 커졌다.","실적 전망 하향에 향후 성장세 우려"),
        (1,r"^(?:its )?(?:quarterly |q[1-4] )?(?:earnings|revenue|sales|profit) (?:beat|topped|exceeded) (?:wall street.s |analysts?.? )?(?:expectations|estimates)",
         "시장 예상을 웃돈 실적","실적이 시장 예상치를 웃돌면서 매수세가 유입됐다.","시장 예상치를 뛰어넘은 실적 발표"),
        (-1,r"^(?:its )?(?:quarterly |q[1-4] )?(?:earnings|revenue|sales|profit) (?:missed|fell short of) (?:wall street.s |analysts?.? )?(?:expectations|estimates)",
         "시장 기대에 못 미친 실적","시장 예상보다 부진한 실적이 주가에 부담을 줬다.","시장 기대치에 못 미친 실적 발표"),
        (1,r"^(?:an? )?(?:analyst|brokerage) upgrade(?=$| to buy\b| from \w+ to buy\b)|upgraded (?:it|the stock|the shares) to buy\b",
         "증권사 투자의견 상향","증권사가 투자의견을 높인 것이 호재로 작용했다.","증권사 투자의견 상향에 투자 심리 개선"),
        (-1,r"^(?:an? )?(?:analyst|brokerage) downgrade(?=$| to (?:sell|hold|neutral)\b)|downgraded (?:it|the stock|the shares) to (?:sell|hold|neutral)\b",
         "증권사 투자의견 하향","증권사가 투자의견을 낮추자 투자 심리가 위축됐다.","증권사 투자의견 하향에 매도세 확산"),
        (1,r"^(?:(?:it|the company) )?(?:announced|authorized|unveiled|announcing) (?:a |its )?(?:new )?(?:\$[\d.,]+ (?:billion |million )?)?(?:share|stock) (?:buyback|repurchase)\b",
         "자사주 매입 계획","회사의 자사주 매입 계획이 알려지면서 매수세가 유입됐다.","자사주 매입 계획에 투자 심리 개선"),
        (1,r"^(?:(?:it|the company) )?(?:won|secured|landed|winning|securing) (?:a |an )?(?:(?:new|major|government|defense|cloud|large) )*contract\b",
         "신규 계약 수주","회사가 새 계약을 따냈다는 소식이 주가 상승으로 이어졌다.","신규 계약 수주 소식에 매수세 유입"),
        (-1,r"^(?:a |an )?(?:new )?antitrust (?:probe|investigation|lawsuit)\b(?! (?:into|of|against|involving))",
         "반독점 규제 부담","반독점 규제와 관련한 법적 부담이 부각되면서 주가가 하락했다.","반독점 규제 우려로 투자 심리 위축"),
        (-1,r"^(?:profit[ -]taking\b|investors (?:took|locked in) profits\b)",
         "차익 실현 매물 출회","투자자들이 차익 실현에 나서면서 매도 물량이 늘었다.","차익 실현 매물이 나오면서 주가에 부담"),
    )
    for direction,pattern,label,why,title in events:
        if pct*direction>0 and re.search(pattern,clause):
            return label,why,title
    return None


def enrich(stock, notes, stories, goog_pct=None):
    """Add only traceable evidence. Preserve stronger notes on the same close."""
    t=stock["t"]
    if ready(stock) and stock.get("whyKind")!="market":
        return None
    contextual=None
    for story in stories:
        if re.search("[가-힣]",story.title):
            native=article_reason(stock,[{"title":story.title,"url":story.url}])
            if native:
                (label,why),url=native
                stock.update(short=label,why=why,whyKind="company",whySources=[url])
                return dict(t=t,src=story.source,url=url,title=story.title)
            continue
        event=english_event(t,story,stock.get("pct"))
        if not event:
            continue
        label,why,title,linked=event
        article=dict(t=t,src=story.source,url=story.url,title=ISSUERS[t][0]+" · "+title)
        if linked:
            stock.update(short=label,why=why,whyKind="company",whySources=[story.url])
            return article
        if not contextual:
            contextual=label,why,article
    if not ready(stock) and (sibling:=sibling_reason(stock,notes,goog_pct)):
        label,why,url=sibling
        stock.update(short=label,why=why,whyKind="company",whySources=[url])
    if not contextual:
        return None
    label,why,article=contextual
    if stock.get("whyKind")=="market" and stock.get("why","").endswith(SECTOR_CAVEAT):
        market=stock["why"].removesuffix(SECTOR_CAVEAT)
        context_label=stock["short"].split(" · ")[-1]+" · "+label
        stock.update(short=context_label if len(context_label)<=27 else stock["short"],why=market+why,
                     whySources=[*stock["whySources"],article["url"]])
    elif not ready(stock):
        stock.update(short=label+" · 장중 보도",why=why+" 종가에 미친 영향은 확인되지 않았다.",
                     whyKind="context",whySources=[article["url"]])
    return article
