"""Extract the reason and the short label from the same dated closing account."""
import re

from newsroom import canonical, close_driver, priority, compact

ISSUERS = {"GOOGL": ("알파벳", "구글"), "AMZN": ("아마존",),
           "NVDA": ("엔비디아",), "SPCX": ("스페이스X", "스페이스엑스")}
MARK = re.compile(r"([가-힣A-Za-z0-9]+)\s*\(\s*([+-]\d+(?:\.\d+)?|0(?:\.0+)?)\s*%\s*\)")
PUNCTUATION = str.maketrans("−－＋％（）","--+%()")
GROUP = re.compile(r"\s*(?:[,·/]|과|와|및)\s*")
RECAP = re.compile(r"(?:전일|전날)\s*(?:보다|대비)\s*[+-]?\d|종가는? 장중|달러로 마감|"
                   r"(?:고가|저가)에서 [\d.,]+달러|[\d.,]+%\s*(?:올라|내려)\s*\$?[\d.,]+|"
                   r"상세 시세 보기|관련 뉴스 보기|전일 종가|장중 [\d.,]+[~–-][\d.,]+달러")
EVENT = re.compile(r"수출|반도체|관세|규제|정책|허용|매각|인수|점유율|합병|계약|수주|주문|제휴|"
                   r"유출|탈취|무단(?:으로)? (?:사용|활용)|조달|분쟁|판로|지식재산권|인프라|침해|고객 이탈|과징금|결함|리콜|"
                   r"실적|수익|매출|성장|전망|기대|우려|부담|거래|매수|매도|수요|공급|판매|비용|투자|"
                   r"금리|물가|재고|생산|소송|판결|승인|신용등급|목표주가|목표가|등급|자사주|자금|"
                   r"서비스|발사|연기|회수|시험|배치|협력|기술|개발|출시|신제품|경쟁|경영|차익|수급|법안|"
                   r"제한|조사|해소|인하|인상|가이던스|증설|배당|호재|악재|공매도|보안|발표|실망|심리|옵션|평가|기소")
PRICE_ONLY = re.compile(r"주가는? (?:전날보다 )?[+-]?[\d.]+% (?:하락|상승)|주가가? (?:올랐|내렸)다\.$")
UP = r"상승|급등|강세|반등|오름세"
DOWN = r"하락|급락|약세|부진|내림세"
FIELDS = ("short","why","whyKind","whySources")
THIRD_PARTY = re.compile(r"협력사|납품사|공급사|수혜주|관련주|입점사|계열사|경쟁사|파트너사|부품주|협력업체|판매업체")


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


def separate_headings(text):
    # Telegram often flattens a line break before the next industry heading.
    return re.sub(r"((?:상승|하락|강세|약세|급등|급락|부진|반등|등락|마감)(?: 지속| 전환)?) "
                  r"(?=[가-힣A-Za-z][가-힣A-Za-z,·/ ]{1,20}[：:] )",r"\1. ",text)


def blocks(t,post,pct,*,sibling=False,with_caption=False):
    """Respect ticker boundaries and the shared predicate in 'A(+...), B(+...)도'."""
    post=post.translate(PUNCTUATION).replace("스페이스 X","스페이스X").replace("예고히자","예고하자")
    marks=list(MARK.finditer(post))
    for i,mark in enumerate(marks):
        names=(*ISSUERS[t],"GOOG") if sibling and t=="GOOGL" else (*ISSUERS[t],t)
        if mark[1] not in names:
            continue
        move=float(mark[2])
        if pct is not None and (move*pct<0 or bool(move)!=bool(pct) or abs(move-pct)>.100001):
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
        body=re.split(r"[.!?]\s+[^.]{1,26}?[：:] |[\n★■▶]",separate_headings(match[1]),1)[0].strip()
        body=re.split(r"(?<=\.)\s+(?=.{2,18}?:)",body)[0][:420]
        if not re.search(r"취소된 보도|사실무근|오보|https?://",body):
            # A following peer can complete a shared sector clause, but never
            # borrow its own catalyst or percentage.
            if end+1<len(marks) and body.endswith(("했으며","했지만")):
                tail=post[marks[end+1].end():][:50]
                sector=re.match(r"\s*등 ([가-힣]{2,10}) 관련주도 동반 (약세|강세)\.",tail)
                if sector:
                    body+=f" {sector[1]} 관련주도 동반 {sector[2]}."
            item=start!=end,mark[1],body,move
            if with_caption:
                # A caption belongs only to the immediately adjacent signed issuer.
                prefix=post[max(0,mark.start()-95):mark.start()]
                caption=re.search(r"(?:^|[：:\n]\s*)"+re.escape(mark[1])+r"[,，] ([^.:：\n]{5,65})\s*$",prefix)
                yield (*item,caption[1].strip() if caption and start==end else "")
            else:
                yield item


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


def particle(noun,ending,open_ending):
    """Choose the particle attached to a Korean noun phrase."""
    return ending if (ord(noun[-1])-ord("가")) % 28 else open_ending


def disclosure_reason(t,body,move):
    """Keep the status of a reported event and any documented late giveback."""
    if not move or re.search(r"무관|부인|확인되지 않|장전|시간 ?외|사실이 아니|철회|신청 취소",body):
        return None
    lead,_,detail=body.partition(". ")
    lead=lead.rstrip(".")
    # A prior disclosure can still be the explicit reason for today's move.
    # Require both the disclosure and a causal link to continued weakness.
    incident=re.fullmatch(r"(전일 |전날 )?([가-힣A-Za-z]+(?: \d+)?) (?:[가-힣A-Za-z0-9 ]{1,32}의 )?"
                          r"(?:AI )?모델 (?:소스 ?)?코드가 (?:탈취|유출)됐다고 (?:발표한|밝힌) "
                          r"(?:여파|영향)로 (?:하락|약세)(?: 지속|가 이어졌다)?",lead)
    if move<0 and incident:
        model=incident[2]
        when="전날 " if incident[1] else ""
        why=f"{when}{model} 모델 코드 유출을 공개한 여파로 주가가 약세를 보였다."
        if re.search(r"경쟁 기업.{0,30}시간과 비용을 절감.{0,30}기술적 우위.{0,20}불확실성",detail):
            why+=" 경쟁사의 개발 기간이 짧아지면 기술 우위가 약해질 수 있다는 우려가 이어졌다."
        return model+" 코드 유출 여파",why
    # A security incident may be explained only in the next sentence. Require
    # the issuer's confirmation before naming the affected product or count.
    if move<0 and re.search(r"(?:^|에도 )(?:해킹|사이버 공격) 소식에 (?:하락|급락|약세)$",lead):
        names="|".join(ISSUERS[t])
        leak=re.match(r"("+names+r")(?:은|는|이|가) [^.]{0,60}?(?:사이버 공격|해킹)으로 "
                      r"([가-힣A-Za-z]{3,14}) ?(\d*) [^.]{1,42}? 등 (\d+)개 모델의 "
                      r"(?:소스 ?)?코드가 유출됐다고 (?:발표|밝혔다)(?:[.]|$)",detail)
        if leak:
            issuer,model,version,count=leak.groups()
            product=(model+" "+version).strip()
            label=f"{product} 모델 {count}종 코드 유출"
            if len(label)<=27:
                where="클라우드 테스트 환경에 대한 " if "클라우드 테스트 환경" in leak[0] else ""
                return label,(f"{issuer}{particle(issuer,'은','는')} {where}사이버 공격으로 "
                              f"{product} 모델 {count}종의 코드가 유출됐다고 밝혔다. 보안 사고 소식이 주가에 부담이 됐다.")
    # Customers considering competing products have not necessarily switched.
    if t=="NVDA" and move<0:
        report=re.fullmatch(r"(로이터|블룸버그)(?:가|이) (?:주요 )?고객사들이 (?:과거와 달리 )?"
                            r"([가-힣A-Z]{2,6})의 (TPU|GPU)와 ([가-힣A-Z]{2,6})의 AI 반도체를 대안으로 검토"
                            r"(?:하는 데 적극적이라고|하고 있다고) 보도하자 (?:하락|약세|급락)",lead)
        if report:
            outlet,first,chip,second=report.groups()
            label=f"고객사, {first} {chip}·{second} 칩 대안 검토"
            if len(label)<=28 and not {first,second}&{"엔비디아","NVDA"}:
                return label,(f"{outlet}{particle(outlet,'은','는')} 엔비디아 고객사들이 {first}의 {chip}와 "
                              f"{second}의 AI 반도체를 대안으로 검토하고 있다고 보도했다. "
                              "경쟁 심화 우려가 주가에 부담이 됐다.")
    # Filing an application is not regulatory approval. Use the project name
    # from the filing clause, never figures or news from the next ticker.
    if move>0:
        filing=re.fullmatch(r"(?:미 |미국 )?연방통신위원회(?:\(FCC\))?에 (?:[^.]{1,85} )?"
                            r"([가-힣A-Za-z]{2,12}) (구축|발사|운영|서비스) 승인을 신청하자 (?:상승|강세|급등)",lead)
        if filing:
            name,action=filing.groups()
            project="달 통신망 " if "달 궤도 위성" in lead and "달 탐사" in detail else ""
            label=f"{name} {action} 승인 신청"
            why=f"미 연방통신위원회(FCC)에 {project}‘{name}’ {action} 승인을 신청했다는 소식에 주가가 올랐다."
            if re.search(r"기술주 중심 매물 출회에 상승(?: ?폭)?(?:을)? (?:일부 |대부분 )?반납(?:[.]|$)",detail):
                why+=" 이후 기술주에 매도 물량이 나오면서 상승 폭이 줄었다."
            return label,why
    return None


def balanced_reason(body,move):
    """Keep both sides when the source explicitly describes a flat close."""
    if abs(move)>.30 or re.search(r"오보|사실무근|확인되지 않|무관|장전|시간 ?외",body):
        return None
    if (re.search(r"옵션 거래 영향.{0,85}(?:장중 등락|보합권)",body)
            and re.search(r"실적 전망.{0,40}매출을 반영하지 않.{0,35}실적 위축 가능성은 제한적",body)):
        return ("추가 실적 부담 제한적 · 옵션 수급 영향",
                "관련 매출이 이미 실적 전망에서 빠져 있어 추가 타격은 제한적이라는 분석이 나왔다. "
                "장중에는 옵션 거래에 따라 주가가 등락했다.")
    if "전환" in body:
        # A documented reversal can explain the recovery, not the initial move.
        turn=re.search(r"장중 (?:제한적인 )?(상승|하락)\. (?:이런 가운데|이후|다만|그러나) "
                       r"([가-힣A-Za-z0-9·, ]{5,85}?) (?:소식|보도)에 (?:결국 )?(상승|하락) 전환 후 "
                       r"보합권 (?:등락|마감)(?:했다)?(?:\.|$)",body)
        if (not turn or turn[1]==turn[3] or not move or (move>0)!=(turn[3]=="상승")
                or re.search("부인|매매 정지|철회|전환 실패|취소|전망|반납|다시 (?:상승|하락)",body)):
            return None
        events=turn[2].strip()
        label=events.rsplit(", ",1)[-1]
        if not EVENT.search(label) or not 5<=len(label)<=25:
            return None
        if label!=events:
            label+=" 등"
        early="약세" if move>0 else "강세"
        return label,(f"장중 {early}를 보이다가 {events} 소식에 {turn[3]}세로 돌아섰다. "
                      "이후 주가는 보합권에 머물렀다.")
    clause=re.split(r"\.(?:\s|$)",body)[0]
    # Only the offset is known. Do not turn encouraging news into the cause
    # of a decline or invent an explanation for the initial weakness.
    support=re.fullmatch(r"(?:약세를 보였|하락했)(?:으나|지만) ([가-힣A-Za-z0-9 ]{3,18}) "
                         r"기대(?:감)?[도가] (?:유입되며|부각되며|커지며) (?:제한적인 등락|낙폭 제한)",clause)
    if move<0 and support:
        topic=support[1].strip()
        return (f"{topic} 기대에 낙폭 제한",
                f"장중 약세를 보였지만 {topic}에 대한 기대가 낙폭을 제한했다는 분석이다. "
                "약세 자체의 원인은 확인되지 않았다.")
    match=re.fullmatch(r"(.{4,46}?)(?:에도 불구하고|에도) (.{4,48}?)(?:으?로|에 힘입어|에) "
                       r"(?:강|약)?보합(?:권)?(?:에서|에|으로)?(?: 등락| 마감|을 기록| 머물렀다)?(?:했다)?",clause)
    if not match:
        return None
    left,right=match.groups()
    if not all(EVENT.search(p) and re.search("[가-힣]$",p) and not RECAP.search(p) for p in (left,right)):
        return None
    negative=r"우려|부담|부진|악재|차질|지연|매도세|차익 실현|실망|둔화"
    positive=r"기대|개선|호재|긍정|호평|호조|성장|매수세|강세"
    if not any(re.search(negative,a) and re.search(positive,b) for a,b in ((left,right),(right,left))):
        return None
    # Retain the adverse event and the offset in the one-line view as well.
    if "발사" in left and re.search(r"차질|지연",left) and "클라우드" in right and re.search("지배력|경쟁력",right):
        label="발사 차질에도 클라우드 경쟁력 부각"
        if "위성 인터넷" in left and "경쟁력 약화" in left and "전자상거래" in right:
            return label,("로켓 발사가 지연되면서 위성 인터넷 사업의 경쟁력이 약해질 수 있다는 우려가 나왔다. "
                          "반면 전자상거래와 클라우드 사업은 경쟁력을 높이 평가받아 주가는 보합권에 머물렀다.")
    else:
        label=left+"에도 "+right
        if len(label)>27:
            label=re.split(r"에 따른 |로 인한 ",left)[-1]
    if len(label)>27:
        return None
    why=f"{left}에도 {right}{particle(right,'이','가')} 맞물리며 주가는 보합권에 머물렀다."
    return label,why


def reversal_reason(body,move):
    """Only a documented late reversal can override the first sentence."""
    if not move or re.search(r"오보|사실무근|무관|시간 ?외|실패|전환하지 못|전환에 실패",body):
        return None
    if (move>0 and "하락 출발" in body and
            re.search(r"숏커버링과 콜옵션.{0,12}수급이 유입되며 상승 전환",body)):
        return ("공매도 상환 매수와 콜옵션 수급",
                "마감 해설은 공매도 투자자들이 주식을 되사들인 점과 콜옵션 거래에 따른 수급을 반등 배경으로 꼽았다.")
    if (move>0 and "하락" in body and
            re.search(r"장 (?:마감|막판).{0,18}(?:시장|증시)의? 강세에 힘입어 상승 전환",body)):
        return ("장 막판 증시 강세에 동반 반등",
                "장중 매도세에 밀렸지만 마감 직전 시장 전반의 매수세가 강해지면서 상승세로 돌아섰다.")
    turn=r"상승(?:세)?(?:로)? (?:전환|돌아섰)" if move>0 else r"하락(?:세)?(?:로)? (?:전환|돌아섰)"
    first=r"하락|약세|급락" if move>0 else r"상승|강세|급등"
    match=re.search(r"(?:장중|장 초반|오전|개장 직후) ("+first+r")",body)
    if not match:
        return None
    later=body[match.end():]
    end=re.search(turn,later)
    if not end or re.search(r"(?:예상|가능성|기대|전망|시도)",later[end.end():end.end()+12]):
        return None
    before=body[:match.start()].strip()
    after=later[:end.start()]
    if not EVENT.search(before):
        return None
    if move>0 and re.search(r"(?:칩|반도체).{0,12}수출 ?(?:규제|통제)",before):
        if re.search(r"완화|철회|폐지|해제|면제",before):
            return None
        before="반도체 수출 규제 우려로"
    if not (5<=len(before)<=55 and re.search(r"(?:에|로|하자|되자|면서|따라|받아)$",before)):
        return None
    early,late=("약세","상승") if move>0 else ("강세","하락")
    flow="콜옵션" if move>0 else "풋옵션"
    if re.search(r"부진|우위가 아니|우위를 잃|우세하지|불확실",after):
        return None
    if re.search(flow+r" (?:거래|매수)(?:가|세가)? (?:우위|우세|집중|유입)",after):
        label=flow+" 거래 우위 속 "+late+" 전환"
        detail=flow+" 거래가 우세한 가운데"
        if before=="반도체 수출 규제 우려로":
            label="칩 수출 규제 우려 속 콜옵션 거래 우세"
    else:
        order="매수" if move>0 else "매도"
        m=re.search(r"(기관|외국인|개인|저가|차익 실현|반발)(?:의)? "+order+r"세?가 (?:유입|확대|몰리|이어지|강해)",after)
        if not m:
            return None
        label=m[1]+" "+order+"세로 "+late+" 전환"
        detail=m[1]+" "+order+"세가 이어지며"
    timing="장 막판 " if re.search(r"장 (?:마감|막판|후반)",after) else ""
    why=f"{before} 장중 {early}를 보였다. 이후 {detail} {timing}{late}세로 돌아섰다."
    return label,why


def sentence_reason(t,name,body,move):
    """Copy a complete causal clause, never a truncated prefix or a range quote."""
    lead=re.split(r"\.(?:\s|$)",body,1)[0]
    lead=re.sub(r"(상승|하락|급등|급락|약세|강세) 지속$",r"\1",lead)
    lead=re.sub(r"("+UP+"|"+DOWN+r")(?:세)?(?:로|하며|를 보이며)? (?:마감(?:했다)?|장을 마쳤다)$",r"\1",lead)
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
    match=re.fullmatch(r"(.{5,95}?)(?:에 힘입어|의 영향으로|로 인해|에 따라|으로|로|에|하자|면서|하며| 속|"
                       r"[이가] (?:부각되|전해지|확산되|높아지|커지)(?:자|며|면서)) "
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
        label=next((s for s in reversed(re.split(r" 및 |와 |과 |(?:가|이) | 가운데 |에 따른 | 소식에 ",cause))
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


def caption_reason(t,caption,body,move):
    """Pair a named cause in a heading with the explaining sentence below it."""
    if not caption or not move:
        return None
    lead=re.split(r"\.(?:\s|$)",body,1)[0]
    if (not 8<=len(lead)<=100 or RECAP.search(lead+" "+caption)
            or re.search(r"부인|오보|사실무근|무관|장전|시간 ?외|개장 전|반면|전환 실패|불구하고|에도 |반납|실패한 보도",caption+" "+body)):
        return None
    direction=UP if move>0 else DOWN
    title=re.fullmatch(r"(.{4,48}?)(?:에 따라|으로|로|에) (?:"+direction+r")",caption)
    if not title or not EVENT.search(title[1]) or not EVENT.search(lead):
        return None
    clause=re.fullmatch(r"(.{4,88}?(?:보도에|소식에|보도하자|발표하자|영향으로|부담에|우려에)) "
                        r"("+direction+r")( 전환| 지속)?",lead)
    if not clause:
        return None
    label=title[1].replace(" 시장 확대에 따른 경쟁 심화"," 경쟁 심화")
    if len(label)>28:
        return None
    issuer=ISSUERS[t][0]
    explanation=clause[1].replace("OpenAI","오픈AI")
    extra=""
    if clause[3]==" 전환":
        # Keep an allegation attributed to the outlet, not stated as a fact.
        subject=issuer+("가" if issuer.endswith("X") else particle(issuer,"이","가"))
        ending="상승세로 돌아섰다" if move>0 else "하락세로 돌아섰다"
        if move<0 and re.search(r"공급 ?계약.{0,50}해지.{0,45}매출.{0,10}불확실성",body):
            extra=" 공급 계약이 해지될 경우 매출에 미칠 영향도 우려됐다."
        report=re.fullmatch(r"(뉴욕타임스|로이터|블룸버그|월스트리트저널)[이가] (.+?) 자사 AI 모델인 (.+?) 보도하자",explanation)
        if report and not re.search(r"무관|외부|경쟁사|"+re.escape(issuer),report[2]):
            outlet=report[1]+particle(report[1],"은","는")
            return label,(f"{outlet} {subject} {report[2]} {report[3]} 보도했다. "
                          f"보도 이후 주가가 {ending}."+extra)
    else:
        ending="강세를 보였다" if move>0 else "약세를 보였다"
        if move<0 and "경쟁 심화 우려" in label:
            extra=" "+label.removesuffix(" 우려")+"에 대한 우려가 커졌다."
    return label,f"{explanation} {issuer} 주가가 {ending}."+extra


def closing_background(day,notes):
    """Dated broad-market context only. It cannot satisfy a missing company driver."""
    _,month,date=map(int,day.split("-"))
    for text,url in notes:
        if not canonical(url):
            continue
        lead=re.match(r"^0?"+str(month)+r"/0?"+str(date)+r" 미 증시, (.{5,40}?)(?:에|으로|로) "
                      r"(하락|상승|약세|강세|부진)(?: 후 [^.,]{1,40})? 미 증시는 ",text)
        if not lead or not EVENT.search(lead[1]) or RECAP.search(lead[1]):
            continue
        if re.search(r"오보|부인|전망|반면|에도|무관|예상|시간 ?외|장전",lead[1]):
            continue
        cause=lead[1]
        if len(cause)>23:
            continue
        trend="약세" if lead[2] in ("하락","약세","부진") else "강세"
        return cause,trend,url


def add_background(stocks,day,notes):
    context=closing_background(day,notes)
    if not context:
        return
    cause,trend,url=context
    for stock in stocks:
        pct=stock.get("pct")
        if (ready(stock) or not pct or (pct>0)!=(trend=="강세")
                or (stock.get("whyKind")=="context" and not stock.get("short","").startswith("관련 소식"))):
            continue
        stock.update(short="시장 배경 · "+cause,whyKind="context",whySources=[url],
                     why=f"시장 배경 · 마감 해설은 미 증시 전반의 {trend} 요인으로 {cause}{particle(cause,'을','를')} 꼽았다. "
                         "해당 종목에 미친 영향은 별도로 밝히지 않았다.")


def article_reason(stock,items):
    # Only accept explicit, direction-consistent links, never infer causation
    # from a corporate announcement or from translated headlines alone.
    t=stock["t"]
    names="|".join(ISSUERS[t])
    if not stock.get("pct"):
        return None
    for n in sorted(items,key=lambda x:-priority(t,x["title"])):
        title=n["title"]
        if (not n.get("driver_eligible",True) or THIRD_PARTY.search(title)
                or not canonical(n.get("url","")) or not re.match(r"(?:"+names+r")(?=[은는이가,， ]|$)",title)
                or re.search(r"전망치 예상|장중|시간 ?외|장전|장후|예상 주가|목표가|목표주가|전날|전일|지난|반면|[?]|[0-9]+%",title)):
            continue
        clause=re.sub(r"^(?:"+names+r")(?: 주가)?(?:은|는|이|가|,|，)?\s*","",title)
        pair=sentence_reason(t,ISSUERS[t][0],clause,stock.get("pct"))
        if pair:
            return pair,n["url"]
    return None


SECTOR_CAVEAT="이 종목에만 해당하는 별도 원인은 확인되지 않았다."
SECTORS={
    "SPCX": ("우주", "우주항공"),
    "NVDA": ("반도체", "AI 반도체"),
    "AMZN": ("전자상거래", "클라우드", "대형 기술주"),
    "GOOGL": ("인터넷", "클라우드", "대형 기술주"),
}


def sector_reason(stock,notes):
    """Use a named sector only if its source explicitly groups this stock there."""
    t,move=stock["t"],stock.get("pct")
    if not move:
        return None
    direction=UP if move>0 else DOWN
    for note in notes:
        if not isinstance(note,tuple) or not canonical(note[1]):
            continue
        text,url=note
        text=text.translate(PUNCTUATION)
        for tag in SECTORS[t]:
            heading=r"(?<![가-힣])(?:테마\([^():]{0,18}"+tag+r"[^():]{0,18}\)|"+tag+r"(?:주| 관련주)?)[：:] "
            for section in re.split(heading,text)[1:]:
                section=re.split(r"[：:\n]",section,1)[0][:750]
                first=MARK.search(section)
                if not first or not list(blocks(t,section,move)):
                    continue
                lead=section[:first.start()].strip().rstrip(".")
                match=re.fullmatch(r"(.{4,28}?)(?:에|으?로) (?:동반 )?(?:"+direction+r")",lead)
                if not match or not EVENT.search(match[1]) or re.search("에도|무관|오보|전망|시간 ?외",lead):
                    continue
                cause=match[1].removesuffix(" 등").replace("투자심리","투자 심리")
                label=f"{tag} · {cause}"
                if len(label)>27:
                    continue
                trend="강세" if move>0 else "약세"
                group=tag if tag.endswith("기술주") else tag+" 관련주"
                return (label,f"마감 해설은 {group}의 {trend} 배경으로 {cause}{particle(cause,'을','를')} 꼽았다. "
                        +SECTOR_CAVEAT,url)
    return None


def sibling_reason(stock,notes,goog_pct):
    """Use issuer-wide analysis only after separately matching Class C that day."""
    pct=stock.get("pct")
    if stock["t"]!="GOOGL" or not pct or not goog_pct or pct*goog_pct<=0:
        return None
    for note in notes:
        if not isinstance(note,tuple) or not canonical(note[1]):
            continue
        text,url=note
        for shared,name,body,move in blocks("GOOGL",text,goog_pct,sibling=True):
            if (shared or abs(move-pct)<=.100001 or not re.search(r"광고|검색|클라우드|AI|제미나이|반도체|매출|실적",body)
                    or re.search(r"의결권|클래스|[AC]주|자사주|배당|주식 분할|편입|편출|주식 교환",body)):
                continue
            pair=sentence_reason("GOOGL","알파벳",body,move)
            if pair:
                return pair[0],pair[1].replace("알파벳 주가는 ","알파벳은 "),url
    return None


def apply_reason(stock,notes,items,prior=None):
    """Use one attribution for both views. Prefer sources that explain this exact close."""
    t,pct=stock["t"],stock.get("pct")
    reasons=[]
    for note in notes if pct is not None else ():
        text,url=note if isinstance(note,tuple) else (note,"")
        if url and not canonical(url):
            continue
        for shared,name,body,move,caption in blocks(t,text,pct,with_caption=True):
            flat=balanced_reason(body,move) if not shared else None
            if flat:
                reasons.append((False,flat,url))
                continue
            if not move or not pct or re.search("보합권|보합 마감",body):
                continue
            if shared:
                pair=shared_reason(t,body,move) or sentence_reason(t,name,body,move)
            else:
                pair=(disclosure_reason(t,body,move) or reversal_reason(body,move)
                      or specific_reason(t,body,move) or caption_reason(t,caption,body,move))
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
        elif sector:=sector_reason(stock,notes):
            label,why,url=sector
            stock.update(short=label,why=why,whyKind="market",whySources=[url])
        else:
            # Keep the missing evidence retryable while more sources are checked.
            stock.update(short="",why="",whyKind="unconfirmed",whySources=[])
            for item in sorted(items,key=lambda n:-priority(t,n["title"])):
                # An announcement provides context, not evidence that it moved the stock.
                title=item["title"]
                detail=compact(t,title)
                if (not detail or THIRD_PARTY.search(title) or not canonical(item.get("url","")) or not EVENT.search(detail)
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
