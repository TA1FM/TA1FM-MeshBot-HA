"""Independent APRS-IS text-message bridge; no radio or second HA connection."""
import asyncio
from collections import OrderedDict
import re
import time
import secrets
from version import RELEASE

CALL = re.compile(r'[A-Z0-9]{1,6}(?:-(?:[0-9]|1[0-5]))?\Z')

def calls(value):
    return ','.join(dict.fromkeys(x.strip().upper() for x in str(value).split(',') if x.strip()))

def ascii_text(text):
    text=text.translate(str.maketrans('çğıöşüÇĞİÖŞÜ','cgiosuCGIOSU'))
    return ''.join(c if 32<=ord(c)<=126 and c not in '|~{' else ' ' for c in text).strip()

def parse(line, own):
    head, sep, data=line.partition(':')
    if not sep or '>' not in head or not data.startswith(':') or len(data)<11 or data[10]!=':': return None
    sender=head.split('>',1)[0].upper()
    if not CALL.fullmatch(sender) or sender==own or data[1:10].strip().upper()!=own: return None
    text=data[11:]
    if not text or len(text)>80 or not text.isascii() or not text.isprintable(): return None
    match=re.fullmatch(r'(ack|rej)([A-Za-z0-9]{1,5})(?:\}[A-Za-z0-9]{0,5})?',text)
    if match: return sender,'',None,match.group(1),match.group(2)
    body, sep, mid=text.partition('{')
    if len(body)>67: return None
    if sep:
        m=re.fullmatch(r'([A-Za-z0-9]{1,5})(?:\}[A-Za-z0-9]{0,5})?',mid)
        if not m: return None
        mid=m.group(1)
    return sender,body,mid if sep else None,None,None

class Bridge:
    def __init__(self,bot):
        self.bot=bot; self.writer=None; self.connected=False; self.sig=None
        self.seen=OrderedDict(); self.last=OrderedDict(); self.pending=OrderedDict(); self.lock=asyncio.Lock(); self.last_tx=0
        self.stats=dict(rx=0,tx=0,ack=0,mesh=0,drop=0)
    def signature(self):
        c=self.bot.cfg
        return tuple(c[k] for k in ('enabled','aprs_enabled','aprs_call','aprs_pass','aprs_host','aprs_port','aprs_out','aprs_in','aprs_channels','aprs_access','aprs_allow','aprs_block','aprs_entry','channels','allow_mqtt','scope'))
    def ready(self):
        return self.connected and self.writer is not None and self.sig==self.signature()
    def trim(self):
        now=time.monotonic()
        for store,age in ((self.seen,3600),(self.last,3600)):
            for k,v in list(store.items()):
                if now-(v[0] if isinstance(v,tuple) else v)>age: store.pop(k,None)
            while len(store)>1024: store.popitem(last=False)
        for k,(stamp,d) in list(self.pending.items()):
            if now-stamp>600:
                self.pending.pop(k,None); self.bot.log('APRS',f'{k[0]} ACK alınmadı (teslim bilinmiyor; tekrar TX yok).')
    async def send(self,target,text,signature=None):
        if not CALL.fullmatch(target) or not text.isascii() or not text.isprintable() or len(text)>73: raise ValueError('APRS paket biçimi')
        async with self.lock:
            await asyncio.sleep(max(0, self.bot.cfg['tx_gap']-(time.monotonic()-self.last_tx)))
            if not self.ready() or (signature is not None and signature!=self.sig): raise RuntimeError('APRS bağlantısı yok/değişti')
            own=self.bot.cfg['aprs_call']; self.writer.write(f'{own}>APRS,TCPIP*::{target:<9}:{text}\r\n'.encode('ascii'))
            self.last_tx=time.monotonic(); await asyncio.wait_for(self.writer.drain(),10)
    async def send_object(self,info,signature,guard):
        if not info.isascii() or not info.isprintable() or not re.fullmatch(r';EQ[0-9A-F]{7}[*_][0-9]{6}z.{19}.{0,43}',info):
            raise ValueError('APRS obje paketi')
        async with self.lock:
            await asyncio.sleep(max(0,self.bot.cfg['tx_gap']-(time.monotonic()-self.last_tx)))
            if not self.ready() or signature!=self.sig or not guard():
                raise RuntimeError('APRS bağlantısı/ayarları değişti')
            own=self.bot.cfg['aprs_call']
            self.writer.write(f'{own}>APRS,TCPIP*:{info}\r\n'.encode('ascii'))
            self.last_tx=time.monotonic(); await asyncio.wait_for(self.writer.drain(),10)

    async def from_mesh(self,d,q):
        c=self.bot.cfg; p=q.strip().split(maxsplit=1)
        if not c['aprs_enabled'] or not c['aprs_out']: return 'MeshBot | APRS çıkışı kapalı.'
        if not self.ready(): return 'MeshBot | APRS bağlantısı yok.'
        if len(p)!=2 or not CALL.fullmatch(p[0].upper()) or p[0].upper()==c['aprs_call']: return 'MeshBot | Kullanım: /aprs TA1FM-9 Mesaj'
        target=p[0].upper(); msg=ascii_text(p[1]); name=ascii_text(d.get('from_name') or d['from'])[:20]
        body=f'Mesh {name}: {msg}'
        if not msg or len(body)>67: return f'MeshBot | APRS mesajı çok uzun/boş. Metin en fazla {67-len(name)-7} ASCII karakter.'
        self.trim(); sig=self.signature()
        if not c['aprs_ack']:
            try: await self.send(target,body,sig)
            except Exception: return 'MeshBot | APRS gönderimi doğrulanamadı.'
            self.stats['tx']+=1; self.bot.log('APRS',f'Mesh -> {target}: {body} (ACK kapalı)')
            return f'MeshBot | APRS\nHedef: {target}\nAPRS-IS gönderildi.'
        mid=secrets.token_hex(2).upper()
        while (target,mid) in self.pending: mid=secrets.token_hex(2).upper()
        if len(self.pending)>=128: return 'MeshBot | APRS ACK kuyruğu dolu.'
        self.pending[target,mid]=(time.monotonic(),dict(d)); sig=self.signature()
        try: await self.send(target,body+'{'+mid,sig)
        except Exception:
            self.pending.pop((target,mid),None); return 'MeshBot | APRS gönderimi doğrulanamadı.'
        self.stats['tx']+=1; self.bot.log('APRS',f'Mesh -> {target}: {body} (ACK {mid})')
        return f'MeshBot | APRS\nHedef: {target}\nAPRS-IS gönderildi.\nTeslim ACK bekleniyor.'
    async def receive(self,line):
        c=self.bot.cfg; parsed=parse(line,c['aprs_call'])
        if not parsed: return
        sender,text,mid,ack,ackid=parsed; self.trim(); now=time.monotonic()
        if ack:
            record=self.pending.pop((sender,ackid),None)
            if record:
                self.stats['ack']+=1; d=record[1]; self.bot.log('APRS',f'{sender} {ack.upper()} {ackid}')
                if c['aprs_ack'] and self.bot.connected and not self.bot.queue.full() and str(d['channel']) in c['channels'].split(','):
                    self.bot.enqueue({**d,'type':'bridge_ack','ack_scope':d['type'],'message':f'MeshBot | APRS\n{sender}: {"ACK alındı" if ack=="ack" else "REJ alındı"}.', 'from_name':sender},'APRS ACK',now)
            return
        if not c['aprs_in']: return
        if sender in c['aprs_block'].split(',') or (c['aprs_access']=='allow' and sender not in c['aprs_allow'].split(',')): return
        m=re.fullmatch(r'CH([0-7])\s+(.+)',text,re.I)
        if not m: return
        ch=m.group(1)
        if ch not in c['aprs_channels'].split(',') or ch not in c['channels'].split(','): return
        key=(sender,mid or text)
        prev=self.seen.get(key)
        if prev and (mid or now-prev[0]<60):
            if mid and prev[1]=='sent' and c['aprs_ack']:
                try: await self.send(sender,'ack'+mid,self.sig)
                except Exception: pass
            return
        if now-self.last.get(sender,-1e9)<c['aprs_cooldown'] or self.bot.queue.full() or not self.bot.connected:
            self.stats['drop']+=1; self.bot.log('APRS',f'{sender}: koruma/kuyruk/HA nedeniyle atlandı.'); return
        self.last[sender]=now; self.seen[key]=(now,'queued'); self.stats['rx']+=1
        self.bot.enqueue(dict(type='bridge_in',channel=int(ch),config_entry_id=c['aprs_entry'],from_name=sender,message=f'MeshBot | APRS\nKimden: {sender}\n{m.group(2)}',aprs_key=key,aprs_mid=mid,aprs_sender=sender,aprs_sig=self.sig),'APRS '+text,now)
        self.bot.log('APRS',f'{sender} -> CH{ch}: {m.group(2)}')
    async def delivered(self,d):
        self.stats['mesh']+=1; key=d['aprs_key']; self.seen[key]=(time.monotonic(),'sent')
        if d['aprs_mid'] and self.bot.cfg['aprs_ack']:
            try: await self.send(d['aprs_sender'],'ack'+d['aprs_mid'],d['aprs_sig'])
            except Exception: self.bot.log('APRS','ACK gönderilemedi; Mesh HA eylemi başarılı.')
    async def loop(self):
        delay=2
        while True:
            self.trim(); c=self.bot.cfg
            if not(c['enabled'] and c['aprs_enabled']): await asyncio.sleep(1); continue
            sig=self.signature(); self.sig=sig
            try:
                reader,writer=await asyncio.wait_for(asyncio.open_connection(c['aprs_host'],c['aprs_port'],limit=8192),15)
                self.writer=writer
                writer.write(f"user {c['aprs_call']} pass {c['aprs_pass']} vers TA1FMMeshBot {RELEASE}\r\n".encode('ascii')); await asyncio.wait_for(writer.drain(),10)
                deadline=time.monotonic()+20; verified=False
                while time.monotonic()<deadline and sig==self.signature():
                    line=await asyncio.wait_for(reader.readline(),max(0.1,deadline-time.monotonic()))
                    if not line: break
                    s=line.decode('ascii','replace').strip()
                    if s.lower().startswith('# logresp'):
                        if not re.match(r'# logresp '+re.escape(c['aprs_call'])+r' verified\b',s,re.I): raise RuntimeError('APRS-IS doğrulama başarısız')
                        verified=True; break
                if not verified or sig!=self.signature(): raise RuntimeError('APRS login tamamlanmadı')
                self.connected=True; delay=2; self.bot.log('APRS',f"{c['aprs_call']} doğrulandı, bağlantı açık.")
                last_rx=time.monotonic()
                while sig==self.signature():
                    try: line=await asyncio.wait_for(reader.readline(),2)
                    except asyncio.TimeoutError:
                        self.trim()
                        if time.monotonic()-last_rx>180: raise RuntimeError('APRS-IS zaman aşımı')
                        continue
                    if not line: raise RuntimeError('APRS-IS bağlantısı kapandı')
                    last_rx=time.monotonic()
                    if sig!=self.signature(): break
                    await self.receive(line.decode('ascii','replace').strip('\r\n'))
            except Exception as ex:
                self.bot.log('APRS',f'Bağlantı kapalı: {type(ex).__name__}; yeniden denenecek.')
            finally:
                self.connected=False
                if self.writer:
                    self.writer.close(); self.writer=None
                self.pending.clear()
            if sig==self.signature(): await asyncio.sleep(delay); delay=min(60,delay*2)

