"""Collect public landslide news and export reviewable evidence. Run as a separate job."""

import argparse
import asyncio
import csv
import hashlib
import json
import logging
import os
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from urllib.error import HTTPError

from incident_updates import COLLECTION, article_identity, clean_article_url, collection_snapshot

SOURCES = {
    "Bernama": ("bernama.com", "https://www.bernama.com/en/general/"),
    "RTM": ("berita.rtm.gov.my", "https://berita.rtm.gov.my/nasional/"),
    "NADMA": ("mydims.nadma.gov.my", "https://mydims.nadma.gov.my/awam/laporan-situasi-semasa"),
    "JMG": ("jmg.gov.my", "https://www.jmg.gov.my/"),
    "JBPM": ("bomba.gov.my", "https://www.bomba.gov.my/"),
    "JKR": ("jkr.gov.my", "https://www.jkr.gov.my/"),
    "The Star": ("thestar.com.my", "https://www.thestar.com.my/news/nation/"),
    "New Straits Times": ("nst.com.my", "https://www.nst.com.my/news/nation"),
    "Malay Mail": ("malaymail.com", "https://www.malaymail.com/news/malaysia"),
    "Sinar Harian": ("sinarharian.com.my", "https://www.sinarharian.com.my/"),
    "Astro Awani": ("astroawani.com", "https://www.astroawani.com/"),
    "Harian Metro": ("hmetro.com.my", "https://www.hmetro.com.my/"),
    "Borneo Post": ("theborneopost.com", "https://www.theborneopost.com/"),
    "Daily Express Sabah": ("dailyexpress.com.my", "https://www.dailyexpress.com.my/"),
}
OFFICIAL = {"NADMA", "JMG", "JBPM", "JKR"}
TERMS = re.compile(r"\b(landslides?|landslips?|tanah runtuh|gelongsoran tanah|cerun runtuh|slope (?:collapse|failure)|debris flow|aliran puing)\b", re.I)
ALERT = re.compile(r"\b(denies|denied|risk|risiko|amaran|menafikan|waspada|drill|simulasi)\b", re.I)
STATES = ("Johor", "Kedah", "Kelantan", "Melaka", "Negeri Sembilan", "Pahang",
          "Penang", "Pulau Pinang", "Perak", "Perlis", "Sabah", "Sarawak",
          "Selangor", "Terengganu", "Kuala Lumpur", "Putrajaya", "Labuan")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH_ALIASES = {"mac": "mar", "mei": "may", "ogo": "aug", "okt": "oct", "dis": "dec"}
MYT = timezone(timedelta(hours=8))
ROBOTS = {}
LAST_FETCH = {}
SOURCE_HEALTH = {}
REQUEST_TIMEOUT = 5
PUBLISHER_COOLDOWN = 900
COLLECTION_INTERVAL = timedelta(hours=6)


class PublisherDeferred(ValueError):
    pass


class FetchedText(str):
    """Keep the verified redirect destination without changing existing text callers."""
    def __new__(cls, text, url):
        value=super().__new__(cls,text)
        value.url=url
        return value
USER_AGENT = 'MalaysiaLandslideFYP/1.0'
FOREIGN = re.compile(r'\b(Nepal|Indonesia|Philippines|Thailand|Vietnam|India|China|Sri Lanka|Pakistan|Myanmar|Japan|Taiwan|Colombia|Ecuador|Peru|Brazil|Mexico|Guatemala|Afghanistan|Bangladesh|Bhutan|Laos|Cambodia|Papua New Guinea|New Zealand|Australia|Italy|Switzerland|United States)\b',re.I)
FIGURATIVE = re.compile(r'\b(election|elections|electoral|victory|seat[s-]|polls|pilihan raya|kemenangan)\b',re.I)


def exclusion_reason(title,body=''):
    if FOREIGN.search(title+' '+body): return 'foreign'
    if FIGURATIVE.search(title) or re.search(r'landslide (?:victory|win|majority)|kemenangan besar',body,re.I): return 'figurative/non-geological landslide'
    if ALERT.search(title): return 'warning or non-occurrence discussion'
    return None


def article_role(row):
    """Article relevance is distinct from evidence of a new physical occurrence."""
    title=row['title']
    if re.search(r'\b(evacuees?|relief centres?|pemindahan|mangsa banjir)\b',title,re.I):return 'aggregate disaster update; distinct landslide unresolved'
    if not TERMS.search(title):return 'context only; no distinct occurrence established'
    if re.search(r'\b(repair|repaired|repairs|mitigation|probe|inquiry|technical report|to investigate|orders.*monitor|stop.work|must take responsibility|considers|awaits|to decide|preparedness|standby)\b',title,re.I):
        return 'follow-up or historical context; distinct occurrence unresolved'
    if row.get('occurrence_date') and row['occurrence_date']<'2026-01-01':return 'historical occurrence outside 2026 backfill'
    return 'occurrence candidate'


def robots_allowed(url, source):
    origin=urlunsplit((*urlsplit(url)[:2], '', '', ''))
    if origin not in ROBOTS:
        parser=RobotFileParser(origin+'/robots.txt')
        try:
            parser.parse(fetch(origin+'/robots.txt',source,_robots=True).splitlines())
        except HTTPError as error:
            if error.code==404: parser.parse([])
            else: raise ValueError(f'Robots unavailable: HTTP {error.code}') from error
        ROBOTS[origin]=parser
    parser=ROBOTS[origin]
    if not parser.can_fetch(USER_AGENT,url): raise ValueError('Publisher robots policy disallows this URL')
    delay=max(1,parser.crawl_delay(USER_AGENT) or parser.crawl_delay('*') or 1)
    wait=delay-(time.monotonic()-LAST_FETCH.get(origin,0))
    if wait>0: time.sleep(min(wait,60))
    LAST_FETCH[origin]=time.monotonic()


def source_for(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or parsed.username or parsed.password:
        return None
    return next((name for name, (domain, _) in SOURCES.items()
                 if host == domain or host.endswith("." + domain)), None)


def canonical(url):
    url=clean_article_url(url)
    parsed = urlsplit(url)
    query = urlencode(sorted((key, value) for key, value in parse_qsl(parsed.query)
                             if not key.startswith("utm_") and key not in {"fbclid", "gclid"}))
    return article_identity(urlunsplit((parsed.scheme, parsed.netloc.lower(), parsed.path.rstrip("/"), query, "")))


def identity_url(key):
    if re.fullmatch(r'bernama:\d+',key):return 'https://www.bernama.com/en/news.php?id='+key.split(':',1)[1]
    return clean_article_url(key) if source_for(key) else None


def resolve_report_url(original, title):
    """Check at most the original and the known ID route; never infer a working URL."""
    key=canonical(original)
    choices=list(dict.fromkeys(filter(None,[clean_article_url(original),identity_url(key)])))
    errors=[]
    for url in choices:
        try:
            page=Page(fetch(url,source_for(url)))
            destination=page.resolved_url
            actual=page.meta.get('og:title') or page.meta.get('h1') or page.meta.get('title','')
            words=lambda s:set(re.findall(r'\w{4,}',s.lower()))-{'bernama','news'}
            expected=words(title)
            if (not destination or canonical(destination)!=key or not expected
                    or len(expected & words(actual))/len(expected)<.5):
                raise ValueError('Response did not verify the saved article identity and title')
            return {'display_url':destination,'url_status':'verified','url_checked_at':datetime.now(MYT).isoformat()}
        except PublisherDeferred as error:
            errors.append(str(error));break
        except (OSError,ValueError) as error:errors.append(str(error)[:180])
    return {'url_status':'unavailable','url_checked_at':datetime.now(MYT).isoformat(),'url_error':'; '.join(errors)}


def repair_saved_report_links(snapshot, limit=2):
    """Bounded maintenance of cached evidence only, with no collection or event rebuilding."""
    lock=snapshot.parent/'collection.lock'
    with lock.open('x') as stream:stream.write(str(os.getpid()))
    try:return _repair_saved_report_links(snapshot,limit)
    finally:lock.unlink(missing_ok=True)


def _repair_saved_report_links(snapshot, limit):
    saved=json.loads(snapshot.read_text(encoding='utf-8'))
    SOURCE_HEALTH.update(saved.get('source_health',{}))
    rows=saved.get('articles',{})
    resolutions=saved.setdefault('url_resolutions',{})
    for result in resolutions.values():
        if result.get('display_url'):
            result.setdefault('original_url',result['display_url'])
            result['display_url']=clean_article_url(result['display_url'])
    bernama=[(key,row) for key,row in rows.items() if canonical(row['url']).startswith('bernama:')]
    bernama.sort(key=lambda item:item[0]!='bernama:2636736')
    checked=0
    for key,row in bernama:
        if checked>=limit or SOURCE_HEALTH.get('Bernama',{}).get('deferredUntil',0)>time.time():break
        resolutions[key]=resolve_report_url(row.get('original_url') or row['url'],row['title']);checked+=1
    def apply(row):
        key=canonical(row.get('url',''))
        if not key.startswith('bernama:'):return
        row.setdefault('original_url',row['url'])
        row['search_url']='https://www.google.com/search?'+urlencode({'q':row.get('title','')+' site:bernama.com'})
        result=resolutions.get(key)
        if result:
            row.update(result)
            if result.get('display_url') and result['url_status']=='verified':row['url']=result['display_url']
        else:row.setdefault('url_status','unverified')
        row['url']=clean_article_url(row['url'])
        if row.get('display_url'):row['display_url']=clean_article_url(row['display_url'])
    for row in rows.values():apply(row)
    for row in saved.get('events',[]):
        apply(row)
        for evidence in row.get('evidence',[]):apply(evidence)
    saved['source_health']=SOURCE_HEALTH
    write_atomic(snapshot,lambda stream:json.dump(saved,stream,ensure_ascii=False))
    return {'checkedArticles':checked,'resolutions':resolutions,'publisherHealth':SOURCE_HEALTH}


class PublisherRedirect(HTTPRedirectHandler):
    max_redirections = 3
    max_repeats = 2
    def __init__(self, source):
        self.source = source

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        newurl=clean_article_url(newurl)
        allowed = (source_for(newurl) == self.source if self.source
                   else urlsplit(newurl).scheme == "https" and urlsplit(newurl).hostname == "api.gdeltproject.org")
        if not allowed:
            raise ValueError("Unexpected publisher redirect")
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def fetch_article(url, source):
    """One original request, then at most one known Bernama ID route."""
    url=clean_article_url(url)
    try:return fetch(url,source)
    except PublisherDeferred:raise
    except (OSError,ValueError):
        alternative=identity_url(canonical(url)) if source=='Bernama' else None
        if not alternative or alternative==url:raise
        return fetch(alternative,source)


def fetch(url, allowed_source=None, _robots=False):
    url=clean_article_url(url)
    health=SOURCE_HEALTH.setdefault(allowed_source or 'GDELT',{})
    if health.get('deferredUntil',0)>time.time():
        raise PublisherDeferred('Publisher temporarily deferred after repeated connection failures')
    if allowed_source:
        if source_for(url)!=allowed_source: raise ValueError('URL outside publisher allowlist')
        if not _robots: robots_allowed(url,allowed_source)
    elif urlsplit(url).scheme!='https' or urlsplit(url).hostname!='api.gdeltproject.org':
        raise ValueError('URL outside discovery allowlist')
    opener = build_opener(PublisherRedirect(allowed_source))
    for attempt in range(1):
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                destination = clean_article_url(response.geturl())
                if allowed_source and source_for(destination) != allowed_source:
                    raise ValueError("Unexpected publisher redirect")
                if (allowed_source=='Bernama' and canonical(url).startswith('bernama:')
                        and canonical(destination)!=canonical(url)):
                    raise ValueError('Publisher redirect changed the Bernama article ID')
                encoding = response.headers.get_content_charset() or "utf-8"
                content = response.read(2_000_001)
                if len(content) > 2_000_000:
                    raise ValueError("Response exceeds supported size")
                if not _robots: health.update(failures=0,deferredUntil=0)
                return FetchedText(content.decode(encoding, errors="replace"),destination)
        except OSError as error:
            if isinstance(error,HTTPError) and error.code not in {429,500,502,503,504}: raise
            health['failures']=health.get('failures',0)+1
            health['lastError']=str(error)[:180]
            if health['failures']>=2: health['deferredUntil']=time.time()+PUBLISHER_COOLDOWN
            raise


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.resolved_url=getattr(html,'url',None)
        self.meta, self.links, self.paragraphs = {}, [], []
        self.tag, self.text, self.href = "", [], ""
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "time" and attrs.get("datetime"):
            self.meta.setdefault("time", attrs["datetime"])
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name") or attrs.get("itemprop")
            if key:
                self.meta[key] = attrs.get("content") or ""
        if tag in {"a", "p", "h1", "title"}:
            self.tag, self.text, self.href = tag, [], attrs.get("href") or ""

    def handle_data(self, data):
        if self.tag:
            self.text.append(data)
        if re.fullmatch(r"\s*\d{2}/\d{2}/\d{4}\s+\d{1,2}:\d{2}\s+[AP]M\s*", data, re.I):
            self.meta.setdefault("visible_timestamp", data)

    def handle_endtag(self, tag):
        if tag != self.tag:
            return
        value = " ".join(" ".join(self.text).split())
        if tag == "a" and self.href:
            self.links.append((self.href, value))
        elif tag == "p" and value:
            self.paragraphs.append(value)
        elif tag in {"h1", "title"}:
            self.meta.setdefault(tag, value)
        self.tag = ""


def parse_date(value):
    # Month-first English dates, preserving unresolved month/year-only evidence.
    monthfirst=re.search(r'\b([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b',value or '')
    if monthfirst: value=f'{monthfirst[2]} {monthfirst[1]} {monthfirst[3]}'
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})(?!\d)", value or "")
    if match:
        try:
            return date.fromisoformat(match[1])
        except ValueError:
            return None
    match = re.search(r"\b(\d{1,2})[ /-]([a-z]{3,9}|\d{1,2})[ /,-]+(\d{4})\b", value or "", re.I)
    if match:
        day, month, year = match.groups()
        month_name = month[:3].lower()
        try:
            number = int(month) if month.isnumeric() else MONTHS.index(MONTH_ALIASES.get(month_name, month_name)) + 1
            return date(int(year), number, int(day))
        except ValueError:
            return None
    return None


def extract(url, page):
    source = source_for(url)
    title = page.meta.get("og:title") or page.meta.get("h1") or page.meta.get("title", "")
    paragraphs = [p for p in page.paragraphs if TERMS.search(p)]
    description = page.meta.get("og:description") or page.meta.get("description", "")
    lead = paragraphs[0] if paragraphs else description
    if not TERMS.search(title+' '+lead) or ALERT.search(title) or not lead:
        return None
    if exclusion_reason(title,lead):
        return None
    published = next((value for key in ("article:published_time", "datePublished", "pubdate", "date", "time", "visible_timestamp")
                      if (value := parse_date(page.meta.get(key)))), None)
    publication_stamp=next((page.meta[k] for k in ('article:published_time','datePublished','time') if page.meta.get(k)),None)
    if publication_stamp:
        try:
            stamp=datetime.fromisoformat(publication_stamp.replace('Z','+00:00'))
            if stamp.tzinfo: published=stamp.astimezone(MYT).date()
        except ValueError:pass
    # A publisher dateline is never location evidence.
    event_lead=re.sub(r'^[A-Z][A-Z ]{2,30},\s*(?:\d{1,2}\s+[A-Za-z]+|[A-Za-z]+\s+\d{1,2}).*?(?:--|–|—|:)\s*','',lead)
    text = title + " " + event_lead
    state = next((item for item in STATES if re.search(r"\b" + re.escape(item) + r"\b", text, re.I)), None)
    if not state:
        aliases={'Setia Alam':'Selangor','Gua Musang':'Kelantan','Tanjung Tokong':'Penang','Paya Terubong':'Penang',
                 'Ranau':'Sabah','Miri':'Sarawak','Kuching':'Sarawak','Batu Kitang':'Sarawak','Sibu':'Sarawak',
                 'Rawang':'Selangor','Kuala Selangor':'Selangor'}
        matches={region for locality,region in aliases.items() if re.search(r'\b'+re.escape(locality)+r'\b',text,re.I)}
        if len(matches)==1:state=next(iter(matches))
    dateline = re.match(r"^([A-Z][A-Z ]{2,30}),\s*(?:\d{1,2}|[A-Za-z]{3,9}\s+\d)", lead)
    locality = re.search(r"\b(?:FT\s*\d+\s+)?(?:Jalan|Taman|Kampung|Persiaran)\s+[\w–-]+(?:[ -][\w–-]+){0,3}", title, re.I)
    if locality:
        locality = re.split(r"\s+(?:closed|ditutup|susulan|blocked|closure)\b", locality[0], maxsplit=1, flags=re.I)[0]
    else:
        named_place = re.search(r"\b(?:landslide\s+in|tanah runtuh\s+di)\s+([\w -]+),", title, re.I)
        locality = named_place[1].strip() if named_place else None
    district_match = re.search(r"\b(?:district of|daerah) ([\w-]+(?: [\w-]+)?)(?=[,.'’])", text, re.I)
    district = district_match[1] if district_match else None
    if not (state or district or locality):
        return None
    explicit=re.search(r'\b(?:on|pada|berlaku pada)\s+((?:\d{1,2}[ /-][A-Za-z0-9]{3,9}[ ,/-]+\d{4})|(?:[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}))',event_lead,re.I)
    occurrence = parse_date(explicit[1]) if explicit else None
    if not occurrence and published:
        partial=re.search(r'\b(?:on|pada)\s+(\d{1,2})\s+([A-Za-z]{3,9})(?!\s+\d{4})\b',event_lead,re.I)
        if partial:
            occurrence=parse_date(f'{partial[1]} {partial[2]} {published.year}')
    if published:
        if not occurrence and re.search(r"\b(yesterday|semalam)\b", event_lead, re.I):
            occurrence = published - timedelta(days=1)
        elif not occurrence and re.search(r"\b(today|this morning|hari ini|pagi tadi)\b", event_lead, re.I):
            occurrence = published
        weekdays={'monday':0,'isnin':0,'tuesday':1,'selasa':1,'wednesday':2,'rabu':2,'thursday':3,'khamis':3,'friday':4,'jumaat':4,'saturday':5,'sabtu':5,'sunday':6,'ahad':6}
        weekday=re.search(r'\b(?:on|pada)\s+(last\s+)?('+ '|'.join(weekdays)+r')\b',event_lead,re.I)
        if not occurrence and weekday:
            delta=(published.weekday()-weekdays[weekday[2].lower()])%7
            occurrence=published-timedelta(days=7 if weekday[1] and delta==0 else delta)
    if occurrence and published and occurrence>published: occurrence=None
    coordinate_match=re.search(r'\b(\d{1,2}\.\d{3,})\s*°?\s*N\s*[,; ]+\s*(\d{2,3}\.\d{3,})\s*°?\s*E\b',event_lead,re.I)
    lon=lat=None
    if coordinate_match:
        from incident_updates import valid_coordinate
        candidate_lat,candidate_lon=map(float,coordinate_match.groups())
        if valid_coordinate(candidate_lon,candidate_lat):lat,lon=candidate_lat,candidate_lon
    authorities = sorted({authority for authority in OFFICIAL if re.search(r"\b" + authority + r"\b", text, re.I)}
                         | ({source} if source in OFFICIAL else set()))
    image = urljoin(url, page.meta.get("og:image", ""))
    return {
        "url": clean_article_url(page.resolved_url if page.resolved_url and canonical(page.resolved_url)==canonical(url) else url),
        "original_url": url,
        "display_url": clean_article_url(page.resolved_url if page.resolved_url and canonical(page.resolved_url)==canonical(url) else url),
        "url_status": 'verified' if page.resolved_url and canonical(page.resolved_url)==canonical(url) else 'unverified',
        "publisher": source, "title": title,
        "image": ({"url": image, "credit": f"Article preview · {source}"}
                  if page.meta.get("og:image") and source_for(image) == source else None),
        "publication_date": published.isoformat() if published else None,
        "publication_timestamp":publication_stamp,
        "occurrence_date": occurrence.isoformat() if occurrence else None,
        "date_precision": 'day' if occurrence else 'unresolved',
        "coordinate_status": 'reported_point_requires_review' if lon is not None else 'unavailable', "coordinate_source": url if lon is not None else None, "uncertainty_m": None,
        "collected_at":datetime.now(MYT).isoformat(),
        "follow_up": bool(re.search(r'\b(repair|repairs|reopen|baik pulih|dibuka semula)\b',title,re.I)),
        "state": state, "district": district, "locality": locality,
        "description": lead[:450], "authorities": authorities,
        "latitude": lat, "longitude": lon, "coordinate_precision": 'reported coordinates; unreviewed' if lon is not None else None,
        "occurrence_time": (m[0] if (m:=re.search(r'\b\d{1,2}[.:]\d{2}\s*(?:am|pm|pagi|petang|malam)\b',event_lead,re.I)) else None),
        "landslide_type": (m[0] if (m:=TERMS.search(event_lead)) else None),
        "trigger": (m[0] if (m:=re.search(r'\b(?:heavy rain(?:fall)?|hujan lebat|prolonged rain)\b',event_lead,re.I)) else None),
        "rainfall_description": None, "casualties": None, "damage": None,
        "road_closure": bool(re.search(r"\b(closed|closure|ditutup|penutupan)\b", text, re.I)) or None,
        "direct_observation": bool(source in OFFICIAL and re.search(
            r"\b(our (?:team|officers) (?:inspected|confirmed|observed)|(?:pasukan|anggota) kami (?:mengesahkan|meninjau))\b",
            lead, re.I)),
        "missing_information": ["event coordinates", "independent source confirmation"],
    }


def discover(source, homepage, search_results=False):
    page = Page(fetch(homepage, source))
    urls = [urljoin(homepage, href) for href, title in page.links if TERMS.search(title)
            or (search_results and re.search(r'news\.php\?id=|/news/\d{4}/|/\d{4}/\d{2}/\d{2}/',href))]
    return [url for url in urls if source_for(url) == source]


def search_publisher(source,term,max_pages=10):
    """Bounded publisher search pages; robots/HTTP failures remain explicit."""
    base=SOURCES[source][1]
    origin=urlunsplit((*urlsplit(base)[:2],'','',''))
    routes={'Borneo Post':lambda p:origin+'/?'+urlencode({'s':term,'paged':p}),
            'Malay Mail':lambda p:origin+'/search?'+urlencode({'query':term,'page':p}),
            'The Star':lambda p:origin+'/search?'+urlencode({'q':term,'pgno':p}),
            'Astro Awani':lambda p:origin+'/search?'+urlencode({'query':term,'page':p})}
    if source not in routes: return discover(source,base)
    found={}
    for page in range(1,max_pages+1):
        links=discover(source,routes[source](page));fresh={canonical(u):u for u in links if canonical(u) not in found}
        if not fresh:break
        found.update(fresh)
    return list(found.values())


def search_bernama(term, max_pages=20):
    links = []
    seen=set()
    for page in range(1, max_pages+1):
        query = urlencode({"cat1": "all", "submit": "cari", "terms": term, "page": page})
        try:
            found=discover("Bernama", "https://www.bernama.com/en/search.php?" + query,search_results=True)
            fresh=[url for url in found if canonical(url) not in seen]
            if not fresh: break
            links.extend(fresh); seen.update(map(canonical,fresh))
        except (OSError, ValueError):
            if not links:
                raise
            break
    return list(dict.fromkeys(links))


def gdelt(start, end):
    domains = " OR ".join(f"domain:{domain}" for domain, _ in SOURCES.values())
    params = {
        "query": f'("landslide" OR "landslides" OR "tanah runtuh") ({domains})',
        "mode": "artlist", "format": "json", "maxrecords": 250, "sort": "datedesc",
        "startdatetime": start.strftime("%Y%m%d") + "000000",
        "enddatetime": end.strftime("%Y%m%d") + "235959",
    }
    result = json.loads(fetch("https://api.gdeltproject.org/api/v2/doc/doc?" + urlencode(params)))
    if 'articles' not in result: raise ValueError('GDELT did not return an article response; historical availability unverified')
    if len(result['articles'])>=250:
        if start>=end: raise ValueError('GDELT saturated at daily resolution; incomplete window')
        midpoint=start+(end-start)//2
        time.sleep(5)
        return list(dict.fromkeys(gdelt(start,midpoint)+gdelt(midpoint+timedelta(days=1),end)))
    return [row["url"] for row in result.get("articles", []) if source_for(row.get("url", ""))]


def match_key(row):
    location = row.get("locality")
    if not (location and row.get("occurrence_date") and row.get("state")):
        title=re.sub(r'\s*\|.*$','',row.get('title','')).casefold()
        normalized=' '.join(re.findall(r'\w+',title))
        return ('syndication',row.get('publication_date'),normalized) if normalized else None
    return (row["occurrence_date"], row["state"].casefold(), " ".join(re.findall(r"\w+", location.casefold())))


def candidates(articles):
    groups = {}
    for key, article in articles.items():
        groups.setdefault(match_key(article) or key, []).append((key, article))
    events = []
    for evidence in groups.values():
        key, first = evidence[0]
        reports = [article for _, article in evidence]
        authorities = set().union(*(row["authorities"] for row in reports))
        # News syndication and shared authority statements never establish independence.
        direct = [row for row in reports if row["publisher"] in OFFICIAL
                  and row["authorities"] == [row["publisher"]] and row.get("direct_observation")]
        independent = len({row["publisher"] for row in direct}) >= 2
        status = ("VERIFIED" if independent else "PARTIALLY_VERIFIED"
                  if first["occurrence_date"] and first["state"] else "PENDING_REVIEW")
        events.append({
            **first, "id": "collected-" + hashlib.sha256(key.encode()).hexdigest()[:20],
            "verification_status": status, "authorities": sorted(authorities),
            "evidence": reports, "ml_eligible": False,
        })
    return events


def inventory_duplicates(events):
    inventory = Path(__file__).resolve().parents[2] / "data/processed/inventory/event_candidates.csv"
    with inventory.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    matches = []
    for event in events:
        if not event["occurrence_date"]:
            continue
        for row in rows:
            same_date = event["occurrence_date"] == row["event_date"]
            same_state = event["state"] and event["state"].casefold() == row["state_raw"].casefold()
            locality = event["locality"]
            same_place = locality and locality.casefold() in row["location_raw"].casefold()
            if same_date and same_place and (same_state or not event['state']):
                matches.append({"id": event["id"], "inventory_id": row["event_candidate_id"],
                                "source": row["source"], "reason": "Same date and specific locality; review required"})
    return matches


def write_atomic(path, write, encoding="utf-8"):
    with tempfile.NamedTemporaryFile(mode="w", encoding=encoding, newline="", dir=path.parent,
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            write(stream)
            stream.close()
            for attempt in range(5):
                try:
                    temporary.replace(path)
                    break
                except PermissionError:
                    if attempt==4:raise
                    time.sleep(0.1*(attempt+1))
        finally:
            temporary.unlink(missing_ok=True)


def write_csv(path, rows, fields):
    def cell(value):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    def write(stream):
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: cell(value) for key, value in row.items()})
    write_atomic(path, write, "utf-8-sig")


def date_windows(start,end):
    import calendar
    while start<=end:
        stop=min(end,date(start.year,start.month,calendar.monthrange(start.year,start.month)[1]))
        yield start,stop
        start=stop+timedelta(days=1)


def collect(start, end, directory, seeds=(), *, backfill=False, batch_size=80, discovery_limit=30, retry_access=False):
    directory.mkdir(parents=True, exist_ok=True)
    # Exclusive file lock prevents CLI/scheduler overlap. Removed on normal/failure exit.
    lock=directory/'collection.lock'
    with lock.open('x') as handle:
        handle.write(str(os.getpid()))
    try:
        return _collect(start,end,directory,seeds,backfill,batch_size,discovery_limit,retry_access)
    finally:
        lock.unlink(missing_ok=True)


def _collect(start,end,directory,seeds,backfill,batch_size,discovery_limit,retry_access=False):
    snapshot = directory / COLLECTION.name
    saved=json.loads(snapshot.read_text(encoding='utf-8')) if snapshot.exists() else {}
    SOURCE_HEALTH.update(saved.get('source_health',{}))
    articles = saved.get('articles',{})
    # Re-parse saved evidence once per extraction revision; never re-fetch unchanged
    # publisher pages or modify the independent approved SQLite evidence snapshots.
    if saved.get('extractionVersion')!=3:
        from html import escape
        for key,row in articles.items():
            cached=Page('<meta property="og:title" content="'+escape(row['title'],quote=True)+'">'
                +'<meta property="article:published_time" content="'+escape(row.get('publication_timestamp') or row.get('publication_date') or '',quote=True)+'">'
                +'<p>'+escape(row.get('description',''))+'</p>')
            parsed=extract(row['url'],cached)
            if parsed:
                for field in ('state','district','locality','date_precision','coordinate_status'):
                    row[field]=parsed[field]
                if parsed['occurrence_date']:row['occurrence_date']=parsed['occurrence_date']
        saved['extractionVersion']=3
    processed=saved.setdefault('processed_urls',{})
    queue=saved.setdefault('queue',{})
    checkpoints=saved.setdefault('search_windows',{})
    if not saved.get('source_audit'):
        saved['source_audit']=[*checkpoints.values(), *(
            {'source':source_for(url),'status':row['status'],'url':url,'error':row.get('error'),
             'checkedAt':row.get('checkedAt'),'provenance':'Recovered from retained processed-URL checkpoint'}
            for key,row in processed.items() if (url:=row.get('url') or identity_url(key)))]
    if retry_access:
        saved.setdefault('access_retry_history',[]).append({'at':datetime.now(MYT).isoformat(),
            'failedSearches':{k:v for k,v in checkpoints.items() if v['status']=='discovery_failed'},
            'articleFailures':dict(saved.get('article_failures',{}))})
        for key in [k for k,v in checkpoints.items() if v['status']=='discovery_failed']:checkpoints.pop(key)
        previous_urls={canonical(a['url']):a['url'] for a in saved.get('source_audit',[]) if a.get('url')}
        for key,row in list(processed.items()):
            if row['status']=='access_failed' and (url:=row.get('url') or previous_urls.get(key) or identity_url(key)):
                queue[key]=url;processed.pop(key);saved.get('article_failures',{}).pop(key,None)
    def checkpoint():
        saved.update(articles=articles,queue=queue,processed_urls=processed,search_windows=checkpoints,source_health=SOURCE_HEALTH)
        write_atomic(snapshot,lambda stream:json.dump(saved,stream,ensure_ascii=False))
    explicit = {canonical(url): url for url in seeds}
    audits, urls = [], dict(explicit)
    jobs = [("Bernama search (English)", search_bernama, ("landslide",)),
            ("Bernama search (Malay)", search_bernama, ("tanah runtuh",))]
    jobs.extend((source, discover, (source, homepage)) for source, (_, homepage) in SOURCES.items())
    jobs.append(('RTM incident desk', discover, ('RTM', 'https://berita.rtm.gov.my/kes/')))
    jobs.append(("GDELT", gdelt, (start, end)))
    if backfill:
        jobs=[]
        for a,b in date_windows(start,end):
            jobs.append((f'GDELT {a}/{b}',gdelt,(a,b)))
            for term in ('landslide','tanah runtuh'):
                jobs.append((f'Bernama {a}/{b} {term}',search_bernama,(f'{term} {a:%B %Y}',)))
        # Regional aliases supplement date windows; archive coverage remains explicitly bounded.
        for region in ('Sabah','Sarawak','Kelantan','Terengganu','Pahang','Selangor','Perak','Johor',
                       'Kedah','Perlis','Penang','Pulau Pinang','Negeri Sembilan','Melaka','Kuala Lumpur','Labuan','Putrajaya'):
            jobs.append((f'Bernama {start.year} {region}',search_bernama,(f'tanah runtuh {region} {start.year}',)))
        for term in ('landslide','tanah runtuh','cerun runtuh','gelongsoran tanah','slope failure','debris flow'):
            jobs.append((f'Bernama general archive {term}',search_bernama,(term,)))
        for source in SOURCES:
            if source=='Bernama':continue
            for term in ('landslide','tanah runtuh'):
                jobs.append((f'{source} archive/discovery {term}',search_publisher,(source,term)))
        saved['backfill']={'start':start.isoformat(),'end':end.isoformat(),'plannedSearches':len(jobs),
                          'limitations':['Bounded publisher index coverage; not a census of Malaysian landslides',
                                          'Homepage sources do not establish historical coverage']}
    pending_jobs=[job for job in jobs if not backfill or job[0] not in checkpoints
                  or (job[0].startswith('Bernama') and checkpoints[job[0]].get('adapterVersion')!=2)]
    for source,function,args in pending_jobs[:discovery_limit]:
            try:
                links = function(*args)
                for url in links:
                    if source_for(url): urls.setdefault(canonical(url), url)
                entry={"source": source, "status": "discovery_ok", "count": len(links), 'checkedAt':datetime.now(MYT).isoformat()}
            except PublisherDeferred:
                checkpoint();continue
            except (OSError, ValueError, KeyError) as error:
                entry={"source": source, "status": "discovery_failed", "error": str(error)[:180], 'checkedAt':datetime.now(MYT).isoformat()}
            entry['adapterVersion']=2
            entry['coverage']='Bounded index query; occurrence coverage is unverified'
            audits.append(entry); checkpoints[source]=entry
            queue.update({key:url for key,url in urls.items() if key not in processed and key not in articles})
            checkpoint()
    queue.update({key:url for key,url in urls.items() if key not in processed and key not in articles})
    # Filter BEFORE applying batch limits; rejected unchanged articles are cached too.
    pending_urls=[(key,url) for key,url in {**explicit, **urls, **queue}.items() if key not in articles and key not in processed]
    for key, url in pending_urls[:batch_size]:
        source = source_for(url)
        try:
            article = extract(url, Page(fetch_article(url, source)))
            if article and article["publication_date"] and start.isoformat() <= article["publication_date"] <= end.isoformat():
                articles[key] = article
                status = "stored"
            else:
                status = "skipped_date_or_relevance"
            audits.append({"source": source, "status": status, "url": url})
            processed[key]={'status':status,'url':url,'checkedAt':datetime.now(MYT).isoformat()}
            queue.pop(key,None)
        except PublisherDeferred:
            checkpoint();continue
        except (OSError, ValueError) as error:
            audits.append({"source": source, "status": "article_failed", "url": url, "error": str(error)[:180]})
            failures=saved.setdefault('article_failures',{})
            failure=failures.setdefault(key,{'attempts':0})
            failure.update(attempts=failure['attempts']+1,error=str(error)[:180],url=url)
            if failure['attempts']>=3:
                processed[key]={'status':'access_failed','url':url,'error':str(error)[:180]}
                queue.pop(key,None)
        checkpoint()
    # Remove legacy foreign evidence from candidates while preserving its original article snapshot.
    exclusions={key:exclusion_reason(row['title'],row.get('description','')) for key,row in articles.items()}
    eligible={key:row for key,row in articles.items() if not exclusions[key]}
    for row in eligible.values():row['article_role']=article_role(row)
    occurrence_articles={key:row for key,row in eligible.items() if row['article_role']=='occurrence candidate'}
    events = candidates(occurrence_articles)
    prior_by_url={canonical(e['url']):event['id'] for event in saved.get('events',[]) for e in event.get('evidence',[])}
    for event in events:
        prior=next((prior_by_url[canonical(e['url'])] for e in event['evidence'] if canonical(e['url']) in prior_by_url),None)
        if prior: event['id']=prior
    duplicates = inventory_duplicates(events)
    verified = [event for event in events if event["verification_status"] == "VERIFIED"]
    pending = [event for event in events if event["verification_status"] != "VERIFIED"]
    article_fields = ["url", "publisher", "title", "publication_date", "occurrence_date", "state", "district",
                      "locality", "description", "authorities", "latitude", "longitude", "coordinate_precision",
                      "occurrence_time", "landslide_type", "trigger", "rainfall_description", "casualties",
                      "damage", "road_closure", "missing_information"]
    article_fields += ['publication_timestamp','date_precision','coordinate_status','coordinate_source','uncertainty_m','collected_at','article_role','follow_up']
    event_fields = ["id", "verification_status", "ml_eligible", *article_fields, "evidence"]
    history=[*saved.get('source_audit',[]),*audits]
    exports = [
        ("raw_articles", list(articles.values()), article_fields),
        ("event_candidates", events, event_fields),
        ("verified_events", verified, event_fields),
        ("pending_review", pending, event_fields),
        ("source_audit", history, ["source", "status", "count", "url", "error"]),
        ("duplicate_review", duplicates, ["id", "inventory_id", "source", "reason"]),
    ]
    for name, rows, fields in exports:
        write_csv(directory / ("landslide_" + name + ".csv"), rows, fields)
    saved.update(events=events,duplicate_review=duplicates,updated_at=datetime.now(MYT).isoformat(),
                 source_audit=history,collection_range={'start':start.isoformat(),'end':end.isoformat()},
                 exclusions={key:reason for key,reason in exclusions.items() if reason},
                 counts={'storedArticles':len(articles),'retainedArticles':len(eligible),'foreignExcluded':sum(v=='foreign' for v in exclusions.values()),
                         'irrelevantExcluded':sum(bool(v) and v!='foreign' for v in exclusions.values()),
                         'contextOrFollowupArticles':len(eligible)-len(occurrence_articles),
                         'distinctCandidates':len(events),'queuedUrls':len(queue),'processedUrls':len(processed),
                         'datesResolved':sum(bool(e.get('occurrence_date')) for e in events),
                         'coordinatesAvailable':sum(e.get('longitude') is not None for e in events)},
                 last_successful_refresh=datetime.now(MYT).isoformat() if any(a['status']=='discovery_ok' for a in audits) else saved.get('last_successful_refresh'))
    if backfill:
        saved['backfill'].update(attemptedSearches=sum(job[0] in checkpoints for job in jobs),
            failedSearches=[job[0] for job in jobs if checkpoints.get(job[0],{}).get('status')=='discovery_failed'],
            unprocessedSearches=[job[0] for job in jobs if job[0] not in checkpoints])
        saved['counts']['confirmedDateInRequestedRange']=sum(bool(e.get('occurrence_date')) and start.isoformat()<=e['occurrence_date']<=end.isoformat() for e in events)
    checkpoint()
    print(f"Saved {len(articles)} articles, {len(events)} candidates, {len(verified)} two-source matches.")
    for row in audits:
        if row["status"].startswith("discovery"):
            print(row["source"], row["status"], row.get("count", ""), row.get("error", ""))


def refresh_recent_if_due():
    now = datetime.now(MYT)
    snapshot = collection_snapshot()
    attempt = snapshot.get('updated_at')
    attempted_at = datetime.fromisoformat(attempt) if attempt else None
    if attempted_at and now - attempted_at < COLLECTION_INTERVAL:
        return
    today = now.date()
    start = today - timedelta(days=7)
    if attempted_at:
        start = max(today - timedelta(days=14), min(start, attempted_at.astimezone(MYT).date()))
    collect(start, today, COLLECTION.parent, batch_size=25)


async def schedule_recent_collection():
    logger = logging.getLogger(__name__)
    while True:
        try:
            await asyncio.to_thread(refresh_recent_if_due)
        except FileExistsError:
            logger.info('Incident collection already active; retrying on the next check.')
        except (OSError, ValueError):
            logger.exception('Recent incident collection did not complete.')
        await asyncio.sleep(300)


if __name__ == "__main__":
    today = datetime.now(MYT).date()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="start", type=date.fromisoformat, default=today - timedelta(days=7))
    parser.add_argument("--to", dest="end", type=date.fromisoformat, default=today)
    parser.add_argument("--output", type=Path, default=COLLECTION.parent)
    parser.add_argument("--article", action="append", default=[], help="Known public publisher URL to check alongside feeds.")
    parser.add_argument("--interval-minutes", type=int, help="Repeat with a rolling seven-day window while this process is running.")
    parser.add_argument('--backfill',action='store_true',help='Resume monthly and regional searches; checkpoints persist in collection.json')
    parser.add_argument('--batch-size',type=int,default=80)
    parser.add_argument('--discovery-limit',type=int,default=30)
    parser.add_argument('--retry-access-failures',action='store_true',help='Explicitly begin a new bounded retry cycle after publisher access recovers; prior failures remain in history')
    args = parser.parse_args()
    if args.start > args.end or args.end > today:
        parser.error("Specify an ordered collection window ending today or earlier.")
    if any(not source_for(url) for url in args.article):
        parser.error("Article URLs must use HTTPS on a configured publisher domain.")
    if args.interval_minutes is not None and args.interval_minutes < 15:
        parser.error("The collection interval must be at least 15 minutes.")
    collect(args.start, args.end, args.output, args.article,backfill=args.backfill,batch_size=args.batch_size,discovery_limit=args.discovery_limit,retry_access=args.retry_access_failures)
    while args.interval_minutes is not None:
        time.sleep(args.interval_minutes * 60)
        today = datetime.now(MYT).date()
        collect(today - timedelta(days=7), today, args.output)
