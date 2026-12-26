"""MEDPOV duty service: deterministic location parsing, fresh data and compact RF replies."""
from collections import OrderedDict
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import json
import re
import time
from zoneinfo import ZoneInfo

import aiohttp

URL = 'https://eczane.medpov.com/api/v1/duty'
TZ = ZoneInfo('Europe/Istanbul')
DEFAULTS = dict(pharmacy_enabled=False, pharmacy_api_key='', pharmacy_city='59',
                pharmacy_district='', pharmacy_count=1, pharmacy_cache_minutes=5)
LIMIT = 200
WORDS = set('nobet nobetci nobetcisi nobetcileri eczane eczanesi eczaneler eczaneleri eczanelerin eczaneyi eczanelerini eczanesini eczanenin eczanelerinden eczanelei bugun bugunku su an simdi gece bu acik var mi nerede hangisi hangileri hangi kim ne neler liste listele goster getir soyle bul bana verir ver misin lutfen bilgi bilgisi bilgileri bilgilerini adres adresi adresleri adreslerini telefon telefonu telefonlari telefonlarini numarasi numaralari il ili ilinde ilce ilcesi ilcesinde icin de da te ta'.split())

def fold(text):
    return str(text).casefold().translate(str.maketrans('ıİçğöşü','iicgosu')).replace('\u0307','')

def district_key(text):
    return re.sub(r'[^a-z0-9]+','',fold(text))

def is_query(question):
    q=fold(question)
    return bool(re.search(r'\bnobet(?:ci\w*)?\b',q) and re.search(r'\beczane\w*\b',q)
                and not re.search(r'\b(nasil belirlenir|nasil secilir|ne demek|ne anlama gelir|nobetci eczane nedir)\b',q))

def validate(s,obj,city_id):
    for key,default in DEFAULTS.items():
        s[key]=obj.get(key,default)
    if type(s['pharmacy_enabled']) is not bool:
        raise ValueError('Eczane etkinlik ayarı geçersiz.')
    key=s['pharmacy_api_key']
    if not isinstance(key,str) or (key and not re.fullmatch(r'[A-Za-z0-9_.-]{12,256}',key)):
        raise ValueError('Eczane API anahtarı geçersiz.')
    city=city_id(str(s['pharmacy_city']))
    if not city:
        raise ValueError('Eczane: geçerli il plakası veya adı girin.')
    s['pharmacy_city']=city
    district=s['pharmacy_district']
    if not isinstance(district,str) or len(district)>60 or (district.strip() and not re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+)*",district.strip())):
        raise ValueError('Eczane: geçerli ilçe adı girin.')
    s['pharmacy_district']=district.strip()
    for k,lo,hi in [('pharmacy_count',1,3),('pharmacy_cache_minutes',1,30)]:
        value=s[k]
        if type(value) is not int or not lo<=value<=hi:
            raise ValueError(f'{k}: {lo}-{hi}')
    if s['pharmacy_enabled'] and not key:
        raise ValueError('Nöbetçi eczane için MEDPOV API anahtarı gerekli.')

def place(question,cfg,cities):
    """Return canonical city and district, or None for ambiguous/unsupported requests."""
    q=fold(question)
    if re.search(r'\b(yarin|dun|haftaya|gecen|yakindaki|yakinimdaki|en yakin|konumum|buralarda|obur gun)\b',q):
        return None
    # Turkish locative suffix after apostrophe: Tekirdağ'da, Çorlu’da.
    raw=re.sub(r"['’](?:daki|deki|taki|teki|da|de|ta|te|dan|den|tan|ten|nin|nun|nın|nün|in|un|ın|ün)\b",'',question,flags=re.I)
    tokens=re.findall(r'[^\W_]+',raw,re.UNICODE)
    names={fold(c['name']):code for code,c in cities.items()}
    found=[]; other=[]
    for token in tokens:
        k=fold(token)
        if k in WORDS:
            continue
        city=names.get(k) or (k.zfill(2) if k.isdigit() and len(k)<=2 and k.zfill(2) in cities else None)
        if not city:
            city=next((code for name,code in names.items() if k in tuple(name+suffix for suffix in ('da','de','ta','te','daki','deki','taki','teki'))),None)
        if city:
            found.append(city)
        else:
            other.append(token)
    if len(set(found))>1 or any(not token.isalpha() for token in other) or len(other)>4:
        return None
    if not found and not other:
        return cities[cfg['pharmacy_city']]['name'],cfg['pharmacy_district']
    city=cities[found[0] if found else cfg['pharmacy_city']]['name']
    district=' '.join(other)
    if len(district)>60:
        return None
    return city,district

def duty_day(now):
    local=now.astimezone(TZ)
    return (local.date()-timedelta(days=int(local.hour<9))).isoformat()

def tidy(value):
    return ' '.join(value.split()) if isinstance(value,str) else ''

def clip(value,budget):
    if len(value.encode())<=budget:
        return value
    if budget<4:
        return ''
    return value.encode()[:budget-3].decode('utf-8','ignore').rstrip()+'...'

def size(text):
    return len(text.encode('utf-8'))

def date_value(value):
    if not isinstance(value,str):
        return ''
    try:
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        return parsed.date().isoformat()
    except ValueError:
        return ''

def parse(body,city,district,expected):
    """Never use an archive or previous-day record; validate location and date."""
    if not isinstance(body,dict) or body.get('ok') is not True or not isinstance(body.get('data'),list):
        raise ValueError('schema')
    containers=[body]+[body[k] for k in ('meta','metadata') if isinstance(body.get(k),dict)]
    supplied=[container[k] for container in containers for k in ('servingDutyDate','dutyDate') if container.get(k) is not None]
    if not supplied and body['data'] and all(isinstance(row,dict) and row.get('dutyDate') for row in body['data']):
        supplied=[row['dutyDate'] for row in body['data']]
    if not supplied or any(date_value(v)!=expected for v in supplied):
        raise ValueError('duty date')
    rows=[]; seen=set()
    for item in body['data']:
        if not isinstance(item,dict):
            continue
        if item.get('countryCode','TR')!='TR':
            continue
        if any(date_value(item[k])!=expected for k in ('dutyDate','servingDutyDate') if item.get(k) is not None):
            continue
        name,rcity,rdistrict,address,phone=(tidy(item.get(k)) for k in ('name','city','district','address','phone'))
        if not name or district_key(rcity)!=district_key(city) or not rdistrict:
            continue
        if district and district_key(rdistrict)!=district_key(district):
            continue
        # A provider can return a formatted phone number. Never invent or cut one.
        if not re.fullmatch(r'[+0-9() .-]{7,30}',phone) or len(re.sub(r'\D','',phone))<7:
            phone=''
        if not address and not phone:
            continue
        ident=(district_key(name),district_key(rdistrict))
        if ident in seen:
            continue
        seen.add(ident)
        rows.append((name,rdistrict,address,phone))
    if body['data'] and not rows:
        raise ValueError('location/schema')
    return rows

def render(city,district,day,rows,count):
    # Include brand now, so the existing TX formatter cannot trim date or warning.
    shortday=datetime.strptime(day,'%Y-%m-%d').strftime('%d.%m.%Y')
    header=f'MeshBot | Nöbetçi eczane\n{city}'+(f'/{district}' if district else '')+f' {shortday}'
    footer='\nMEDPOV • Gitmeden ara, teyit et.'
    candidates=rows[:count]
    if not candidates:
        result=f'MeshBot | {city}'+(f'/{district}' if district else '')+f'\n{shortday} MEDPOV: kayıt bulunamadı. Oda listesini kontrol edin.'
        return result if size(result)<=LIMIT else f'MeshBot | {city} {shortday} MEDPOV: kayıt bulunamadı. İlçeyi kontrol edin.'
    # Try requested number of complete records; if not enough RF space, prioritize
    # one usable name + telephone + address, with an explicit truncated address.
    def record(row):
        n,d,a,p=row
        return n+(f' ({d})' if not district else '')+'\n'+(a or 'Adres yok')+'\n'+('Tel: '+p if p else 'Tel yok')
    for n in range(len(candidates),0,-1):
        body='\n'.join(record(row) for row in candidates[:n])
        shown=f' ({n}/{len(rows)})' if n<len(rows) else ''
        result=header+shown+'\n'+body+footer
        if size(result)<=LIMIT:
            return result
    name,rdistrict,address,phone=candidates[0]
    prefix=header+(f' (1/{len(rows)})' if len(rows)>1 else '')+'\n'+name+(f' ({rdistrict})' if not district else '')+'\n'
    suffix='\n'+('Tel: '+phone if phone else 'Tel yok')+footer
    budget=LIMIT-size(prefix)-size(suffix)
    if budget<4:
        # Long names/places must not be silently cut into a misleading identity.
        return 'MeshBot | Eczane kaydı RF mesajına sığmadı. İlçe belirtin; eczacı odasından teyit edin.'
    return prefix+clip(address or 'Adres yok',budget)+suffix

class PharmacyService:
    def __init__(self,bot,cities):
        self.bot=bot
        self.cities=cities
        self.cache=OrderedDict()
        self.retry_until=0
        self.status='Henüz sorgulanmadı'
        self.last_success=''
    def reset(self):
        self.cache.clear()
        self.status='Henüz sorgulanmadı'
        self.last_success=''
    def now(self):
        return datetime.now(TZ)
    def state(self):
        return dict(key_set=bool(self.bot.cfg['pharmacy_api_key']),status=self.status,last_success=self.last_success)
    def failure(self,status,answer):
        self.status=status
        self.bot.log('ECZANE',status)
        return answer
    async def answer(self,question):
        c=self.bot.cfg
        if not c['pharmacy_enabled']:
            return 'Nöbetçi eczane servisi kapalı.'
        if not c['pharmacy_api_key']:
            return 'Nöbetçi eczane API anahtarı tanımlı değil.'
        location=place(question,c,self.cities)
        if not location:
            return 'Güncel nöbet için il ve varsa ilçe yazın. Örnek: '+c['ai_prefix']+' Tekirdağ Çorlu nöbetçi eczane.'
        city,district=location
        expected=duty_day(self.now())
        cachekey=(city,district_key(district),expected)
        now=time.monotonic()
        old=self.cache.get(cachekey)
        if old and now-old[0]<c['pharmacy_cache_minutes']*60:
            self.bot.stats['cache_hits']+=1
            return render(city,district,expected,old[1],c['pharmacy_count'])
        if now<self.retry_until:
            return 'Nöbetçi eczane API geçici kota sınırında; daha sonra tekrar deneyin.'
        params={'country':'TR','city':city}
        if district:
            params['district']=district
        try:
            async with self.bot.session.get(URL,params=params,headers={'X-API-Key':c['pharmacy_api_key']},
                                            timeout=aiohttp.ClientTimeout(total=12),allow_redirects=False) as response:
                if response.status in (401,403):
                    return self.failure('API anahtarı yetkisiz','Nöbetçi eczane API anahtarı geçersiz veya yetkisiz.')
                if response.status==429:
                    retry=response.headers.get('Retry-After','60')
                    try:
                        delay=int(retry)
                    except (TypeError,ValueError):
                        try:
                            delay=(parsedate_to_datetime(retry)-self.now()).total_seconds()
                        except (TypeError,ValueError,OverflowError):
                            delay=60
                    self.retry_until=time.monotonic()+max(1,delay)
                    return self.failure('API kota sınırı','Nöbetçi eczane API kota sınırına ulaştı; daha sonra deneyin.')
                if response.status==422:
                    return self.failure('İl/ilçe geçersiz','İl/ilçe doğrulanamadı; il ve ilçe adını birlikte yazın.')
                if response.status!=200:
                    return self.failure(f'API HTTP {response.status}','Güncel nöbetçi eczane bilgisi alınamadı; eczacı odasından teyit edin.')
                chunks=bytearray()
                async for chunk in response.content.iter_chunked(16384):
                    chunks.extend(chunk)
                    if len(chunks)>2*1024*1024:
                        raise ValueError('size')
                body=json.loads(chunks)
            if duty_day(self.now())!=expected:
                raise ValueError('rollover')
            rows=parse(body,city,district,expected)
            if c is not self.bot.cfg:
                return 'Eczane ayarı değişti; yeniden sorgulayın.'
            self.cache[cachekey]=(time.monotonic(),rows)
            self.cache.move_to_end(cachekey)
            while len(self.cache)>64:
                self.cache.popitem(last=False)
            self.last_success=self.now().strftime('%d.%m.%Y %H:%M:%S')
            self.status='Veri alındı' if rows else 'Kayıt bulunamadı'
            return render(city,district,expected,rows,c['pharmacy_count'])
        except (aiohttp.ClientError,TimeoutError,ValueError,TypeError,KeyError,OverflowError):
            return self.failure('Güncel veri doğrulanamadı','Güncel nöbetçi eczane bilgisi doğrulanamadı; eczacı odasından teyit edin.')
