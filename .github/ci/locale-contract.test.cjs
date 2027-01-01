/* Real inline hub functions in an isolated VM. No browser/provider/network. */
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const repo = path.resolve(__dirname, '../..');
const html = fs.readFileSync(path.join(repo, 'index.html'), 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match=>match[1]);
const inline = scripts.find(script=>script.includes('const L10N = '));
const appearanceBoot = scripts.find(script=>script!==inline);
// The clock follows the vendored registry: the day it was generated for, the next day, and the day after everything in it expires.
const registry = JSON.parse(fs.readFileSync(path.join(__dirname, 'portfolio-registry.json'), 'utf8'));
const nextDay = date => new Date(Date.parse(date + 'T09:00:00Z') + 864e5).toISOString().slice(0, 10);
const TODAY = registry.asOf, TOMORROW = nextDay(TODAY);
const LAPSED = nextDay(registry.products.flatMap(p => [...p.surfaces, ...p.claims]).map(i => i.expiresAt).sort().at(-1));
const locales = ['tr','en','es-419','pt-BR','de','fr','ja','ar','it','ko','id','pl','hi','zh-Hans'];
const keys = ['holding','bl','lo','gravita','lissom','jablab','ostinato','choreia'];

function boot({locale='tr', stored=null, storedAppearance=null, blockedStorage=false, blockedStorageRead=false,
  blockedStorageWrite=false, network='pending', enabled=false, search, hash='#lifeos', browserLanguages,
  browserLanguage='tr', osDark=false, blockedHistory=false, clock=TODAY+'T09:00:00Z',
  cookie='', nav={}, docProps={}, win={}, blockedSession=false} = {}){
  const listeners = {}, windowListeners = {}, mediaListeners = [], requests = [], beacons = [], sessionReads = [], writes = [], historyEntries = [], historyWrites = [], scrolls = [];
  let location = new URL('https://links.yulalab.com/' + (search === undefined ? '?lang='+locale : search) + hash);
  let dark = osDark, randoms = 16;
  const metas = new Map(), alternatives = Array.from({length:13},()=>({content:''}));
  const pages = new Map();
  let doc;
  function attributes(text){
    return Object.fromEntries([...text.matchAll(/([\w:-]+)(?:="([^"]*)")?/g)].map(match=>[match[1],match[2]??'']));
  }
  function node(tag, attrs, page){
    return {tagName:tag.toUpperCase(),page,attrs,value:'',textContent:'',
      hasAttribute(name){return Object.hasOwn(attrs,name);},getAttribute(name){return this.hasAttribute(name)?attrs[name]:null;},
      matches(selector){return /^\[[\w-]+\]$/.test(selector)&&this.hasAttribute(selector.slice(1,-1));},
      focus(){doc.activeElement=this;}};
  }
  const app = {
    id:'app', text:'', focus(){doc.activeElement=this;}, querySelector(){return {textContent:''};},
    set innerHTML(value){
      this.text=value;pages.clear();
      for(const match of value.matchAll(/<section id="pg-([^"]+)"[\s\S]*?(?=<section id="pg-|$)/g)){
        const page={id:'pg-'+match[1],html:match[0],active:false,
          classList:{add(){page.active=true;},remove(){page.active=false;}},
          contains(node){return node && node.page===page;},
          querySelectorAll(){return page.controls;},controls:[],statuses:[]};
        for(const select of match[0].matchAll(/<select\b([^>]*)>([\s\S]*?)<\/select>/g)){
          const control=node('select',attributes(select[1]),page);
          const options=[...select[2].matchAll(/<option\b([^>]*)>/g)].map(option=>attributes(option[1]));
          control.value=(options.find(option=>Object.hasOwn(option,'selected'))||options[0]||{}).value||'';
          page.controls.push(control);
          if(control.hasAttribute('data-language'))page.select=control;
          if(control.hasAttribute('data-appearance'))page.appearance=control;
        }
        for(const link of match[0].matchAll(/<a\b([^>]*)>/g))page.controls.push(node('a',attributes(link[1]),page));
        for(const status of match[0].matchAll(/<span\b([^>]*data-appearance-status[^>]*)>([\s\S]*?)<\/span>/g)){
          const control=node('span',attributes(status[1]),page);control.textContent=status[2];page.statuses.push(control);
        }
        pages.set(page.id,page);
      }
    },
    get innerHTML(){return this.text;}
  };
  const rootClasses=new Set();
  // The line in the visitor's language: a link and a button, both without anything until the page fills them.
  function lineNode(){return {attrs:{},on:{},textContent:'',setAttribute(k,v){this.attrs[k]=v;},addEventListener(name,fn){this.on[name]=fn;}};}
  const line=Object.assign(lineNode(),{hidden:true,offsetHeight:45,children:[lineNode(),lineNode()]});
  doc={documentElement:{lang:'en',dir:'ltr',dataset:{},style:{},classList:{toggle(name,on){if(on)rootClasses.add(name);else rootClasses.delete(name);},contains:name=>rootClasses.has(name)}},title:'Yula Lab — Links',activeElement:null,
    getElementById(id){return id==='app'?app:id==='read-here'?line:pages.get(id)||null;},
    querySelector(selector){
      if(selector==='.page.active') return [...pages.values()].find(p=>p.active)||null;
      if(!metas.has(selector))metas.set(selector,{content:''});
      return metas.get(selector);
    },
    querySelectorAll(selector){
      if(selector==='.page')return [...pages.values()];
      if(selector==='meta[property="og:locale:alternate"]')return alternatives;
      if(selector==='[data-appearance]')return [...pages.values()].flatMap(page=>page.controls.filter(control=>control.hasAttribute('data-appearance')));
      if(selector==='[data-appearance-status]')return [...pages.values()].flatMap(page=>page.statuses);
      return [];
    },
    addEventListener(name,fn){(listeners[name]||=[]).push(fn);}
  };
  Object.assign(doc,{cookie,visibilityState:'visible'},docProps);
  const saved = new Map(stored?[['yula.links.locale',stored]]:[]), session = new Map();
  if(storedAppearance!==null)saved.set('yula.appearance.v1',storedAppearance);
  const storage={getItem(k){if(blockedStorage||blockedStorageRead)throw Error('storage unavailable');return saved.get(k)||null;},setItem(k,v){if(blockedStorage||blockedStorageWrite)throw Error('storage unavailable');saved.set(k,v);writes.push([k,v]);}};
  const history={pushState(state,title,url){if(blockedHistory)throw Error('history unavailable');historyEntries.push(location.href);historyWrites.push(['push',String(url)]);location=new URL(url,location);},replaceState(state,title,url){if(blockedHistory)throw Error('history unavailable');historyWrites.push(['replace',String(url)]);location=new URL(url,location);}};
  const media={get matches(){return dark;},addEventListener(name,fn){if(name==='change')mediaListeners.push(fn);}};
  const window={get location(){return location;},scrollX:0,scrollY:0,scrollTo(value){scrolls.push(value);},matchMedia(query){return query==='(prefers-color-scheme: dark)'?media:{matches:false};},addEventListener(name,fn){(windowListeners[name]||=[]).push(fn);}};
  Object.assign(window,win);
  class FixedDate extends Date {constructor(...args){super(...(args.length?args:[clock]));}static now(){return Date.parse(clock);}}
  let resolveFetch, rejectFetch;
  const fetchResult = new Promise((resolve,reject)=>{resolveFetch=resolve;rejectFetch=reject;});
  const context={window,document:doc,history,localStorage:storage,get sessionStorage(){if(blockedSession)throw Error('storage unavailable');return {getItem:k=>{sessionReads.push(k);return session.get(k)||null;},setItem:(k,v)=>session.set(k,v),removeItem:k=>session.delete(k)};},URL,URLSearchParams,Intl,Date:FixedDate,Set,Map,TextEncoder,Uint8Array,Blob,
    crypto:{getRandomValues(b){b.fill(++randoms);return b;}},
    matchMedia:window.matchMedia,navigator:{languages:browserLanguages,language:browserLanguage,sendBeacon(url,body){beacons.push({url,body});return true;},cookieEnabled:true,...nav},
    AbortSignal:{timeout(){return {testOnly:true};}},
    fetch(url,options){requests.push({url,options});return fetchResult;},console};
  let code=inline;
  if(enabled)code=code.replace('var ENABLED = false;', 'var ENABLED = true;');
  code=code.replace(/\}\)\(\);\s*$/,`globalThis.hub={get locale(){return locale;},L10N,SUPPORTED_LOCALES,canonicalLocale,localeFromLocation,localeFromBrowser,navigate,applyAppearance,appearanceHTML,changeLocale,siteUrl,languageHTML,holdingHTML,brandHTML,normaliseRegistry,normaliseProduct,applyRegistry,FALLBACK_REGISTRY,routeFromHash,refreshPages,registryStatusHTML,get state(){return registrySyncState;},get models(){return PRODUCT_MODELS;}};})();`);
  vm.createContext(context);vm.runInContext(appearanceBoot,context,{timeout:1500});vm.runInContext(code,context,{timeout:1500});
  const hub=context.hub;
  function response(data,type='application/json',ok=true){resolveFetch({ok,status:ok?200:503,headers:{get(){return type;}},text(){return Promise.resolve(typeof data==='string'?data:JSON.stringify(data));}});}
  if(network==='reject')rejectFetch(Error('synthetic offline'));
  return {hub,doc,line,nav:context.navigator,app,pages,metas,alternatives,requests,beacons,sessionReads,writes,historyEntries,historyWrites,scrolls,saved,session,listeners,windowListeners,response,storage,
    dispatchChange(target){for(const fn of listeners.change||[])fn({target});},
    dispatchDocument(name){for(const fn of listeners[name]||[])fn({});},
    sent(){return Promise.all(beacons.map(async item=>JSON.parse(await item.body.text())));},
    dispatchWindow(name,event={}){for(const fn of windowListeners[name]||[])fn(event);},
    setOSDark(value){dark=value;for(const fn of mediaListeners)fn({matches:value});},
    get location(){return location;},setLocation(url){location=new URL(url,location);},reject:rejectFetch};
}
const YES='yula_count_visits=yes';
const flush=()=>new Promise(resolve=>setImmediate(resolve));

for(const locale of locales){
  test(locale+': actual eight route renderers, localized copy, direction and metadata',()=>{
    const b=boot({locale});const h=b.hub,c=h.L10N[locale];
    assert.equal(h.locale,locale);assert.equal(b.doc.documentElement.lang,locale);assert.equal(b.doc.documentElement.dir,locale==='ar'?'rtl':'ltr');
    assert.equal(Object.keys(c.ui).length,41);assert.equal(Object.keys(c.products).length,7);
    assert.ok(Object.values(c.ui).every(value=>typeof value==='string'&&value.trim()&&!/TODO|FIXME/.test(value)));
    assert.equal(b.pages.size,8);
    assert.ok(b.pages.get('pg-holding').html.includes(c.ui.title));
    for(const key of keys){
      const rendered=key==='holding'?h.holdingHTML():h.brandHTML(key);
      assert.ok(rendered.includes(c.ui.registryLoading));assert.ok(rendered.includes(c.ui.privacy));assert.ok(rendered.includes(c.ui.support));
      assert.ok(!/undefined|\[object Object\]/.test(rendered));
      assert.equal((rendered.match(/<option /g)||[]).length,17);
      assert.ok(rendered.includes('value="'+locale+'" lang="'+locale+'" dir="'+c.dir+'" selected'));
    }
    for(const model of h.models){assert.equal(model.sub,c.products[model.slug][0]);assert.ok(model.type.startsWith(c.products[model.slug][1]));}
    assert.equal(b.metas.get('meta[name="description"]').content,c.ui.description);
    assert.equal(b.metas.get('meta[property="og:locale"]').content,c.og);
    assert.equal(new Set(b.alternatives.map(m=>m.content)).size,13);assert.ok(!b.alternatives.some(m=>m.content===c.og));
    assert.equal(h.siteUrl('/privacy'),'https://yulalab.com/'+locale+'/privacy');
    assert.ok(b.app.innerHTML.includes('dir="ltr"'));assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
  });

  test(locale+': rejected registry keeps the localized saved directory and stale status once the embedded windows lapse',async()=>{
    const b=boot({locale,network:'reject',clock:LAPSED+'T09:00:00Z'});await flush();
    assert.equal(b.hub.state,'fallback');assert.equal(b.pages.size,8);
    assert.ok(b.hub.registryStatusHTML().includes(b.hub.L10N[locale].ui.registryUnavailable));
    const life=b.hub.models.find(m=>m.slug==='lifeos');
    assert.equal(life.storeStates.ios,'stale');assert.equal(life.stores.ios,null);
    assert.ok(life.type.includes(b.hub.L10N[locale].ui.verificationNeeded));
    assert.equal(b.requests.length,1);assert.equal(b.requests[0].options.credentials,'omit');
  });

  test(locale+': embedded registry is current at the fixed date, lists Ostinato live and no Burun Farki',async()=>{
    const b=boot({locale,network:'reject'});await flush();
    assert.equal(b.hub.state,'fallback');assert.equal(JSON.stringify(b.hub.models.map(m=>m.slug).sort()),JSON.stringify(['braavolabs','choreia','gravita','jablab','lifeos','lissom','ostinato']));
    const ostinato=b.hub.models.find(m=>m.slug==='ostinato');
    assert.equal(ostinato.lifecycle,'live');assert.equal(ostinato.storeStates.ios,'live');assert.equal(ostinato.stores.ios,'https://apps.apple.com/app/id6794717868');
    assert.ok(ostinato.type.startsWith(b.hub.L10N[locale].products.ostinato[1]+' · '+b.hub.L10N[locale].ui.live));
    assert.equal(ostinato.tagline,b.hub.L10N[locale].ui.ostinatoTagline);
    assert.ok(!/Burun|burunfark/i.test(b.app.innerHTML));assert.ok(!b.app.innerHTML.includes('YULA Lab'));assert.ok(!b.app.innerHTML.includes('YULA LAB'));
    assert.equal(JSON.stringify(b.hub.models.slice(0,3).map(m=>m.slug)),JSON.stringify(['braavolabs','lifeos','ostinato']));
  });

  test(locale+': successful synthetic registry uses dated current links and local copy',async()=>{
    const b=boot({locale});const fixture=JSON.parse(JSON.stringify(b.hub.FALLBACK_REGISTRY));
    for(const p of fixture.products){p.updatedAt=TODAY;for(const item of [...p.surfaces,...p.claims]){item.verifiedAt=TODAY;item.expiresAt=TOMORROW;}}
    b.response(fixture);await flush();
    assert.equal(b.hub.state,'network');assert.ok(b.app.innerHTML.includes(b.hub.L10N[locale].ui.registryReady));
    assert.equal(b.hub.models.find(m=>m.slug==='lifeos').stores.ios,'https://apps.apple.com/app/id6771527233');
    assert.ok(b.hub.models.find(m=>m.slug==='braavolabs').stats.includes(b.hub.L10N[locale].ui.providers+': 14'));
  });

  test(locale+': attribution branch uses the current locale only under a synthetic enabled flag',async()=>{
    const b=boot({locale,enabled:true,cookie:YES});assert.equal(b.beacons.length,1);
    assert.equal(JSON.parse(await b.beacons[0].body.text()).locale,locale);
    assert.equal(JSON.parse(await b.beacons[0].body.text()).product,'lifeos');
    assert.ok(/var ENABLED = false;/.test(inline));
  });

  test(locale+': native appearance selection updates all controls without navigation, refetch or attribution',()=>{
    const b=boot({locale,storedAppearance:'system',osDark:true,search:'?lang='+locale+'&utm_source=fixture'});
    const page=b.pages.get('pg-lo'), select=page.appearance;
    assert.ok(select.getAttribute('aria-label').trim());
    assert.ok([...b.pages.values()].every(item=>item.statuses.length===1));
    const url=b.location.href, historyCount=b.historyWrites.length;
    b.doc.activeElement=select;select.value='light';b.dispatchChange(select);
    assert.equal(b.doc.documentElement.dataset.themePreference,'light');
    assert.equal(b.doc.documentElement.dataset.theme,'light');
    assert.equal(b.doc.documentElement.style.colorScheme,'light');
    assert.equal(b.doc.documentElement.classList.contains('dark'),false);
    assert.equal(b.metas.get('meta[name="theme-color"]').content,'#f5f3ee');
    assert.equal(b.saved.get('yula.appearance.v1'),'light');
    assert.equal(b.doc.activeElement,select);assert.ok(page.active);
    assert.equal(b.location.href,url);assert.equal(b.historyWrites.length,historyCount);
    assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
    assert.ok([...b.pages.values()].every(item=>item.appearance.value==='light'));
    assert.ok([...b.pages.values()].every(item=>item.statuses.every(status=>status.textContent==='')));
    assert.deepEqual(b.writes,[['yula.appearance.v1','light']]);
  });
}

test('selection preserves hash/query, focus, stored preference and history route',()=>{
  const b=boot({search:'?utm_source=fixture&lang=tr',hash:'#lifeos'});
  for(const locale of locales.slice(1)){
    const page=b.pages.get('pg-lo');b.doc.activeElement=page.select;
    b.hub.changeLocale(locale);
    assert.equal(b.location.searchParams.get('lang'),locale);assert.equal(b.location.searchParams.get('utm_source'),'fixture');assert.equal(b.location.hash,'#lifeos');
    assert.equal(b.saved.get('yula.links.locale'),locale);assert.equal(b.doc.activeElement.page.id,'pg-lo');assert.equal(b.doc.documentElement.dir,locale==='ar'?'rtl':'ltr');
  }
  b.setLocation(b.historyEntries[0]);b.windowListeners.popstate.forEach(fn=>fn());assert.equal(b.hub.locale,'tr');assert.ok(b.pages.get('pg-lo').active);
  assert.equal(b.beacons.length,0);assert.ok(b.writes.every(([key])=>key==='yula.links.locale'));
});

test('URL choice wins, aliases normalize, unknown input and blocked storage remain bounded',()=>{
  assert.equal(boot({locale:'de',stored:'ar'}).hub.locale,'de');
  assert.equal(boot({search:'?lang=PT-br'}).hub.locale,'pt-BR');
  const preference=boot({search:'?utm_source=fixture',stored:'ja'});assert.equal(preference.hub.locale,'ja');assert.equal(preference.location.searchParams.get('lang'),'ja');
  assert.equal(boot({search:'?lang=xx',stored:'ar'}).hub.locale,'en');
  const blocked=boot({blockedStorage:true});blocked.hub.changeLocale('ar');assert.equal(blocked.hub.locale,'ar');assert.equal(blocked.location.searchParams.get('lang'),'ar');
  blocked.hub.changeLocale('unsupported');assert.equal(blocked.hub.locale,'ar');
});

// What the browser asks for never moves anybody: the page stays English, its address stays as it is, and one line offers.
function offered(options,expected){
  const b=boot({search:'?utm_source=fixture',...options}),[link,close]=b.line.children;
  assert.equal(b.hub.locale,'en');assert.equal(b.doc.documentElement.lang,'en');assert.equal(b.location.search,'?utm_source=fixture');
  assert.equal(b.historyWrites.length,0);assert.equal(b.writes.length,0);
  assert.equal(b.line.hidden,expected===null);
  if(expected===null){assert.equal(b.doc.documentElement.style.paddingBottom,undefined);return b;}
  assert.equal(b.line.lang,expected);assert.equal(link.lang,expected);assert.equal(link.hreflang,expected);
  assert.equal(b.line.dir,expected==='ar'?'rtl':'ltr');
  assert.ok(link.textContent.trim());assert.equal(b.line.attrs['aria-label'],link.textContent);assert.ok(close.attrs['aria-label'].trim());
  assert.equal(link.href,'/?utm_source=fixture&lang='+expected+'#lifeos');
  assert.equal(b.doc.documentElement.style.paddingBottom,'45px');
  return b;
}
const click=(extra={})=>({prevented:false,preventDefault(){this.prevented=true;},...extra});

test('URL and saved preference choose; ordered browser preferences only offer',()=>{
  assert.equal(boot({search:'?lang=pl',stored:'ar',browserLanguages:['ja-JP']}).hub.locale,'pl');
  assert.equal(boot({search:'',stored:'ko',browserLanguages:['ja-JP']}).hub.locale,'ko');
  offered({stored:'unknown',browserLanguages:['xx-YY','fr-CA','de-DE']},'fr');
  offered({blockedStorage:true,browserLanguages:['pt-PT']},'pt-BR');
  assert.equal(boot({search:'?lang=unknown',stored:'ko',browserLanguages:['ja-JP']}).hub.locale,'en');
  assert.equal(boot({search:'?lang=',stored:'ko',browserLanguages:['ja-JP']}).hub.locale,'en');
  offered({browserLanguages:['es-MX']},'es-419');
});

test('an address without a language is English, whatever the browser asks for',()=>{
  for(const code of locales){
    const b=boot({search:'',hash:'',browserLanguages:[code]});
    assert.equal(b.hub.locale,'en',code);assert.equal(b.location.href,'https://links.yulalab.com/',code);
    assert.equal(b.line.hidden,code==='en',code);
    assert.equal(b.metas.get('meta[property="og:url"]').content,'https://links.yulalab.com/');
  }
});

test('the line offers every other language in its own words, and nobody who chose or reads English sees it',()=>{
  const words=new Set();
  for(const code of locales.slice(2).concat('tr'))words.add(offered({browserLanguages:[code]},code).line.children[0].textContent);
  assert.equal(words.size,13);
  offered({browserLanguages:['en-GB','de']},null);offered({browserLanguages:['nl','sv']},null);
  for(const options of [{search:'?lang=en'},{search:'?lang=fr'},{search:'',stored:'en'},{search:'',stored:'ja'}]){
    assert.equal(boot({...options,browserLanguages:['de']}).line.hidden,true,JSON.stringify(options));
  }
});

test('the link of the line chooses like the menu; a new tab opens its address and leaves this page alone',()=>{
  const b=offered({browserLanguages:['de-DE']},'de'),link=b.line.children[0];
  const tab=click({metaKey:true});link.on.click(tab);
  assert.equal(tab.prevented,false);assert.equal(b.hub.locale,'en');assert.equal(b.line.hidden,false);
  const here=click();link.on.click(here);
  assert.equal(here.prevented,true);assert.equal(b.hub.locale,'de');assert.equal(b.saved.get('yula.links.locale'),'de');
  assert.equal(b.location.search+b.location.hash,'?utm_source=fixture&lang=de#lifeos');assert.ok(b.pages.get('pg-lo').active);
  assert.equal(b.line.hidden,true);assert.equal(b.doc.documentElement.style.paddingBottom,'');assert.equal(b.doc.activeElement,b.app);
  // "Back" returns to the English page that was left; the next page of the visit is German again.
  b.setLocation(b.historyEntries[0]);b.windowListeners.popstate.forEach(fn=>fn());assert.equal(b.hub.locale,'en');
});

test('"back" shows every page in the language it was left in',()=>{
  const back=b=>{b.setLocation(b.historyEntries.pop());b.windowListeners.popstate.forEach(fn=>fn());};
  // Two pages in English, then the menu, then back over both.
  const b=offered({browserLanguages:['de']},'de');b.hub.navigate('ostinato');b.hub.changeLocale('ko');
  back(b);assert.equal(b.hub.locale,'en');assert.ok(b.pages.get('pg-ostinato').active);
  back(b);assert.equal(b.hub.locale,'en');assert.ok(b.pages.get('pg-lo').active);
  // The line closed first: English is saved, the address still names nothing.
  const closed=offered({browserLanguages:['de']},'de');closed.line.children[1].on.click();closed.hub.changeLocale('ko');
  back(closed);assert.equal(closed.hub.locale,'en');
});

test('closing the line keeps English and is remembered; the menu ends it as well',()=>{
  const b=offered({browserLanguages:['ar']},'ar');b.line.children[1].on.click();
  assert.equal(b.line.hidden,true);assert.equal(b.hub.locale,'en');assert.deepEqual(b.writes,[['yula.links.locale','en']]);
  assert.equal(b.doc.activeElement,b.app);assert.equal(b.location.search,'?utm_source=fixture');
  assert.equal(boot({search:'',stored:b.saved.get('yula.links.locale'),browserLanguages:['ar']}).line.hidden,true);
  const blocked=offered({blockedStorage:true,browserLanguages:['ar']},'ar');blocked.line.children[1].on.click();assert.equal(blocked.line.hidden,true);
  const menu=offered({browserLanguages:['ar']},'ar');menu.hub.changeLocale('ko');assert.equal(menu.line.hidden,true);
});

test('the link of the line follows the product page that is open',()=>{
  const b=offered({browserLanguages:['pl']},'pl');
  b.setLocation('/?utm_source=fixture#gravita');b.line.on.focusin();
  assert.equal(b.line.children[0].href,'/?utm_source=fixture&lang=pl#gravita');
  b.setLocation('/#ostinato');b.line.on.pointerover();assert.equal(b.line.children[0].href,'/?lang=pl#ostinato');
});

for(const [input,expected] of [['it-IT','it'],['ko-KR','ko'],['id-ID','id'],['pl-PL','pl'],['hi-IN','hi'],['en-GB','en'],['de-AT','de'],['ar-EG','ar']]){
  test('ordered browser regional preference '+input+' stands for '+expected,()=>{
    const b=offered({browserLanguages:['unsupported',input,'tr']},expected==='en'?null:expected);
    assert.equal(b.hub.localeFromBrowser(),expected);
    b.hub.changeLocale(expected);
    assert.equal(b.hub.locale,expected);assert.equal(b.doc.documentElement.dir,expected==='ar'?'rtl':'ltr');
  });
}

for(const alias of ['zh-Hans','zh-CN','zh-SG','zh-Hans-CN','zh-Hans-SG','ZH-hans-cn']){
  test('explicit Simplified Chinese '+alias+' normalizes in URL, storage and browser preferences',()=>{
    assert.equal(boot({search:'?lang='+alias}).hub.locale,'zh-Hans');
    assert.equal(boot({search:'',stored:alias,browserLanguages:['fr-FR']}).hub.locale,'zh-Hans');
    const b=offered({browserLanguages:[alias,'ko-KR']},'zh-Hans');b.line.children[0].on.click(click());
    assert.equal(b.hub.locale,'zh-Hans');assert.equal(b.location.searchParams.get('lang'),'zh-Hans');
  });
}

for(const unsupported of ['zh','zh-TW','zh-HK','zh-MO','zh-Hant','zh-Hant-TW','zh-Hant-CN']){
  test('Traditional or unspecified Chinese '+unsupported+' does not imply Simplified Chinese',()=>{
    offered({browserLanguages:[unsupported,'pl-PL']},'pl');
    offered({browserLanguages:[unsupported]},null);
    offered({stored:unsupported,browserLanguages:['ko-KR']},'ko');
    assert.equal(boot({search:'?lang='+unsupported,stored:'zh-Hans'}).hub.locale,'en');
  });
}

test('a non-array browser language source uses navigator.language; malformed entries are skipped',()=>{
  offered({browserLanguage:'fr-CA'},'fr');
  offered({browserLanguages:[null,17,'zh-TW','ko-KR']},'ko');
  offered({browserLanguages:[],browserLanguage:'fr-CA'},null);
});

test('prepaint and runtime honour saved appearance and follow system changes only in system mode',()=>{
  const b=boot({storedAppearance:'system',osDark:true});
  const select=b.pages.get('pg-lo').appearance;
  assert.equal(b.doc.documentElement.dataset.themePreference,'system');
  assert.equal(b.doc.documentElement.dataset.theme,'dark');
  assert.equal(b.metas.get('meta[name="theme-color"]').content,'#09060e');
  b.setOSDark(false);assert.equal(b.doc.documentElement.dataset.theme,'light');
  assert.equal(b.pages.get('pg-lo').appearance,select);assert.equal(select.value,'system');
  select.value='dark';b.dispatchChange(select);b.setOSDark(true);b.setOSDark(false);
  assert.equal(b.doc.documentElement.dataset.themePreference,'dark');assert.equal(b.doc.documentElement.dataset.theme,'dark');
  assert.equal(b.doc.documentElement.classList.contains('dark'),true);
  select.value='system';b.dispatchChange(select);assert.equal(b.doc.documentElement.dataset.theme,'light');
  assert.equal(b.saved.get('yula.appearance.v1'),'system');assert.equal(b.requests.length,1);
  assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
});

for(const [saved,osDark,expected] of [['light',true,'light'],['dark',false,'dark'],['unexpected',false,'light'],[null,true,'dark']]){
  test('saved appearance '+String(saved)+' resolves against the OS without writing storage',()=>{
    const b=boot({storedAppearance:saved,osDark});
    assert.equal(b.doc.documentElement.dataset.theme,expected);
    assert.equal(b.pages.get('pg-lo').appearance.value,saved==='light'||saved==='dark'?saved:'system');
    assert.equal(b.writes.length,0);assert.equal(b.requests.length,1);
  });
}

test('blocked storage keeps theme and language functional in the tab with localized status',()=>{
  const b=boot({locale:'ar',blockedStorage:true,osDark:false});
  const page=b.pages.get('pg-lo'),select=page.appearance;
  b.doc.activeElement=select;select.value='dark';b.dispatchChange(select);
  assert.equal(b.doc.documentElement.dataset.theme,'dark');assert.equal(b.doc.activeElement,select);
  assert.equal(b.saved.size,0);assert.equal(b.writes.length,0);
  assert.ok(page.statuses[0].textContent.trim());assert.ok(b.hub.appearanceHTML().includes(page.statuses[0].textContent));
  b.hub.changeLocale('pl');
  assert.equal(b.location.searchParams.get('lang'),'pl');assert.equal(b.location.hash,'#lifeos');
  assert.equal(b.doc.documentElement.dataset.theme,'dark');assert.equal(b.doc.documentElement.dir,'ltr');
  assert.equal(b.pages.get('pg-lo').appearance.value,'dark');assert.equal(b.doc.activeElement,b.pages.get('pg-lo').appearance);
  assert.ok(b.pages.get('pg-lo').statuses[0].textContent.trim());
  assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
});

test('write-only storage failure does not discard a readable stored preference',()=>{
  const b=boot({storedAppearance:'light',blockedStorageWrite:true,osDark:true});
  assert.equal(b.doc.documentElement.dataset.theme,'light');
  const select=b.pages.get('pg-lo').appearance;select.value='dark';b.dispatchChange(select);
  assert.equal(b.doc.documentElement.dataset.theme,'dark');assert.equal(b.saved.get('yula.appearance.v1'),'light');
  assert.ok(b.pages.get('pg-lo').statuses[0].textContent.trim());assert.equal(b.writes.length,0);
});

test('storage events synchronize appearance while foreign storage areas and unrelated keys are ignored',()=>{
  const b=boot({storedAppearance:'light',osDark:false});const url=b.location.href;
  b.dispatchWindow('storage',{key:'yula.appearance.v1',newValue:'dark',storageArea:{}});
  b.dispatchWindow('storage',{key:'unrelated',newValue:'dark',storageArea:b.storage});
  assert.equal(b.doc.documentElement.dataset.theme,'light');
  b.dispatchWindow('storage',{key:'yula.appearance.v1',newValue:'dark',storageArea:b.storage});
  assert.equal(b.doc.documentElement.dataset.theme,'dark');assert.equal(b.pages.get('pg-lo').appearance.value,'dark');
  b.dispatchWindow('storage',{key:'yula.appearance.v1',newValue:null,storageArea:b.storage});
  assert.equal(b.doc.documentElement.dataset.themePreference,'system');assert.equal(b.doc.documentElement.dataset.theme,'light');
  b.setOSDark(true);assert.equal(b.doc.documentElement.dataset.theme,'dark');
  b.dispatchWindow('storage',{key:null,newValue:null,storageArea:b.storage});
  assert.equal(b.pages.get('pg-lo').appearance.value,'system');assert.equal(b.writes.length,0);
  assert.equal(b.location.href,url);assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);
});

test('appearance focus and route survive locale and asynchronous directory refresh without another fetch',async()=>{
  const b=boot({storedAppearance:'system',osDark:false,search:'?lang=tr&utm_source=fixture'});
  const select=b.pages.get('pg-lo').appearance;b.doc.activeElement=select;select.value='dark';b.dispatchChange(select);
  b.hub.changeLocale('zh-Hans');
  const afterLocale=b.pages.get('pg-lo').appearance;
  assert.notEqual(afterLocale,select);assert.equal(b.doc.activeElement,afterLocale);assert.equal(afterLocale.value,'dark');
  const fixture=JSON.parse(JSON.stringify(b.hub.FALLBACK_REGISTRY));
  for(const product of fixture.products){product.updatedAt=TODAY;for(const item of [...product.surfaces,...product.claims]){item.verifiedAt=TODAY;item.expiresAt=TOMORROW;}}
  b.response(fixture);await flush();
  assert.equal(b.hub.state,'network');assert.ok(b.pages.get('pg-lo').active);
  assert.equal(b.doc.activeElement,b.pages.get('pg-lo').appearance);assert.notEqual(b.doc.activeElement,afterLocale);
  assert.equal(b.doc.activeElement.value,'dark');assert.equal(b.doc.documentElement.dataset.theme,'dark');
  assert.equal(b.location.hash,'#lifeos');assert.equal(b.location.searchParams.get('lang'),'zh-Hans');
  assert.equal(b.location.searchParams.get('utm_source'),'fixture');
  assert.ok(b.app.innerHTML.includes(b.hub.L10N['zh-Hans'].ui.registryReady));
  assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
});

test('offline directory refresh preserves appearance control focus and local-only preference',async()=>{
  const b=boot({locale:'ko',blockedStorage:true});const select=b.pages.get('pg-lo').appearance;
  b.doc.activeElement=select;select.value='light';b.dispatchChange(select);b.reject(Error('synthetic offline'));await flush();
  assert.equal(b.hub.state,'fallback');assert.equal(b.doc.activeElement,b.pages.get('pg-lo').appearance);
  assert.equal(b.doc.activeElement.value,'light');assert.equal(b.doc.documentElement.dataset.theme,'light');
  assert.ok(b.pages.get('pg-lo').statuses[0].textContent.trim());
  assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);assert.equal(b.writes.length,0);
});

test('popstate and hash routes change locale/page without resetting appearance or refetching',()=>{
  const b=boot({storedAppearance:'dark',search:'?lang=tr&utm_source=fixture'});
  b.hub.changeLocale('ar');
  b.setLocation('?lang=pl&utm_source=fixture#braavolabs');b.dispatchWindow('popstate');
  assert.equal(b.hub.locale,'pl');assert.ok(b.pages.get('pg-bl').active);assert.equal(b.doc.activeElement,b.app);
  assert.equal(b.doc.documentElement.dataset.theme,'dark');assert.equal(b.pages.get('pg-bl').appearance.value,'dark');
  b.setLocation('#ostinato');b.dispatchWindow('hashchange');
  assert.ok(b.pages.get('pg-ostinato').active);assert.equal(b.location.searchParams.get('lang'),'pl');
  assert.equal(b.doc.documentElement.dataset.theme,'dark');
  b.setLocation('#unknown-route');b.dispatchWindow('hashchange');assert.ok(b.pages.get('pg-holding').active);
  assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
});

test('history failure leaves native locale/theme selection usable without extra requests',()=>{
  const b=boot({locale:'tr',blockedHistory:true});
  b.hub.changeLocale('ar');assert.equal(b.hub.locale,'ar');assert.equal(b.doc.documentElement.dir,'rtl');
  const select=b.pages.get('pg-lo').appearance;select.value='light';b.dispatchChange(select);
  assert.equal(b.doc.documentElement.dataset.theme,'light');assert.equal(b.historyWrites.length,0);
  assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);
});

test('delegated native selection and in-hub navigation keep the locale contract wired',()=>{
  const b=boot({search:'?lang=de&utm_source=fixture'});
  b.listeners.change[0]({target:{value:'ar',matches:selector=>selector==='[data-language]'}});
  assert.equal(b.hub.locale,'ar');assert.equal(b.doc.documentElement.dir,'rtl');
  let prevented=false;
  b.listeners.click[0]({target:{closest:selector=>selector==='[data-nav]'?{getAttribute:()=> 'braavolabs'}:null},preventDefault(){prevented=true;}});
  assert.ok(prevented);assert.equal(b.location.hash,'#braavolabs');assert.equal(b.location.searchParams.get('lang'),'ar');assert.ok(b.pages.get('pg-bl').active);
  b.listeners.change[0]({target:{value:'en',matches:()=>false}});assert.equal(b.hub.locale,'ar');
  assert.equal(b.beacons.length,0);
});

test('non-JSON response fails into localized fallback without replacing the directory',async()=>{
  const b=boot({locale:'fr'});b.response('<html>offline</html>','text/html');await flush();
  assert.equal(b.hub.state,'fallback');assert.equal(b.pages.size,8);assert.ok(b.app.innerHTML.includes(b.hub.L10N.fr.ui.registryUnavailable));
});

for(const unsafeURL of ['javascript:alert(1)','https://apps.apple.com.attacker.invalid/app/fixture','https://fixture:fixture@apps.apple.com/app/fixture']){
  test('a synthetic disallowed registry URL is rejected without entering the rendered directory: '+unsafeURL,async()=>{
    const b=boot({locale:'pl'});const fixture=JSON.parse(JSON.stringify(b.hub.FALLBACK_REGISTRY));
    fixture.products.find(product=>product.slug==='lifeos').surfaces.find(surface=>surface.kind==='ios').url=unsafeURL;
    b.response(fixture);await flush();
    assert.equal(b.hub.state,'fallback');assert.equal(b.pages.size,8);
    assert.ok(!b.app.innerHTML.includes(unsafeURL));assert.equal(b.hub.models.find(model=>model.slug==='lifeos').stores.ios,'https://apps.apple.com/app/id6771527233');
    assert.ok(b.app.innerHTML.includes(b.hub.L10N.pl.ui.registryUnavailable));
    assert.equal(b.requests.length,1);assert.equal(b.beacons.length,0);
  });
}

test('synthetic attribution follows a later language change rather than the initial locale',async()=>{
  const b=boot({enabled:true,cookie:YES});b.hub.changeLocale('ar');
  b.setLocation('#holding');b.windowListeners.hashchange.forEach(fn=>fn());
  b.setLocation('#lifeos');b.windowListeners.hashchange.forEach(fn=>fn());
  assert.equal(b.beacons.length,2);
  assert.equal(JSON.parse(await b.beacons[0].body.text()).locale,'tr');
  assert.equal(JSON.parse(await b.beacons[1].body.text()).locale,'ar');
});

// ─── The visit count needs a yes (YL-034b). The rules are those of the site; the fixture names the source commit. ───
const rules=JSON.parse(fs.readFileSync(path.join(__dirname,'site-visit-rules.json'),'utf8'));
const productLink={target:{closest:selector=>selector==='a[href^="https://"]'?{href:'https://apps.apple.com/app/id6771527233'}:null}};
const asks=b=>b.doc.documentElement.dataset.visitQuestion==='open';
const clickProduct=b=>b.listeners.click.forEach(fn=>fn({...productLink,preventDefault(){}}));

test('the copies of the cookie name, campaign tags and texts are those of the site at the named commit',()=>{
  assert.match(rules.commit,/^[0-9a-f]{40}$/);
  const constant=name=>vm.runInNewContext('JSON.stringify('+inline.match(new RegExp('const '+name+' = ([\\s\\S]*?);\\n(?=const|function)'))[1]+')');
  assert.deepEqual(JSON.parse(constant('VISIT_TAGS')),rules.tags);
  assert.deepEqual(JSON.parse(constant('VISIT_TEXTS')),rules.texts);
  assert.equal(JSON.parse(constant('VISIT_COOKIE')),rules.cookie);
  assert.equal(JSON.parse(constant('VISIT_OLD_REFUSAL')),rules.oldRefusal);
  assert.deepEqual(Object.keys(rules.texts),locales);
  assert.equal(rules.otherTag,'other');
  assert.equal(YES,rules.cookie+'=yes');
});

test('switched off: no question, no link, no listener, nothing touched, also over a stored yes',()=>{
  const off=boot({cookie:YES}), on=boot({enabled:true,cookie:YES});
  assert.ok(!/sb-ask|opt-out|visit-choice/.test(off.app.innerHTML));assert.ok(!asks(off));
  assert.equal(off.beacons.length,0);assert.equal(off.session.size,0);assert.equal(off.sessionReads.length,0);
  assert.ok(!off.listeners.visibilitychange&&on.listeners.visibilitychange);
  assert.ok(off.listeners.click.length<on.listeners.click.length);
});

for(const locale of locales){
  test(locale+': the question stands on every page in the words of the site and leads to the choice in this language',()=>{
    const b=boot({locale,enabled:true}), copy=rules.texts[locale];
    const address='https://yulalab.com'+rules.choicePath+'?lang='+locale;
    assert.ok(asks(b));
    for(const page of b.pages.values()){
      const box=page.html.match(/<div class="sb-ask">[\s\S]*?<\/div>/)[0];
      for(const text of Object.values(copy))assert.ok(box.includes(text),text);
      assert.equal(page.html.split('href="'+address+'"').length-1,2,'question and footer');
      assert.ok(page.html.lastIndexOf(address)>page.html.indexOf('class="sb-foot"'),'the footer keeps the way to change it');
    }
    assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);assert.equal(b.sessionReads.length,0);
  });
  test(locale+': every link of the page keeps the language',()=>{
    const b=boot({locale});
    const own=[...b.app.innerHTML.matchAll(/href="(https:\/\/yulalab\.com[^"]*)"/g)].map(match=>match[1]);
    assert.ok(own.length>=9&&own.some(url=>url.includes("/projects/")),"8 footers, the home page and product pages");
    for(const url of own)assert.ok(url==='https://yulalab.com/'+locale||url.startsWith('https://yulalab.com/'+locale+'/'),url);
  });
  test(locale+': the address that yulalab.com/links leads to opens this language',()=>{
    const b=boot({search:'?lang='+locale,hash:'',stored:'de',browserLanguages:['fr']});
    assert.equal(b.hub.locale,locale);assert.ok(b.pages.get('pg-holding').active);assert.equal(b.doc.documentElement.lang,locale);
  });
}

test('an unknown language opens the default page without an error',()=>{
  for(const value of ['xx','','%00','constructor','__proto__','<b>']){
    const b=boot({search:'?lang='+encodeURIComponent(value),hash:'',stored:'de'});
    assert.equal(b.hub.locale,'en',value);assert.equal(b.pages.size,8);assert.ok(b.pages.get('pg-holding').active);
  }
});

for(const [name,options] of [
  ['no answer',{}],['a no',{cookie:'yula_count_visits=no'}],['a yes beside a no',{cookie:YES+'; yula_count_visits=no'}],
  ['the old refusal',{cookie:'yula_uncounted=1'}],['the old refusal over a yes',{cookie:YES+'; yula_uncounted=1'}],
  ['another value',{cookie:'yula_count_visits=yes1'}],['another cookie',{cookie:'xyula_count_visits=yes; yula_count_speed=yes'}],
  ['Global Privacy Control over a yes',{cookie:YES,nav:{globalPrivacyControl:true}}],['Do Not Track over a yes',{cookie:YES,nav:{doNotTrack:'1'}}],
  ['the old form of Do Not Track over a yes',{cookie:YES,win:{doNotTrack:'1'}}],
]){
  test('refused by '+name+': nothing is read, kept or sent, and what the tab still holds goes',()=>{
    const b=boot({enabled:true,search:'?lang=tr&utm_source=google',...options});
    b.session.set('yula.session','a'.repeat(32));b.session.set('yula.utm','{"source":"google"}');
    clickProduct(b);
    b.setLocation('#ostinato');b.dispatchWindow('hashchange');
    assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);assert.equal(b.sessionReads.length,0);
    assert.equal(b.requests.length,1,'only the product directory');
  });
}

test('who has answered, sends a signal or keeps no cookies is not asked',()=>{
  assert.ok(asks(boot({enabled:true})));assert.ok(asks(boot({enabled:true,cookie:'yula_count_visits=maybe'})));
  assert.ok(asks(boot({enabled:true,cookie:'yula_uncounted=0'})));
  for(const options of [{cookie:YES},{cookie:'yula_count_visits=no'},{cookie:'yula_uncounted=1'},{nav:{globalPrivacyControl:true}},{nav:{doNotTrack:'1'}},{nav:{doNotTrack:'yes'}},{win:{doNotTrack:'1'}},{nav:{cookieEnabled:false}}])
    assert.ok(!asks(boot({enabled:true,...options})),JSON.stringify(options));
});

test('a yes given in the other tab counts the open page once; a no taken there ends it and empties the tab',async()=>{
  const b=boot({enabled:true});
  b.doc.cookie=YES;b.dispatchDocument('visibilitychange');b.dispatchDocument('visibilitychange');
  assert.ok(!asks(b));assert.deepEqual((await b.sent()).map(e=>[e.event,e.product]),[['product_view','lifeos']]);assert.ok(b.session.size);
  b.doc.cookie='yula_count_visits=no';b.dispatchWindow('pageshow',{persisted:true});
  assert.equal(b.session.size,0);assert.ok(!asks(b));clickProduct(b);assert.equal(b.beacons.length,1);
  b.doc.cookie='';b.doc.visibilityState='hidden';b.dispatchDocument('visibilitychange');assert.ok(!asks(b));
  b.doc.visibilityState='visible';b.dispatchDocument('visibilitychange');assert.ok(asks(b),'after 12 months the question is open again');
});

test('the events are exactly what the site accepts: address, fields, page and target',async()=>{
  const b=boot({locale:'en',enabled:true,cookie:YES,search:'?lang=en&utm_source=google'});
  const link={target:{closest:()=>({href:'https://apps.apple.com/app/id6771527233?ct=jane#x'})}};
  for(const fn of b.listeners.auxclick){fn({...link,button:2});fn({...link,button:1});}
  const [view,click,...more]=await b.sent();assert.equal(more.length,0,'a right click is no visit to the store');
  const common={v:1,locale:'en',page:'/links/lifeos',session:view.session,source:'google',product:'lifeos'};
  assert.deepEqual(view,{...common,event:'product_view'});
  assert.deepEqual(click,{...common,event:'store_outbound',target:'https://apps.apple.com/app/id6771527233',targetCategory:'store'});
  assert.ok(b.beacons.every(item=>item.url==='https://yulalab.com/api/events'));
  assert.deepEqual([...b.session.keys()].sort(),['yula.session','yula.utm']);assert.equal(b.saved.size,0,'nothing outlives the tab');
});

for(const [name,leave] of [['coming back',b=>b.dispatchDocument('visibilitychange')],['a second window beside it',b=>b.dispatchWindow('focus')]]){
  test('a no taken elsewhere empties the tab without a click, on the start page too: '+name,()=>{
    const b=boot({enabled:true,cookie:YES,hash:''});clickProduct(b);assert.ok(b.session.size);
    b.doc.cookie='yula_count_visits=no';leave(b);assert.equal(b.session.size,0);
  });
}

test('before a yes the address of the visit is not looked at for campaign tags',()=>{
  const code=inline.slice(inline.indexOf('function track(event'));
  assert.ok(code.indexOf('if(!visitAllowed())')<code.indexOf('utm()'));
  assert.equal(inline.split('utm()').length-1,2,'its definition and the one call after the consent');
  assert.equal(inline.split("'utm_'").length-1,1);
});

test('the question is shown only while it is open, and hands its focus to the footer when it closes',()=>{
  const css=html.match(/<style>([\s\S]*?)<\/style>/)[1];
  assert.deepEqual(css.split('\n').filter(line=>/\.sb-ask\s*\{/.test(line)).map(line=>line.match(/^(.*?)\{.*?(display:\w+)/).slice(1)),
    [['.sb-ask','display:none'],['html[data-visit-question] .sb-ask','display:block']]);
  for(const [from,want] of [['visit-question',1],['language',0]]){
    const b=boot({enabled:true});let moved=0;
    b.metas.set('.page.active [data-focus="visit-choice"]',{focus(){moved++;}});
    b.doc.activeElement={getAttribute:()=>from};b.doc.cookie=YES;b.dispatchDocument('visibilitychange');
    assert.equal(moved,want,from);assert.ok(!asks(b));
  }
});

test('only sendBeacon: missing, refusing or failing, no other request takes its place',()=>{
  for(const sendBeacon of [undefined,()=>false,()=>{throw Error('blocked');}]){
    const b=boot({enabled:true,cookie:YES,nav:{sendBeacon}});clickProduct(b);
    assert.equal(b.requests.length,1);assert.ok(b.requests[0].url.endsWith('/portfolio-registry.json'));assert.equal(b.pages.size,8);
  }
});

test('an unknown campaign tag becomes other before it is kept; a malformed one is dropped',async()=>{
  const b=boot({enabled:true,cookie:YES,search:'?lang=tr&utm_source=google&utm_medium=jane.doe&utm_campaign=constructor&utm_content=a%20b'});
  assert.equal(b.session.get('yula.utm'),'{"source":"google","medium":"other","campaign":"other"}');
  const [event]=await b.sent();
  assert.deepEqual([event.source,event.medium,event.campaign,event.content],['google','other','other',undefined]);
  // A value of the tab from before this rule is checked again.
  const later=boot({enabled:true,search:'?lang=tr'});
  later.session.set('yula.utm','{"source":"jane.doe","medium":"qr","content":7,"extra":"x"}');
  later.doc.cookie=YES;clickProduct(later);
  const [click]=await later.sent();
  assert.deepEqual([click.source,click.medium,click.content,click.extra],['other','qr',undefined,undefined]);
});

test('blocked storage: one value for the page load, another one for the next',async()=>{
  const b=boot({enabled:true,cookie:YES,blockedSession:true});clickProduct(b);clickProduct(b);
  const values=(await b.sent()).map(event=>event.session);
  assert.equal(values.length,3);assert.equal(new Set(values).size,1);assert.match(values[0],/^[0-9a-f]{32}$/);
  b.doc.cookie='yula_count_visits=no';clickProduct(b);b.doc.cookie=YES;clickProduct(b);
  assert.notEqual((await b.sent()).at(-1).session,values[0],'a value does not outlive a no');
});

test('before a yes the page looks at the signals of the browser and the stored answer first, and at nothing else for the count',()=>{
  const read=[];
  const watch=(target,key,value)=>Object.defineProperty(target,key,{configurable:true,enumerable:true,get(){read.push(key);return value();}});
  let cookie='';const b=boot({enabled:true});
  watch(b.doc,'cookie',()=>cookie);watch(b.doc,'prerendering',()=>false);watch(b.nav,'globalPrivacyControl',()=>false);watch(b.nav,'webdriver',()=>false);
  clickProduct(b);assert.deepEqual(read,['globalPrivacyControl','cookie']);
  read.length=0;b.dispatchDocument('visibilitychange');assert.deepEqual(read.slice(0,2),['globalPrivacyControl','cookie']);assert.ok(!read.includes('webdriver'));
  read.length=0;cookie=YES;clickProduct(b);assert.deepEqual(read,['globalPrivacyControl','cookie','globalPrivacyControl','cookie','prerendering','webdriver']);
  assert.equal(b.beacons.length,1);
});

test('before a yes neither the link that was pressed nor the address of the page is read for the count',()=>{
  const reads=[];
  const link={get href(){reads.push('href');return 'https://apps.apple.com/app/id6771527233';}};
  const press=b=>b.listeners.click.forEach(fn=>fn({target:{closest:selector=>selector==='a[href^="https://"]'?link:null},preventDefault(){}}));
  for(const cookie of ['','yula_count_visits=no','yula_uncounted=1']){
    const b=boot({enabled:true,cookie});press(b);assert.deepEqual(reads,[]);
    assert.equal(b.beacons.length,0);
  }
  const b=boot({enabled:true,cookie:YES});press(b);assert.deepEqual(reads,['href']);
  const source=html.slice(html.indexOf('function reportCurrentView()'));
  assert.match(source,/^function reportCurrentView\(\)\{ if\(!visitAllowed\(\)\) return; /);
});

test('a page opened in advance sends, keeps and asks nothing until it is shown; a browser under test control never',async()=>{
  const b=boot({enabled:true,cookie:YES,docProps:{prerendering:true}});clickProduct(b);
  assert.equal(b.beacons.length,0);assert.equal(b.session.size,0);
  b.doc.prerendering=false;b.dispatchDocument('prerenderingchange');
  assert.deepEqual((await b.sent()).map(event=>event.event),['product_view']);
  const asked=boot({enabled:true,docProps:{prerendering:true}});assert.ok(!asks(asked));
  asked.doc.prerendering=false;asked.dispatchDocument('prerenderingchange');assert.ok(asks(asked));
  const robot=boot({enabled:true,cookie:YES,nav:{webdriver:true}});clickProduct(robot);
  assert.equal(robot.beacons.length,0);assert.equal(robot.session.size,0);
});

test('both exact script digests are pinned in HTML and Netlify headers; attribution remains off',()=>{
  assert.equal(scripts.length,2);
  for(const name of ['index.html','_headers']){
    const source=fs.readFileSync(path.join(repo,name),'utf8');
    const directive=source.match(/script-src ([^;]+)/)[1];
    const actual=[...directive.matchAll(/'sha256-([^']+)'/g)].map(match=>match[1]);
    const expected=scripts.map(script=>crypto.createHash('sha256').update(script).digest('base64'));
    const page=path.join(repo,'lifeos/auth/confirm.html'); // YL-095: exists only while an app link file is switched on
    if(name==='_headers'&&fs.existsSync(page)){
      expected.push(crypto.createHash('sha256').update(fs.readFileSync(page,'utf8').match(/<script>([\s\S]*?)<\/script>/)[1]).digest('base64'));
    }
    assert.deepEqual(actual,expected,name);
    assert.deepEqual(directive.trim().split(/\s+/),expected.map(digest=>"'sha256-"+digest+"'"),name+': no additional script sources');
    assert.ok(!/unsafe-inline|unsafe-eval|https?:/.test(directive),name);
  }
  const redirects=fs.readFileSync(path.join(repo,'_redirects'),'utf8').split('\n').filter(line=>line.trim());
  assert.equal(redirects.length,16);
  assert.ok(!html.includes('locale:\'tr\', page:'));assert.ok(/var ENABLED = false;/.test(inline));
});

test('names and addresses shown in capitals are marked English, so a Turkish page writes no dotted capitals',()=>{
  const b=boot({locale:'tr'});
  for(const [start,count] of [[/<span class="sb-tile-name"[^>]*>/g,1],[/<div class="sb-prod-name"><bdi[^>]*>/g,1],
    [/<div class="sb-url-name"[^>]*>/g,2],[/<div class="sb-platbtn-n"[^>]*>/g,2],[/<span dir="ltr"[^>]*>(?=[^<]*\/projects\/)/g,1]]){
    const found=b.app.innerHTML.match(start)||[];
    assert.ok(found.length>=count,start.source+' not found');
    for(const tag of found)assert.ok(tag.includes('lang="en"'),tag);
  }
  assert.ok(b.app.innerHTML.includes('● LIFEOS')&&!b.app.innerHTML.includes('● LİFEOS'));
});
