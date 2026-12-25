import asyncio
import tempfile
import time
import unittest
from datetime import datetime
from xml.etree import ElementTree
from pathlib import Path
from unittest.mock import patch, AsyncMock

from ai_task_bridge import AITaskBridge, HA_AI_URL, quote_assets, TZ
from bot import Bot, DEFAULT, branded, byte_len, validate

class MockResponse:
    status=200
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass
    def raise_for_status(self): pass
    async def json(self): return {'changed_states':[], 'service_response':{'data':'APRS otomatik paket raporlama sistemidir.'}}

class MockSession:
    def __init__(self): self.posts=[]
    def post(self,url,**kwargs):
        self.posts.append((url,kwargs))
        return MockResponse()

class TestAI(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patch=patch('bot.DATA',Path(self.tmp.name)); self.patch.start()
        self.session=MockSession()
        self.b=Bot(self.session,'TEST')
        self.b.cfg=validate(dict(DEFAULT,enabled=True,prefix='/bot',scope='both',channels='0,2',ai_enabled=True,ai_nodes='!1234abcd',ai_daily_limit=1))
        self.b.connected=True
        self.packet=dict(message='/bot ai APRS nedir?',from_name='TEST',channel=2,type='dm',via_mqtt=False,config_entry_id='radyo',message_id=1)
        self.packet['from']='!1234abcd'

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def test_old_defaults_and_validation(self):
        old={k:v for k,v in DEFAULT.items() if not k.startswith('ai_')}
        self.assertFalse(validate(old)['ai_enabled'])
        for obj in (dict(ai_enabled=True),dict(ai_entity='conversation.agent'),dict(ai_nodes='not-id'),dict(ai_cooldown=0)):
            with self.assertRaises(ValueError): validate(dict(DEFAULT,**obj))

    async def test_allowed_dm_only_and_quota_persists(self):
        for changes in ({'type':'channel'}, {'via_mqtt':True}, {'from':'!aabbccdd'}):
            self.b.accept({**self.packet,**changes,'message_id':None})
            self.assertFalse(self.b.ai.task)
        self.b.accept(self.packet)
        await self.b.ai.task
        self.assertEqual(len(self.session.posts),1)
        url,kw=self.session.posts[0]
        self.assertEqual(url,HA_AI_URL)
        self.assertEqual(kw['json']['entity_id'],'ai_task.google_ai_task')
        self.assertNotIn('!1234abcd', str(kw['json']))
        self.assertNotIn('radyo', str(kw['json']))
        self.assertNotIn('APRS nedir?', ' '.join(self.b.logs))
        self.assertEqual(self.b.queue.qsize(),1)
        item=self.b.queue.get_nowait()
        self.assertEqual(item[1]['type'],'ai_reply')
        self.assertEqual(item[1]['from'],'!1234abcd')
        self.assertLessEqual(byte_len(branded('ş'*400)),200)
        self.b.ai=AITaskBridge(self.b,Path(self.tmp.name)/'ai_quota.json')
        self.b.accept({**self.packet,'message_id':2})
        self.assertFalse(self.b.ai.task)
        self.assertEqual(self.b.ai.state()['used'],1)

    async def test_public_ban_precedes_quota(self):
        self.b.set_cfg(dict(ai_access='public',ai_nodes='',ai_banned='!1234ABCD,!1234abcd',ai_scope='both',ai_cooldown=5))
        self.assertEqual(self.b.cfg['ai_banned'],'!1234abcd')
        for kind in ['channel','dm']:
            for msg in ['/ai deneme','/bot ai deneme']:
                self.b.accept({**self.packet,'type':kind,'message':msg,'message_id':None})
        self.assertEqual(self.b.ai.state()['used'],0)
        self.assertFalse(self.session.posts)
        for extra in [{'via_mqtt':True},{'channel':7},{'via_mqtt':None}]:
            self.assertFalse(self.b.ai.eligible({**self.packet,'from':'!abcdef12',**extra}))
        self.b.accept({**self.packet,'from':'!abcdef12','message':'/ai test'})
        await self.b.ai.task
        self.assertEqual(len(self.session.posts),1)
        self.assertEqual(Bot(self.session,'TEST').cfg['ai_access'],'public')
        self.b.set_cfg(dict(ai_banned='!abcdef12'))
        self.assertTrue(self.b.queue.empty())

    def test_access_validation(self):
        for change in [dict(ai_banned='bad'),dict(ai_access='everyone'),dict(ai_cooldown=4)]:
            with self.assertRaises(ValueError): validate({**self.b.cfg,**change})
        self.b.set_cfg(dict(ai_banned='!1234abcd'))
        self.assertFalse(self.b.ai.eligible(self.packet))
        old={k:v for k,v in self.b.cfg.items() if k not in ('ai_access','ai_banned')}
        self.b.set_cfg(dict(ai_access='public'))
        self.b.restore_cfg(old)
        self.assertEqual(self.b.cfg['ai_access'],'allow')

    def test_limit_300(self):
        self.b.set_cfg(dict(ai_daily_limit=300))
        self.assertEqual(Bot(self.session,"TEST").cfg["ai_daily_limit"],300)
        for n in (0,1001):
            with self.assertRaises(ValueError): self.b.set_cfg(dict(ai_daily_limit=n))

    async def test_afad_real_wording(self):
        now=datetime.now(TZ)
        self.b.quakes=AsyncMock(return_value=[('a',3.5,now,'Test',8,'ML',40,27)])
        self.b.accept({**self.packet,'message':'/ai yakın zamanda deprem oldu mu olduysa bilgi ver'})
        await self.b.ai.task
        self.assertFalse(self.session.posts)
        msg=self.b.queue.get_nowait()[1]['message']
        for s in ('AFAD','Test','M3.5','24 sa'): self.assertIn(s,msg)
        self.assertLessEqual(byte_len(msg),200)

    async def test_afad_empty_error_disabled(self):
        from datetime import timedelta
        self.b.quakes=AsyncMock(return_value=[('a',4,datetime.now(TZ)-timedelta(days=2),'Old')])
        self.assertIn('eşleşen kayıt yok',await self.b.ai_quake_answer())
        self.b.quakes.side_effect=TimeoutError()
        self.assertIn('alınamadı',await self.b.ai_quake_answer())
        self.b.cfg['earthquake']=False
        self.assertIn('kapalı',await self.b.ai_quake_answer())

    def test_afad_intents(self):
        for q in ('son depremler','Deprem oldu mu?', 'Az önce sarsıntı oldu mu?', 'deprem'):
            self.assertTrue(self.b.recent_quakes(q))
        for q in ('Deprem nedir?', 'Yarın deprem olacak mı?', 'Deprem çantası nasıl hazırlanır?', 'Hava nasıl?'):
            self.assertFalse(self.b.recent_quakes(q))

    def test_headline_intents(self):
        for q in ['günün önemli haber başlıkları nelerdir','son dakika haberleri','gündemde ne var?', 'bugünkü haberleri özetle','haber','son haberler','güncel haberler neler?']:
            self.assertTrue(self.b.news_query(q),q)
        for q in ['haber nasıl yazılır','haberleşme nedir','deprem haberleri','dün ne oldu','APRS nedir?']:
            self.assertFalse(self.b.news_query(q))

    async def test_cached_news(self):
        self.b.cfg['news']=True
        self.b.service_cache['news:'+self.b.cfg['news_source']]=(time.monotonic(),['Deneme bir','Deneme iki'])
        self.b.accept({**self.packet,'message':'/ai günün önemli haber başlıkları nelerdir'})
        await self.b.ai.task
        self.assertFalse(self.session.posts)
        answer=self.b.queue.get_nowait()[1]['message']
        self.assertIn('Deneme bir',answer)
        self.assertIn('TRT Haber',answer)
        self.assertLessEqual(byte_len(answer),200)

    async def test_news_unavailable(self):
        self.b.cfg['news']=False
        self.assertIn('kapalı',await self.b.answer('haber'))
        self.b.cfg['news']=True
        self.assertIn('alınamadı',await self.b.answer('haber'))

    def test_weather_parse(self):
        for q,w in [('hava durumu','hava'),('Tekirdağ’da hava nasıl?', 'hava 59'),('yarın İstanbul hava durumu','yarin 34'),('hava 06','hava 06'),('İzmir kaç derece?', 'hava 35'),('Londra hava durumu',''),('haftalık hava durumu',''),('Hava basıncı nedir?',None),('APRS nedir?',None)]:
            self.assertEqual(self.b.weather_query(q),w,q)

    async def test_weather_without_ai(self):
        self.b.forecast=AsyncMock(return_value={'current':{'time':'2026-12-25T10:00','temperature_2m':10},'daily':{}})
        self.b.accept({**self.packet,'message':'/ai Tekirdağ hava durumu'})
        await self.b.ai.task
        self.assertFalse(self.session.posts)
        self.b.forecast.assert_awaited_once_with('59')
        self.assertIn('Tekirdağ',self.b.queue.get_nowait()[1]['message'])

    def test_quote_classifier(self):
        for query, key in [('Dolar kaç TL?', 'market_usd'), ('Euro ne kadar?', 'market_eur'),
                           ('Gram altın fiyatı', 'market_gold'), ('Ons altın kaç dolar?', 'market_ounce'),
                           ('Sterlin kuru', 'market_gbp'), ('Gümüş kaç?', 'market_silver')]:
            self.assertEqual(quote_assets(query), {key})
        for query in ('Dolar nedir?', 'Dolar almalı mıyım?', '100 dolar kaç TL?', 'Euro yarın kaç olur?', 'Dolar kaç TL ve altın alayım mı?'):
            self.assertIsNone(quote_assets(query), query)

    async def test_alias_and_market_skip_ai(self):
        self.b.market_answer=AsyncMock(return_value='MeshBot | Piyasa (TL)\nDolar: 10,00\nTCMB 01.01')
        for changes in ({'type':'channel'}, {'via_mqtt':True}, {'from':'!aabbccdd'}):
            self.b.accept({**self.packet,**changes,'message':'/ai Dolar kaç TL?', 'message_id':None})
            self.assertFalse(self.b.ai.task)
        self.b.accept({**self.packet,'message':'/AI Dolar kaç TL?'})
        await self.b.ai.task
        self.b.market_answer.assert_awaited_once_with({'market_usd'})
        self.assertEqual(self.session.posts, [])
        self.assertIn('TCMB', self.b.queue.get_nowait()[1]['message'])
        self.assertEqual(self.b.ai.state()['used'],1)

    async def test_market_selected_asset_and_source(self):
        date=datetime.now(TZ).strftime('%d.%m.%Y')
        xml=ElementTree.fromstring(f'<Tarih_Date Tarih="{date}"><Currency CurrencyCode="USD"><ForexSelling>40.15</ForexSelling><Unit>1</Unit></Currency></Tarih_Date>')
        self.b.get_cached=AsyncMock(return_value=xml)
        answer=await self.b.market_answer({'market_usd'})
        self.assertIn('Dolar: 40,15',answer)
        self.assertIn('TCMB',answer)
        self.assertNotIn('Euro:',answer)
        self.b.get_cached.assert_awaited_once()
        self.b.cfg['market_usd']=False
        self.assertIn('kapalı',await self.b.market_answer({'market_usd'}))
        self.b.get_cached.assert_awaited_once()

    async def test_alias_general(self):
        self.b.accept({**self.packet,'message':'/ai APRS nedir?'})
        await self.b.ai.task
        self.assertEqual(len(self.session.posts),1)

    async def test_market_disabled_no_ai(self):
        self.b.cfg['market']=False
        self.b.accept({**self.packet,'message':'/ai dolar kaç TL?'})
        await self.b.ai.task
        self.assertEqual(self.session.posts, [])
        self.assertIn('kapalı',self.b.queue.get_nowait()[1]['message'])

    async def test_custom_prefix_collision(self):
        self.b.cfg=validate({**self.b.cfg,'prefix':'/ai','ai_prefix':'/sor'})
        self.b.accept({**self.packet,'message':'/ai ping'})
        self.assertIsNone(self.b.ai.task)
        self.assertEqual(self.b.queue.qsize(),1)

    def test_old_settings_migrate_private(self):
        old={k:v for k,v in self.b.cfg.items() if k not in ('ai_prefix','ai_channels','ai_scope','ai_reply','ai_legacy','ai_market_enabled')}
        old['channels']='2'
        old['scope']='both'
        new=validate(old)
        self.assertEqual(new['ai_channels'],'2')
        self.assertEqual(new['ai_scope'],'dm')
        self.assertEqual(new['ai_reply'],'dm')
        for changes in ({'ai_prefix':'/bot'},{'ai_prefix':'/aprs'},{'ai_channels':'8'},{'ai_scope':'bad'},{'ai_reply':'bad'}):
            with self.assertRaises(ValueError): validate({**new,**changes})

    async def test_channel_independent_custom_prefix_and_same_reply(self):
        self.b.cfg=validate({**self.b.cfg,'channels':'2','scope':'dm','ai_channels':'1',
                             'ai_scope':'channel','ai_reply':'same','ai_prefix':'/sor','ai_legacy':False})
        for change in ({'message':'/ai test'}, {'message':'/bot ai test'}, {'channel':2}, {'type':'dm'}, {'via_mqtt':True}, {'from':'!aabbccdd'}):
            self.b.accept({**self.packet,'message':'/sor APRS nedir?','type':'channel','channel':1,'message_id':None,**change})
            self.assertIsNone(self.b.ai.task)
        self.b.clear_queue() # legacy command may have been handled by ordinary bot
        self.b.accept({**self.packet,'message':'/sor APRS nedir?','type':'channel','channel':1})
        await self.b.ai.task
        task=asyncio.create_task(self.b.worker())
        await asyncio.wait_for(self.b.queue.join(),2)
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        url,kw=self.session.posts[-1]
        self.assertIn('send_message',url)
        self.assertNotIn('to',kw['json'])
        self.assertEqual(kw['json']['channel'],1)

    async def test_channel_query_can_reply_privately(self):
        self.b.cfg['ai_scope']='both'
        self.b.cfg['ai_reply']='dm'
        self.b.accept({**self.packet,'message':'/ai APRS nedir?','type':'channel'})
        await self.b.ai.task
        task=asyncio.create_task(self.b.worker())
        await asyncio.wait_for(self.b.queue.join(),2)
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        self.assertEqual(self.session.posts[-1][1]['json']['to'],'!1234abcd')

    async def test_market_routing_can_be_disabled(self):
        self.b.cfg['ai_market_enabled']=False
        self.b.accept({**self.packet,'message':'/ai dolar kaç TL?'})
        await self.b.ai.task
        self.assertEqual(len(self.session.posts),1)

    async def test_setting_change_discards_pending(self):
        self.b.accept(self.packet)
        self.b.clear_queue()
        await self.b.ai.task
        self.assertTrue(self.b.queue.empty())

    async def test_worker_private_reply(self):
        self.b.accept(self.packet)
        await self.b.ai.task
        task=asyncio.create_task(self.b.worker())
        await asyncio.wait_for(self.b.queue.join(),2)
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        url,kw=self.session.posts[-1]
        self.assertIn('send_message',url)
        self.assertEqual(kw['json']['to'],'!1234abcd')
        self.assertTrue(kw['json']['message'].startswith('MeshBot'))
        self.assertNotIn('otomatik paket', ' '.join(self.b.logs))

if __name__=='__main__': unittest.main()
