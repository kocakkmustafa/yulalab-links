// YL-095: the page behind an app link (.github/app-links/confirm.html), run as a browser would run it.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const html=fs.readFileSync(path.join(__dirname,'../app-links/confirm.html'),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const LOCALES=['tr','en','es-419','pt-BR','de','fr','ja','ar','it','ko','id','pl','hi','zh-Hans'];

function open(search,languages=['en-US']){
  const nodes={text:{},computer:{},get:{},open:{hidden:true,href:'/'}};
  const document={documentElement:{},getElementById:id=>nodes[id]};
  vm.runInNewContext(script,{window:{location:{search}},document,navigator:{languages},URLSearchParams});
  return {...nodes,root:document.documentElement};
}

test('a valid code is handed to the app unchanged, for both kinds of mail',()=>{
  for(const type of ['signup','recovery']){
    const page=open('?token_hash=pkce_Ab-9&type='+type);
    assert.equal(page.open.hidden,false);
    assert.equal(page.open.href,'io.supabase.lifeos://login-callback?token_hash=pkce_Ab-9&type='+type);
  }
});

test('anything else gives no app button and shows no part of the address',()=>{
  const long='a'.repeat(513);
  for(const search of ['','?token_hash=abc','?type=signup','?token_hash=&type=signup','?token_hash=abc&type=magiclink',
    '?token_hash=abc&type=SIGNUP','?token_hash=a&token_hash=b&type=signup','?token_hash=a&type=signup&type=recovery',
    '?token_hash=a%26x%3D1&type=signup','?token_hash=%22%3E%3Cimg%3E&type=signup','?token_hash=abc%0A&type=signup',
    '?token_hash='+long+'&type=signup','?token_hash=%FF&type=signup']){
    const page=open(search);
    assert.equal(page.open.hidden,true,search);
    assert.equal(page.open.href,'/',search);
    assert.equal(page.text.textContent,'This link is incomplete. Ask for a new e-mail in the app.',search);
  }
});

test('14 languages: from the address first, then from the device, English otherwise',()=>{
  const seen=new Set();
  for(const code of LOCALES){
    const page=open('?token_hash=abc&type=signup&lang='+code);
    assert.equal(page.root.lang,code);
    assert.equal(page.root.dir,code==='ar'?'rtl':'ltr');
    assert.equal(page.get.href,'/?lang='+code+'#lifeos');
    for(const text of [page.text.textContent,page.computer.textContent,page.open.textContent,page.get.textContent,open('?lang='+code).text.textContent]){
      assert.ok(text,code);
      seen.add(text);
    }
    assert.ok(page.open.textContent.includes('LifeOS')&&page.get.textContent.includes('LifeOS'),code);
  }
  assert.equal(seen.size,LOCALES.length*5,'no text is missing or shared');
  for(const [device,code] of [['de-AT','de'],['es-ES','es-419'],['pt-PT','pt-BR'],['zh-CN','zh-Hans'],['nl-NL','en']]){
    assert.equal(open('',[device]).root.lang,code);
  }
  assert.equal(open('?lang=constructor',['nl','pl']).root.lang,'pl');
});

test('the page loads nothing, sends no referrer and stays out of search',()=>{
  assert.match(html,/<meta name="robots" content="noindex">/);
  assert.match(html,/<meta name="referrer" content="no-referrer">/);
  assert.ok(!/<link|<img|<iframe|<form|@import|url\(|https?:|\ssrc=|\son\w+=|innerHTML|fetch\(/i.test(html));
  assert.equal(html.match(/<script/g).length,1);
});
