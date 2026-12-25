# links.yulalab.com

Yula Lab ürün dizini ve doğrulanmış bağlantı hub'ı. Vanilla HTML/CSS/JS kullanır; build ve çalışma zamanı bağımlılığı yoktur.

## Public truth sözleşmesi

- Ürün adı, lifecycle, güncel web/store yüzeyleri ve gösterilen sayısal claim'ler `https://yulalab.com/portfolio-registry.json` kaynağından gelir.
- Canlı/beta ürünler önce; araştırma ürünleri açıkça `Araştırma` olarak render edilir. Archived kayıtlar gösterilmez.
- Ağ cevabı JSON değilse (JSON olmayan ya da meydan okuma sayfası dönen yanıt), tarih/şema/URL doğrulaması geçmiyorsa veya fetch başarısızsa sayfa fail-closed son bilinen snapshot'a döner.
- Teknik registry uyarısı sabit bir alt şerit olarak gösterilmez; ağ/veri hatalarında güvenli fallback davranışı korunur. Tarihi dolmuş web/store yüzeyi `current/live` kabul edilmez ve dış CTA olarak render edilmez.
- Registry metni HTML olarak işlenmez; text escape edilir. Yüzey URL'leri ürün + yüzey türü bazlı HTTPS host allowlist'inden geçer. Registry sosyal hesap üretemez.
- Doğrulanmış sosyal allowlist yalnız Yula Lab X ve Instagram hesaplarını içerir. Diğer kutular güvenli `SOON` durumundadır.

Son bilinen canonical snapshot:

```text
verifiedAt: 2026-12-23
source registry SHA-256: 104f3aa1f7b065e3c0c160f155e03f7939cdf77a6146a2a72a94fce2ba5d38f3
```

## Sürüm eşliği ve güvenli geri dönüş (YL-023)

- Sürüm özeti = kayıt baytlarının SHA-256 değeri + `asOf` + ürün başına `updatedAt`. `registry-parity.py` bunu vendored kopyada, README anlık görüntüsünde ve `index.html` gömülü yedeğinde karşılaştırır; site dosyası verilirse (`registry-parity.py <yulalab-web>/public/portfolio-registry.json` ya da `YULALAB_WEB_REGISTRY`) kopya eskiyse ya da farklıysa kırmızıdır. CI'da site dosyası yoktur: o yarı "SKIPPED" yazılır, kanıt sayılmaz. `--self-test` eski, yeni, farklı ve sürüklenmiş kopyanın kırmızı olduğunu kanıtlar.
- `links-contract.test.cjs` gerçek hub betiğini VM'de koşar: bilinmeyen, kaldırılmış, bozuk, kodlanmış, büyük/küçük harfli, eğik çizgili ve iç içe adreslerde tam bir sayfa görünür kalır ve adres hub'dan çıkmaz; sorgu değeri işaretlemeye yansımaz; bozuk kayıt cevabı gömülü anlık görüntüde kalır; mağaza bağlantısı yalnız kayıtta doğrulanmış, tarihi geçerli yüzey için vardır (7 ürün x iOS/Android).
- Barındırıcıda bilinmeyen yol, yönlendirmesiz 404 alır (`url-matrix-contract.py`); canlı kodlar bu depodan doğrulanmaz.

## Rotalar

| Canonical route | Hash route | Lifecycle |
|---|---|---|
| `/braavolabs` | `#braavolabs` | Beta |
| `/lifeos` | `#lifeos` | Canlı |
| `/gravita` | `#gravita` | Araştırma |
| `/lissom` | `#lissom` | Araştırma |
| `/jablab` | `#jablab` | Araştırma |
| `/ostinato` | `#ostinato` | Canlı |
| `/choreia` | `#choreia` | Araştırma |

16 kısa yol `_redirects` içinde (302) hash rotalarına yönlenir. Router browser back/forward, keyboard navigation ve ürün bazlı `document.title` davranışını korur.

## Güvenlik ve dayanıklılık

- CSP header ve eşdeğer meta policy; inline JavaScript SHA-256 ile sabittir.
- `frame-src`, `object-src`, `base-uri`, `form-action` ve `frame-ancestors` fail-closed; yalnız canonical registry/event origin'i için `connect-src` açıktır.
- Ziyaret sayımı (`var ENABLED`) varsayılan kapalıdır; kapalıyken soru da bağlantı da görünmez. Sitedeki sayımla aynı sürümde ya da ondan sonra açılır.
  - Açıkken saklanmış bir evet (`yula_count_visits=yes`, yulalab.com çerezi) olmadan seçimin kendisi ve tarayıcının sinyalleri dışında hiçbir şey okunmaz, hiçbir şey saklanmaz, gönderilmez; GPC ve Do Not Track hayır sayılır. Sayfa soruyu sorar, seçim yulalab.com'da yapılır ve oradan değiştirilir: 12 ay boyunca her tarayıcıda kalan çerezi yalnız sunucu yazabilir.
  - Kurallar, etiket listesi ve 14 dildeki metinler sitenindir. Kopya `.github/ci/site-visit-rules.json` içindedir (kaynak commit yazılı); `locale-contract.test.cjs` sayfadakini onunla karşılaştırır. Sitede biri değişince ikisi birlikte yenilenir.
- Sayım açıldığında UTM session sözleşmesi, `product_view`, `product_primary_cta` ve `store_outbound` event sınıflandırması korunur; ürün host allowlist'i güncel registry yüzeylerinden türetilir.
- JavaScript kapalıyken güvenli Yula Lab ürün sayfaları, snapshot tarihi ve hash görünür. Offline/fetch-failure durumunda aynı deterministic renderer fallback snapshot'ını kullanır.
- `prefers-reduced-motion`, 320 px tek-sütun davranışı, görünür focus ve ana içerik landmark'ı desteklenir.

## Dil

- Dil yazmayan adres, tarayıcı ne derse desin İngilizcedir. Seçim sırası: adresteki `?lang=`, sonra saklanan seçim (`yula.links.locale`), sonra İngilizce. Hiçbir şey seçilmemişse adrese bir şey yazılmaz.
- Tarayıcısı diğer 13 dilden birini isteyen ziyaretçi alt kenarda kendi dilinde tek satır görür: bağlantı o dili seçer, düğme İngilizcede bırakır; ikisi de menüdeki seçim gibi hatırlanır. Kimse kendiliğinden başka dile gönderilmez. Cümleler yulalab.com ile aynıdır.
- JavaScript kapalıyken İngilizce liste başta ve açıktır. `404.html` önce İngilizce, sonra Türkçedir.
- yulalab.com bağlantıları dili her zaman adıyla taşır (`/en/…`, `/tr/…`); böylece sitenin hangi sürümü yayında olursa olsun o dile gider. Tek istisna: sitede başka bir dil seçmiş olan, `/en/…` bağlantısından da kendi seçtiği dile varır.

## Gömülü kayıt üretimi

Gömülü yedek kayıt, `<noscript>` ürün listeleri (14 dil) ve CSP `script-src` özetleri tek adımda üretilir:

```bash
python3 .github/ci/build-embedded.py            # üretir; tekrar koşunca fark çıkmaz
python3 .github/ci/build-embedded.py --check    # CI: üretilen içerik bayatsa kırmızı
python3 .github/ci/build-embedded.py --registry <yulalab-web>/public/portfolio-registry.json   # kaydı tazele, sonra üret
```

Kaynak `.github/ci/portfolio-registry.json`, yulalab-web `public/portfolio-registry.json` dosyasının bayt kopyasıdır. Üretilen bölgeler `index.html` (işaretli gömülü kayıt, noscript listeleri, meta CSP), `_headers` (CSP) ve bu dosyanın snapshot satırlarıdır; elle düzenlenmez. Üretilen dosyaların değişmesi `reviewed-source-changes.json` içindeki aday SHA-256 değerlerinin de yenilenmesini gerektirir (`verify-published-source.py` denetler).

## Lokal doğrulama

`.github/workflows/ci.yml` içindeki adımlar sırasıyla (depo kökünden):

```bash
git diff --check <taban-sha> HEAD
python3 -I .github/ci/build-embedded.py --check
python3 -I .github/ci/registry-parity.py
python3 -I .github/ci/registry-parity.py --self-test
node --test .github/ci/links-contract.test.cjs
python3 .github/ci/verify-published-source.py
python3 .github/ci/static-contract.py
python3 .github/ci/url-matrix-contract.py
node --test .github/ci/static-day-boundary.test.cjs
node --test .github/ci/locale-contract.test.cjs
python3 .github/ci/locale-html-contract.py
python3 -B -O .github/ci/test-netlify-ignore.py
python3 .github/ci/netlify-contract.py <hedef-dizin>
```

CI'da ayrıca `deploy-gate` işi (`deploy-title-gate.py`) `main`e giden PR başlığında `[skip netlify]` ya da `release:` arar.

Yerel önizleme için basit kök sunucu (port 3300–3399 arası örnek):

```bash
python3 -m http.server 3300 --bind 127.0.0.1
```

## Barındırma

- Site Netlify üzerinden sunulur. `netlify.toml` yalnız `publish = "."` ve yayın tetiği `ignore` içerir; build komutu, eklenti ya da function yoktur.
- WEB-057: üretim derlemesi yalnız `release:` ile başlayan commit satırında ya da `release-*` etiketinde koşar (`.github/netlify/ignore-build.sh`). Birleştirme başlığında `[skip netlify]` bulunur.
- Yayın paketi, `netlify-contract.py`nin sahnelediği altı dosyadır (açıkken YL-095 dosyaları eklenir): `index.html`, `404.html`, `_headers`, `_redirects`, `robots.txt`, `sitemap.xml`.
- Kaldırılan `/burunfarki`, `/burunfark` ve `/bf` için ilk yanıt yönlendirmesiz 404'tür; gövde her bilinmeyen adresteki gibi `404.html`dir (statik sözleşme; canlı durum kodu bu depodan doğrulanmaz).
- Bu belge yayın kanıtı değildir.

## Cloudflare Workers önizlemesi (YL-034)

Aynı paket, Worker kodu olmadan statik varlık olarak sunulur. Yapılandırma `.github/cloudflare/wrangler.jsonc`: hesap, adres, bağlama ve Worker kodu içermez; `workers_stage.py` başka anahtarı reddeder.

- `workers_stage.py` Netlify paketini sahneler ve yalnız kopyaya Workers'ın Netlify gibi yanıt vermesi için gereken kuralları ekler: kısa yolların `/` ile biten biçimi, `/index.html` için 200, `*.workers.dev` adlarına bağlı `X-Robots-Tag: noindex, nofollow`.
- Sahnedeki `_headers` her adresin `Content-Type` başlığını kendisi yazar, çünkü Cloudflare yanıtta karakter kümesini belirtmez (bkz. `workers_stage.py`); türü bilinmeyen yeni bir dosya sahnelemeyi durdurur.
- `workers-preview-parity.py` gerçek bir yerel Worker'da her adresin durum kodunu, hedefini, başlıklarını, türünü ve baytlarını Netlify kurallarının belgelere dayalı modeliyle karşılaştırır; `--self-test` her fark türünü bozup kırmızı olduğunu kanıtlar; `--base https://<ad>.workers.dev` aynı denetimi gerçek önizlemeye yapar. Paket dışındaki depo dosyaları Workers'ta 404'tür; Netlify depo kökünü yayımladığından orada bu dosyalar için aynı yanıt beklenmez. İki yerel denetim CI'da hesapsız koşar.
- `deploy.sh <preview|production>` iki Worker'ın tek dağıtım yoludur; `--dry-run` hesapsız paketler, hiçbir şey yüklemez. `preview.sh` yalnız önizlemeye giden kısa biçimidir.
- Yayın Worker'ı (YL-110) `wrangler.production.jsonc` içindedir: önizlemeyle aynı dosyalar ve kurallar, yalnız adı `yulalab-links` ve kendi adresi yoktur (`workers_dev` kapalı, rota ve alan adı yok). `workers_stage.py` yalnız bu iki adı ve bu iki biçimi kabul eder.

```bash
(cd .github/cloudflare && npm ci --ignore-scripts)
python3 .github/ci/workers-preview-parity.py
python3 .github/ci/workers-preview-parity.py --self-test
sh .github/cloudflare/preview.sh --dry-run
sh .github/cloudflare/deploy.sh production --dry-run
```

`.github/cloudflare/package.json` yalnız bu denetim ve önizleme için sabit sürümlü `wrangler` getirir; sitenin kendisinin bağımlılığı yoktur.

## Uygulamayı açan bağlantılar (YL-095)

Telefon, `/lifeos/auth/` ile başlayan bir bağlantıyı tarayıcı yerine uygulamada açmak için iki dosya okur: `/.well-known/apple-app-site-association` ve `/.well-known/assetlinks.json`. İkisi de 200, `application/json`, yönlendirmesiz ve dil öneksiz yanıtlanır.

- Değerlerin tek yeri `.github/ci/app-links.json` dosyasıdır. `null` olan değerin dosyası hiç yoktur ve adresi 404 verir; yarım dosya oluşamaz. İkisi de `null` iken özellik kapalıdır.
- `playAppSigningSha256`, Play Console'daki **uygulama imzalama anahtarı** sertifikasının SHA-256 değeridir; yükleme anahtarı ya da hata ayıklama anahtarı değildir.
- Açmak ya da kapatmak: değeri yaz (ya da `null` yap), üreticiyi koş, çıkan her dosyayı birlikte commit'le. `_headers`, CSP özeti ve `_headers` makbuzu birlikte yenilenir.
- Dosyalardan biri açıkken uygulaması olmayan telefon için `/lifeos/auth/confirm` sayfası da sunulur (14 dil; adreste `lang` yoksa İngilizce ve ziyaretçinin dilinde tek satır; kaynağı `.github/app-links/confirm.html`).
- `app-links-states.py` kapalı, yalnız Apple, yalnız Android ve ikisi açık durumlarını uydurma değerlerle depo kopyasında kurar; bütün sözleşmeler her durumda yeşil olmalıdır. `--worker` aynı durumları gerçek bir yerel Worker'da sorar.

```bash
python3 .github/ci/app_links.py            # app-links.json durumunu yazar
python3 .github/ci/app_links.py --check    # CI: dosyalar bu durumdan farklıysa kırmızı
python3 .github/ci/app-links-states.py
python3 .github/ci/app-links-states.py --worker
node --test .github/ci/app-links-page.test.cjs
```

## Lisans

Kod ve içerik Yula Lab'a aittir, tüm hakları saklıdır: `LICENSE`.
