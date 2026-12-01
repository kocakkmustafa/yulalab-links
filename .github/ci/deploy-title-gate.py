"""WEB-057 CI kapisi: main'e giden PR basliginda `[skip netlify]` ya da `release:` yoksa kirmizi.

Kullanim: PR_TITLE ortam degiskeni (baslik kabuga gomulmez, enjeksiyon yok) -> cikis 0/1.
Site deposundaki betikle aynidir. Baslik duzenlenince is yeniden kosmaz (workflow `edited`
dinlemez): baslik degisince bos commit ya da kapat-yeniden-ac gerekir.
"""
import os
import re
import sys

SKIP = re.compile(r'\[skip netlify\]', re.IGNORECASE)
RELEASE = re.compile(r'^\s*release:', re.IGNORECASE)


def check(title):
    """(gecti_mi, aciklama)"""
    if SKIP.search(title):
        return True, 'baslikta [skip netlify] var: bu birlesim deploy tetiklemez'
    if RELEASE.match(title):
        return True, 'baslik release: ile basliyor: bilincli uretim deploy\'u'
    return False, ("main'e giden PR basliginda `[skip netlify]` ya da `release:` yok; "
                   'her birlesim 15 kredilik uretim deploy\'u olur (K-H1, ayda <=6). '
                   'Basligi duzelt, sonra bos commit ya da kapat-yeniden-ac ile CI\'yi yeniden kos.')


def main():
    ok, why = check(os.environ.get('PR_TITLE', ''))
    print(('PASS: ' if ok else 'FAIL: ') + why)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
