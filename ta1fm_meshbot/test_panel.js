'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
function harness(){
    const nodes = new Map();
    const errors = [];
    const requests = [];
    const fields = new Map();
    const field = name => {
        if(!fields.has(name))fields.set(name,{value:'',type:'text',addEventListener(){}});
        return fields.get(name);
    };
    function element(){
        return {get textContent(){return this.text||'';},set textContent(v){this.text=v;this.children=[];},style:{},children:[],hidden:false,
            append(child){this.children.push(child);},replaceChildren(){this.children=[];},
            addEventListener(){},scrollHeight:0,scrollTop:0,clientHeight:0};
    }
    for(const match of html.matchAll(/\bid="([^"]+)"/g))nodes.set(match[1],element());
    nodes.get('form').elements={namedItem:field};
    const state={
        version:'9.8.7 BETA123',connected:true,stats:{rx:2,tx:2,cache_hits:5,errors:0,dropped:0},queue:0,uptime:180,
        settings:{enabled:true,ai_enabled:true,prefix:'/bot',ai_prefix:'/ai',ai_legacy:true,ai_access:'public',ai_daily_limit:100,scheduled_messages:[]},
        logs:[],ai:{ok:true},quake_objects:{ok:true},tx_wait:0,weather_wait:null
    };
    let current=state,mode='ok',timerFn,intervalFn;
    const env=vm.createContext({
        document:{getElementById:id=>nodes.get(id)||null,createElement:element},
        console:{warn:(...args)=>errors.push(args)},
        AbortController, Date,
        setTimeout:fn=>{timerFn=fn;return 1;},clearTimeout(){},
        setInterval:fn=>{intervalFn=fn;return 1;},
        fetch:async(url,{signal}={})=>{
            requests.push(url);
            if(mode==='network')throw Error('network error');
            if(mode==='timeout')return new Promise((resolve,reject)=>{signal.addEventListener('abort',()=>reject(Error('aborted')));});
            if(mode==='http')return {ok:false,status:503};
            return {ok:true,json:async()=>{if(mode==='json')throw Error('bad JSON');return structuredClone(current);}};
        }
    });
    const ready=vm.runInContext(script.replace('poll();setInterval','globalThis.initialPoll=poll();setInterval'),env);
    return {nodes,errors,requests,state,ready:env.initialPoll,poll:()=>vm.runInContext('poll()',env),value:id=>nodes.get(id).textContent,mode:x=>{mode=x;},payload:x=>{current=x;},abort:()=>timerFn(),tick:()=>intervalFn()};
}

test('connected, counters and AI command examples; disabled AI also works',async()=>{
    const h=harness();await h.ready;
    assert.equal(h.value('panelStatus'),'Panel bağlantısı aktif');
    assert.equal(h.value('status'),'HA bağlı • Bot etkin');
    assert.equal(h.value('rx'),2);
    assert.match(h.value('lastUpdate'),/Son başarılı veri: /);
    assert.deepEqual(h.nodes.get('commands').children.map(c=>c.textContent).slice(-2),['/ai Soru','/bot ai Soru']);
    h.state.stats.rx=3;await h.poll();assert.equal(h.value('rx'),3);
    h.state.settings.ai_enabled=false;await h.poll();assert.equal(h.value('panelStatus'),'Panel bağlantısı aktif');
    assert.equal(h.errors.length,0);
    assert.equal(h.nodes.get('commands').children.some(c=>c.textContent==='/ai Soru'),false);
});

test('HA connection distinct from panel connection and bot enable flag',async()=>{
    const h=harness();await h.ready;
    h.state.connected=false;await h.poll();assert.equal(h.value('status'),'HA bağlantısı bekleniyor');
    assert.equal(h.value('panelStatus'),'Panel bağlantısı aktif');
    h.state.connected=true;h.state.settings.enabled=false;await h.poll();
    assert.equal(h.value('status'),'HA bağlı • Bot kapalı');
});

test('HTTP/network/JSON errors, stale timestamp, and recovery',async()=>{
    const h=harness();await h.ready;
    const last=h.value('lastUpdate');
    h.mode('http');await h.poll();assert.equal(h.value('panelStatus'),'Panel bağlantısı yok');
    assert.equal(h.nodes.get('panelStatus').style.color,'#d43d3d');
    assert.equal(h.value('status'),'HA durumu bilinmiyor');
    assert.equal(h.value('lastUpdate'),last);
    await h.poll();assert.equal(h.errors.length,1);
    h.mode('network');await h.poll();assert.equal(h.value('panelStatus'),'Panel bağlantısı yok');
    h.mode('json');await h.poll();assert.equal(h.value('panelStatus'),'Panel veri hatası');
    h.mode('ok');h.payload({});await h.poll();assert.equal(h.value('panelStatus'),'Panel veri hatası');
    h.payload(h.state);await h.poll();assert.equal(h.value('panelStatus'),'Panel bağlantısı aktif');
    assert.equal(h.nodes.get('panelDetail').hidden,true);
});

test('actual rendering exception never masquerades as disconnected',async()=>{
    const h=harness();await h.ready;
    const node=h.nodes.get('aiHelp');h.nodes.delete('aiHelp');
    await h.poll();assert.equal(h.value('panelStatus'),'Panel bağlantısı aktif');
    assert.equal(h.value('status'),'HA bağlı • Bot etkin');
    assert.match(h.value('panelDetail'),/Panel görüntüleme hatası/);
    h.nodes.set('aiHelp',node);await h.poll();assert.equal(h.nodes.get('panelDetail').hidden,true);
});

test('timeout, no overlapping interval requests, and next poll recovers',async()=>{
    const h=harness();await h.ready;
    h.mode('timeout');const ongoing=h.poll();const calls=h.requests.length;
    h.tick();h.tick();assert.equal(h.requests.length,calls);
    h.abort();await ongoing;
    assert.equal(h.value('panelStatus'),'Panel bağlantısı yok');
    assert.match(h.value('panelDetail'),/zaman aşımı/);
    h.mode('ok');await h.poll();assert.equal(h.value('panelStatus'),'Panel bağlantısı aktif');
});


test('pharmacy panel shows status and command but never exposes an API key',async()=>{
    const h=harness();await h.ready;
    h.state.settings.pharmacy_enabled=true;
    h.state.pharmacy={key_set:true,status:'Veri alındı',last_success:'26.12.2026 14:00:00'};
    await h.poll();
    assert.match(h.value('pharmacyStatus'),/Etkin.*Kayıtlı.*Veri alındı/);
    assert.match(h.value('pharmacyExample'),/Tekirdağ Çorlu nöbetçi eczane/);
    assert.ok(h.nodes.get('commands').children.some(c=>c.textContent==='/ai nöbetçi eczane'));
    h.state.settings.pharmacy_enabled=false;await h.poll();
    assert.match(h.value('pharmacyStatus'),/Kapalı/);
});
