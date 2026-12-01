#!/bin/sh
# WEB-057 (K-H1): Netlify `[build] ignore` komutu. Çıkış 0 = derlemeyi iptal et, 1 = derle
# (https://docs.netlify.com/build/configure-builds/ignore-builds/). Site deposundaki betikle aynıdır.
#
# Kural: yalnız üretim bağlamında, yalnız açık tetikte derlenir:
#   - taranan commit'in mesajında `release:` ile başlayan bir satır (GitHub birleştirme commit'inde
#     PR başlığı gövdedeki satırdır, bu yüzden yalnız ilk satıra bakılmaz), ya da
#   - o commit'e işaret eden `release-*` / `release/*` etiketi.
# Başka her üretim derlemesi iptal edilir. Üretim dışı bağlamlar (deploy-preview, branch-deploy)
# bu betikle değişmez: eskisi gibi derlenir (onları kapatmak WEB-057'nin ölçüm kısmıdır).
# Güvenli yön: taranan commit okunamazsa derleme iptal edilir (kredi korunur; sonuç logda yazar).
#
# Not: Netlify belgesi "iptal edilen derleme kredi harcamaz" demiyor (belgede yok; doğrulanmadı) ve
# ignore betiğinde klonda git etiketlerinin/commit mesajının okunabildiğini yazmıyor. Bu yüzden asıl
# tetik `release:` commit mesajıdır; etiket yalnız ek yoldur. Gerçek davranış ilk üretim
# derlemesinde Netlify build logundan okunur.
CONTEXT_NAME="${CONTEXT:-}"
if [ "$CONTEXT_NAME" != "production" ]; then
  echo "ignore-build: bağlam '${CONTEXT_NAME:-bilinmiyor}' üretim değil; betik karışmıyor (derle)."
  exit 1
fi

REF="${COMMIT_REF:-HEAD}"
if ! MESSAGE=$(git log -1 --format=%B "$REF" 2>/dev/null); then
  echo "ignore-build: ${REF} okunamadı; kredi korunsun diye derleme iptal."
  exit 0
fi

if printf '%s\n' "$MESSAGE" | grep -q '^release:'; then
  echo "ignore-build: 'release:' satırı bulundu; üretim derlemesi açık tetikle başlıyor."
  exit 1
fi

TAGS=$(git tag --points-at "$REF" 2>/dev/null | grep -E '^release[-/]' || true)
if [ -n "$TAGS" ]; then
  echo "ignore-build: release etiketi bulundu; üretim derlemesi açık tetikle başlıyor."
  exit 1
fi

echo "ignore-build: üretim derlemesi için 'release:' tetiği yok; iptal (kredi korunuyor)."
exit 0
