import asyncio
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from bot import DEFAULT, validate, Bot
from aprs_bridge import Bridge
from quake_objects import QuakeObjects, coordinate, packet


class Writer:
    def __init__(self): self.packets=[]
    def write(self, data): self.packets.append(data.decode('ascii'))
    async def drain(self): pass


class FakeBot:
    def __init__(self):
        self.cfg=validate(dict(DEFAULT,enabled=True,aprs_enabled=True,aprs_call='TA0XYZ-12',aprs_pass='12345',quake_object_enabled=True))
        self.bridge=Bridge(self); self.writer=Writer()
        self.bridge.writer=self.writer; self.bridge.connected=True
        self.bridge.sig=self.bridge.signature()
        self.rows=[]; self.logs=[]
    async def quakes(self): return self.rows
    def log(self,*args): self.logs.append(args)
    def row(self,id,stamp,mag=4.2,lat=40.9,lon=27.5):
        return id,mag,datetime.fromtimestamp(stamp,timezone.utc),'Tekirdağ',8.2,'ML',lat,lon


class TestObjects(unittest.IsolatedAsyncioTestCase):
    async def test_lifecycle(self):
        now=time.time()
        with tempfile.TemporaryDirectory() as d:
            b=FakeBot(); path=Path(d)/'objects.json'; q=QuakeObjects(b,path)
            b.rows=[b.row('old',now-60)]
            await q.tick(now)
            self.assertEqual(b.writer.packets,[])
            b.rows=[b.row('new',now+10),b.row('small',now+10,2.9),b.row('outside',now+10,4.0,45)]
            await q.tick(now+61)
            self.assertEqual(len(q.data['records']),1)
            await q.tick(now+66)
            first=b.writer.packets[0]
            self.assertRegex(first,r'^TA0XYZ-12>APRS,TCPIP\*:;EQ[0-9A-F]{7}\*[0-9]{6}z4054\.00N\\02730\.00EQAFAD M4\.2')
            self.assertEqual(q.state()['active'],1)
            q=QuakeObjects(b,path)  # restart, state persisted
            await q.tick(now+70)
            self.assertEqual(len(b.writer.packets),1)
            q.data['records']['TA0XYZ-12:new']['last']=now-3600
            b.bridge.last_tx=0
            await q.tick(now+80)
            self.assertEqual(len(b.writer.packets),2)
            b.bridge.connected=False
            await q.tick(now+25*3600)
            self.assertEqual(q.state()['pending'],1)
            b.bridge.connected=True; b.bridge.last_tx=0
            await q.tick(now+25*3600+5)
            self.assertEqual(len(b.writer.packets),3)
            self.assertIn('_',b.writer.packets[-1].split(':',1)[1][:11])
            self.assertEqual(q.state()['active'],0)
            self.assertEqual(len(q.data['records']),0)
            b.cfg['quake_object_hours']=48
            await q.tick(now+25*3600+10)
            self.assertEqual(len(q.data['records']),0) # no resurrection

    async def test_disable_and_kill(self):
        now=time.time()
        with tempfile.TemporaryDirectory() as d:
            b=FakeBot(); q=QuakeObjects(b,Path(d)/'objects.json')
            await q.tick(now)
            b.rows=[b.row('event',now+1)]
            await q.tick(now+60); await q.tick(now+65)
            b.cfg['quake_object_enabled']=False
            b.bridge.last_tx=0
            await q.tick(now+70)
            self.assertEqual(len(b.writer.packets),2)
            self.assertEqual(b.writer.packets[-1].split(':',1)[1][10],'_')

    def test_validation_and_rounding(self):
        self.assertFalse(validate({})['quake_object_enabled'])
        self.assertEqual(coordinate(12.999999,True),'1300.00N')
        self.assertEqual(coordinate(-27.5,False),'02730.00W')
        for kwargs in ({'quake_object_hours':0},{'quake_object_min':float('nan')},{'quake_object_lat_min':43.5},{'quake_object_enabled':True}):
            with self.assertRaises(ValueError): validate(kwargs)

    async def test_bad_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'objects.json'; path.write_text('invalid')
            b=FakeBot(); q=QuakeObjects(b,path)
            await q.tick(time.time())
            self.assertFalse(q.ok)
            self.assertEqual(b.writer.packets,[])


if __name__=='__main__': unittest.main()

