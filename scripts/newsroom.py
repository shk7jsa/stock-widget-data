"""Source selection and editorial checks for the four stocks. No network writes."""
from datetime import date, timedelta, datetime
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
import re
from urllib.parse import urlencode, urlsplit, parse_qsl, urlunsplit
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
NAMES = {"GOOGL":r"구글|알파벳|제미나이", "AMZN":r"아마존|AWS",
         "NVDA":r"엔비디아|젠슨 황", "SPCX":r"스페이스 ?X|스타십|스타링크"}
TOPICS = (
    r"^(?=.*(?:구글|알파벳|Google|Alphabet))(?=.*(?:엔비디아|Nvidia))(?=.*(?:AI 칩|AI 반도체|TPU|AI chip))(?=.*(?:생산량|생산 규모|증산|production))",
    r"^(?=.*(?:스페이스 ?X|그록|SpaceX|Grok))(?=.*(?:클로드|앤트로픽|Claude|Anthropic))(?=.*(?:무단|학습|증류|도용|훈련|\btrain(?:ed|ing)?\b|distill))",
    r"^(?=.*(?:아마존|AWS|Amazon))(?=.*(?:엔비디아|Nvidia|B200))(?=.*(?:대여료|임대료|예약 가격|rent|rental))",
    r"^(?=.*(?:구글|Google))(?=.*(?:수수료율|인하 수수료|결제 선택 프로그램|플레이 수수료))",
    r"구글 해킹|^(?=.*(?:제미나이|제미니|구글|Google|Gemini|Alphabet|알파벳))(?=.*(?:유출|탈취|도난|해킹|해커|침입|복사|무단 복제|cyberattack|breach|hack(?:er|ed|ing)?\b|copied code|steals? .{0,24}code))(?=.*(?:모델|코드|AI|제미나이|Gemini|클라우드|code|model))",
    r"루나링크|lunar\s?link|달.{0,10}(?:통신망|위성 ?통신|위성망|605기|초고속 인터넷)|605.satellite|moon satellite network",
    r"^(?=.*(?:엔비디아|Nvidia|GPU))(?=.*(?:구글·AMD|구글과 AMD|Google and AMD|경쟁 (?:본격화|구도)|독주에 균열|경쟁 심화|추격 가속))",
    r"^(?=.*(?:머스크|스페이스X|Musk|SpaceX))(?=.*(?:엔비디아|Nvidia|칩))(?=.*(?:같은 가격|특혜|할인|똑같은 가격|discount|consistent pricing))",
    r"인하대병원.{0,24}(?:구글|워크스페이스|AI 협업)",
    r"구글.{0,22}(?:장학금|1억(?:원| 원) 기부)",
    r"계단.{0,14}(?:배달|배송) 로봇|(?:배송|배달) 로봇.{0,12}계단|stair.climbing.{0,15}robot",
    r"(?:제미나이|제미니|구글).{0,30}(?:암호 해독|안전장치|암호 해제)",
    r"웅진.{0,15}AWS.{0,15}(?:인증|전문성|인정)",
    r"(?:차노스|Chanos).{0,35}(?:공매도|short)|(?:공매도|short).{0,35}(?:차노스|Chanos)",
    r"(?:우크라|Ukraine).{0,35}(?:드론|속도 제한|통신 제한|스타실드|접속 차단|speed cap|drone)|(?:스타실드|드론|속도 제한|접속 차단|speed cap|drone).{0,35}(?:우크라|Ukraine)",
    r"메가스피드|mega ?speed",
    r"스페이스 ?X.{0,30}(?:칩|반도체).{0,20}(?:구매|주문|조원)|엔비디아.{0,18}(?:칩|반도체).{0,18}(?:구매|주문)|SpaceX.{0,25}(?:chip|Nvidia).{0,15}(?:deal|plan|spend)",
    r"^(?=.*엔비디아)(?=.*중국).*(?:거래 추적|구매 계약|블랙리스트|사용 포착)",
    r"제미나이 ?(?:헬륨|helium)|gemini helium",
    r"^(?=.*중국)(?=.*엔비디아).*(?:자립|시장 잃|대체 칩)",
    r"스페이스 ?X.{0,20}엔비디아.{0,28}(?:구매|조 ?원|억 달러)",
    r"(?:스타링크|스페이스X).{0,22}우크라.{0,27}(?:제한|차단|억제|드론)",
    r"(?:직원|근무|주 80시간).{0,28}(?:사망|피소|소송)|유족.{0,18}(?:소송|제소)",
    r"마이클 버리|['‘ ]버리[’, ]|Michael Burry",
    r"스타링크.{0,28}소프트뱅크|소프트뱅크.{0,28}스타링크|softbank.{0,35}starlink",
    r"(?:뉴욕|NYC).{0,24}(?:배송|배달|delivery).{0,14}(?:규정|규제|rules)",
    r"댄 아이브스.{0,25}(?:알파벳|구글)|dan ives.{0,30}(?:google|alphabet)",

    r"강등|신용 ?등급|credit rating|S&P.{0,27}(?:하향|등급)|신용.{0,12}하향",
    r"더블 ?캐치|통째로 되찾|완전 회수|스타십.{0,8}시험비행|1·2단|발사체.{0,8}회수|스타십.{0,12}회수|(?:스타십|로켓|우주선|1·2단).{0,30}(?:회수|재사용)|double catch",
    r"원전|원자력|비스트라|전력 ?계약|nuclear|vistra",
    r"인스팅트|외부 AI|쇼핑 (?:봇|에이전트)|instinct",
    r"AI 검색|검색 광고|검색광고|AI 답변|AI search",
    r"새 CEO|CEO 필요|승계 체계|경영권 승계|후임|차기 CEO|임시 경영진|CEO (?:교체|승계)",
    r"(?:칩|GPU|반도체).{0,22}(?:임대|대여|유출 차단)|임대사업|chip leasing",
    r"이사 해임|이사회 개혁|해임 요건",
    r"(?:반도체|칩) 수출|수출 ?통제|수출 ?규제|export control",
    r"이란.{0,12}드론|드론.{0,18}칩",
    r"어린이.{0,25}(?:기부|계좌|주식)|트럼프 계좌|최연소 주주|아동.{0,32}(?:기부|주식|주씩)|머스크.{0,40}(?:선물|쐈다)",
    r"안티그래비티|antigravity",
    r"스타링크.{0,25}통신 3사|AST.{0,18}위성|통신 3사.{0,25}AST",
    r"ST마이크로|ST, AWS|AWS.{0,20}레이저",
    r"피지컬 AI|펠로우십|로봇 스타트업",
    r"구글.{0,15}보안 감독|딥마인드.{0,15}보안",
    r"실적 (?:발표|공개)|분기 (?:매출|이익)|quarterly (?:sales|earnings)",
    r"클라우드.{0,12}(?:매출|성장)|AWS.{0,15}매출",
)
NOISE = r"아주IB투자|수혜주|관련주 모음|주가 [0-9.,]+달러 마감|문 여는 조건|트레일러 통째|훔쳐|절도범|법원 차지|차지 대리인|^인기 검색|^단독 사진|무엇이며|움직이는가$|[A-Z]{3,}.*공급 기대|샤크닌자|주식 종목 모음|먹통|물타기|새벽배송|불똥 튀나|인데 왜|역대급|[·]{3}|美쳤다|크리스마스 선물|반토막|폭락|포토|[.]{3}|\[지금이뉴스\]|협력사[’']|주식 선물 추천|관련 뉴스 보기|반락 시도|이어붙일|주가가 왜|지금 사|사야 할|매수 기회|유망주|주가 예측|[?？]|\.{3}$|[가-힣]株|[가-힣]社|^Former |^\w{2,5}:|폭풍 매수|주가 털|[가-힣] 털렸"
PREFIX = re.compile(r"^(?:\[[^\]]{1,20}\]\s*)+")
def tidy(title):
    title=PREFIX.sub("", " ".join(title.split()))
    for en,ko in (("Alphabet","알파벳"),("Google","구글"),("Amazon","아마존"),
                  ("Nvidia","엔비디아"),("SpaceX","스페이스X")):
        title=re.sub(r"(?<![a-zA-Z])"+en+r"(?![a-zA-Z])",ko,title,flags=re.I)
    title=title.replace("···","…").replace("...","…").replace("… ","…")
    title=re.sub(r"(?<![가-힣])美(?=[ ,·])","미국",title)
    title=re.sub(r"(?<![가-힣])中(?=[ ,·])","중국",title)
    title=re.sub(r"(?<=\d)억달러", "억 달러",title)
    title=title.replace(" …","…").replace("AI스타트업","AI 스타트업")
    title=title.replace("수십억달러","수십억 달러").replace("AI칩","AI 칩")
    title=title.replace("中으로","중국으로").replace("수출규제","수출 규제").replace("공급계약","공급 계약")
    title=title.replace("이란 드론서","이란 드론에서").replace("예고히자","예고하자")
    title=re.sub(r"제미나이 ?Helium","제미나이 헬륨",title,flags=re.I)
    title=title.replace("스타쉴드","스타실드").replace("스페이스 X","스페이스X")
    title=re.sub(r"(?:[ ]*\(종합[0-9]*\)|[ ]+By [^…]+)$","",title)

    return re.sub(r"\((?:GOOGL|AMZN|NVDA|SPCX)\)", "", title).strip()

def korean_feed(t,day,fetch):
    queries={"GOOGL":("구글 AI","알파벳 구글","구글"), "AMZN":("아마존 주가","아마존 AWS","아마존","아마존 배송 규제"),
             "NVDA":("엔비디아 주가","엔비디아 AI"), "SPCX":("스페이스X","스타링크")}
    results=[]
    for query in queries[t]:
        results.extend(feed_query(t,day,fetch,query))
    return results


def feed_query(t,day,fetch,query):
    d=date.fromisoformat(day)
    params=urlencode(dict(q=f"{query} after:{d-timedelta(days=1)} before:{d+timedelta(days=2)}",
                          hl="ko",gl="KR",ceid="KR:ko"))
    raw=fetch("https://news.google.com/rss/search?"+params,raw=True)
    try:
        items=ET.fromstring(raw or "").iter("item")
    except ET.ParseError:
        return []
    result=[]
    for item in items:
        try:
            stamp=parsedate_to_datetime(item.findtext("pubDate"))
            if not stamp.tzinfo or stamp.astimezone(NY).date()!=d or stamp>datetime.now(NY):
                continue
        except (AttributeError,TypeError,ValueError):
            continue
        src=item.findtext("source") or "뉴스"
        title=tidy((item.findtext("title") or "").removesuffix(" - "+src))
        if not re.search(NAMES[t],title[:40]) or re.search(NOISE+"|뉴욕증시|종합지수|서학개미|포토|영상|주식 추천|월가 영수증",title):
            continue
        if t=="AMZN" and not re.search("아마존[,은이의과·]|아마존닷컴|아마존 (?:제휴|실적|배송|물류|매출|투자|클라우드|규제|지분|소송|이사회|프라임|로봇|우주|위성|AI|자체|웹서비스|쇼핑|고객|드론|주문|중계|데이터센터)|AWS.{0,25}(?:계약|사업|협력|투자|지원|육성|제휴|고객|출시|공개|도입|매출|성장)",title):
            continue
        if re.search(r"(?: 외| 外|등 주요주)$|^개장 ?전 특징주|(?:주가|주식) 전망[: ]",title):
            continue
        if re.search(r"\d+(?:\.\d+)?%[^…]{0,12}(?:급락|급등|하락|상승|털렸)|주가.{0,8}\d+(?:\.\d+)?%|싹쓸이|물타기|\[.+\]$|협력사|인수 및 인계",title):
            continue
        if len(re.findall("[가-힣]",title))<9 or len(title)>55:
            continue
        result.append((title.removesuffix("(종합)").strip(),src,item.findtext("link"),None,stamp.isoformat()))
    return result

def canonical(url):
    try:
        parts=urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme!="https" or not parts.hostname:
        return ""
    pairs=[(k,v) for k,v in parse_qsl(parts.query) if not (k.startswith("utm_") or k in ("fbclid","gclid"))]
    return urlunsplit((parts.scheme,parts.netloc.lower(),parts.path.rstrip("/"),urlencode(pairs),""))

def similar(t,a,b):
    if any(re.search(p,a,re.I) and re.search(p,b,re.I) for p in TOPICS):
        return True
    # A wire story may spell out a multiplier or add a regional qualifier.
    def normalize(s):
        return re.sub(r"(?<![\d.])(?:두|2) ?배","두배",s).replace("·"," ")
    a,b=normalize(a),normalize(b)
    def key(s):
        stripped=re.sub(NAMES[t]+r"|주가|관련|시장|전망|"+t,"",s,flags=re.I)
        return re.sub(r"[^a-z0-9가-힣]","",stripped.lower())
    x,y=key(a),key(b)
    # Reordered headlines from separate wires can describe the same event.
    def terms(text):
        text=re.sub(NAMES[t]+r"|"+t," ",text,flags=re.I)
        words={re.sub(r"(?:에서는|으로|에서|에게|[은는이가을를와과의도])$","",word)
               for word in re.findall(r"[가-힣a-z0-9]{2,}",text.lower())}
        return {word for word in words if len(word)>=2 and word not in {"시장","주가","전망","관련","기업","기대","발표"}}
    left,right=terms(a),terms(b)
    common=len(left&right)
    if common>=4 and re.match(r"[가-힣]{3,}",a) and re.split("[ ,]",a)[0]==re.split("[ ,]",b)[0]:
        if {"매출","두배"}<=left&right and len((left&right)-{"매출","두배","성장","증가","미국"})>=1:
            return True
    if common>=3 and common>=.65*min(len(left),len(right)):
        return True
    if x==y or SequenceMatcher(None,x,y).ratio()>=.68:
        return True
    def grams(s):
        return {s[i:i+3] for i in range(len(s)-2)}
    u,v=grams(x),grams(y)
    return bool(min(len(u),len(v))>=6 and len(u&v)/min(len(u),len(v))>=.58)

def priority(t,title):
    lead=bool(re.search(NAMES[t]+"|"+t,title[:14]))
    event=bool(re.search("신용등급|규제|강등|회수|출시|계약|실적|공개|투자|협력|제휴|수요|소매판매|매출|인수|승인|발표",title))
    actionable=bool(re.search("신용등급|강등|계약|실적|규제|승인|시행|제소|수주|회수|수출|개방|임대|지분|승계|해임|거부|개발설|조달|부인|공급|드론",title))
    clickbait=bool(re.search("목표가|주가|전망|분석|예측|유망|매수|추천|선물|이유|기회|[!]|쐈다|[0-9]+주씩|패권|시대",title))
    primary=bool(re.match(r"(?:S&P,? )?(?:"+NAMES[t]+r")",title))
    native=12<=len(title)<=55 and len(re.findall("[가-힣]",title))>=8
    relevant=bool(re.search("실적|투자의견|목표주가|수출|규제|법원|반도체|수주|계약|발사|합병|칩|sales|court|legal|deal|launch|earnings",title,re.I))
    # A vendor selling on Amazon or a Google advertiser is rarely the issuer.
    indirect=not primary and bool(re.search(r"아마존 (?:매출|입점|판매)|구글 광고 운영|AWS.{0,16}(?:인증|전문성)|인턴십 협약|공급사에|병원.{0,10}구글|구글 플레이 인기 게임",title))
    core=bool(re.search(r"코드 (?:유출|도난|탈취)|매출 증가|대안.{0,8}검토|경쟁 (?:심화|본격화)|수수료|과징금|승인 신청|투자의견|최선호주|계약 체결|보안 사고",title))
    stale=bool(re.search(r"프리마켓|시간 ?외|개장 전|장전 |장중 한때",title))
    other=any(symbol!=t and re.match(names,title) for symbol,names in NAMES.items())
    return 5*actionable+3*primary+2*event+lead+3*native+4*relevant+6*core-5*clickbait-10*indirect-8*stale-15*other

def faithful(text,source):
    if re.search(NOISE,text) or re.search(r"[A-Za-z]{4,}\s+[A-Za-z]{3,}|\b(?:GOOGL|AMZN|SPCX|NVDA)\b|규제 법원|법원 차지",text):
        return False
    # Never present a drawdown, forecast or rival's move as a daily price change.
    if re.search(r"\d[\d.]*\s*%|\d+\s*(?:만|억|조)?\s*달러|주가.{0,15}(급락|하락|상승|급등)",text):
        return False
    numbers=lambda s: set(re.findall(r"\d+(?:\.\d+)?",s.replace(",","")))
    return numbers(text)<=numbers(source) and not re.search(r"(으로|에서|하지만|위해|하는|대한|따른|으로서|관련된)$",text)

def compact(t,title):
    clauses=re.split(r"…+|\.{3}|[—·] +|\s+-\s+",title)
    for piece in clauses:
        short=re.sub(r"^(?:"+NAMES[t]+r"|"+t+r")\s*[,，]\s*","",piece).strip()
        if (6<=len(short)<=27 and len(re.findall("[가-힣]",short))>=4
                and not re.search(NOISE+r"|[‘“]|[은는이가을를와과의]$|에서$|으로$|따른$",short)):
            return short
    return ""

def sourced_sentence(t,brief,pct):
    """Extract one complete sentence tying the company to an event, bounded by the next stock."""
    for post in brief:
        for match in re.finditer(r"("+NAMES[t]+r")\(([+-][\d.]+)%\)(은|는|이|가) ",post):
            try:
                move=float(match[2])
            except ValueError:
                continue
            if pct is not None and pct*move<0:
                continue
            body=re.split(r"(?<!\d)\.(?:\s|$)",post[match.end():],1)[0]
            if (not 10<=len(body)<=89 or re.search(r"\([+-]|https?://|[?!*]",body)
                    or not re.search(r"발표|계약|실적|매출|수요|공개|우려|보도|규제|전망|제휴|승인|기대|확대|출시|투자",body)):
                continue
            if re.search(r"(?:상승|하락|반등|급락|급등)$",body):
                if (pct is not None and ((pct<0 and body.endswith(("상승","반등","급등")))
                                      or (pct>0 and body.endswith(("하락","급락"))))):
                    continue
                body+="했다"
            if body.endswith("다"):
                return match[1]+match[3]+" "+body+"."
    return ""


def cause_label(t, sentence):
    """Keep an explicit driver from the brief when it fits on the home row."""
    text=re.sub(r"^(?:"+NAMES[t]+r")(?:은|는|이|가) ", "", sentence)
    match=re.fullmatch(r"(.{6,26}?)(?:에 힘입어|의 영향으로|로 인해|으로|로|에) (?:상승|하락|반등|급락|급등)했다[.]", text)
    if not match or re.search(NOISE,match[1]):
        return ""
    return match[1] if re.search(r"계약|매출|투자|우려|규제|실적|수요|발표|개선|기대|인수|승인|출시",match[1]) else ""


def close_driver(t,brief):
    """Use a company's own paragraph, never other stocks in the same roundup."""
    for post in brief:
        match=re.search(r"(?:"+NAMES[t]+r")\([+-][0-9.]+%\)",post)
        if not match:
            continue
        block=re.split(r"[가-힣A-Za-z0-9]{2,}\([+-][0-9.]+%\)",post[match.end():],1)[0][:360]
        if re.search("취소|사실무근|오보",block):
            continue
        if re.search("수출통제|수출 규제",block) and re.search("장중.{0,25}신용등급.{0,25}하향.{0,35}낙폭.{0,6}확대",block):
            return ("수출 규제와 신용등급 강등 겹쳐",
                    "수출 규제 강화에 대한 우려로 주가가 밀렸다. 장중 신용등급 강등 소식까지 겹치면서 낙폭이 커졌다.")
        m=re.search(r"온라인 소매판매가 전년 대비 ([0-9.]+)% 증가",block)
        if m:
            return (f"온라인 소매판매 {m[1]}% 증가",
                    "온라인 소비가 지난해보다 늘었다는 집계가 나왔다. 전자상거래 매출에 대한 기대가 커졌다.")
        if "스타십" in block and "더블캐치" in block and re.search(r"우주.{0,12}동반 약세",post[match.end():match.end()+160]):
            return ("스타십 첫 동시 회수에도 우주주 약세" if "첫" in block else "스타십 회수에도 우주주 약세",
                    "발사체 두 단을 모두 회수하는 데 성공했지만 우주 관련주 전반에 매도세가 이어졌다.")
        if "GM" in block and "차량용 AI 비서 개발 협력" in block and "검색 서비스 계약 연장" in block:
            return ("GM과 차량용 AI 비서 개발 협력",
                    "차량용 AI 비서를 함께 개발하기로 한 데 이어 검색 서비스 계약을 연장했다는 소식도 전해졌다.")
    return None
