"""Bounded official school-calendar adapters. No family identifiers leave the server."""
import json,re,hashlib
from datetime import date,datetime,timedelta
from html.parser import HTMLParser
from urllib.parse import urlencode,urljoin,urlsplit
from urllib.request import build_opener,Request,ProxyHandler,HTTPRedirectHandler
from urllib.error import HTTPError
from zoneinfo import ZoneInfo
FWB='https://www.enseignement.be/calendrier-scolaire'
FL='https://www.vlaanderen.be/onderwijs-en-vorming/wat-mag-en-moet-op-school/schoolvakanties-vrije-dagen-en-afwezigheden/schoolvakanties'
DE='https://ostbelgienbildung.be/desktopdefault.aspx/tabid-2212/4397_read-31727/8336read-47405'
FR='https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records'
SOURCES={'fwb':('BE','BE-FR',FWB),'flanders':('BE','BE-NL',FL),'ostbelgien':('BE','BE-DE',DE),'france':('FR',None,FR)}

def validate(profile):
    if profile.source=='openholidays':return
    country,group,_=SOURCES[profile.source]
    if profile.country!=country or profile.kind!='holiday' or (group and profile.group!=group):raise ValueError('School source does not match authority')
    if profile.source=='france' and profile.group not in ('A','B','C','Corse'):raise ValueError('Choose French zone A, B, C or Corse')

def download(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname not in ('www.enseignement.be','www.vlaanderen.be','ostbelgienbildung.be','data.education.gouv.fr') or u.port not in (None,443) or u.username or u.password or u.fragment:raise ValueError('Unapproved school source')
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):raise HTTPError(req.full_url,code,'Redirect blocked',headers,fp)
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,headers={'User-Agent':'KidOnTrack'}),timeout=10) as res:data=res.read(2000001)
    if len(data)>2000000:raise ValueError('School source too large')
    return data

def entry(source,key,title,first,last,lang):
    if not title.strip() or len(title)>120 or not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>=366:raise ValueError('Invalid source date')
    return {'id':source+':'+hashlib.sha256(key.encode()).hexdigest()[:32],'startDate':str(first),'endDate':str(last),'name':[{'language':lang,'text':title}],'authority':source,'url':SOURCES[source][2]}

class HTML(HTMLParser):
    def __init__(self,raw):
        super().__init__(convert_charrefs=True);self.links=[];self.blocks=[];self.rows=[];self.stack=[];self.row=None
        self.feed(raw.decode('utf-8-sig'))
    def handle_starttag(self,tag,attrs):
        if tag in ('a','li','h2','h3','h4','p','td','th'):self.stack.append([tag,dict(attrs),[]])
        elif tag=='tr':self.row=[]
        elif tag=='br':
            for item in self.stack:item[2].append(' ')
    def handle_data(self,data):
        for item in self.stack:item[2].append(data)
    def handle_endtag(self,tag):
        if tag=='tr':
            if self.row:self.rows.append(self.row)
            self.row=None;return
        if not self.stack or self.stack[-1][0]!=tag:return
        _,attrs,parts=self.stack.pop();value=' '.join(''.join(parts).split())
        if tag=='a':self.links.append((attrs.get('href',''),value))
        elif tag in ('td','th') and self.row is not None:self.row.append(value)
        else:self.blocks.append((tag,value))

def fwb(raw):
    links=[]
    for href,label in HTML(raw).links:
        url=urljoin(FWB,href);u=urlsplit(url)
        if u.scheme=='https' and u.hostname=='www.enseignement.be' and u.port in (None,443) and not u.username and not u.password and not u.query and not u.fragment and u.path.lower().endswith('.ics') and 'obligatoire' in label.lower() and 'esahr' not in label.lower():links.append(url)
    if not links or len(set(links))>4:raise ValueError('Official compulsory-school ICS link unavailable')
    return [row for url in dict.fromkeys(links) for row in fwb_ics(download(url))]

def calendar_fields(raw):
    """Parse a bounded, non-nested VEVENT subset without silently dropping records."""
    text=re.sub(r'\r?\n[ \t]','',raw.decode('utf-8-sig'))
    lines=[line for line in text.splitlines() if line.strip()]
    if not lines or lines[0].upper()!='BEGIN:VCALENDAR' or lines[-1].upper()!='END:VCALENDAR':
        raise ValueError('Invalid calendar envelope')
    current=None
    unique={'DTSTART','DTEND','SUMMARY','UID','STATUS','RRULE','RDATE','EXDATE','RECURRENCE-ID','DURATION','EXRULE'}
    for line in lines[1:-1]:
        upper=line.upper()
        if upper in ('BEGIN:VCALENDAR','END:VCALENDAR'):raise ValueError('Nested calendar')
        if upper=='BEGIN:VEVENT':
            if current is not None:raise ValueError('Nested event')
            current={}
        elif upper=='END:VEVENT':
            if current is None:raise ValueError('Unexpected event end')
            yield current
            current=None
        elif current is not None:
            if ':' not in line or upper.startswith(('BEGIN:','END:')):
                raise ValueError('Unsupported event component')
            prop,value=line.split(':',1)
            key,_,params=prop.partition(';')
            key=key.upper()
            if key in unique and key in current:raise ValueError('Duplicate event property')
            if key in ('DTSTART','DTEND') and params.upper() not in ('','VALUE=DATE'):
                # Preserve unsupported timed properties for ignored, non-closure FWB events,
                # but reject them if the event is actually imported as an all-day closure.
                current[key+'_UNSUPPORTED']=True
            current[key]=value
    if current is not None:raise ValueError('Unclosed event')

def calendar_dates(fields):
    if set(fields)&{'RRULE','RDATE','EXDATE','RECURRENCE-ID','DURATION','EXRULE','DTSTART_UNSUPPORTED','DTEND_UNSUPPORTED'}:
        raise ValueError('Unsupported all-day calendar event')
    if not re.fullmatch(r'\d{8}',fields.get('DTSTART','')) or ('DTEND' in fields and not re.fullmatch(r'\d{8}',fields['DTEND'])):
        raise ValueError('Expected all-day event')
    a=datetime.strptime(fields['DTSTART'],'%Y%m%d').date()
    b=datetime.strptime(fields['DTEND'],'%Y%m%d').date()-timedelta(days=1) if 'DTEND' in fields else a
    if b<a:raise ValueError('Empty or reversed calendar interval')
    return a,b

def calendar_title(fields):
    return re.sub(r'\\([nN,;\\])',lambda m:' ' if m[1] in 'nN' else m[1],fields.get('SUMMARY',''))

def fwb_ics(raw):
    out=[]
    for fields in calendar_fields(raw):
        title=calendar_title(fields)
        if not re.search(r'vacances|cong[eé]|f[eê]te|armistice|ascension|pentec[oô]te|lundi de p[aâ]ques|mardi gras|jour f[eé]ri[eé]',title,re.I) or fields.get('STATUS','').upper()=='CANCELLED':continue
        if not fields.get('UID'):raise ValueError('Missing official event UID')
        a,b=calendar_dates(fields)
        out.append(entry('fwb',fields['UID'],title,a,b,'FR'))
    if not out:raise ValueError('No official holidays')
    return out

MONTHS={v:i for i,v in enumerate(('januari','februari','maart','april','mei','juni','juli','augustus','september','oktober','november','december'),1)}
FL_LABELS={'herfstvakantie','wapenstilstand','kerstvakantie','krokusvakantie','paasvakantie','dag van de arbeid','hemelvaart','pinkstermaandag','zomervakantie'}
def flanders(raw):
    out=[];year=None
    for tag,value in HTML(raw).blocks:
        match=re.fullmatch(r'(?:Schooljaar\s+|Schoolvakanties\s+)?(20\d\d)\s*[-–]\s*(20\d\d)',value,re.I)
        if match:
            year=int(match[1])
            if int(match[2])!=year+1:raise ValueError('Invalid school year')
            continue
        if tag!='li' or year is None or ':' not in value:continue
        title,body=value.split(':',1)
        if title.lower() not in FL_LABELS:continue
        body=re.sub(r'\([^()]*\)',' ',body).lower()
        dates=re.findall(r'\b(\d{1,2})\s*(?:('+'|'.join(MONTHS)+r')\s*)?(?:(20\d\d)\b)?',body)
        if not dates or len(dates)>2:raise ValueError('Unexpected Flemish date format')
        month=next((MONTHS[m] for _,m,_ in reversed(dates) if m),None)
        if not month:raise ValueError('Missing month')
        a,b=[date(int(y) if y else year+(MONTHS.get(m,month)<9),MONTHS.get(m,month),int(d)) for d,m,y in (dates if len(dates)==2 else dates*2)]
        if not year<=a.year<=b.year<=year+1:raise ValueError('Invalid Flemish year')
        out.append(entry('flanders',str(year)+':'+title.lower(),title,a,b,'NL'))
    if not out:raise ValueError('No Flemish school holidays')
    return out

DE_LABELS={'allerheiligenferien','waffenstillstand','tag der deutschsprachigen gemeinschaft','heiligabend','weihnachtsferien','karnevalsferien','osterferien','ostermontag','tag der arbeit','christi himmelfahrt','pfingstmontag'}
def ostbelgien(raw):
    out=[];years=None
    for row in HTML(raw).rows:
        if len(row)>1 and all(re.fullmatch(r'20\d\d\s*[-–]\s*20\d\d',x) for x in row[1:]):
            years=[int(x[:4]) for x in row[1:]];continue
        if not years or not row or row[0].lower() not in DE_LABELS:continue
        if len(row)!=len(years)+1:raise ValueError('Unexpected German table width')
        for year,value in zip(years,row[1:]):
            dates=re.findall(r'\b(\d{1,2})\.(\d{1,2})\.',value)
            if not dates or len(dates)>2:raise ValueError('Unexpected German dates')
            a,b=[date(year+(int(m)<9),int(m),int(d)) for d,m in (dates if len(dates)==2 else dates*2)]
            out.append(entry('ostbelgien',str(year)+':'+row[0].lower(),row[0],a,b,'DE'))
    if not out:raise ValueError('No German-community school holidays')
    return out

def france(q):
    zone='Corse' if q.group=='Corse' else 'Zone '+q.group
    out={}
    for year in range(q.first.year-1,q.last.year+1):
        where="zones = '"+zone+"' AND annee_scolaire = '"+str(year)+'-'+str(year+1)+"'"
        payload=json.loads(download(FR+'?'+urlencode({'where':where,'limit':100,'timezone':'Europe/Paris'})))
        rows=payload['results']
        if payload['total_count']>len(rows):raise ValueError('Incomplete official response')
        for row in rows:
            if row.get('population') not in (None,'','-','Élèves','Eleves','élèves'):continue
            if row.get('zones')!=zone or row.get('annee_scolaire')!=str(year)+'-'+str(year+1):raise ValueError('Wrong official zone')
            title=row['description']
            if re.search(r'rentr[eé]e|d[eé]but des vacances',title,re.I):continue
            def civil(value):
                d=datetime.fromisoformat(value.replace('Z','+00:00'))
                return d.astimezone(ZoneInfo('Europe/Paris')).date() if d.tzinfo else d.date()
            a=civil(row['start_date']);b=civil(row['end_date'])-timedelta(days=1)
            if b<a:continue
            key=str(year)+':'+zone+':'+title
            item=entry('france',key,title,a,b,'FR')
            if key in out and out[key]!=item:raise ValueError('Official dates differ within zone; manual review required')
            out[key]=item
    return list(out.values())

def fetch(profile):
    validate(profile)
    if profile.source=='france':rows=france(profile)
    elif profile.source=='fwb':rows=fwb(download(FWB))
    elif profile.source=='flanders':rows=flanders(download(FL))
    elif profile.source=='ostbelgien':rows=ostbelgien(download(DE))
    else:raise ValueError('Unknown official source')
    unique={}
    for row in rows:
        if row['endDate']<str(profile.first) or row['startDate']>str(profile.last):continue
        if row['id'] in unique and unique[row['id']]!=row:raise ValueError('Conflicting source records')
        unique[row['id']]=row
    if not unique:raise ValueError('No published data in requested interval')
    return list(unique.values())
