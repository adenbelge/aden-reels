# -*- coding: utf-8 -*-
"""REELS VERİ DALI — iş akışları ile sunucu arasındaki TEK alışveriş yolu (06.12.2026, kullanıcı "KALAN UÇLARI DA GITHUB'A TAŞI").

Kök sebep (ölçüldü 05.12.2026, memory github-erisim-yeniden): GitHub Actions makinelerinin bir kısmı Alastyr ağına (AS3188) hiç ulaşamıyor.
Bu yüzden betikler sunucumuza BAĞLANMAZ; özel deponun (VERI_DEPO = adenbelge/aden-reels-kaynak) 'veri' dalındaki dosyaları okur/yazar,
sunucu bağlantıyı kendisi kurar (App\\Services\\Sosyal\\GithubVeri / GithubEsitleme). Dal düzeni:
    plan/reels.json · plan/etkinlik.json   sunucu yazar; 'gun' bugün (TSİ) değilse plan KULLANILMAZ, iş kırmızı olur
    defter.json                            yayın defteri (il:meslek → platform kayıtları) — yalnız betikler
    istatistik.json                        günlük toplamlar (tarih → değerler) — yalnız betikler (tools/istatistik_durum.py okur)
    etkinlik/fb.json · etkinlik/kapak.json Facebook etkinlik listesi ve kapak kayıtları — sunucu alır (FbEtkinlik)
Etkinlik kapak dosyaları (~1,7 MB × aktif oturum) git geçmişini şişirmesin diye dalda DEĞİL, aynı deponun 'etkinlik-kapak' sürümünün eklerinde.
Anahtar: VERI_TOKEN (iş akışında secrets.KAYNAK_TOKEN) ya da yerelde .env GITHUB_REELS_TOKEN; değer yazdırılmaz."""
import base64, datetime as dt, json, os, random, re, time
import requests

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DAL = 'veri'
KAPAK_SURUM = 'etkinlik-kapak'
TR = dt.timezone(dt.timedelta(hours=3))


def env(k):
    """Ortam değişkeni (GitHub gizli değeri) ya da yerel .env; yoksa boş."""
    if os.environ.get(k):
        return os.environ[k]
    yol = os.path.join(KOK, '.env')
    m = re.search(rf'^{k}=(.*)$', open(yol, encoding='utf-8').read(), re.M) if os.path.exists(yol) else None
    return m.group(1).strip().strip('"') if m else ''


def depo():
    d = env('VERI_DEPO') or env('GITHUB_REELS_KAYNAK_DEPO')
    if not d and env('GITHUB_REELS_DEPO'):
        d = env('GITHUB_REELS_DEPO').split('/')[0] + '/aden-reels-kaynak'
    if not d:
        raise RuntimeError('veri deposu tanımlı değil (VERI_DEPO ya da .env GITHUB_REELS_DEPO)')
    return d


def _h(kabul='application/vnd.github+json'):
    tok = env('VERI_TOKEN') or env('GITHUB_REELS_TOKEN')
    if not tok:
        raise RuntimeError('veri deposu anahtarı yok (VERI_TOKEN ya da .env GITHUB_REELS_TOKEN)')
    return {'Authorization': f'Bearer {tok}', 'Accept': kabul}


def _api(yol):
    return f'https://api.github.com/repos/{depo()}/{yol}'


def _dogrula(r, ne):
    if r.status_code >= 400:
        raise RuntimeError(f'veri dalı {ne}: {r.status_code} {r.text[:300]!r}')
    return r


def ham(yol):
    """Dosyanın baytları ya da yoksa None (boyut sınırı yok)."""
    r = requests.get(_api(f'contents/{yol}'), headers=_h('application/vnd.github.raw+json'), params={'ref': DAL}, timeout=120)
    return None if r.status_code == 404 else _dogrula(r, yol).content


def _sha_ile(yol):
    """(bayt | None, blob sha | None) — yazmadan önce okuma (1 MB altı dosyalar: defter, istatistik, kapak kaydı)."""
    r = requests.get(_api(f'contents/{yol}'), headers=_h(), params={'ref': DAL}, timeout=60)
    if r.status_code == 404:
        return None, None
    j = _dogrula(r, yol).json()
    if j.get('encoding') != 'base64':
        raise RuntimeError(f'veri dalı {yol}: 1 MB üstü dosya bu yoldan güncellenmez ({j.get("size")} bayt)')
    return base64.b64decode(j['content']), j['sha']


def yaz(yol, icerik, mesaj, sha=None):
    """Dosyayı yazar; sha = üzerine yazılan dosyanınki (yeni dosyada None). Çakışmada (dosya bu arada değişti) Cakisma."""
    if isinstance(icerik, (dict, list)):
        icerik = (json.dumps(icerik, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    govde = {'message': mesaj, 'content': base64.b64encode(icerik).decode(), 'branch': DAL, **({'sha': sha} if sha else {})}
    r = requests.put(_api(f'contents/{yol}'), headers=_h(), json=govde, timeout=180)
    if r.status_code in (409, 422) and ('sha' in r.text or 'does not match' in r.text or r.status_code == 409):
        raise Cakisma(f'{yol}: {r.status_code} {r.text[:200]}')
    return _dogrula(r, f'yaz {yol}').json()['content']['sha']


class Cakisma(RuntimeError):
    pass


def json_oku(yol, bos=None):
    b = ham(yol)
    return json.loads(b) if b is not None else (bos if bos is not None else {})


def guncelle(yol, degistir, mesaj, bos=None):
    """Oku → degistir(veri) → yaz; başka iş aynı anda yazdıysa (IG/FB/YT işleri, kanal, etkinlik aynı dalda) yeniden okuyup tekrarlar.
    degistir yeni veriyi döndürür; dönen değer kaydedilen veridir."""
    for deneme in range(1, 11):
        b, sha = _sha_ile(yol)
        veri = json.loads(b) if b is not None else (bos if bos is not None else {})
        yeni = degistir(veri)
        try:
            yaz(yol, yeni, mesaj, sha)
            return yeni
        except Cakisma:
            if deneme == 10:
                raise
            time.sleep(random.uniform(1, 4))


def bugun():
    return dt.datetime.now(TR).date().isoformat()


def plan(ad):
    """Sunucunun yazdığı plan (ad: 'reels' | 'etkinlik'). Plan bugünün değilse kullanılmaz: eski tarihli pencereyle yayın yapılmasın."""
    j = json_oku(f'plan/{ad}.json', bos={})
    if not j:
        raise RuntimeError(f'plan/{ad}.json veri dalında yok — sunucu henüz yazmadı')
    if j.get('gun') != bugun():
        raise RuntimeError(f"plan/{ad}.json bayat: sunucu {j.get('gun')} tarihli planı yazmış, bugün {bugun()} "
                           '(sunucu planı istek aldıkça en geç 10 dk\'da bir yazar — GithubEsitleme)')
    return j


# ── etkinlik kapakları: 'etkinlik-kapak' sürümünün ekleri ──────────────────────────────────────────────────────────────
_SURUM = {}


def _surum(ad):
    """Ekin sürümü 'etkinlik-kapak-0…3' (yoksa açılır; aynı anda iki iş açmaya kalkarsa ikincisi var olanı okur). Süreç içinde bir kez okunur.
    GitHub bir sürüme en çok 1000 ek alır (754 oturum × 2 dosya, 01.01.2027) → ek, oturum kimliğinin ilk hanesine göre dört sürüme dağılır."""
    etiket = f'{KAPAK_SURUM}-{int(ad[0], 16) % 4}'
    if etiket not in _SURUM:
        r = requests.get(_api(f'releases/tags/{etiket}'), headers=_h(), timeout=60)
        if r.status_code == 404:
            r = requests.post(_api('releases'), headers=_h(), timeout=60, json={'tag_name': etiket, 'target_commitish': DAL, 'name': f'Etkinlik kapakları {etiket[-1]}',
                              'body': 'Facebook etkinlik kapakları (tools/reels/etkinlik.py). Elle düzenlenmez; kayıt veri dalı etkinlik/kapak.json.'})
            if r.status_code == 422 and 'already_exists' in r.text:
                r = requests.get(_api(f'releases/tags/{etiket}'), headers=_h(), timeout=60)
        _SURUM[etiket] = _dogrula(r, 'kapak sürümü').json()
    return _SURUM[etiket]


def kapak_ekle(ad, icerik, tur):
    """Eki yükler, ek kimliğini döndürür. Ad benzersizdir (uuid-imza.uzantı); aynı ad zaten varsa (yarıda kalmış önceki deneme) o ek silinip yeniden yüklenir."""
    s = _surum(ad)
    url = s['upload_url'].split('{')[0]
    for deneme in (1, 2):
        r = requests.post(url, headers={**_h(), 'Content-Type': tur}, params={'name': ad}, data=icerik, timeout=300)
        if r.status_code == 422 and 'already_exists' in r.text and deneme == 1:
            sayfa = 1
            while True:
                lst = _dogrula(requests.get(_api(f'releases/{s["id"]}/assets'), headers=_h(), params={'per_page': 100, 'page': sayfa}, timeout=60), 'ek listesi').json()
                for e in lst:
                    if e['name'] == ad:
                        kapak_sil(e['id'])
                if len(lst) < 100:
                    break
                sayfa += 1
            continue
        return _dogrula(r, f'ek yükle {ad}').json()['id']


def kapak_sil(ek_id):
    r = requests.delete(_api(f'releases/assets/{ek_id}'), headers=_h(), timeout=60)
    if r.status_code != 404:
        _dogrula(r, f'ek sil {ek_id}')
