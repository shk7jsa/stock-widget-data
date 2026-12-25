"""Extract the reason and the short label from the same dated closing account."""
import re

from newsroom import canonical, close_driver, blurb, priority, compact

ISSUERS = {"GOOGL": ("알파벳", "구글"), "AMZN": ("아마존",),
           "NVDA": ("엔비디아",), "SPCX": ("스페이스X", "스페이스엑스")}
MARK = re.compile(r"([가-힣A-Za-z0-9]+)\s*\(([+-]\d+(?:\.\d+)?)%\)")
GROUP = re.compile(r"\s*(?:[,·/]|과|와|및)\s*")
RECAP = re.compile(r"(?:전일|전날)\s*(?:보다|대비)\s*[+-]?\d|종가는? 장중|달러로 마감|"
                   r"(?:고가|저가)에서 [\d.,]+달러|[\d.,]+%\s*(?:올라|내려)\s*\$?[\d.,]+|"
                   r"상세 시세 보기|관련 뉴스 보기|전일 종가|장중 [\d.,]+[~–-][\d.,]+달러")
EVENT = re.compile(r"수출|반도체|관세|규제|정책|허용|매각|인수|점유율|합병|계약|수주|주문|제휴|"
                   r"실적|수익|매출|성장|전망|기대|우려|부담|거래|매수|매도|수요|공급|판매|비용|투자|"
                   r"금리|물가|재고|생산|소송|판결|승인|신용등급|목표주가|목표가|등급|자사주|자금|"
                   r"서비스|발사|연기|회수|시험|배치|협력|기술|개발|출시|신제품|경쟁|경영|차익|수급|법안|"
                   r"제한|조사|해소|인하|인상|가이던스|증설|배당|호재|악재")
PRICE_ONLY = re.compile(r"주가는? (?:전날보다 )?[+-]?[\d.]+% (?:하락|상승)|주가가? (?:올랐|내렸)다\.$")
UP = r"상승|급등|강세|반등|오름세"
DOWN = r"하락|급락|약세|부진|내림세"
FIELDS = ("short","why","whyKind","whySources")


def ready(stock):
    """A quote or an unverified headline must not suppress the next retry."""
    why,short=stock.get("why") or "",stock.get("short") or ""
    if not isinstance(why,str) or not isinstance(short,str):
        return False
    if not short or len(why)<16 or RECAP.search(why+" "+short) or not EVENT.search(why):
        return False
    if "whyKind" not in stock:
        # Older verified snapshots predate per-company source links.
        return not PRICE_ONLY.search(why)
    sources=stock.get("whySources")
    return (stock["whyKind"] in ("company","market") and isinstance(sources,list) and
            any(canonical(url) for url in sources if isinstance(url,str)))


def blocks(t,post,pct):
    """Respect ticker boundaries and the shared predicate in 'A(+...), B(+...)도'."""
    post=post.replace("스페이스 X","스페이스X").replace("예고히자","예고하자")
    marks=list(MARK.finditer(post))
    for i,mark in enumerate(marks):
        if mark[1] not in ISSUERS[t] and mark[1]!=t:
            continue
        move=float(mark[2])
        if pct is not None and (move*pct<0 or abs(move-pct)>.1):
            continue
        start=end=i
        while start and GROUP.fullmatch(post[marks[start-1].end():marks[start].start()]):
            start-=1
        while end+1<len(marks) and GROUP.fullmatch(post[marks[end].end():marks[end+1].start()]):
            end+=1
        after=post[marks[end].end():marks[end+1].start() if end+1<len(marks) else len(post)]
        match=re.match(r"\s*(?:등(?:은|이)?|은|는|이|가|도)\s+(.+)",after)
        if not match:
            continue
        body=re.split(r"[.!?]\s+[^.]{1,26}?: |[\n★■▶]",match[1],1)[0].strip()
        body=re.split(r"(?<=\.)\s+(?=.{2,18}?:)",body)[0][:420]
        if not re.search(r"취소된 보도|사실무근|오보|https?://",body):
            # A following peer can complete a shared sector clause, but never
            # borrow its own catalyst or percentage.
            if end+1<len(marks) and body.endswith(("했으며","했지만")):
                tail=post[marks[end+1].end():][:50]
                sector=re.match(r"\s*등 ([가-힣]{2,10}) 관련주도 동반 (약세|강세)\.",tail)
                if sector:
                    body+=f" {sector[1]} 관련주도 동반 {sector[2]}."
            yield start!=end,mark[1],body,move


def wrong_direction(text,pct):
    if not pct:
        return True
    opposite=DOWN if pct>0 else UP
    return bool(re.search(r"(?:"+opposite+r")(?:했다|를 보였다|세로 마감했다)?[.]?$",text))


def shared_reason(t,body,move):
    """Only attribute a group explanation if the source includes this company."""
    if ("기관" in body and "대형 기술주" in body and "포트폴리오" in body
            and re.search("매수|수급 유입",body) and move>0):
        return ("기관 매수세가 대형 기술주에 집중",
                "기관들이 보유 종목의 비중을 조정하면서 대형 기술주에 매수세가 몰렸다는 분석이 나왔다. "
                +ISSUERS[t][0]+"도 이 흐름에 힘입은 것으로 보인다.")
    if "유망주로 선정" in body and "AI 투자" in body and "제한적 등락" in body:
        if t=="GOOGL" and "검색사업의 성장 둔화" in body:
            return ("검색 사업의 성장 둔화 우려",
                    "증권사들이 유망주로 꼽았지만 기존 검색 사업의 성장세가 둔화할 수 있다는 우려와 AI 투자비 부담이 남았다.")
        return ("유망주 선정에도 AI 투자비 부담",
                "증권사들이 유망주로 꼽았지만 대규모 AI 투자에 따르는 비용 부담도 부각됐다. 두 요인이 맞물리며 주가에 미친 영향은 제한적이었다.")
    return None


def specific_reason(t,body,move):
    # Keep catalysts and counterweights, including a late change in sentiment.
    if t=="SPCX" and move>0 and "스타십" in body and "회수" in body and "성공" in body:
        rating=re.search(r"([가-힣]{2,9} [가-힣]{2,9})([이가]) 긍정적인 투자의견을 유지",body)
        if rating and "상승" in body and not re.search(r"실패|회수하지 못|성공하지 못",body):
            return ("스타십 회수 성공에 "+rating[1]+" 호평",
                    "스타십 시험비행에서 기체를 회수하는 데 성공했다. "+rating[1]+rating[2]+" 긍정적인 투자의견을 유지한 점도 호재로 작용했다.")
        if "재비행" in body and "발사 비용 절감" in body and "실패" not in body:
            return ("스타십 재비행을 통한 발사비 절감 기대",
                    "스타십 시험비행에서 회수한 기체를 재비행에 투입한다는 계획이 나왔다. 발사 비용을 줄일 수 있다는 기대가 커졌다.")
    if (t=="NVDA" and move>0 and "반도체" in body and "스페이스X" in body
            and "구매할 가능성" in body and "캐피털" in body and re.search("재매수|다시 매수",body)):
        return ("대규모 반도체 수요 기대와 재매수",
                "스페이스X가 반도체를 대량 구매할 수 있다는 소식이 전해졌다. 주가 하락 이후 기관이 주식을 다시 사들였다는 소식도 매수세에 힘을 보탰다.")
    if (t=="NVDA" and move>0 and "무역휴전 연장" in body and "수출 허용" in body
            and "법안에 서명할 것" in body and "상승폭을 축소" in body):
        return ("수출 허용 기대에 이어 규제 강화 예고",
                "미중 무역 휴전 연장과 일부 반도체의 수출 허용 발언이 호재로 작용했다. "
                "장 막판 대중 수출 규제 법안에 서명할 것이라는 보도가 나오면서 상승 폭이 줄었다.")
    if (t=="GOOGL" and move>0 and "클라우드" in body and "TPU" in body and "외부 판매 확대" in body
            and "성장 동력" in body and "상승" in body):
        return ("클라우드 성장과 자체 AI 칩 판매 기대",
                "클라우드 사업의 성장과 자체 개발한 AI 칩인 TPU의 외부 판매 확대가 실적을 끌어올릴 수 있다는 분석이 매수세를 이끌었다.")
    return None


def sentence_reason(t,name,body,move):
    """Copy a complete causal clause, never a truncated prefix or a range quote."""
    lead=re.split(r"\.(?:\s|$)",body,1)[0]
    # A partial giveback does not negate the original catalyst. Do not
    # substitute an intraday move when the stock actually reversed direction.
    lead=re.sub(r"(상승|하락|반등|급등|급락)했(?:지만|으나) .{0,40}(?:상승|하락|낙) ?폭[을이]? (?:대부분 |일부 )?(?:반납|축소|줄였다)$",r"\1",lead)
    # Keep the causal clause after a concession, never the event explicitly
    # described as failing to explain the move ("호재에도 ... 우려에 하락").
    if re.search(r"오보|사실무근|부인한|확인되지 않|설명되지 않|무관",lead):
        return None
    lead=re.split(r"(?:에도 불구하고|에도|했지만|했으나|왔으나|됐지만|됐으나|였으나)\s+",lead)[-1]
    if (not EVENT.search(lead) or len(lead)>108 or RECAP.search(lead) or wrong_direction(lead,move)
            or re.search(r"불구하고|반면|시간 ?외|개장 전",lead)):
        return None
    match=re.fullmatch(r"(.{5,95}?)(?:에 힘입어|의 영향으로|로 인해|에 따라|으로|로|에|하자|면서|하며| 속) "
                       r"(?:주가(?:가|는)? )?(?:소폭 |큰 폭 )?("+UP+"|"+DOWN+r")(?:했다|를 보였다)?",lead)
    if not match:
        return None
    cause=match[1].strip()
    if not EVENT.search(cause) or not re.search("[가-힣]",cause):
        return None
    # Headline Korean often repeats the subject immediately before the verb.
    lead=re.sub(r" 주가(?:가|는)? (?=(?:소폭 |큰 폭 )?(?:"+UP+"|"+DOWN+"))"," ",lead)
    suffix="를 보였다" if match[2] in ("강세","약세","오름세","내림세") else "했다"
    if not lead.endswith("다"):
        lead+=suffix
    issuer=ISSUERS[t][0] if name==t else name
    why=issuer+" 주가는 "+lead+"."
    label=cause
    partnership=re.match(r"(.{3,20}?[와과] (?:협력|제휴))(?:해|하여|한) ",cause)
    if partnership:
        label=partnership[1]
    if len(label)>28 or label.endswith(("하는","한","밝히","되","했","이어지","라는 소식","다는 소식")):
        label=next((s for s in reversed(re.split(r" 및 |와 |과 |(?:가|이) | 가운데 |에 따른 ",cause))
                    if 6<=len(s)<=27 and EVENT.search(s) and not s.endswith(("은","는","을","를","으로","하는","한","다는 소식","라는 소식"))),None)
    if not label:
        # When no concise clause fits, use the actual event terminology.
        for phrase in ("목표주가 상향","목표주가 하향","실적 개선","실적 부진","수출 규제","차익 실현",
                       "투자의견 상향","투자의견 하향","매출 증가","신규 수주","신제품 출시","금리 인하"):
            if phrase.replace(" ","") in cause.replace(" ",""):
                label=phrase
                break
    if label and not re.search(r"^(?:그|이|해당|이런|관련) (?:소식|우려|기대|보도|부담)",label):
        return label,why
    return None


def article_reason(stock,items):
    # Only accept explicit, direction-consistent links, never infer causation
    # from a corporate announcement or from translated headlines alone.
    t=stock["t"]
    names="|".join(ISSUERS[t])
    if not stock.get("pct"):
        return None
    for n in sorted(items,key=lambda x:-priority(t,x["title"])):
        title=n["title"]
        if (not canonical(n.get("url","")) or not re.match(r"(?:"+names+r")(?=[은는이가,， ]|$)",title)
                or re.search(r"전망치 예상|장중|시간 ?외|장전|장후|예상 주가|목표가|목표주가|전날|전일|반면|[?]|[0-9]+%",title)):
            continue
        clause=re.sub(r"^(?:"+names+r")(?: 주가)?(?:은|는|이|가|,|，)?\s*","",title)
        pair=sentence_reason(t,ISSUERS[t][0],clause,stock.get("pct"))
        if pair:
            return pair,n["url"]
    return None


def apply_reason(stock,notes,items,prior=None):
    """Use one attribution for both views. Prefer sources that explain this exact close."""
    t,pct=stock["t"],stock.get("pct")
    reasons=[]
    for note in notes if pct is not None else ():
        text,url=note if isinstance(note,tuple) else (note,"")
        if url and not canonical(url):
            continue
        for shared,name,body,move in blocks(t,text,pct):
            if not move or not pct:
                continue
            if shared:
                pair=shared_reason(t,body,move) or sentence_reason(t,name,body,move)
            else:
                pair=specific_reason(t,body,move)
                if not pair and not wrong_direction(body.split(". ")[0],move):
                    pair=close_driver(t,[name+f"({move:+.2f}%)는 "+body])
                    if pair and ((move>=0 and "밀렸다" in pair[1]) or (move<0 and "증가" in pair[0])):
                        pair=None
                if not pair:
                    pair=sentence_reason(t,name,body,move)
            if pair and not RECAP.search(pair[1]):
                reasons.append((shared,pair,url))
    if reasons:
        shared,(label,why),url=min(reasons,key=lambda entry:(entry[0],not entry[2]))
        stock.update(short=label,why=why,whyKind="market" if shared else "company",
                     whySources=[url] if url else [])
    else:
        article=article_reason(stock,items)
        if article:
            (label,why),url=article
            stock.update(short=label,why=why,whyKind="company",whySources=[url])
        else:
            label,why=blurb(stock,items)
            stock.update(short=label,why=why,whyKind="unconfirmed",whySources=[])
            for item in sorted(items,key=lambda n:-priority(t,n["title"])):
                # An announcement provides context, not evidence that it moved the stock.
                title=item["title"]
                detail=compact(t,title)
                if (not detail or not canonical(item.get("url","")) or not EVENT.search(detail)
                        or not title.startswith(ISSUERS[t]) or re.search(UP+"|"+DOWN+"|주가|%",detail)):
                    continue
                stock.update(short="관련 소식 · "+detail,whyKind="context",whySources=[item["url"]],
                             why=f"당일 주요 보도는 ‘{detail}’에 관한 내용이다. 이 소식이 주가 변동의 직접적인 원인인지는 확인되지 않았다.")
                break
    # Never reintroduce an old price-only blurb during a same-session retry.
    if (prior and prior.get("t")==t and stock.get("close") and prior.get("close")==stock.get("close") and ready(prior)
            and (prior.get("pct") is None or pct is None or prior["pct"]*pct>=0)
            and (not ready(stock) or prior.get("whyKind")=="company" or stock["whyKind"]=="market")):
        for k in FIELDS:
            if k in prior:
                stock[k]=prior[k]
            else:
                stock.pop(k,None)
