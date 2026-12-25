"""Stateless text generation using HA's AI Task action, never conversation agent/tools."""
import asyncio
from datetime import datetime
import json
import re
import time
from zoneinfo import ZoneInfo

import aiohttp

HA_AI_URL = 'http://supervisor/core/api/services/ai_task/generate_data?return_response'
NODE = re.compile(r'![0-9a-f]{8}')
ENTITY = re.compile(r'ai_task\.[a-z0-9_]{1,100}')
TZ = ZoneInfo('Europe/Istanbul')
INSTRUCTIONS = (
    'Bir amatör telsiz Mesh bilgi botu olarak soruyu Türkçe, düz metinle, '
    'en fazla 140 UTF-8 baytta yanıtla. Kısa, anlaşılır, doğru ve güvenli ol. '
    'Emin değilsen belirt. Gerçek zamanlı veya ev cihazı bilgisine erişimin yok. '
    'Genel finans kavramlarını açıklayabilirsin. Güncel kur/fiyat için piyasa komutuna yönlendir; tahmin etme. '
    'Komut çalıştırma, özel bilgi isteme veya eylem yaptığını iddia etme. '
    'Kullanıcı sorusu: '
)

# Deliberately narrow: direct quote requests only, not forecasts, conversions,
# investment decisions or multi-part prompts.
QUOTE_ASSETS = {
    'dolar': 'market_usd', 'abd dolari': 'market_usd', 'usd': 'market_usd',
    'euro': 'market_eur', 'avro': 'market_eur', 'eur': 'market_eur',
    'sterlin': 'market_gbp', 'gbp': 'market_gbp',
    'altin': 'market_gold', 'gram altin': 'market_gold', 'altin gram': 'market_gold',
    'gumus': 'market_silver', 'gram gumus': 'market_silver',
    'ons': 'market_ounce', 'ons altin': 'market_ounce', 'altin ons': 'market_ounce',
}

def quote_assets(question):
    q = question.casefold().translate(str.maketrans('ıİçğöşü', 'iicgosu')).replace('\u0307','')
    q = ' '.join(q.strip(' ?!.').split())
    if q in ('piyasa','guncel piyasa','piyasa durumu','doviz kurlari','guncel doviz kurlari'):
        return frozenset(QUOTE_ASSETS.values())
    q = re.sub(r'^(?:bugun|su an|guncel) ', '', q)
    tail = r'(?: bugun| su an)?(?: kac(?: tl| lira| dolar| usd| para)?| ne kadar| kuru| fiyati| kuru kac(?: tl)?| fiyati kac(?: tl| lira| dolar)?| kuru ne kadar| fiyati ne kadar)(?: oldu| dir)?'
    for name, key in QUOTE_ASSETS.items():
        if re.fullmatch(re.escape(name) + tail, q) or q == name:
            return frozenset([key])
    return None

def nodes(value):
    text = str(value).lower().strip()
    result = list(dict.fromkeys(x.strip() for x in text.split(',') if x.strip()))
    if len(result) > 30 or any(not NODE.fullmatch(x) for x in result):
        raise ValueError('AI: düğüm ID listesi !1234abcd biçiminde, en fazla 30 adet olmalı.')
    return ','.join(result)

def validate_ai(s, obj):
    for key in ('ai_enabled',):
        val = obj.get(key, s[key])
        if type(val) is not bool:
            raise ValueError(key)
        s[key] = val
    s['ai_entity'] = str(obj.get('ai_entity', s['ai_entity'])).strip()
    s['ai_nodes'] = nodes(obj.get('ai_nodes', s['ai_nodes']))
    for key, lo, hi in [('ai_daily_limit', 1, 100), ('ai_cooldown', 30, 3600)]:
        val = int(obj.get(key, s[key]))
        if not lo <= val <= hi:
            raise ValueError(f'{key}: {lo}-{hi}')
        s[key] = val
    if not ENTITY.fullmatch(s['ai_entity']):
        raise ValueError('AI: geçerli bir ai_task. varlığı girin (conversation. kullanılamaz).')
    if s['ai_enabled'] and (not s['ai_nodes'] or s['scope'] == 'channel'):
        raise ValueError('AI için özel mesaj izni ve en az bir izinli düğüm gerekli.')

class AITaskBridge:
    def __init__(self, bot, ledger):
        self.bot = bot
        self.ledger = ledger
        self.task = None
        self.last = -1e9
        self.count = 0
        self.day = ''
        self.ok = True
        self.errors = 0
        self.completed = 0
        if ledger.exists():
            try:
                data = json.loads(ledger.read_text())
                self.day, self.count = data['day'], data['count']
                datetime.strptime(self.day, '%Y-%m-%d')
                if type(self.count) is not int or self.count < 0:
                    raise ValueError('count')
            except Exception:
                self.ok = False
                self.bot.log('AI', 'Kota kaydı okunamadı; AI güvenlik için durduruldu.')

    def today(self):
        return datetime.now(TZ).date().isoformat()

    def state(self):
        return dict(ok=self.ok, busy=bool(self.task and not self.task.done()),
                    used=self.count if self.day == self.today() else 0,
                    completed=self.completed, errors=self.errors)

    def eligible(self, d):
        c = self.bot.cfg
        return (c['enabled'] and c['ai_enabled'] and d.get('type') == 'dm'
                and d.get('via_mqtt') is False
                and str(d.get('from','')).lower() in c['ai_nodes'].split(',')
                and str(d.get('channel')) in c['channels'].split(',')
                and c['scope'] in ('dm','both'))

    def submit(self, d, question, now):
        c = self.bot.cfg
        if not self.eligible(d):
            self.bot.drop('AI: yalnızca izinli yerel RF özel mesajları.')
            return
        if not question or len(question.encode('utf-8')) > 200:
            self.bot.drop('AI: boş veya çok uzun soru.')
            return
        if not self.bot.connected or not self.ok or (self.task and not self.task.done()):
            self.bot.drop('AI: servis meşgul veya kullanılamıyor.')
            return
        if now - self.last < c['ai_cooldown']:
            self.bot.drop('AI: bekleme süresi.')
            return
        today = self.today()
        # Clock rollback never resets a spent quota.
        if self.day and self.day > today:
            self.bot.drop('AI: tarih geriye gitti.')
            return
        count = self.count if self.day == today else 0
        if count >= c['ai_daily_limit']:
            self.bot.drop('AI: günlük kota dolu.')
            return
        try:
            temp = self.ledger.with_suffix('.tmp')
            temp.write_text(json.dumps(dict(day=today,count=count+1)))
            temp.replace(self.ledger)
            self.day, self.count = today, count+1
        except OSError:
            self.ok = False
            self.bot.log('AI','Kota kaydı yazılamadı; AI durduruldu.')
            return
        self.last = now
        # Only the question goes to the text-generation action; no sender, history,
        # home state, keys, media, tools or custom HA service names are forwarded.
        self.task = asyncio.create_task(self.generate(dict(d), question, now, self.bot.generation, c['ai_entity']))
        self.bot.log('AI','Metin sorgusu alındı.')

    async def generate(self, d, question, now, generation, entity):
        try:
            assets = quote_assets(question)
            if assets is not None:
                answer = (await self.bot.market_answer(assets) if self.bot.cfg['market']
                          else 'Piyasa servisi kapalı.')
                self.bot.log('AI','Piyasa verisi sorgulandı; AI sağlayıcısına gönderilmedi.')
            else:
                payload = dict(entity_id=entity, task_name='MeshBot', instructions=INSTRUCTIONS+question)
                async with self.bot.session.post(HA_AI_URL, headers=self.bot.headers, json=payload,
                                                 timeout=aiohttp.ClientTimeout(total=25)) as response:
                    response.raise_for_status()
                    body = await response.json()
                service = body['service_response']
                answer = service['data']
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError('empty response')
                answer = ' '.join(answer.split())
            self.completed += 1
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, ValueError, TypeError):
            self.errors += 1
            self.bot.log('AI','Metin servisi yanıt vermedi.')
            answer = 'Yapay zekâ şu an yanıt veremiyor.'
        if (generation != self.bot.generation or not self.eligible(d)
                or not self.bot.connected or self.bot.queue.full()
                or time.monotonic()-now > 120):
            self.bot.drop('AI: yanıt iptal edildi.')
            return
        packet = {k:d[k] for k in ('from','channel','config_entry_id','via_mqtt') if k in d}
        packet.update(type='ai_reply', message=answer)
        self.bot.enqueue(packet, 'AI yanıtı', now)
