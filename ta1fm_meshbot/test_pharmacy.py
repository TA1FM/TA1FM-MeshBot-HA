import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

from bot import Bot, DEFAULT, CITIES, branded, validate
from pharmacy import URL, TZ, duty_day, is_query, place, parse, render

DAY='2026-12-26'
KEY='med_live_fake_test_key'
ROW={'name':'Örnek Eczanesi','city':'Tekirdağ','district':'Çorlu','address':'Örnek Mah. Test Cad. No:1','phone':'0282 000 00 00','countryCode':'TR','dutyDate':DAY}
def body(*rows,day=DAY):
    return {'ok':True,'servingDutyDate':day,'data':list(rows)}
class Content:
    def __init__(self,data): self.data=data
    async def iter_chunked(self,n): yield json.dumps(self.data,ensure_ascii=False).encode()
class Response:
    def __init__(self,payload,status,headers):
        self.status=status;self.headers=headers;self.content=Content(payload)
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass
class Session:
    def __init__(self):
        self.gets=[]; self.posts=[];self.payload=body(ROW);self.status=200;self.headers={}
    def get(self,url,**kwargs):
        self.gets.append((url,kwargs));return Response(self.payload,self.status,self.headers)
    def post(self,url,**kwargs):
        self.posts.append((url,kwargs));raise AssertionError('Pharmacy must not reach Gemini')

class TestPharmacy(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patcher=patch('bot.DATA',Path(self.temp.name));self.patcher.start()
        self.session=Session()
        self.bot=Bot(self.session,'HA_TEST_TOKEN')
        self.bot.cfg=validate(dict(DEFAULT,enabled=True,prefix='/bot',ai_enabled=True,ai_nodes='!1234abcd',
                                   ai_daily_limit=10,pharmacy_enabled=True,pharmacy_api_key=KEY,pharmacy_district='Çorlu'))
        self.bot.connected=True
        self.now=patch.object(self.bot.pharmacy,'now',return_value=datetime(2026,12,26,12,tzinfo=TZ));self.clock=self.now.start()
    def tearDown(self):
        self.now.stop();self.patcher.stop();self.temp.cleanup()
    def test_intent_and_places(self):
        c=self.bot.cfg
        for q,expected in [
            ('nöbetçi eczane',('Tekirdağ','Çorlu')),
            ('Süleymanpaşa nöbetçi eczane',('Tekirdağ','Süleymanpaşa')),
            ('Bugün Tekirdağ nöbetçi eczaneler',('Tekirdağ','')),
            ('İstanbul Kadıköy nöbetçi eczane',('İstanbul','Kadıköy')),
            ("Tekirdağ'da hangi eczane nöbetçi",('Tekirdağ','')),
            ("Tekirdağ Çorlu’daki nöbetçi eczane bilgilerini ver",("Tekirdağ","Çorlu")),
            ("59 Çorlu’da nöbetçi eczane nerede",('Tekirdağ','Çorlu')),
            ('yarın nöbetçi eczane',None),
            ('en yakın nöbetçi eczane',None),
            ('İstanbul Tekirdağ nöbetçi eczane',None)]:
            self.assertTrue(is_query(q),q);self.assertEqual(place(q,c,CITIES),expected,q)
        self.assertFalse(is_query('Nöbetçi eczane nedir?'))
        self.assertFalse(is_query('eczane nasıl açılır?'))
    def test_setting_migration_and_secrets(self):
        old={k:v for k,v in DEFAULT.items() if not k.startswith('pharmacy_')}
        self.assertFalse(validate(old)['pharmacy_enabled'])
        for data in (dict(pharmacy_enabled=True,pharmacy_api_key=''),dict(pharmacy_city='99'),dict(pharmacy_count=4),
                     dict(pharmacy_cache_minutes=0),dict(pharmacy_api_key='bad\nkey')):
            with self.assertRaises(ValueError):validate({**self.bot.cfg,**data})
        self.bot.set_cfg({'pharmacy_api_key':''})
        self.assertEqual(self.bot.cfg['pharmacy_api_key'],KEY)
        self.assertNotIn(KEY,json.dumps(self.bot.state()))
        self.assertNotIn('pharmacy_api_key',self.bot.state()['settings'])
        self.assertTrue(self.bot.state()['pharmacy']['key_set'])
        self.bot.set_cfg({'pharmacy_clear_key':True})
        self.assertFalse(self.bot.cfg['pharmacy_enabled'])
        self.assertFalse(self.bot.cfg['pharmacy_api_key'])
        warnings=self.bot.restore_cfg(dict(DEFAULT,prefix='/bot',pharmacy_enabled=True,pharmacy_api_key=''))
        self.assertTrue(any('MEDPOV' in w for w in warnings))
        self.assertFalse(self.bot.cfg['pharmacy_enabled'])
    def test_duty_transition(self):
        self.assertEqual(duty_day(datetime(2026,12,26,8,59,tzinfo=TZ)),'2026-12-25')
        self.assertEqual(duty_day(datetime(2026,12,26,9,0,tzinfo=TZ)),DAY)
    def test_parse_rejects_stale_and_wrong_region(self):
        for bad in (body(ROW,day='2026-12-25'),{'ok':True,'data':[{k:v for k,v in ROW.items() if k!='dutyDate'}]},body({**ROW,'city':'İstanbul'}),
                    body({**ROW,'district':'Çerkezköy'}),body({**ROW,'dutyDate':'2026-12-25'})):
            with self.assertRaises(ValueError):parse(bad,'Tekirdağ','Çorlu',DAY)
        self.assertEqual(len(parse(body(ROW,ROW),'Tekirdağ','Çorlu',DAY)),1)
        self.assertEqual(parse(body(),'Tekirdağ','Çorlu',DAY),[])
    def test_message_budget(self):
        rows=parse(body(ROW,{**ROW,'name':'İkinci Eczane'}),'Tekirdağ','Çorlu',DAY)
        msg=render('Tekirdağ','Çorlu',DAY,rows,3)
        self.assertLessEqual(len(branded(msg).encode()),200)
        for part in ['Örnek Eczanesi','0282 000 00 00','MEDPOV','26.12.2026','teyit']:
            self.assertIn(part,msg)
        rows=[('Örnek Eczanesi','Çorlu','Uzun adres çşüöğ '*100,'0282 000 00 00')]
        msg=render('Tekirdağ','Çorlu',DAY,rows,1)
        self.assertLessEqual(len(branded(msg).encode()),200)
        self.assertIn('...',msg);self.assertIn('0282 000 00 00',msg);self.assertIn('teyit',msg)
    async def test_ai_routed_to_medpov(self):
        self.bot.accept({'message':'/ai Tekirdağ Çorlu nöbetçi eczane','from':'!1234abcd','channel':2,'type':'dm','via_mqtt':False,'config_entry_id':'radyo','message_id':1})
        await self.bot.ai.task
        self.assertFalse(self.session.posts)
        self.assertEqual(len(self.session.gets),1)
        url,args=self.session.gets[0]
        self.assertEqual(url,URL)
        self.assertEqual(args['headers'],{'X-API-Key':KEY})
        self.assertEqual(args['params'],{'country':'TR','city':'Tekirdağ','district':'Çorlu'})
        self.assertFalse(args['allow_redirects'])
        self.assertNotIn('HA_TEST_TOKEN',str(args))
        self.assertNotIn('!1234abcd',str(args))
        msg=self.bot.queue.get_nowait()[1]['message']
        self.assertIn('Örnek Eczanesi',msg);self.assertNotIn(KEY,msg)
        self.assertEqual(self.bot.ai.state()['used'],1)
        self.assertNotIn(KEY,' '.join(self.bot.logs))
    async def test_cache_and_rollover(self):
        svc=self.bot.pharmacy
        first=await svc.answer('nöbetçi eczane')
        self.assertIn('Örnek Eczanesi',first)
        self.assertEqual(await svc.answer('nöbetçi eczane'),first)
        self.assertEqual(len(self.session.gets),1)
        self.clock.return_value=datetime(2026,12,27,9,tzinfo=TZ)
        msg=await svc.answer('nöbetçi eczane')
        self.assertIn('doğrulanamadı',msg)
        self.assertNotIn('Örnek Eczanesi',msg)
        self.assertEqual(len(self.session.gets),2)
    async def test_http_failures_retry_and_no_fake_answer(self):
        svc=self.bot.pharmacy
        for status,part in [(401,'geçersiz'),(503,'alınamadı'),(422,'doğrulanamadı')]:
            self.session.status=status
            msg=await svc.answer('nöbetçi eczane');self.assertIn(part,msg);self.assertNotIn('Örnek Eczanesi',msg)
        self.session.status=429;self.session.headers={'Retry-After':'120'}
        self.assertIn('kota',await svc.answer('nöbetçi eczane'))
        calls=len(self.session.gets)
        self.assertIn('kota',await svc.answer('nöbetçi eczane'))
        self.assertEqual(len(self.session.gets),calls)
    async def test_disabled_never_contacts_api(self):
        self.bot.set_cfg({'pharmacy_enabled':False})
        self.assertIn('kapalı',await self.bot.pharmacy.answer('nöbetçi eczane'))
        self.assertFalse(self.session.gets)

if __name__=='__main__':unittest.main()
