"""Opt-in Telegram group bridge; independent token, bounded queues, no radio client."""
import asyncio
from collections import OrderedDict
import re
import time
import aiohttp

TOKEN = re.compile(r'[0-9]{5,20}:[A-Za-z0-9_-]{20,100}\Z')
CHAT = re.compile(r'-?[1-9][0-9]{0,18}\Z')

def tg_users(value):
    items=list(dict.fromkeys(x.strip() for x in str(value).split(',') if x.strip()))
    if any(not re.fullmatch(r'[1-9][0-9]{0,18}', x) for x in items) or len(items)>100:
        raise ValueError('Telegram kullanıcı ID listesi geçersiz.')
    return ','.join(items)

class APIError(Exception):
    def __init__(self, code, retry=0):
        self.code=code; self.retry=retry
        super().__init__(f'Telegram HTTP/API {code}')

class TelegramBridge:
    def __init__(self, bot):
        self.bot=bot; self.queue=asyncio.Queue(maxsize=50)
        self.seen=OrderedDict(); self.last_user=OrderedDict(); self.last_tx=0
        self.stats=dict(tx=0,rx=0,mesh=0,drop=0,errors=0)
        self.status='Kapalı'; self.poll_status='Kapalı'; self.last_error={}
    def signature(self):
        c=self.bot.cfg
        return tuple(c[k] for k in ('enabled','tg_enabled','tg_token','tg_chat','tg_out','tg_in','tg_channels','tg_tx_channel','tg_entry','tg_signal','tg_botmsg','tg_mqtt','tg_mode','tg_users','tg_cooldown','channels'))
    def active(self, direction):
        c=self.bot.cfg
        return c['enabled'] and c['tg_enabled'] and c[direction] and bool(c['tg_token'] and c['tg_chat'])
    def error(self, kind, ex):
        # Never log URLs, response bodies, or raw exceptions (token is in URL).
        self.stats['errors']+=1
        msg=str(ex) if isinstance(ex,APIError) else type(ex).__name__
        key=(kind,msg); now=time.monotonic()
        if now-self.last_error.get(key,-1e9)>60:
            self.bot.log('TG',f'{kind}: {msg}; bağlantı/ayarları kontrol edin.'); self.last_error[key]=now
    def drop(self, reason):
        self.stats['drop']+=1; self.bot.log('TG',reason)
    async def api(self, token, method, data, timeout=35):
        async with self.bot.session.post(f'https://api.telegram.org/bot{token}/{method}',json=data,timeout=aiohttp.ClientTimeout(total=timeout),allow_redirects=False) as r:
            try: obj=await r.json(content_type=None)
            except Exception: raise APIError(r.status) from None
            if r.status!=200 or not isinstance(obj,dict) or not obj.get('ok'):
                code=obj.get('error_code',r.status) if isinstance(obj,dict) else r.status
                try: retry=max(1,min(3600,int(obj.get('parameters',{}).get('retry_after',1)))) if code==429 else 0
                except (ValueError,TypeError,AttributeError): retry=1
                raise APIError(code,retry)
            return obj['result']
    def put(self, text):
        if self.queue.full(): self.drop('Telegram TX kuyruğu dolu.'); return
        self.queue.put_nowait((self.signature(),time.monotonic(),text))
    def from_mesh(self,d):
        c=self.bot.cfg
        if not self.active('tg_out') or not isinstance(d,dict) or d.get('type')!='channel': return
        ch=d.get('channel'); sender=d.get('from'); text=d.get('message'); entry=d.get('config_entry_id')
        if type(ch) is not int or str(ch) not in c['tg_channels'].split(',') or str(ch) not in c['channels'].split(','): return
        if not isinstance(sender,str) or not isinstance(text,str) or not text.strip() or not isinstance(entry,str): return
        if c['tg_entry'] and entry!=c['tg_entry']: return
        if d.get('via_mqtt') and not c['tg_mqtt']: return
        # Ignore relayed Telegram messages, including RF/MQTT echoes.
        if text.startswith('MeshBot | Telegram\n'): return
        if (text.startswith('MeshBot') or text.startswith('🚨 AFAD DEPREM\n')) and not c['tg_botmsg']: return
        mid=d.get('message_id'); key=(entry,sender,str(mid))
        if mid is not None:
            if key in self.seen: return
            self.seen[key]=time.monotonic()
            while len(self.seen)>2048: self.seen.popitem(last=False)
        from datetime import datetime
        from zoneinfo import ZoneInfo
        name=str(d.get('from_name') or sender)[:80]
        info=f"📡 CH{ch} | {name}\n{datetime.now(ZoneInfo('Europe/Istanbul')):%d.%m %H:%M}\n\n{text[:2000]}"
        if c['tg_signal']:
            info+=f"\n\nRSSI: {d.get('rssi','N/A')} dBm | SNR: {d.get('snr','N/A')} dB | Hop: {d.get('hops_away','N/A')}"
        info+='\nKaynak: '+('MQTT' if d.get('via_mqtt') else 'RF/yerel')
        self.put(info)
    def bot_message(self,d,payload):
        c=self.bot.cfg
        if not self.active('tg_out') or not c['tg_botmsg'] or payload.get('to') or d['type'] in ('tg_in','ai_reply'): return
        if str(payload['channel']) not in c['tg_channels'].split(',') or str(payload['channel']) not in c['channels'].split(','): return
        if c['tg_entry'] and payload.get('config_entry_id')!=c['tg_entry']: return
        self.put(payload['message'] if d['type']=='alert' else f"📡 CH{payload['channel']} | MeshBot (HA TX)\n\n{payload['message']}")
    def incoming(self, update, started):
        c=self.bot.cfg
        if not self.active('tg_in'): return
        m=update.get('message') or {}; chat=m.get('chat') or {}; user=m.get('from') or {}
        if str(chat.get('id'))!=c['tg_chat'] or chat.get('type') not in ('group','supergroup','private') or user.get('is_bot') or m.get('sender_chat'): return
        if m.get('has_protected_content') or chat.get('has_protected_content'): return
        if not isinstance(m.get('date'),(int,float)) or m['date']<started or time.time()-m['date']>120: return
        uid=str(user.get('id','')); text=m.get('text')
        if not re.fullmatch(r'[1-9][0-9]{0,18}',uid) or not isinstance(text,str) or not text.strip(): return
        if c['tg_users'] and uid not in c['tg_users'].split(','): return
        text=text.strip()
        if c['tg_mode']=='command':
            p=text.split(maxsplit=1)
            if len(p)!=2 or not re.fullmatch(r'/mesh(?:@[A-Za-z0-9_]+)?',p[0],re.I): return
            text=p[1].strip()
        elif text.startswith('/'): return  # do not transmit Telegram bot commands
        if not text or text.startswith('MeshBot | Telegram'): return
        ch=int(c['tg_tx_channel']); now=time.monotonic()
        if not self.bot.connected or str(ch) not in c['channels'].split(',') or self.bot.queue.full(): self.drop('Telegram → Mesh: HA/kuyruk/kanal nedeniyle atlandı.'); return
        if now-self.last_user.get(uid,-1e9)<c['tg_cooldown']: self.drop('Telegram → Mesh: kullanıcı koruması.'); return
        name=' '.join(str(user.get('first_name') or 'Telegram').split())[:32]
        if user.get('username'): name='@'+str(user['username'])[:32]
        result=f'MeshBot | Telegram\nKimden: {name}\n{text}'
        if len(result.encode('utf-8'))>200: self.drop('Telegram → Mesh: mesaj 200 baytı aşıyor, gönderilmedi.'); return
        self.last_user[uid]=now; self.last_user.move_to_end(uid)
        while len(self.last_user)>1024: self.last_user.popitem(last=False)
        self.stats['rx']+=1
        self.bot.enqueue(dict(type='tg_in',channel=ch,config_entry_id=c['tg_entry'],message=result,from_name=name,tg_sig=self.signature()),'Telegram: '+text[:100],now)
        self.bot.log('TG',f'Telegram → CH{ch}: kuyruğa alındı.')
    async def tx_loop(self):
        while True:
            sig,stamp,text=await self.queue.get()
            try:
                if sig!=self.signature() or not self.active('tg_out') or time.monotonic()-stamp>120: self.drop('Telegram TX: eski/iptal mesaj.'); continue
                for attempt in range(3):
                    await asyncio.sleep(max(0,3.2-(time.monotonic()-self.last_tx)))
                    if sig!=self.signature() or not self.active('tg_out') or time.monotonic()-stamp>120: break
                    self.last_tx=time.monotonic()
                    try:
                        c=self.bot.cfg
                        await self.api(c['tg_token'],'sendMessage',dict(chat_id=int(c['tg_chat']),text=text),20)
                        self.status='Gönderim başarılı'; self.stats['tx']+=1; self.bot.log('TG','Telegram mesajı gönderildi.'); break
                    except APIError as e:
                        self.status='Gönderim hatası'; self.error('TX',e)
                        if e.code!=429 or attempt==2: break
                        await asyncio.sleep(e.retry)
                    except Exception as e:
                        # A timeout may have occurred after Telegram accepted the message.
                        # Do not retry ambiguous sends, avoiding duplicates.
                        self.status='Gönderim doğrulanamadı'; self.error('TX',e); break
            finally: self.queue.task_done()
    async def rx_loop(self):
        sig=None; offset=None; delay=2; started=0
        while True:
            if not self.active('tg_in'):
                self.poll_status='Kapalı'; sig=None; offset=None; await asyncio.sleep(1); continue
            current=self.signature()
            if current!=sig:
                sig=current; offset=None; started=int(time.time())+1; delay=2
            c=self.bot.cfg
            try:
                params=dict(timeout=20 if offset is not None else 0,allowed_updates=['message'],limit=100)
                # Discard old backlog on enabling/restart; do not replay messages to RF.
                params['offset']=offset if offset is not None else -1
                batch=await self.api(c['tg_token'],'getUpdates',params,30)
                if sig!=self.signature() or not self.active('tg_in'): continue
                self.poll_status='Bağlı'; delay=2
                first=offset is None
                if first: offset=0
                for u in batch:
                    n=u.get('update_id')
                    if type(n) is not int or n<offset: continue
                    offset=n+1
                    if not first: self.incoming(u,started)
                if first: await asyncio.sleep(.1)
            except Exception as e:
                self.poll_status='Bağlantı hatası'; self.error('RX',e)
                await asyncio.sleep(e.retry if isinstance(e,APIError) and e.code==429 else delay)
                delay=min(60,delay*2)

