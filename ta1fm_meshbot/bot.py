"""TA1FM MeshBot: HA event bus -> information services -> Mesh UI action."""
import asyncio
from collections import deque, OrderedDict
from datetime import datetime, timezone, timedelta
import json
import math
import xml.etree.ElementTree as ET
import logging
import os
from pathlib import Path
import re
import time
import uuid
from email.utils import parsedate_to_datetime
from html import unescape
from version import VERSION
from ai_task_bridge import AITaskBridge, validate_ai, ai_question
from pharmacy import DEFAULTS as PHARMACY_DEFAULTS, PharmacyService, validate as validate_pharmacy, is_query as pharmacy_query, duty_day
from aprs_bridge import Bridge, CALL, calls
from quake_objects import QuakeObjects
from telegram_bridge import TelegramBridge, TOKEN, CHAT, tg_users
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web

BASE = Path(__file__).resolve().parent
DATA = Path(os.getenv('MESHBOT_DATA', '/data'))
CITIES = json.loads((BASE / 'cities.json').read_text())
TZ = ZoneInfo('Europe/Istanbul')
EVENT = 'meshtastic_ui_message_received'
MAX_BYTES = 200
BRAND = 'MeshBot'

DEFAULT = dict(enabled=False, prefix='/testbot', channels='0,1,2',
               scope='dm', reply='dm', cooldown=30, tx_gap=10, cache_minutes=10,
               default_city='59', allow_mqtt=False, weather=True, market=True, earthquake=True,
               market_usd=True, market_eur=True, market_gbp=True, market_gold=True, market_ounce=True, market_silver=True,
               quake_min=2.5, quake_count=3, quake_alert=False, alert_min=4.5, alert_channel='2', alert_entry='',
               quake_object_enabled=False, quake_object_min=3.0, quake_object_hours=24,
               quake_object_repeat=30, quake_object_poll=60, quake_object_max=20, quake_object_kill=True,
               quake_object_lat_min=34.0, quake_object_lat_max=43.5, quake_object_lon_min=24.0, quake_object_lon_max=47.0,
               auto_weather=False, auto_weather_city='59', auto_weather_minutes=60,
               auto_weather_channel='2', auto_weather_entry='', news=False, news_source='trt_gundem',
               news_count=2, news_cache_minutes=15, scheduled_enabled=False, scheduled_messages=[],
               aprs_enabled=False, aprs_out=True, aprs_in=True, aprs_ack=True, aprs_call="", aprs_pass="",
               aprs_host="euro.aprs2.net", aprs_port=14580, aprs_channels="2", aprs_entry="",
               aprs_access="allow", aprs_allow="", aprs_block="", aprs_cooldown=60,
               tg_enabled=False,tg_out=True,tg_in=False,tg_token="",tg_chat="",tg_channels="2",tg_tx_channel="2",
               tg_entry="",tg_signal=True,tg_botmsg=True,tg_mqtt=True,tg_mode="all",tg_users="",tg_cooldown=30,
               ai_enabled=False, ai_entity="ai_task.google_ai_task", ai_nodes="", ai_access="allow", ai_banned="", ai_daily_limit=20, ai_cooldown=60,
               ai_prefix='/ai', ai_channels='0,1,2', ai_scope='dm', ai_reply='dm', ai_legacy=True, ai_market_enabled=True, **PHARMACY_DEFAULTS)
NEWS_FEEDS = {
    'trt_gundem': ('TRT Haber', 'https://www.trthaber.com/gundem_articles.rss'),
    'trt_son': ('TRT Haber', 'https://www.trthaber.com/sondakika_articles.rss'),
    'trt_dunya': ('TRT Haber', 'https://www.trthaber.com/dunya_articles.rss'),
    'ntv': ('NTV', 'https://www.ntv.com.tr/gundem.rss'),
}
HELP = 'MeshBot | Komutlar\n{p} ping\n{p} hava il plakası\n{p} yarin il plakası\n{p} piyasa\n{p} deprem\n{p} sistem\n{p} yardim'
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')


def normal(s):
    return s.casefold().translate(str.maketrans('ıİçğöşü', 'iicgosu')).replace('\u0307', '')


def city_id(s):
    if re.fullmatch(r'[0-9]{1,2}', s):
        k = s.zfill(2)
        return k if k in CITIES else None
    return next((k for k, v in CITIES.items() if normal(v['name']) == normal(s)), None)


def news_query(question):
    q=' '.join(re.findall(r'[a-z0-9]+',normal(question)))
    return bool(re.fullmatch(
        r'(?:(?:bana|lutfen|turkiye|turkiyede|turkiyenin|bugun|bugunku|gunun|simdi|su an|en|yeni|son dakika|son|guncel|onemli|one cikan|baslica|sicak|gundemdeki|gundemden|gundem) )*'
        r'(?:haber(?:ler(?:i|ini|den)?|leriyle)?(?: basliklar(?:i|ini))?|gundem(?:i|de)?|mansetler(?:i)?|son dakika|basliklari)'
        r'(?: (?:ne|var|oldu|nedir|neler|nelerdir|nelerden|olsun|mi|mu|ver|sirala|listele|oku|getir|goster|ozetle|aktar|soyle|yaz|paylas|bilgi|misin|musun|verir|soyler|verebilir|ozetler|lutfen))*',q))


def recent_quakes(question):
    q=' '.join(re.findall(r'[a-z0-9]+', normal(question)))
    if not re.search(r'\b(?:deprem|depremler|depremleri|depremleriyle|depremi|sarsinti|sarsintilar)\b',q):
        return False
    if re.search(r'\b(?:neden|nasil|onlem|korunma|olacak|olur|tahmin|risk|yarin|bekleniyor|cantasi|nedir deprem|gecmis|tarihi)\b',q):
        return False
    return bool(re.fullmatch(r'(?:afad )?(?:deprem|depremler|deprem bilgisi|deprem durumu|sarsinti)',q)
                or re.search(r'\b(?:son depremler|son deprem|en son|son dakika|yakin zamanda|az once|biraz once|simdi|guncel|oldu mu|olduysa|var mi|nerede oldu|kac buyuklugunde oldu|listele|son sarsintilar)\b',q))


def weather_query(question):
    """None: general question. Empty: weather request outside supported cities/dates."""
    q = re.sub(r"['’]", "", normal(question))
    q = ' '.join(re.findall(r'[a-z0-9]+',q))
    if not re.search(r'\b(hava|havasi|havadurumu|sicaklik|sicakligi|yagmur|yagis|kar yagacak|kac derece)\b',q):
        return None
    if re.search(r'\b(neden|nedir ki|nasil olusur|nasil calisir|nasil yapilir|basinci nedir|hava kuvvetleri|hava alani|hava kirliligi|hava basinci|hava filtresi|hava durumu nedir tam olarak)\b',q):
        return None
    tomorrow='yarin' in q.split()
    if re.search(r'\b(hafta|haftalik|gunluk|dun|obur|pazartesi|sali|carsamba|persembe|cuma|cumartesi|pazar)\b',q):
        return ''
    loc=[]
    words=set('hava havasi havadurumu durumu durumunu durum tahmin tahmini tahminini sicaklik sicakligi yagmur yagis kar var belirtir bilgisi bilgisini bildirir bildir getir ogrenebilir miyim bugunun yarinin mi mu yagacak yagar yagiyor bugun bugunku yarin yarinki simdi su an anda anlik guncel nasil nasildir olacak olur kac derece derecedir nedir ne kadar icin bana soyler misin soyle verir ver goster lutfen ilinde ili de da te ta'.split())
    for w in q.split():
        if w in words: continue
        k=city_id(w)
        if not k:
            k=next((code for code,c in CITIES.items() if w in [normal(c['name'])+suffix for suffix in ('da','de','ta','te','in','un','nin','nun')]),None)
        if not k:
            return '' if re.search(r'\b(hava durumu|havadurumu|hava nasil|kac derece|hava tahmini|yagmur var|hava yarin|hava bugun)\b',q) else None
        loc.append(k)
    if len(loc)>1: return ''
    return ('yarin' if tomorrow else 'hava')+(' '+loc[0] if loc else '')


def byte_len(s):
    return len(s.encode('utf-8'))


def limited(s, budget=MAX_BYTES):
    s=str(s)
    if byte_len(s)<=budget: return s
    if budget<3: return ''
    return s.encode('utf-8')[:budget-3].decode('utf-8','ignore').rstrip()+'...'


def branded(s):
    s=str(s)
    if not s.startswith(BRAND+' | ') and not s.startswith(BRAND+'\n'):
        s=BRAND+'\n'+s
    return limited(s)


def weather_label(code):
    if code in (0, 1): return 'Açık' if code == 0 else 'Az bulutlu'
    if code in (2, 3): return 'Parçalı bulutlu' if code == 2 else 'Kapalı'
    if code in (45, 48): return 'Sisli'
    if code in (51, 53, 55, 56, 57): return 'Çisenti'
    if code in (61, 63, 65, 66, 67): return 'Yağmurlu'
    if code in (71, 73, 75, 77, 85, 86): return 'Karlı'
    if code in (80, 81, 82): return 'Sağanak'
    if code in (95, 96, 99): return 'Gök gürültülü'
    return 'Bilinmiyor'


def direction(deg):
    return ['Yıldız','Poyraz','Gündoğusu','Keşişleme','Kıble','Lodos','Günbatısı','Karayel'][int((float(deg)+22.5)//45)%8]


def current_weather(name, c):
    def num(key, decimals=0):
        v=c.get(key)
        return f'{v:.{decimals}f}'.replace('.', ',') if type(v) in (int,float) and math.isfinite(v) else 'YOK'
    stamp=datetime.fromisoformat(c['time']).strftime('%H:%M')
    interval=c.get('interval')
    period=f'{interval//60} dk' if type(interval) is int and interval>0 and interval%60==0 else (f'{interval} sn' if type(interval) is int and interval>0 else 'aralık ?')
    deg=c.get('wind_direction_10m'); speed=c.get('wind_speed_10m')
    wind_dir='Sakin' if type(speed) in (int,float) and speed==0 else direction(deg) if type(deg) in (int,float) and math.isfinite(deg) else 'YOK'
    title=f'{BRAND} | {name} hava · {stamp}'
    lines=[title, f"Sıcaklık: {num('temperature_2m',1)} °C", f"Hissedilen: {num('apparent_temperature',1)} °C", f"Nem: %{num('relative_humidity_2m')}", f"Basınç: {num('pressure_msl')} hPa", f"Bulutluluk: %{num('cloud_cover')}", f"Rüzgâr: {num('wind_speed_10m',1)} km/sa", f'Yön: {wind_dir}', f"Yağış ({period}): {num('precipitation',2)} mm", 'Model tahmini']
    msg='\n'.join(lines)
    if len(msg.encode('utf-8'))>200:
        lines[0]=f'{BRAND} | {name} · {stamp}'
        lines[4]=lines[4].replace('Basınç:', 'Bsnç:')
        lines[5]=lines[5].replace('Bulutluluk:', 'Bulut:')
        msg='\n'.join(lines)
    if len(msg.encode('utf-8'))>200:
        # Keep every field in ordinary extreme weather without truncating rain or provenance.
        msg='\n'.join([f'{BRAND} | {name} · {stamp}',f"Sıc: {num('temperature_2m',1)}°C / Hissed: {num('apparent_temperature',1)}°C",f"Nem %{num('relative_humidity_2m')} | Bulut %{num('cloud_cover')}",f"Basınç {num('pressure_msl')} hPa",f"Rüzgâr {num('wind_speed_10m',1)} km/sa {wind_dir}",f"Yağış ({period}) {num('precipitation',2)} mm",'Model tahmini'])
    return limited(msg)


def channel_list(value):
    """Preserve requested order, deduplicate, and migrate legacy integer values."""
    text=str(value).strip()
    if not re.fullmatch(r'[0-7](?:\s*,\s*[0-7])*',text):
        raise ValueError('TX kanalları 0,1,2 biçiminde olmalı (0–7).')
    return ','.join(dict.fromkeys(x.strip() for x in text.split(',')))


def validate(obj):
    s = dict(DEFAULT)
    for k in ('enabled','allow_mqtt','weather','market','earthquake','market_usd','market_eur','market_gbp','market_gold','market_ounce','market_silver','quake_alert','quake_object_enabled','quake_object_kill','auto_weather','news','scheduled_enabled','aprs_enabled','aprs_out','aprs_in','aprs_ack','tg_enabled','tg_out','tg_in','tg_signal','tg_botmsg','tg_mqtt'):
        if k in obj:
            if type(obj[k]) is not bool: raise ValueError(k)
            s[k] = obj[k]
    prefix = str(obj.get('prefix', s['prefix'])).strip().lower()
    if not re.fullmatch(r'/[a-z0-9]{1,12}', prefix): raise ValueError('Komut öneki /bot biçiminde olmalı.')
    s['prefix'] = prefix
    channels = str(obj.get('channels', s['channels'])).strip()
    if not re.fullmatch(r'[0-7](?:\s*,\s*[0-7])*', channels): raise ValueError('Kanallar 0,1,2 biçiminde olmalı.')
    s['channels'] = ','.join(sorted(set(x.strip() for x in channels.split(','))))
    for k, choices in [('scope',('both','dm','channel')),('reply',('dm','same'))]:
        if obj.get(k,s[k]) not in choices: raise ValueError(k)
        s[k] = obj.get(k,s[k])
    for k, lo, hi in [('cooldown',10,3600),('tx_gap',5,120),('cache_minutes',1,60)]:
        n = int(obj.get(k,s[k]))
        if not lo <= n <= hi: raise ValueError(f'{k}: {lo}-{hi}')
        s[k] = n
    for k,lo,hi in [('quake_min',2,8),('alert_min',2,9),('quake_object_min',2,9),('quake_object_lat_min',34,43.5),('quake_object_lat_max',34,43.5),('quake_object_lon_min',24,47),('quake_object_lon_max',24,47)]:
        n=float(obj.get(k,s[k]))
        if not math.isfinite(n) or not lo<=n<=hi: raise ValueError(f'{k}: {lo}-{hi}')
        s[k]=n
    for k,lo,hi in [('quake_count',1,3),('news_cache_minutes',1,60),('quake_object_hours',1,168),('quake_object_repeat',5,1440),('quake_object_poll',60,3600),('quake_object_max',1,50)]:
        n=int(obj.get(k,s[k]))
        if not lo<=n<=hi: raise ValueError(k)
        s[k]=n
    if s['quake_object_lat_min']>=s['quake_object_lat_max'] or s['quake_object_lon_min']>=s['quake_object_lon_max']:
        raise ValueError('APRS deprem bölgesi koordinatları geçersiz.')
    if s['quake_object_enabled'] and (not s['aprs_enabled'] or not s['earthquake']):
        raise ValueError('Deprem objeleri için APRS bağlantısı ve deprem servisi açık olmalı.')
    s['alert_channel']=channel_list(obj.get('alert_channel',s['alert_channel']))
    s['alert_entry']=str(obj.get('alert_entry','')).strip()
    if len(s['alert_entry'])>100: raise ValueError('Radyo ID çok uzun')
    if s['quake_alert'] and (not s['earthquake'] or not set(s['alert_channel'].split(',')).issubset(s['channels'].split(','))):
        raise ValueError('Deprem bildirimi için servis açık ve TX kanalı izinli olmalı.')
    c = city_id(str(obj.get('default_city',s['default_city'])))
    if not c: raise ValueError('Geçersiz varsayılan il.')
    s['default_city'] = c
    plate=str(obj.get('auto_weather_city',s['auto_weather_city'])).strip()
    if not re.fullmatch(r'[0-9]{1,2}',plate) or not city_id(plate):
        raise ValueError('Otomatik hava: 01-81 arasında il plakası girin.')
    s['auto_weather_city']=city_id(plate)
    for k,lo,hi in [('auto_weather_minutes',1,1440)]:
        n=float(obj.get(k,s[k]))
        if not math.isfinite(n) or not n.is_integer() or not lo<=n<=hi:
            raise ValueError(f'{k}: {lo}-{hi} arasında tam sayı olmalı.')
        s[k]=int(n)
    s['auto_weather_channel']=channel_list(obj.get('auto_weather_channel',s['auto_weather_channel']))
    s['auto_weather_entry']=str(obj.get('auto_weather_entry',s['auto_weather_entry'])).strip()
    if len(s['auto_weather_entry'])>100: raise ValueError('Hava bildirimi radyo ID çok uzun.')
    if s['auto_weather'] and (not s['weather'] or not set(s['auto_weather_channel'].split(',')).issubset(s['channels'].split(','))):
        raise ValueError('Otomatik hava için hava servisi açık ve TX kanalı izinli olmalı.')
    s['news_count']=min(2,max(1,int(obj.get('news_count',2))))
    s['news_source']=obj.get('news_source',s['news_source'])
    if s['news_source'] not in NEWS_FEEDS: raise ValueError('Geçersiz haber kaynağı.')
    rows=obj.get('scheduled_messages',[])
    if not isinstance(rows,list) or len(rows)>20: raise ValueError('En fazla 20 zamanlanmış mesaj.')
    s['scheduled_messages']=[]; ids=set()
    for row in rows:
        if not isinstance(row,dict): raise ValueError('Geçersiz zamanlanmış mesaj.')
        ident=row.get('id') or uuid.uuid4().hex
        if not isinstance(ident,str) or not re.fullmatch(r'[a-f0-9]{32}',ident) or ident in ids: raise ValueError('Geçersiz/tekrar mesaj ID.')
        ids.add(ident)
        active=row.get('active',False)
        if type(active) is not bool: raise ValueError('Mesaj etkinlik ayarı geçersiz.')
        at=row.get('time','')
        if not isinstance(at,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',at): raise ValueError('Yayın saati SS:DD biçiminde olmalı.')
        channels=channel_list(row.get('channels','2'))
        days=row.get('days',list(range(7)))
        if not isinstance(days,list) or not days or any(type(x) is not int or not 0<=x<=6 for x in days): raise ValueError('En az bir geçerli gün seçin.')
        message=row.get('message','')
        if not isinstance(message,str) or not message.strip() or byte_len('MeshBot\n'+message.strip())>MAX_BYTES: raise ValueError('Zamanlanmış mesaj boş olamaz; MeshBot başlığı dahil en fazla 200 bayt.')
        entry=str(row.get('entry','')).strip()
        if len(entry)>100: raise ValueError('Radyo ID çok uzun.')
        if s['scheduled_enabled'] and active and not set(channels.split(',')).issubset(s['channels'].split(',')): raise ValueError('Zamanlanmış mesaj TX kanalları izinli olmalı.')
        s['scheduled_messages'].append(dict(id=ident,active=active,time=at,channels=channels,days=sorted(set(days)),message=message.strip(),entry=entry))
    for k in ('aprs_allow','aprs_block'):
        s[k]=calls(obj.get(k,s[k]))
        if any(not CALL.fullmatch(x) for x in s[k].split(',') if x) or len(s[k])>1500: raise ValueError('APRS çağrı listesi geçersiz.')
    s['aprs_call']=str(obj.get('aprs_call',s['aprs_call'])).strip().upper()
    s['aprs_pass']=str(obj.get('aprs_pass',s['aprs_pass'])).strip()
    s['aprs_host']=str(obj.get('aprs_host',s['aprs_host'])).strip()
    s['aprs_port']=int(obj.get('aprs_port',s['aprs_port']))
    s['aprs_cooldown']=int(obj.get('aprs_cooldown',s['aprs_cooldown']))
    s['aprs_access']=obj.get('aprs_access',s['aprs_access'])
    s['aprs_channels']=channel_list(obj.get('aprs_channels',s['aprs_channels']))
    s['aprs_entry']=str(obj.get('aprs_entry',s['aprs_entry'])).strip()
    if not re.fullmatch(r'[a-zA-Z0-9.-]{1,253}',s['aprs_host']) or not 1<=s['aprs_port']<=65535 or not 10<=s['aprs_cooldown']<=3600 or len(s['aprs_entry'])>100 or s['aprs_access'] not in ('public','allow'): raise ValueError('APRS ayarları geçersiz.')
    if s['aprs_enabled'] and s['prefix']=='/aprs': raise ValueError('Bilgi komut öneki /aprs olamaz (köprü açık).')
    if s['aprs_enabled']:
        if not CALL.fullmatch(s['aprs_call']): raise ValueError('APRS çağrı işareti eksik veya geçersiz.')
        if not re.fullmatch(r'[0-9]{1,5}',s['aprs_pass']): raise ValueError('APRS-IS passcode eksik veya geçersiz.')
        if not set(s['aprs_channels'].split(',')).issubset(s['channels'].split(',')): raise ValueError('APRS kanalları genel izinli listede olmalı.')
    s['tg_token']=str(obj.get('tg_token',s['tg_token'])).strip()
    s['tg_chat']=str(obj.get('tg_chat',s['tg_chat'])).strip()
    s['tg_channels']=channel_list(obj.get('tg_channels',s['tg_channels']))
    s['tg_tx_channel']=str(obj.get('tg_tx_channel',s['tg_tx_channel'])).strip()
    s['tg_entry']=str(obj.get('tg_entry',s['tg_entry'])).strip()
    s['tg_mode']=obj.get('tg_mode',s['tg_mode'])
    s['tg_users']=tg_users(obj.get('tg_users',s['tg_users']))
    s['tg_cooldown']=int(obj.get('tg_cooldown',s['tg_cooldown']))
    if (s['tg_token'] and not TOKEN.fullmatch(s['tg_token'])) or (s['tg_chat'] and not CHAT.fullmatch(s['tg_chat'])) or not re.fullmatch(r'[0-7]',s['tg_tx_channel']) or len(s['tg_entry'])>100 or s['tg_mode'] not in ('all','command') or not 10<=s['tg_cooldown']<=3600:
        raise ValueError('Telegram ayarları geçersiz.')
    if s['tg_enabled']:
        if not s['tg_token'] or not s['tg_chat']: raise ValueError('Telegram için ayrı bot token ve sohbet ID gerekli.')
        if s['tg_out'] and not set(s['tg_channels'].split(',')).issubset(s['channels'].split(',')): raise ValueError('Telegram takip kanalları genel izinli listede olmalı.')
        if s['tg_in'] and s['tg_tx_channel'] not in s['channels'].split(','): raise ValueError('Telegram TX kanalı genel izinli listede olmalı.')
    validate_ai(s,obj)
    validate_pharmacy(s,obj,city_id)
    return s


class Bot:
    pharmacy_query = staticmethod(pharmacy_query)
    news_query = staticmethod(news_query)
    recent_quakes = staticmethod(recent_quakes)
    weather_query = staticmethod(weather_query)
    def __init__(self, session, token):
        self.session, self.token = session, token
        self.headers = {'Authorization': f'Bearer {token}'}
        self.cfg = dict(DEFAULT)
        self.logs = deque(maxlen=150)
        self.stats = dict(rx=0, tx=0, errors=0, dropped=0, cache_hits=0)
        self.queue = asyncio.Queue(maxsize=12)
        self.seen, self.last_user, self.cache = OrderedDict(), OrderedDict(), {}
        self.connected = False
        self.current = None
        self.phase = ""
        self.pending = {}
        self.seq = 0
        self.alert_seen = set()
        self.alert_generation = -1
        self.alert_revision = 0
        self.alert_since = None
        self.last_alert_error = 0
        self.service_cache = {}
        self.quake_lock = asyncio.Lock()
        self.started = time.monotonic()
        self.last_tx = 0
        self.generation = 0
        self.weather_next = None
        self.bridge=Bridge(self)
        self.telegram=TelegramBridge(self)
        DATA.mkdir(parents=True,exist_ok=True)
        self.schedule_done={}
        self.schedule_store_ok=True
        try:
            if (DATA/'schedule_done.json').exists():
                self.schedule_done=json.loads((DATA/'schedule_done.json').read_text())
                if not isinstance(self.schedule_done,dict): raise ValueError('ledger')
        except Exception:
            self.schedule_store_ok=False
            self.log('ZAMAN','Gönderim kaydı okunamadı; tekrar yayın riskine karşı zamanlanmış TX durduruldu.')
        try:
            if (DATA/'settings.json').exists():
                saved=json.loads((DATA/'settings.json').read_text())
                # BETA3 accepted query thresholds below 2. Preserve the other settings.
                old_min=float(saved.get('quake_min',DEFAULT['quake_min']))
                if math.isfinite(old_min) and 0<=old_min<2:
                    saved['quake_min']=2.0
                    self.log('AYAR','Eski deprem sorgu eşiği 2.0 olarak yükseltildi.')
                self.cfg = validate(saved)
        except Exception:
            self.cfg['enabled']=False
            self.log('AYAR', 'Ayarlar okunamadı; güvenlik için bot kapalı.')

        self.quake_objects=QuakeObjects(self,DATA/'quake_objects.json')
        self.ai=AITaskBridge(self,DATA/'ai_quota.json')
        self.pharmacy=PharmacyService(self,CITIES)

    def log(self, kind, msg):
        line = f"{datetime.now(TZ):%H:%M:%S} [{kind}] {msg}"
        self.logs.append(line)
        logging.info('[%s] %s', kind, msg)

    def set_cfg(self, obj, restore=False):
        obj=dict(obj) if restore else {k:v for k,v in obj.items() if k not in ('aprs_pass','tg_token','pharmacy_api_key') or v}
        if obj.pop('tg_clear_token',False) is True:
            obj.update(tg_token='',tg_enabled=False)
        if obj.pop('pharmacy_clear_key',False) is True:
            obj.update(pharmacy_api_key='',pharmacy_enabled=False)
        new = validate({**self.cfg, **obj})
        p = DATA/'settings.tmp'
        p.write_text(json.dumps(new, ensure_ascii=False, indent=2))
        p.replace(DATA/'settings.json')
        old = self.cfg
        self.cfg = new
        if any(old[k]!=new[k] for k in PHARMACY_DEFAULTS): self.pharmacy.reset()
        if old['aprs_ack'] and not new['aprs_ack']: self.bridge.pending.clear()
        if new == old:
            self.log('AYAR','Ayarlar kaydedildi; zamanlama ve kuyruk değişmedi.')
            return
        # A changed interval or activation starts a new schedule. Editing other
        # settings (including destination/city) does not postpone the next report.
        old_active=old['enabled'] and old['weather'] and old['auto_weather']
        new_active=new['enabled'] and new['weather'] and new['auto_weather']
        if not new_active:
            self.weather_next=None
        elif not old_active or old['auto_weather_minutes']!=new['auto_weather_minutes']:
            self.weather_next=time.monotonic()+new['auto_weather_minutes']*60
        if any(old[k]!=new[k] for k in ('enabled','earthquake','quake_alert','alert_min','alert_channel','alert_entry')):
            self.alert_revision+=1
        self.service_cache.clear()
        self.clear_queue()
        self.log('AYAR','Ayarlar kaydedildi; değişen ayarlar için eski kuyruk iptal edildi.')

    def restore_cfg(self, obj):
        if not isinstance(obj,dict) or not {'prefix','channels'}.issubset(obj):
            raise ValueError('Geçersiz MeshBot ayar yedeği.')
        merged={**self.cfg, **{k:v for k,v in obj.items() if k in DEFAULT}}
        warnings=[]
        if 'ai_access' not in obj:
            merged.update(ai_access='allow',ai_banned='')
        if 'ai_scope' not in obj:
            merged.update(ai_scope='dm',ai_reply='dm',ai_channels=obj['channels'],
                          ai_prefix='/ask' if obj['prefix']=='/ai' else '/ai',ai_legacy=True,ai_market_enabled=True)
        if 'ai_enabled' not in obj:
            merged.update(ai_enabled=False,ai_nodes='')
        if merged['aprs_enabled'] is True and not merged.get('aprs_pass'):
            merged['aprs_enabled']=False
            merged['quake_object_enabled']=False
            warnings.append('APRS passcode eksik; köprü kapalı. Bilgiyi girip yeniden etkinleştirin.')
        if merged['tg_enabled'] is True and not merged.get('tg_token'):
            merged['tg_enabled']=False
            warnings.append('Telegram token eksik; köprü kapalı. Bilgiyi girip yeniden etkinleştirin.')
        if merged['pharmacy_enabled'] is True and not merged.get('pharmacy_api_key'):
            merged['pharmacy_enabled']=False
            warnings.append('MEDPOV anahtarı eksik; eczane servisi kapalı. Anahtarı girip yeniden etkinleştirin.')
        self.set_cfg(merged,restore=True)
        return warnings

    def clear_queue(self):
        self.generation += 1
        while not self.queue.empty():
            self.queue.get_nowait(); self.queue.task_done()
        for item in self.pending.values():
            d=item[1]
            if d.get('type')=='bridge_in': self.bridge.seen.pop(d['aprs_key'],None)
        self.pending.clear()

    def drop(self, reason):
        self.stats['dropped'] += 1
        self.log('ATLA', reason)

    def enqueue(self,d,q,now):
        self.seq += 1
        item=(self.generation,dict(d),q,now,self.seq)
        self.pending[self.seq]=item
        self.queue.put_nowait(item)

    def enqueue_channels(self,d,q,now,channels):
        count=0
        for ch in channels.split(','):
            if ch not in self.cfg['channels'].split(','):
                self.drop(f'{q}: CH{ch} izinli değil'); continue
            if self.queue.full():
                self.drop(f'{q}: CH{ch} kuyruk dolu'); continue
            self.enqueue({**d,'channel':int(ch)},q,now); count+=1
        return count

    def accept(self, d):
        cfg = self.cfg
        if not cfg['enabled'] or not isinstance(d,dict): return
        msg = d.get('message')
        if not isinstance(msg,str): return
        parts = msg.strip().split(maxsplit=1)
        if not parts: return
        is_aprs=parts[0].lower()=='/aprs'
        question=ai_question(msg,cfg)
        if is_aprs and not (cfg['aprs_enabled'] and cfg['aprs_out']): return
        if not is_aprs and question is None and parts[0].lower()!=cfg['prefix']: return
        sender, entry = d.get('from'), d.get('config_entry_id')
        channel, kind = d.get('channel'), d.get('type')
        if not isinstance(sender,str) or not re.fullmatch(r'![0-9a-fA-F]{8}',sender): return
        if not isinstance(entry,str) or not entry or type(channel) is not int or not 0<=channel<=7: return
        if kind not in ('channel','dm') or (question is None and cfg['scope'] not in ('both',kind)):
            self.drop(f'{sender}: mesaj türü kapalı'); return
        if question is None and (str(channel) not in cfg['channels'].split(',') or (d.get('via_mqtt') and not cfg['allow_mqtt'])):
            self.drop(f'{sender}: CH{channel} veya MQTT izinli değil'); return
        if is_aprs and str(channel) not in cfg['aprs_channels'].split(','): return
        now = time.monotonic()
        key = (entry,sender,d.get('message_id'))
        if key[-1] is not None:
            if key in self.seen:
                self.drop(f"{sender}: tekrarlanan paket"); return
            self.seen[key] = now
            while len(self.seen)>1024: self.seen.popitem(last=False)
        self.stats['rx'] += 1
        if question is not None:
            self.ai.submit(d, question, now)
            return
        left=cfg['cooldown']-(now-self.last_user.get(sender,-1e9))
        if left>0:
            self.drop(f'{sender}: kullanıcı koruması {math.ceil(left)} sn'); return
        if self.queue.full():
            self.drop(f'{sender}: kuyruk dolu'); return
        self.last_user[sender] = now; self.last_user.move_to_end(sender)
        while len(self.last_user)>1024: self.last_user.popitem(last=False)
        self.enqueue({**d,'bridge_out':is_aprs},parts[1] if len(parts)>1 else ('' if is_aprs else 'yardim'),now)
        self.log('RX', f"{sender} CH{channel} {'MQTT' if d.get('via_mqtt') else 'RF/yerel'}: {msg[:120]!r}")

    async def forecast(self,k):
        old = self.cache.get(k)
        if old and time.monotonic()-old[0]<self.cfg['cache_minutes']*60:
            self.stats['cache_hits'] += 1; return old[1]
        c=CITIES[k]
        params=dict(latitude=c['lat'],longitude=c['lon'],timezone='Europe/Istanbul',forecast_days=2,
                    current='temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m,pressure_msl,cloud_cover,precipitation',
                    daily='weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max')
        async with self.session.get('https://api.open-meteo.com/v1/forecast',params=params,timeout=aiohttp.ClientTimeout(total=12)) as r:
            r.raise_for_status(); result=await r.json()
        self.cache[k]=(time.monotonic(),result)
        return result

    async def answer(self, query, packet=None):
        parts=query.strip().split(maxsplit=1); cmd=normal(parts[0]) if parts else 'yardim'
        p=self.cfg['prefix']
        if cmd=='ping':
            d=packet or {}
            def metric(k,unit):
                v=d.get(k)
                return f'{v:g} {unit}' if type(v) in (int,float) and math.isfinite(v) else 'N/A'
            return f"MeshBot | PONG! AKTIF.\nRSSI: {metric('rssi','dBm')}\nSNR: {metric('snr','dB')}\nHop: {metric('hops_away','').strip()} (RX)"
        if cmd=='piyasa': return await self.market_answer() if self.cfg['market'] else 'Piyasa servisi kapalı.'
        if cmd=='deprem': return await self.quake_answer() if self.cfg['earthquake'] else 'Deprem servisi kapalı.' 
        if cmd=='haber': return await self.news_answer() if self.cfg['news'] else 'Haber servisi kapalı.'
        if cmd=='yardim':
            if self.cfg['ai_enabled']:
                return f'MeshBot | Komutlar ({p})\nping, hava il plakası, yarin il plakası, piyasa, deprem, sistem, yardim'+(', haber' if self.cfg['news'] else '')+('; '+self.cfg['ai_prefix']+' soru')
            # Keep every command intact even with a long custom prefix.
            return HELP.format(p=p)+('\n'+p+' haber' if self.cfg['news'] else '') if byte_len(HELP.format(p=p)+('\n'+p+' haber' if self.cfg['news'] else ''))<=MAX_BYTES else f'MeshBot | Komutlar ({p})\nping, hava il plakası, yarin il plakası, piyasa, deprem, sistem, yardim'+(', haber' if self.cfg['news'] else '')
        if cmd=='sistem': return f"MeshBot | V{VERSION}\nHA: {'bağlı' if self.connected else 'kapalı'}\nSüre: {int((time.monotonic()-self.started)/60)} dk\nRX: {self.stats['rx']}\nTX: {self.stats['tx']}"
        if cmd not in ('hava','yarin'): return f'Bilinmeyen komut. {p} yardim'
        if not self.cfg['weather']: return 'Hava servisi kapalı.'
        k=city_id(parts[1].strip()) if len(parts)>1 else self.cfg['default_city']
        if not k: return f'Geçersiz il. Örnek: {p} hava 59 (01-81)'
        name=CITIES[k]['name']
        try:
            w=await self.forecast(k); c=w['current']; d=w['daily']
            if cmd=='yarin':
                return f"MeshBot | {name} yarın\nTarih: {d['time'][1]}\n{weather_label(d['weather_code'][1])}\nMin: {d['temperature_2m_min'][1]:.0f}°C\nMax: {d['temperature_2m_max'][1]:.0f}°C\nYağış olasılığı: %{d['precipitation_probability_max'][1]}\nOpen-Meteo"
            return current_weather(name,c)
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, TypeError, ValueError, IndexError) as ex:
            self.stats['errors']+=1; self.log('API',f'Hava sorgusu başarısız: {type(ex).__name__}')
            return f'{name}: Hava bilgisi şu an alınamadı. Daha sonra deneyin.'

    async def get_cached(self,key,url,ttl,params=None,xml=False):
        old=self.service_cache.get(key)
        if old and time.monotonic()-old[0]<ttl:
            self.stats['cache_hits']+=1; return old[1]
        async with self.session.get(url,params=params,timeout=aiohttp.ClientTimeout(total=12)) as r:
            r.raise_for_status()
            data=ET.fromstring(await r.read()) if xml else await r.json()
        self.service_cache[key]=(time.monotonic(),data)
        return data

    async def news_answer(self):
        cfg=self.cfg; source,url=NEWS_FEEDS[cfg['news_source']]
        try:
            key='news:'+cfg['news_source']; old=self.service_cache.get(key)
            if old and time.monotonic()-old[0]<cfg['news_cache_minutes']*60:
                self.stats['cache_hits']+=1; headlines=old[1]
            else:
                async with self.session.get(url,timeout=aiohttp.ClientTimeout(total=12),headers={'User-Agent':'TA1FM-MeshBot RSS reader'}) as r:
                    r.raise_for_status()
                    chunks=bytearray()
                    async for chunk in r.content.iter_chunked(16384):
                        chunks.extend(chunk)
                        if len(chunks)>1024*1024: raise ValueError('RSS çok büyük')
                root=ET.fromstring(chunks); found=[]; seen=set()
                for item in root.findall('.//item')[:100]:
                    title=' '.join(unescape(''.join(item.find('title').itertext()) if item.find('title') is not None else '').split())
                    if not title or title.casefold() in seen: continue
                    seen.add(title.casefold()); date=item.findtext('pubDate')
                    try:
                        stamp=parsedate_to_datetime(date)
                        if stamp.tzinfo is None: stamp=stamp.replace(tzinfo=timezone.utc)
                        stamp=stamp.timestamp()
                    except (ValueError,TypeError,OverflowError): stamp=0
                    found.append((stamp,title))
                if not found: raise ValueError('RSS başlık yok')
                headlines=[title for _,title in sorted(found,key=lambda x:x[0],reverse=True)]
                self.service_cache[key]=(time.monotonic(),headlines)
            header=f'MeshBot | {source}\nGündem'
            result=header
            for i,t in enumerate(headlines[:min(2,cfg['news_count'])]):
                line=f'\n{i+1}. {t}'
                if byte_len(result+line)<=MAX_BYTES: result+=line
                else: break
            if result==header:
                result=header+'\n1. '+limited(headlines[0],MAX_BYTES-byte_len(header+'\n1. '))
            return result
        except Exception as ex:
            self.stats['errors']+=1; self.log('API',f'RSS {source}: {type(ex).__name__}'); return 'Haber başlıkları şu an alınamadı.'

    async def market_answer(self, assets=None):
        # Quote requests respect existing market switches and never enable disabled assets.
        cfg=dict(self.cfg)
        if assets is not None:
            for key in ('market_usd','market_eur','market_gbp','market_gold','market_silver','market_ounce'):
                cfg[key] = cfg[key] and key in assets
            if not any(cfg[key] for key in assets):
                return 'İstenen piyasa kalemi kapalı.'

        async def fetch(key,url,xml=False):
            try: return await self.get_cached(key,url,300,xml=xml)
            except Exception as ex:
                self.stats['errors']+=1; self.log('API',f'{key}: {type(ex).__name__}'); return None
        fx,xau,xag=await asyncio.gather(
            fetch('TCMB','https://www.tcmb.gov.tr/kurlar/today.xml',True),
            fetch('XAU','https://api.gold-api.com/price/XAU') if cfg['market_gold'] or cfg['market_ounce'] else asyncio.sleep(0),
            fetch('XAG','https://api.gold-api.com/price/XAG') if cfg['market_silver'] else asyncio.sleep(0))
        def price(v):
            x=float(v)
            if not math.isfinite(x) or x<=0: raise ValueError('Fiyat geçersiz')
            return x
        rates={}; date='?'
        if fx is not None:
            try:
                dt=datetime.strptime(fx.attrib['Tarih'],'%d.%m.%Y').date()
                if not 0<=(datetime.now(TZ).date()-dt).days<=7: raise ValueError('Kur eski')
                date=dt.strftime('%d.%m')
                for cur in ('USD','EUR','GBP'):
                    try:
                        n=fx.find(f"Currency[@CurrencyCode='{cur}']")
                        rates[cur]=price(n.findtext('ForexSelling'))/price(n.findtext('Unit'))
                    except (ValueError,TypeError,AttributeError): pass
            except (ValueError,KeyError): pass
        def metal(obj):
            try:
                dt=datetime.fromisoformat(obj['updatedAt'].replace('Z','+00:00'))
                if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
                age=(datetime.now(timezone.utc)-dt).total_seconds()
                if not -300<=age<=72*3600: raise ValueError('Metal verisi eski')
                return price(obj['price']),dt.astimezone(TZ)
            except (ValueError,TypeError,KeyError,AttributeError): return None,None
        gold,gt=metal(xau); silver,st=metal(xag); usd=rates.get('USD')
        def fmt(v,n=2): return f'{v:.{n}f}'.replace('.', ',') if v is not None else 'YOK'
        lines=[]
        for key,label,cur in [('market_usd','Dolar','USD'),('market_eur','Euro','EUR'),('market_gbp','Sterlin','GBP')]:
            if cfg[key]: lines.append(f'{label}: {fmt(rates.get(cur))}')
        if cfg['market_gold']: lines.append(f'Altın/gr: ~{fmt(gold*usd/31.1034768 if gold and usd else None,0)}')
        if cfg['market_silver']: lines.append(f'Gümüş/gr: ~{fmt(silver*usd/31.1034768 if silver and usd else None)}')
        if cfg['market_ounce']: lines.append(f'Ons altın: ${fmt(gold,0)}')
        if not lines: return 'Piyasa: gösterilecek kalem seçilmedi.'
        stamps=[]
        if cfg['market_gold'] or cfg['market_ounce']: stamps.append('Au '+(gt.strftime('%d.%m %H:%M') if gt else 'YOK'))
        if cfg['market_silver']: stamps.append('Ag '+(st.strftime('%d.%m %H:%M') if st else 'YOK'))
        source=f'TCMB {date}' + (' / Gold-API '+ ' / '.join(stamps) if stamps else '')
        msg='\n'.join(['MeshBot | Piyasa (TL)',*lines,source])
        if byte_len(msg)>MAX_BYTES:
            msg='\n'.join(['MeshBot | Piyasa (TL)',*lines, f'TCMB {date}'+(' / Au/Ag: Gold-API' if stamps else ''), ' / '.join(stamps) if stamps else '']).rstrip()
        if byte_len(msg)>MAX_BYTES:
            msg=msg.replace('Sterlin:', 'GBP:').replace('Ons altın:', 'Ons:').replace('Gümüş/gr:', 'Ag/gr:').replace('Altın/gr:', 'Au/gr:')
        return limited(msg)

    async def quakes(self):
        async with self.quake_lock:
            raw=await self.get_cached(('AFAD',self.cfg['quake_min'],self.cfg['alert_min'],self.cfg['quake_object_min'] if self.cfg['quake_object_enabled'] else None),'https://servisnet.afad.gov.tr/apigateway/deprem/apiv2/event/filter',60,
                params=dict(minlat=34,maxlat=43.5,minlon=24,maxlon=47,minmag= min(self.cfg['quake_min'],self.cfg['alert_min'],self.cfg['quake_object_min'] if self.cfg['quake_object_enabled'] else 10),limit=100,orderby='timedesc',format='json'))
            if not isinstance(raw,list): raise ValueError('AFAD liste değil')
            out=[]; seen=set()
            for v in raw:
                try:
                    k=str(v['eventID']); mag=float(v['magnitude']); lat=float(v['latitude']); lon=float(v['longitude'])
                    dt=datetime.fromisoformat(v['date'].replace('Z','+00:00'))
                    if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
                    if k in seen or not (34<=lat<=43.5 and 24<=lon<=47 and 0<=mag<=10): continue
                    seen.add(k)
                    loc=' '.join(str(v.get('location') or 'Konum yok').split())
                    try:
                        depth=float(v.get('depth'))
                        if not math.isfinite(depth) or not 0<=depth<=1000: depth=None
                    except (ValueError,TypeError,OverflowError): depth=None
                    kind=str(v.get('type') or '').strip()
                    if not re.fullmatch(r'[A-Za-z0-9]{1,8}',kind): kind=''
                    out.append((k,mag,dt,loc,depth,kind,lat,lon))
                except (ValueError,TypeError,KeyError,AttributeError): continue
            if raw and not out: raise ValueError('AFAD geçerli kayıt yok')
            return sorted(out,key=lambda x:x[2],reverse=True)

    def quake_line(self,e):
        return f'{e[2].astimezone(TZ):%d.%m %H:%M} | M{e[1]:.1f}'

    def quake_message(self, rows, alert=False, title='MeshBot | AFAD son depremler'):
        # Keep every requested event's time and magnitude; shorten only location
        # strings when the actual UTF-8 packet budget makes it unavoidable.
        if alert:
            e=rows[0]
            depth=e[4]
            depth_text=(f'{depth:.2f}'.rstrip('0').rstrip('.')+' km') if depth is not None else 'YOK'
            title='🚨 AFAD DEPREM\n📍 '
            tail=f"\n📈 Büyüklük: {e[1]:.1f}"+(f' ({e[5]})' if e[5] else '')+f"\n⬇️ Derinlik: {depth_text}\n🕒 Saat: {e[2].astimezone(TZ):%H:%M:%S}"
            return title+limited(e[3],MAX_BYTES-byte_len(title+tail))+tail
        base=[self.quake_line(e) for e in rows]
        available=MAX_BYTES-byte_len(title)-sum(byte_len(x)+2 for x in base)
        sizes=[byte_len(e[3]) for e in rows]
        budgets=[0]*len(rows)
        while available>0 and any(b<n for b,n in zip(budgets,sizes)):
            for i,n in enumerate(sizes):
                if available<=0: break
                if budgets[i]<n: budgets[i]+=1; available-=1
        return '\n'.join([title]+[line+'\n'+limited(e[3],b) for line,e,b in zip(base,rows,budgets)])

    async def ai_quake_answer(self):
        if not self.cfg['earthquake']:
            return 'Deprem servisi kapalı.'
        try:
            records=await self.quakes()
            now=datetime.now(timezone.utc)
            minimum=self.cfg['quake_min']
            rows=[e for e in records if e[1]>=minimum and 0<=(now-e[2]).total_seconds()<=86400]
            label=f'AFAD TR ve çevresi | Son 24 sa M≥{minimum:g}'
            if not rows:
                return label+'\nAlınan listede eşleşen kayıt yok.'
            return self.quake_message(rows[:self.cfg['quake_count']],title='MeshBot | '+label)
        except Exception as ex:
            self.stats['errors']+=1
            self.log('API',f'AFAD: {type(ex).__name__}')
            return 'AFAD deprem bilgisi şu an alınamadı.'

    async def quake_answer(self):
        try:
            rows=[e for e in await self.quakes() if e[1]>=self.cfg['quake_min']]
            if not rows: return 'AFAD: seçili bölgede eşik üstü kayıt yok.'
            return self.quake_message(rows[:self.cfg['quake_count']])
        except Exception as ex:
            self.stats['errors']+=1; self.log('API',f'AFAD: {type(ex).__name__}'); return 'AFAD deprem bilgisi şu an alınamadı.'

    async def alert_loop(self):
        while True:
            cfg=self.cfg; gen=self.alert_revision
            if cfg['enabled'] and cfg['earthquake'] and cfg['quake_alert'] and self.connected:
                try:
                    rows=await self.quakes()
                    if gen==self.alert_revision and self.connected:
                        if self.alert_generation!=gen:
                            self.alert_seen={e[0] for e in rows}; self.alert_generation=gen
                            self.alert_since=datetime.now(timezone.utc)
                            self.log('DEPREM','Bildirim dinleme başladı; eski olaylar gönderilmeyecek.')
                        else:
                            for e in reversed(rows):
                                if e[0] in self.alert_seen: continue
                                self.alert_seen.add(e[0])
                                if e[1]<cfg['alert_min'] or e[2]<self.alert_since or (datetime.now(timezone.utc)-e[2]).total_seconds()>600: continue
                                self.enqueue_channels(dict(type='alert',config_entry_id=cfg['alert_entry'],message=self.quake_message([e],alert=True)), 'deprem bildirimi',time.monotonic(),cfg['alert_channel'])
                            if len(self.alert_seen)>4096: self.alert_seen={e[0] for e in rows}
                except Exception as ex:
                    if time.monotonic()-self.last_alert_error>300:
                        self.stats['errors']+=1; self.log('API',f'Deprem bildirimi: {type(ex).__name__}'); self.last_alert_error=time.monotonic()
            await asyncio.sleep(60 if cfg['quake_alert'] else 5)

    def weather_tick(self, now=None):
        """Schedule at most one periodic report; never catch up missed intervals."""
        now=time.monotonic() if now is None else now
        cfg=self.cfg
        if not (cfg['enabled'] and cfg['weather'] and cfg['auto_weather']):
            self.weather_next=None
            return
        if self.weather_next is None:
            self.weather_next=now+cfg['auto_weather_minutes']*60
            self.log('HAVA',f"Otomatik rapor: {CITIES[cfg['auto_weather_city']]['name']}, {cfg['auto_weather_minutes']} dk, CH{cfg['auto_weather_channel']}.")
            return
        if now<self.weather_next: return
        self.weather_next=now+cfg['auto_weather_minutes']*60
        if not self.connected:
            self.drop('Otomatik hava: HA bağlı değil; bu periyot atlandı.'); return
        if self.queue.full():
            self.drop('Otomatik hava: kuyruk dolu; bu periyot atlandı.'); return
        if (self.current and self.current[1]['type']=='weather_auto') or any(x[1]['type']=='weather_auto' for x in self.pending.values()):
            self.drop('Otomatik hava: önceki rapor bekliyor; bu periyot atlandı.'); return
        k=cfg['auto_weather_city']
        count=self.enqueue_channels(dict(type='weather_auto',config_entry_id=cfg['auto_weather_entry'],city=k,from_name='Otomatik hava',report={}),f"Hava raporu: {CITIES[k]['name']}",now,cfg['auto_weather_channel'])
        self.log('HAVA',f"{CITIES[k]['name']} otomatik raporu: {count} kanal kuyruğa alındı.")

    async def weather_loop(self):
        while True:
            self.weather_tick()
            await asyncio.sleep(1)

    def schedule_tick(self, now=None):
        cfg=self.cfg
        if not (cfg['enabled'] and cfg['scheduled_enabled'] and self.schedule_store_ok): return
        now=now or datetime.now(TZ); today=now.date().isoformat(); clock=now.strftime('%H:%M')
        for item in cfg['scheduled_messages']:
            if not item['active'] or now.weekday() not in item['days'] or clock!=item['time']: continue
            ident=item['id']
            if self.schedule_done.get(ident,'')>=today: continue
            # Persist attempt before enqueue. No replay on restart, even if TX fails.
            ledger={k:v for k,v in self.schedule_done.items() if isinstance(v,str) and v>=today}
            ledger[ident]=today
            try:
                p=DATA/'schedule_done.tmp'; p.write_text(json.dumps(ledger)); p.replace(DATA/'schedule_done.json')
                self.schedule_done=ledger
            except OSError:
                self.schedule_store_ok=False; self.stats['errors']+=1; self.log('ZAMAN','Gönderim kaydı yazılamadı; zamanlanmış TX durduruldu.'); return
            if not self.connected:
                self.drop('Zamanlanmış mesaj: HA bağlı değil; bu yayın atlandı.'); continue
            count=self.enqueue_channels(dict(type='scheduled',config_entry_id=item['entry'],message=item['message'],from_name='Zamanlanmış mesaj'),f"Planlı {clock}: {item['message'][:70]}",time.monotonic(),item['channels'])
            self.log('ZAMAN',f'{clock}: {count} kanal kuyruğa alındı.')

    async def schedule_loop(self):
        while True:
            self.schedule_tick()
            await asyncio.sleep(1)

    async def worker(self):
        while True:
            gen,d,q,received,seq = await self.queue.get()
            self.pending.pop(seq,None); self.current=(gen,d,q,received,seq); self.phase='İşleniyor'
            try:
                if gen!=self.generation or not self.cfg['enabled'] or time.monotonic()-received>120:
                    self.drop('İptal veya sorgu süresi doldu'); continue
                if d['type']=='weather_auto':
                    if not self.cfg['auto_weather'] or not self.cfg['weather'] or not self.connected:
                        self.drop('Otomatik hava: servis kapalı veya HA bağlı değil.'); continue
                    # Fetch fresh or valid cached weather; never broadcast an API error message.
                    # The same report is used for every channel in this batch.
                    report=d.setdefault('report',{})
                    if 'message' not in report:
                        w=await self.forecast(d['city'])
                        report['message']=current_weather(CITIES[d['city']]['name'],w['current'])
                    result=report['message']
                elif d.get('bridge_out') and d['type']!='bridge_ack':
                    result=await self.bridge.from_mesh(d,q)
                else:
                    result=d['message'] if d['type'] in ('alert','scheduled','bridge_in','bridge_ack','tg_in','ai_reply') else await self.answer(q,d)
                result=limited(result) if d['type']=='alert' else branded(result)
                self.phase='TX bekliyor'
                await asyncio.sleep(max(0,self.cfg['tx_gap']-(time.monotonic()-self.last_tx)))
                if gen!=self.generation or not self.cfg['enabled'] or not self.connected or time.monotonic()-received>120 or (d['type']!='ai_reply' and str(d['channel']) not in self.cfg['channels'].split(',')):
                    self.drop('TX iptal: ayar, kanal, bağlantı veya süre'); continue
                if d['type']=='bridge_in' and (not self.cfg['aprs_enabled'] or not self.cfg['aprs_in'] or d['aprs_sig']!=self.bridge.signature() or str(d['channel']) not in self.cfg['aprs_channels'].split(',')):
                    self.drop('APRS köprü TX iptal'); continue
                if d['type']=='bridge_ack' and (not self.cfg['aprs_enabled'] or not self.cfg['aprs_ack'] or str(d['channel']) not in self.cfg['aprs_channels'].split(',')):
                    self.drop('APRS ACK iptal'); continue
                if d['type']=='tg_in' and (not self.telegram.active('tg_in') or d['tg_sig']!=self.telegram.signature()):
                    self.drop('Telegram köprü TX iptal'); continue
                if d['type']=='ai_reply' and not self.ai.eligible({**d,'type':d.get('ai_kind')}):
                    self.drop('AI: TX izni kaldırıldı.'); continue
                if d.get('pharmacy_day') and d['pharmacy_day']!=duty_day(self.pharmacy.now()):
                    result=branded('Nöbet günü değişti; eczane sorgusunu yenileyin.')
                self.phase='Gönderiliyor'
                payload=dict(channel=d['channel'],message=result)
                if d['config_entry_id']: payload['config_entry_id']=d['config_entry_id']
                if (d['type']=='ai_reply' and (d['ai_kind']=='dm' or self.cfg['ai_reply']=='dm')) or (d['type']=='bridge_ack' and d.get('ack_scope')=='dm') or (d['type'] not in ('alert','weather_auto','scheduled','bridge_in','bridge_ack','tg_in','ai_reply') and (self.cfg['reply']=='dm' or d['type']=='dm')): payload['to']=d['from']
                self.last_tx=time.monotonic()
                async with self.session.post('http://supervisor/core/api/services/meshtastic_ui/send_message',headers=self.headers,json=payload,timeout=aiohttp.ClientTimeout(total=20)) as r:
                    if r.status>=400: raise RuntimeError(f'HA eylemi HTTP {r.status}: {(await r.text())[:300]}')
                self.stats['tx']+=1
                if d['type']=='ai_reply': self.log('AI','Metin yanıtı TX isteği OK (özel).' if payload.get('to') else 'Metin yanıtı TX isteği OK (kanal).')
                else: self.log('TX',f"{payload.get('to','KANAL')} CH{d['channel']} (HA; MQTT teslimi doğrulanmaz): {result}")
                if d['type']=='tg_in': self.telegram.stats['mesh']+=1
                self.telegram.bot_message(d,payload)
                if d['type']=='bridge_in': await self.bridge.delivered(d)
            except Exception as ex:
                self.stats['errors']+=1; self.log('HATA',('Otomatik hava: ' if d['type']=='weather_auto' else '')+str(ex)[:300])
            finally:
                if d['type']=='bridge_in' and self.bridge.seen.get(d['aprs_key'],(0,''))[1]=='queued': self.bridge.seen.pop(d['aprs_key'],None)
                self.current=None; self.phase=''; self.queue.task_done()

    async def listen(self):
        delay=2
        while True:
            try:
                async with self.session.ws_connect('ws://supervisor/core/websocket',heartbeat=30) as ws:
                    a=await ws.receive_json(timeout=15)
                    if a.get('type')!='auth_required': raise RuntimeError('HA auth_required bekleniyordu')
                    await ws.send_json(dict(type='auth',access_token=self.token))
                    if (await ws.receive_json(timeout=15)).get('type')!='auth_ok': raise RuntimeError('HA kimlik doğrulama başarısız')
                    await ws.send_json(dict(id=1,type='subscribe_events',event_type=EVENT))
                    a=await ws.receive_json(timeout=15)
                    if not a.get('success'): raise RuntimeError('HA olay aboneliği başarısız')
                    self.connected=True; delay=2; self.log('HA','Mesaj olaylarına abone olundu.')
                    async for frame in ws:
                        if frame.type==aiohttp.WSMsgType.TEXT:
                            m=json.loads(frame.data)
                            if m.get('type')=='event' and m.get('id')==1:
                                d=m.get('event',{}).get('data',{})
                                if not isinstance(d,dict) or not isinstance(d.get('message'),str) or ai_question(d['message'],self.cfg) is None:
                                    self.telegram.from_mesh(d)
                                self.accept(d)
                    raise RuntimeError('HA WebSocket kapandı')
            except Exception as ex:
                self.connected=False; self.log('HA',f'Bağlantı yok: {str(ex)[:180]}. {delay} sn sonra tekrar.')
                await asyncio.sleep(delay); delay=min(delay*2,60)

    def state(self):
        def row(item,phase):
            gen,d,q,received,seq=item
            return dict(sender=d.get('from_name') or d.get('from') or 'AFAD',channel=d['channel'],query=q[:120],phase=phase,age=int(time.monotonic()-received))
        items=[row(x,'Kuyrukta') for x in self.pending.values()]
        if self.current and self.current[0]==self.generation: items.insert(0,row(self.current,self.phase))
        return dict(version=VERSION,connected=self.connected,ai=self.ai.state(),pharmacy=self.pharmacy.state(),quake_objects=self.quake_objects.state(),settings={k:v for k,v in self.cfg.items() if k not in ('aprs_pass','tg_token','pharmacy_api_key')},telegram_stats=self.telegram.stats,telegram_status=self.telegram.status,telegram_poll=self.telegram.poll_status,telegram_token_set=bool(self.cfg['tg_token']),aprs_connected=self.bridge.ready(),aprs_stats=self.bridge.stats,stats=self.stats,
                    queue=len(items),pending=items,weather_wait=(max(0,math.ceil(self.weather_next-time.monotonic())) if self.weather_next is not None else None),tx_wait=max(0,math.ceil(self.cfg['tx_gap']-(time.monotonic()-self.last_tx))),uptime=int(time.monotonic()-self.started),logs=list(self.logs))


async def main():
    token=os.environ.get('SUPERVISOR_TOKEN')
    if not token: raise RuntimeError('SUPERVISOR_TOKEN yok; HA eklentisi olarak çalıştırın.')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        bot=Bot(session,token)
        @web.middleware
        async def ingress_only(req, handler):
            # Trust the actual TCP peer, not a client-controlled forwarded header.
            peer = req.transport.get_extra_info('peername') if req.transport else None
            if not peer or peer[0] != '172.30.32.2':
                raise web.HTTPForbidden()
            return await handler(req)
        app=web.Application(client_max_size=65536, middlewares=[ingress_only])
        async def index(req):
            html=(BASE/'index.html').read_text().replace('__MESHBOT_VERSION__',VERSION)
            return web.Response(text=html,content_type='text/html',headers={'Cache-Control':'no-store, no-cache, must-revalidate, max-age=0','Pragma':'no-cache','Expires':'0'})
        async def state(req): return web.json_response(bot.state(),headers={'Cache-Control':'no-store'})
        async def settings(req):
            if req.headers.get('X-MeshBot')!='1' or req.content_type!='application/json': raise web.HTTPForbidden()
            try:
                obj=await req.json()
                if not isinstance(obj,dict): raise ValueError('Ayarlar nesne olmalı')
                bot.set_cfg(obj)
            except (ValueError,TypeError,OverflowError) as ex: return web.json_response({'error':str(ex)},status=400)
            return web.json_response({'ok':True})
        async def backup(req):
            if req.headers.get('X-MeshBot')!='1': raise web.HTTPForbidden()
            return web.json_response(bot.cfg,headers={'Cache-Control':'no-store','Content-Disposition':'attachment; filename="TA1FM_MeshBot_settings.json"'})
        async def restore(req):
            if req.headers.get('X-MeshBot')!='1' or req.content_type!='application/json': raise web.HTTPForbidden()
            try:
                warnings=bot.restore_cfg(await req.json())
            except (ValueError,TypeError,OverflowError):
                return web.json_response({'error':'Yedek geçersiz veya ayarlar uyumsuz. Mevcut ayarlar değiştirilmedi.'},status=400,headers={'Cache-Control':'no-store'})
            return web.json_response({'ok':True,'warnings':warnings},headers={'Cache-Control':'no-store'})
        async def clear(req):
            if req.headers.get('X-MeshBot')!='1': raise web.HTTPForbidden()
            bot.clear_queue(); bot.log('AYAR','Kuyruk elle temizlendi.'); return web.json_response({'ok':True})
        app.router.add_post('/api/backup',backup); app.router.add_post('/api/restore',restore)
        app.router.add_post('/api/clear',clear)
        app.router.add_get('/',index); app.router.add_get('/api/state',state); app.router.add_post('/api/settings',settings)
        runner=web.AppRunner(app); await runner.setup(); await web.TCPSite(runner,'0.0.0.0',8099).start()
        bot.log('SISTEM',f'TA1FM MeshBot {VERSION} başlatıldı.')
        tasks=[asyncio.create_task(bot.listen()),asyncio.create_task(bot.worker()),asyncio.create_task(bot.alert_loop()),asyncio.create_task(bot.quake_objects.loop()),asyncio.create_task(bot.weather_loop()),asyncio.create_task(bot.schedule_loop()),asyncio.create_task(bot.bridge.loop()),asyncio.create_task(bot.telegram.tx_loop()),asyncio.create_task(bot.telegram.rx_loop())]
        try: await asyncio.gather(*tasks)
        finally:
            if bot.ai.task and not bot.ai.task.done(): tasks.append(bot.ai.task)
            for task in tasks: task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True); await runner.cleanup()

if __name__=='__main__': asyncio.run(main())


