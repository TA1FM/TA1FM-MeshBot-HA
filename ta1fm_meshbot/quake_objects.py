"""AFAD earthquake objects on APRS-IS; separate from Mesh alerts."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import time
from aprs_bridge import ascii_text, CALL


def coordinate(value, latitude):
    # Round the complete coordinate in hundredths of a minute (including carry).
    limit=90 if latitude else 180
    if not math.isfinite(value) or abs(value)>limit: raise ValueError('coordinate')
    degrees, mins=divmod(round(abs(value)*6000),6000)
    hemisphere=('N' if value>=0 else 'S') if latitude else ('E' if value>=0 else 'W')
    return f'{degrees:0{2 if latitude else 3}d}{mins//100:02d}.{mins%100:02d}{hemisphere}'


def object_name(owner,event_id):
    return 'EQ'+hashlib.sha256(f'{owner}:{event_id}'.encode()).hexdigest()[:7].upper()


def packet(record, alive, now):
    stamp=datetime.fromtimestamp(now,timezone.utc).strftime('%d%H%Mz')
    pos=coordinate(record['lat'],True)+'\\'+coordinate(record['lon'],False)+'Q'
    when=datetime.fromtimestamp(record['stamp'],timezone.utc).strftime('%d/%m %H:%MZ')
    depth=f" {record['depth']:.1f}km" if record['depth'] is not None else ''
    comment=ascii_text(f"AFAD M{record['mag']:.1f}{depth} {when} {record['loc']}")[:43]
    return f";{record['name']:<9}{'*' if alive else '_'}{stamp}{pos}{comment}"


class QuakeObjects:
    def __init__(self,bot,path):
        self.bot=bot; self.path=path; self.ok=True; self.next_poll=0; self.last_error=0; self.last_key=None
        self.data=dict(owner='',since=0,records={},seen={})
        try:
            if path.exists():
                data=json.loads(path.read_text())
                if not isinstance(data,dict) or not isinstance(data['records'],dict) or not math.isfinite(data['since']): raise ValueError('ledger')
                for key,r in data['records'].items():
                    if not isinstance(key,str) or not CALL.fullmatch(r['owner']) or not re.fullmatch(r'EQ[0-9A-F]{7}',r['name']): raise ValueError('ledger')
                    if not all(math.isfinite(r[k]) for k in ('stamp','lat','lon','mag','last')): raise ValueError('ledger')
                    packet(r,True,time.time())
                data.setdefault('seen',{})
                if not isinstance(data['seen'],dict) or not all(isinstance(k,str) and math.isfinite(v) for k,v in data['seen'].items()): raise ValueError('ledger')
                self.data=data
        except Exception:
            self.ok=False
            bot.log('DEPREM-APRS','Obje kaydı okunamadı; tekrar yayın riskine karşı servis durduruldu.')

    def save(self):
        try:
            tmp=self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.data,ensure_ascii=False))
            tmp.replace(self.path)
        except Exception:
            self.ok=False
            self.bot.log('DEPREM-APRS','Obje kaydı yazılamadı; yayın durduruldu.')
            raise

    @staticmethod
    def active(c):
        return c['enabled'] and c['earthquake'] and c['aprs_enabled'] and c['quake_object_enabled']

    @staticmethod
    def eligible(c,r):
        return (r['mag']>=c['quake_object_min'] and
                c['quake_object_lat_min']<=r['lat']<=c['quake_object_lat_max'] and
                c['quake_object_lon_min']<=r['lon']<=c['quake_object_lon_max'])

    def state(self):
        records=list(self.data['records'].values())
        return dict(ok=self.ok,active=sum(not r.get('kill') and r['last']>0 for r in records),
                    pending=sum(r.get('kill',False) or not r['last'] for r in records))

    def config_key(self):
        c=self.bot.cfg
        return tuple(c[k] for k in c if k.startswith('quake_object_'))+(c['enabled'],c['earthquake'],c['aprs_enabled'],c['aprs_call'])

    async def tick(self,now):
        if not self.ok: return
        c=self.bot.cfg; records=self.data['records']; owner=c['aprs_call']; active=self.active(c)
        key=self.config_key()
        if key!=self.last_key:
            self.next_poll=0; self.last_key=key
        seen=self.data['seen']
        # Reset the admission window on a new activation or change of owner.
        new_owner=owner if active else ''
        changed=False
        for k,stamp in list(seen.items()):
            if now-stamp>8*86400 and k not in records:
                del seen[k]; changed=True
        if self.data['owner']!=new_owner:
            self.data.update(owner=new_owner,since=now if active else 0)
            self.next_poll=0; changed=True
        # Keep pending kills until an authenticated connection for the original owner is available.
        current=[(k,r) for k,r in records.items() if not r.get('kill') and r['owner']==owner]
        current.sort(key=lambda x:x[1]['stamp'],reverse=True)
        excess={x[0] for x in current[c['quake_object_max']:]}
        for k,r in list(records.items()):
            expired=now>=r['stamp']+c['quake_object_hours']*3600
            if r.get('kill'): continue
            if not active or r['owner']!=owner or not self.eligible(c,r) or expired or k in excess:
                if expired and not c['quake_object_kill']:
                    del records[k]
                else: r['kill']=True
                changed=True
        if changed: self.save()

        # Send at most one packet per tick; uses the bridge's shared TX lock and gap.
        if self.bot.bridge.ready():
            candidates=sorted(records.items(),key=lambda x:(not x[1].get('kill',False),x[1]['last'],x[1]['stamp']))
            for k,r in candidates:
                if r['owner']!=owner: continue
                kill=r.get('kill',False)
                if not kill and (not active or (r['last'] and now-r['last']<c['quake_object_repeat']*60)): continue
                sig=self.bot.bridge.signature()
                await self.bot.bridge.send_object(packet(r,not kill,now),sig,lambda: self.ok and self.config_key()==key)
                if kill: del records[k]
                else: r['last']=time.time()
                self.save()
                self.bot.log('DEPREM-APRS',f"{r['name']} {'pasif' if kill else 'yayınlandı'} (AFAD M{r['mag']:.1f})")
                break

        if not active or now<self.next_poll: return
        self.next_poll=now+c['quake_object_poll']
        rows=await self.bot.quakes()
        if self.config_key()!=key: return
        count=sum(not r.get('kill') and r['owner']==owner for r in records.values())
        # Do not backfill earthquakes from before activation; after restart the window is retained.
        for e in rows:
            k,mag,dt,loc,depth,kind,lat,lon=e
            stamp=dt.timestamp()
            if count>=c['quake_object_max']: break
            if stamp<self.data['since'] or stamp>now+60 or now>=stamp+c['quake_object_hours']*3600: continue
            rid=owner+':'+k
            if rid in records or rid in seen: continue
            r=dict(owner=owner,name=object_name(owner,k),stamp=stamp,mag=mag,lat=lat,lon=lon,depth=depth,loc=loc,last=0)
            if not self.eligible(c,r): continue
            # Persist before first TX so an uncertain send can be cleaned up after a restart.
            records[rid]=r; seen[rid]=stamp; count+=1; changed=True
        if changed: self.save()

    async def loop(self):
        while True:
            try: await self.tick(time.time())
            except Exception as ex:
                if time.monotonic()-self.last_error>60:
                    self.last_error=time.monotonic()
                    self.bot.log('DEPREM-APRS',f'İşlem ertelendi: {type(ex).__name__}')
            await asyncio.sleep(5)
