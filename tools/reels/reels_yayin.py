# -*- coding: utf-8 -*-
"""SINAV OTURUMU REELS — YAYIN MOTORU (docs/meta-reels-plani.md Faz 4).
Plan: özel veri deposu 'veri' dalı plan/reels.json (sunucu ReelsPlani üretir, GithubEsitleme yazar). Defter: aynı dal defter.json (veri_dali.py;
06.12.2026'dan beri sunucuya hiç bağlanılmaz — GitHub makinelerinin bir kısmı Alastyr ağına ulaşamıyor)
(anahtar "plaka:meslek" → imza, oturum, ig/fb/yt kimlikleri, zaman). Yaşam döngüsü: yeni → yayınla · imza değişti → eskisini sil + yayınla ·
planda yok → sil · aynı → dokunma. Kota tavan: IG 100 / FB 30 / YT ~6 günde; taşan kuyrukta kalır (sıra: sınavı en yakın, sonra nokta sırası).

    python tools/reels/reels_yayin.py --platform ig    # KURU: ne yapacağını yazar, hiçbir şey yayınlamaz/silmez
    python tools/reels/reels_yayin.py --uygula --tek 23:Sorumlu Emlak Danışmanı --platform ig
    python tools/reels/reels_yayin.py --uygula --platform fb [--en-cok 30] [--sure-dk 330]

Anahtarlar: ortam değişkeni (GitHub gizli değeri) ya da yerel .env — META_SOSYAL_TOKEN, VERI_TOKEN (yerelde GITHUB_REELS_TOKEN), YT_TOKEN_JSON (yoksa ADEN-Kampanya/api/youtube_token.json),
REELS_KAYNAK (kaynak klip klasörü). Yazdırılmaz. Her platform ayrı koşar (--platform ig|fb|yt) ve deftere yalnız kendi kaydını yazar (veri_dali.guncelle);
yayınlanamayan video deftere girmez, sonraki koşum yeniden dener."""
import argparse, datetime as dt, json, os, re, subprocess, sys, tempfile, time
import requests
sys.stdout.reconfigure(encoding='utf-8')
KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veri_dali as V  # noqa: E402 — plan + defter + istatistik dalı (sunucuya bağlanılmaz)
from veri_dali import env  # noqa: E402,F401 — ortam değişkeni / .env tek okuyucu
GRAPH = 'https://graph.facebook.com/v26.0'
# sınav duyurusu açıklamasının ilk satırı (plan 'ilk_satir'): "İnşaat İşçisi (Seviye 2) MYK Sınavı – Elazığ, 01.12.2026 Salı 08:30"
DUYURU = re.compile(r'^.+ MYK Sınavı – [^,]+, \d{2}\.\d{2}\.\d{4}\b')
FB_DURDUR = dt.datetime(2026, 12, 27, 0, 0)   # TSİ — Facebook Reels bu ana kadar yayınlanmaz (kullanıcı 27.12.2026: yeniden açıldı)
KAYITSIZ_TAVAN = 5   # bir koşumda bundan çok kayıt dışı duyuru = defter eksik okunmuş olabilir → silmeden dur
def _ayar(k):
    """Ortam değişkeni (GitHub gizli değeri) ya da yerel .env — hesap kimlikleri herkese açık depoda yazılı durmaz (06.11.2026)."""
    if os.environ.get(k):
        return os.environ[k]
    yol = os.path.join(KOK, '.env')
    m = re.search(rf'^{k}=(.*)$', open(yol, encoding='utf-8').read(), re.M) if os.path.exists(yol) else None
    if not m:
        raise RuntimeError(f'{k} tanımlı değil (ortam değişkeni ya da .env)')
    return m.group(1).strip().strip('"')


IG_HESAP = _ayar('META_IG_HESAP')
FB_SAYFA = _ayar('META_FB_SAYFA')
YT_KLASOR = 'C:/Users/LENOVO/Desktop/ADEN-Kampanya/api'
KAYNAK = os.environ.get('REELS_KAYNAK') or 'C:/Users/LENOVO/Desktop/ADEN-Kampanya/video/ham'
TAKVIM = 'https://adenbelge.com.tr/tr/hizmetler/sinav-tarihleri'
# plan meslek adı → kaynak video (Makine Bakımcı seviyeye göre)
VIDEO = {'Sorumlu Emlak Danışmanı': 'sorumlu-emlak-danismani', 'Motorlu Kara Taşıtları Alım Satım Sorumlusu': 'motorlu-kara-tasitlari-alim-satim-sorumlusu',
         'Çelik Kaynakçısı': 'celik-kaynakcisi', 'İnşaat Boyacısı': 'insaat-boyacisi', 'İnşaat İşçisi': 'insaat-iscisi', 'Ahşap Kalıpçı': 'ahsap-kalipci',
         'Alçı Levha Uygulayıcısı': 'alci-levha', 'Alçı Sıva Uygulayıcısı': 'alci-siva', 'Betonarme Demircisi': 'betonarme-demircisi', 'Duvarcı': 'duvarci',
         'Isı Yalıtımcısı': 'isi-yalitimcisi', 'Seramik Karo Kaplamacısı': 'seramik-karo', 'Panel Kalıpçı': 'panel-kalipci', 'Sıvacı': 'sivaci',
         # 08.12.2026: kendi klipleri üretildi (forklift · kumandalı tavan vinci); 15.11'deki Makine Bakımcı (Seviye 4) klibi ödünç kullanımı kalktı
         'Forklift Operatörü': 'endustriyel-tasimaci', 'Transpalet Operatörü': 'endustriyel-tasimaci-transpalet',
         'İstif Makinesi Operatörü': 'endustriyel-tasimaci-istif-makinesi', 'Sapancı': 'endustriyel-tasimaci-sapanci', 'Köprülü Vinç Operatörü': 'koprulu-vinc'}


# ★ LOGO KURALI KLİBİN KENDİSİNDEN (08.12.2026 kullanıcı "baret veya yelekte aden logosu olan içeriğe tekrar sol üste aden logosu yazdırmanın
#   anlamı yok"): üstte ayrıca "aden" logosu YALNIZ klibinde ADEN markası GÖRÜNMEYEN kliplere basılır. Bu üç klipte kişi takım elbiseli /
#   kaynak maskeli, baret-yelek yok (kapak kareleriyle doğrulandı 08.12). Diğer bütün klipler — ve sonradan eklenen her yeni klip — logosuz.
KLIPTE_ADEN_YOK = {'celik-kaynakcisi', 'sorumlu-emlak-danismani', 'motorlu-kara-tasitlari-alim-satim-sorumlusu'}


def logo_basilir(meslek, seviye):
    return klip_adi(meslek, seviye) in KLIPTE_ADEN_YOK


def plan_oku():
    """Sunucunun veri dalına yazdığı bugünkü Reels planı (tarihi bugün değilse hata — veri_dali.plan)."""
    return V.plan('reels')


def defter_oku():
    return dict(V.json_oku('defter.json', bos={}))


def defter_yama(anahtar, platform, kayit, kaynak):
    """Platform başına yama (kullanıcı 04.11.2026: IG / FB / YT işleri aynı anda yazar, birbirinin kaydını ezmez): kayit None → o platformun kaydı
    silinir, platformu kalmayan anahtar düşer. Oku-birleştir-yaz; başka iş araya yazdıysa yeniden okur (veri_dali.guncelle)."""
    def degistir(d):
        if kayit is None:
            d.get(anahtar, {}).pop(platform, None)
        else:
            d.setdefault(anahtar, {})[platform] = kayit
        if not set(d.get(anahtar, {})) & {'ig', 'fb', 'yt'}:
            d.pop(anahtar, None)
        return d
    V.guncelle('defter.json', degistir, f'defter {platform} {anahtar} ({kaynak})'[:200], bos={})


def anahtar(r):
    # defter anahtarı "plaka:meslek"; iki seviyesi ayrı meslek sayılan Makine Bakımcı seviyeyle ayrılır (16 meslek, kullanıcı 05.11.2026)
    v = r['video']
    return f"{r['plaka']}:{v['meslek']}" + (f" (Seviye {v['seviye']})" if v['meslek'] == 'Makine Bakımcı' else '')


def klip_adi(meslek, seviye):
    # Makine Bakımcı: her seviyenin kendi klibi (08.12.2026: seviye 5 klibi üretildi; 15.11'deki "seviye 4 klibini kullansın" geçici kuralı kalktı)
    if meslek == 'Makine Bakımcı':
        return f"makine-bakimci-{int(seviye)}"
    # VIDEO'da olmayan (yeni) meslek: klip adı meslek adından (endustriyel-tasimaci); özel depoda yoksa klip_var yayından çıkarır, uyarı yazar
    return VIDEO.get(meslek) or re.sub(r'[^a-z0-9]+', '-', meslek.translate(str.maketrans('çğıöşüÇĞİÖŞÜ', 'cgiosuCGIOSU')).lower()).strip('-')


def gorsel(k):
    # GÖRSEL İÇERİK ANAHTARI (kullanıcı 08.11.2026 "NE OLURSA OLSUN AYNI GÖRSEL VİDEO İÇERİĞİ ARKA ARKAYA YAYINLANMAMALI · görsel içerik =
    # HAM VİDEO (kapak fotoğrafı); yazı, tarih, ücret sonradan eklenen katman"): anahtar KAYNAK KLİP dosyasıdır — iki meslek aynı klibi
    # kullansa da aynı içerik sayılır. Defter anahtarı "plaka:meslek" ya da "plaka:Makine Bakımcı (Seviye n)".
    m = re.match(r'^(.*) \(Seviye (\d+)\)$', k.split(':', 1)[1])
    return klip_adi(m.group(1), m.group(2)) if m else klip_adi(k.split(':', 1)[1], '')


def platform_kaydi(d, p):
    # defter biçimi: anahtar → {ig|fb|yt: {id, imza, oturum, ilk_satir, zaman}}; 04.11 öncesi biçim (üstte imza, platformda yalnız kimlik) aynı anlamda okunur
    x = (d or {}).get(p)
    if isinstance(x, dict):
        return x
    return {'id': x, 'imza': d.get('imza')} if x else None


class KlipYok(RuntimeError):
    """Mesleğin (Makine Bakımcı'da seviyenin) kaynak klibi kaynak klasöründe (özel depo) yok."""


_klip = {}


def klip_var(meslek, seviye):
    """KLİBİ OLMAYAN MESLEK YAYINLANMAZ (15.11.2026, kullanıcı: Makine Bakımcı Seviye 5'in klibi gelene kadar listeden çıksın). Plan satırı
    klip yoksa Reels / hikâye / etkinlik işine girmez; klip özel depoya eklenince kendiliğinden geri gelir. İş özetinde uyarı olarak yazılır."""
    ad = klip_adi(meslek, seviye)
    if ad not in _klip:
        try:
            kaynak_video(meslek, seviye); _klip[ad] = True
        except KlipYok:
            _klip[ad] = False
            print(f'::warning::KLİP YOK: {ad} — bu meslek klibi yüklenene kadar yayınlanmaz')
            ozet = os.environ.get('GITHUB_STEP_SUMMARY')
            if ozet:
                open(ozet, 'a', encoding='utf-8').write(f'- KLİP YOK: `{ad}` — yayınlanmadı (klip yüklenince kendiliğinden girer)\n')
    return _klip[ad]


def kaynak_video(meslek, seviye):
    """Kaynak klip yolu. Klipler ÖZEL GitHub deposunda (06.12.2026 kullanıcı "VİDEOLARI DA ÖZEL GITHUB DEPOSUNA TAŞI"; herkese açık depoya konmaz —
    06.11 kararı): iş akışı depoyu KAYNAK klasörüne çeker (actions/checkout, KAYNAK_TOKEN); yerelde ADEN-Kampanya/video/ham. Sunucuya bağlanılmaz."""
    yol = f'{KAYNAK}/{klip_adi(meslek, seviye)}.mp4'
    if not os.path.exists(yol):
        raise KlipYok(f'kaynak klip yok: {yol}')
    return yol


def etiket(s):
    # her sözcüğün ilk harfi Türkçe büyük, kalanı olduğu gibi (Danışmanı, Elazığ, İnşaat — 'i'.upper() = 'I' hatası yok)
    buyuk = lambda c: {'i': 'İ', 'ı': 'I'}.get(c, c.upper())
    return ''.join(buyuk(w[0]) + w[1:] for w in re.split(r'[^0-9A-Za-zÇĞİÖŞÜçğıöşü]+', s) if w)


def utm(url, kaynak, ortam, icerik):
    # 05.11.2026 ziyaret kaynağı sayacı (docs/ziyaret-kaynagi-plani.md Faz 4): kendi bağlantımız kaynağını söyler; sınıflandırıcı
    # App\Support\ZiyaretKaynagi utm_source'u okur. Değerler sayaç biçiminde (küçük harf, a-z0-9._-).
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
    kes = lambda x: re.sub(r'[^a-z0-9._-]+', '-', x.translate(str.maketrans('çğıİöşüÇĞÖŞÜ', 'cgiiosucgosu')).lower()).strip('-')[:64]
    # 18.12.2026 parametre bağı (App\Support\ParametreBag): sorgu adreste değil '#?' sonrasında → arama motoru ayrı adres görmez;
    # sitede resources/js/aden/ui/parametre-bag.js ?a=b'ye çevirir (sunucu utm'yi ve sinav'ı eskisi gibi okur)
    u = urlsplit(url)
    bag = u.fragment[1:] if u.fragment.startswith('?') else ''
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) + parse_qsl(bag, keep_blank_values=True) if not k.startswith('utm_')]
    # ⛔ 21.12.2026 kullanıcı "TAKİP İÇİN EKLEDİĞİMİZ TÜM UZANTILAR KALDIRILACAK · HİÇBİR SAYFADA KULLANILMAYACAK": utm eklenmez; işlevsel
    #   parametre (ör. sinav) sorgulu adres kuralıyla '#?' içinde kalır, yoksa çıplak adres
    return urlunsplit((u.scheme, u.netloc, u.path, '', ('?' + urlencode(q)) if q else ''))


def metinler(r):
    """ÇOKLU OTURUM (08.11.2026): her satır (il · tarih · gün · saatler) kendi merkezi, başvuru ve harita bağlantısıyla; IG'de bağlantı yok (profil)."""
    v = r['video']
    icerik = v['meslek'] + '_' + r['video_il']
    fb_t, yt_t = utm(TAKVIM, 'facebook', 'reels', icerik), utm(TAKVIM, 'youtube', 'shorts', icerik)
    halk = r['halk_adi']
    # ETİKET (kullanıcı 31.12.2026): halk adı 3 + resmî ad 3 (aynıysa tek üçlü) + ortak + sınavın il / ilçesi + komşu iller
    uclu = lambda ad: ['#' + etiket(ad) + x for x in ('', 'MYK', 'MYKBelgesi')]
    yerler = [y for s in r['satirlar'] for y in (s['adres'].rsplit('/', 1)[-1] if '/' in s['adres'] else '', s['etiket'].split(' – ')[0]) if y]
    hashtag = uclu(halk) + uclu(v.get('ust_meslek') or v['meslek']) + ['#MYKBelgesi', '#MYKSınavı', '#MeslekiYeterlilik', '#MeslekiYeterlilikBelgesi'] + ['#AdenHR', '#AdenBelge', '#AdenMYK'] + ['#' + etiket(y) for y in yerler + list(r.get('iller', []))]
    hashtag = list(dict.fromkeys(hashtag))

    # TEK ŞABLON, ÜÇ PLATFORM (kullanıcı 27.12.2026, YouTube Shorts yapısı — halk adı Google aramalarında çıkıyor): başlık = halk adı + il + tarih
    # (YouTube'da başlık alanı, Facebook ve Instagram'da metnin ilk satırı) · resmî ad · oturum · etiketler (halk adı etiketi başta). Bağlantı yok (26.12.2026: Facebook ayda 8 bağlantı hakkı veriyor).
    # OTURUM (kullanıcı 31.12.2026, üç platformda aynı): "Diyarbakır, 05.01.2027 Salı 09:00" + boş satır + "ADEN Diyarbakır Sınav Merkezi" (SinavYeri::konumAdi) + altında açık adres (güven; bağlantı değil)
    yt_baslik = r['yt_baslik']  # halk dili ifadesi + satırların il + tarihi (plan sunucuda üretir)
    oturumlar = []
    for i, s in enumerate(r['satirlar']):
        oturumlar += ([''] if i else []) + [s['etiket'].replace(' – ', ', ', 1), '', s['merkez']] + ([s['adres']] if s['adres'] else [])
    resmi = r['ilk_satir'].split(' – ')[0]
    son = ['', ' '.join(hashtag)]
    # FB ve IG ilk satırı yalnız halk adı (kullanıcı 31.12.2026): "Kaynakçı MYK Belgesi Sınavı" / "Çelik Kaynakçısı (Seviye 3) MYK Sınavı".
    # Halk adı resmî adla aynıysa ad iki kez yazılmaz: "Panel Kalıpçı (Seviye 3) MYK Belgesi Sınavı".
    ilk = [resmi.replace(' MYK Sınavı', ' MYK Belgesi Sınavı', 1)] if halk == (v.get('ust_meslek') or v['meslek']) else [halk + ' MYK Belgesi Sınavı', resmi]
    fb = ig = '\n'.join(ilk + oturumlar + son)
    govde = '\n'.join([resmi] + oturumlar + son)
    return fb, ig, yt_baslik, govde


def metin_imzasi(r, p):
    """METİN İMZASI (08.11.2026): yalnız açıklama/başlık. Görüntü imzası (plan 'imza') videoya basılı bilgiden; ikisi ayrı tutulur —
    yalnız metin değişince video yeniden üretilmez, FB ve YT'de yerinde düzenlenir (IG API yayınlanmış Reels açıklamasını değiştirmez)."""
    import hashlib
    fb, ig, ytb, yta = metinler(r)
    return hashlib.sha256(json.dumps({'fb': [fb], 'ig': [ig], 'yt': [ytb, yta]}[p], ensure_ascii=False).encode()).hexdigest()[:16]


def metin_guncelle(p, kimlik, r, ptok, ys):
    fb, ig, ytb, yta = metinler(r)
    if p == 'fb':
        x = requests.post(f'{GRAPH}/{kimlik}', data={'description': fb, 'access_token': ptok}, timeout=60).json()
        if not x.get('success'):
            raise RuntimeError(f'FB metin: {x}')
    elif p == 'yt':
        v = r['video']
        ys.videos().update(part='snippet', body={'id': kimlik, 'snippet': {'title': ytb, 'description': yta, 'categoryId': '27', 'defaultLanguage': 'tr',
                                                                           'tags': yt_etiketler(r)}}).execute()


def yt_etiketler(r):
    v = r['video']
    return list(dict.fromkeys([r['halk_ifade'], r['halk_adi'], r['halk_adi'] + ' MYK', r['halk_adi'] + ' MYK belgesi', 'MYK belgesi', 'mesleki yeterlilik belgesi', 'MYK sınavı', v['meslek']] + list(r.get('ek_etiket', [])) + list(r.get('iller', [])) + [o['il'] for o in v['oturumlar']] + [r['video_il']]))


def sinir_mi(x):
    """Platformun günlük/anlık sınırı mı (hata değil, normal durak): YouTube kanal yükleme sınırı ve kota, Meta istek ve yayın sınırları."""
    m = str(x)
    return any(i in m for i in ['uploadLimitExceeded', 'quotaExceeded', 'rateLimitExceeded', 'dailyLimitExceeded',
                                "'code': 4,", "'code': 17,", "'code': 32,", "'code': 613,", '2207042', 'request limit reached'])


def eski_gecersiz(kayit, pencere):
    """Eski videoda artık penceredeki açık oturumlar arasında olmayan oturum var mı (sınavı geçti / başvuru kapandı / iptal) — varsa video yanlış bilgi taşır."""
    eski = kayit.get('oturumlar') or ([kayit['oturum']] if kayit.get('oturum') else [])
    return any(o not in pencere for o in eski)


def bekle_ig(kap, tok):
    for _ in range(90):
        s = requests.get(f'{GRAPH}/{kap}', params={'fields': 'status_code,status', 'access_token': tok}, timeout=60).json()
        if s.get('status_code') == 'FINISHED':
            return
        if s.get('status_code') in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f'IG işleme hatası: {s}')
        time.sleep(10)
    raise RuntimeError('IG işleme bitmedi')


KAPAK_DAL = 'kapak'   # GitHub deposunda yalnız Instagram kapaklarının durduğu dal (main'e karışmaz; depo gönderimi main'i yeniler)


def _github():
    """İş akışında GitHub'ın kendi anahtarı (GH_TOKEN = github.token, contents: write) ve deposu; yerelde .env GITHUB_REELS_*."""
    tok = env('GH_TOKEN') or env('GITHUB_REELS_TOKEN'); depo = env('GITHUB_REPOSITORY') or env('GITHUB_REELS_DEPO')
    if not tok or not depo:
        raise RuntimeError('GitHub anahtarı/deposu yok (GH_TOKEN + GITHUB_REPOSITORY ya da .env GITHUB_REELS_TOKEN/DEPO)')
    return f'https://api.github.com/repos/{depo}', {'Authorization': f'Bearer {tok}', 'Accept': 'application/vnd.github+json'}, depo


def kapak_yukle(dosya):
    """Instagram kapağı (08.11.2026 kullanıcı; 06.12.2026 kullanıcı "KAPAĞI KALICI OLARAK GITHUB'DAN VER"): IG API kapak dosyası almaz, yalnız
    herkese açık adres (cover_url) okur. Kapak (kaynak klibin ilk karesi + katman; reels_video.py <video>_kapak.jpg) GitHub deposunun 'kapak'
    dalına yazılır, Instagram ham adresten (raw.githubusercontent.com) okur — sunucumuza bağlanmaz. Gerçek yayınla doğrulandı (06.12.2026,
    IG 18391538503238431: yayının küçük resmi ↔ GitHub kapağı fark 0,0). Yayından sonra dosya silinir (kapak_sil); Instagram kopyasını saklar.
    Döner: (adres, depo yolu, sha)."""
    import base64, secrets
    kap = os.path.splitext(dosya)[0] + '_kapak.jpg'
    if not os.path.exists(kap):
        raise RuntimeError(f'IG kapak dosyası yok: {kap}')
    govde = open(kap, 'rb').read()
    api, h, depo = _github()
    if requests.get(f'{api}/git/ref/heads/{KAPAK_DAL}', headers=h, timeout=60).status_code == 404:
        sha = requests.get(f'{api}/git/ref/heads/main', headers=h, timeout=60).json()['object']['sha']
        requests.post(f'{api}/git/refs', headers=h, json={'ref': f'refs/heads/{KAPAK_DAL}', 'sha': sha}, timeout=60).raise_for_status()
    yol = f'kapak/{secrets.token_hex(16)}.jpg'
    y = requests.put(f'{api}/contents/{yol}', headers=h, timeout=120,
                     json={'message': 'IG kapak', 'content': base64.b64encode(govde).decode(), 'branch': KAPAK_DAL})
    y.raise_for_status()
    url = f'https://raw.githubusercontent.com/{depo}/{KAPAK_DAL}/{yol}'
    for _ in range(12):   # Instagram okumadan önce adres gerçekten açılıyor ve içerik aynı mı (ham adres birkaç saniyede yayılır)
        g = requests.get(url, timeout=60)
        if g.status_code == 200 and g.content == govde:
            return url, yol, y.json()['content']['sha']
        time.sleep(5)
    raise RuntimeError(f'IG kapak adresi okunamadı: {g.status_code}')


def kapak_sil(yol, sha):
    """Yayından (ya da başarısız denemeden) sonra kapak dosyası depodan silinir; silinemezse yayın etkilenmez, uyarı yazılır."""
    try:
        api, h, _ = _github()
        requests.delete(f'{api}/contents/{yol}', headers=h, json={'message': 'IG kapak silindi', 'sha': sha, 'branch': KAPAK_DAL}, timeout=60).raise_for_status()
    except Exception as x:
        print(f'::warning::IG kapak dosyası silinemedi {yol}: {str(x)[:160]}', flush=True)


def ig_yayinla(r, dosya, aciklama, tok):
    url, yol, sha = kapak_yukle(dosya)
    try:
        return _ig_yayinla(r, dosya, aciklama, tok, url)
    finally:
        kapak_sil(yol, sha)


def _ig_yayinla(r, dosya, aciklama, tok, kapak_url):
    veri = {'media_type': 'REELS', 'upload_type': 'resumable', 'caption': aciklama, 'share_to_feed': 'true',
            'cover_url': kapak_url, 'access_token': tok}
    if r.get('konum_id'):
        veri['location_id'] = r['konum_id']
    k = requests.post(f'{GRAPH}/{IG_HESAP}/media', data=veri, timeout=60).json()
    if 'id' not in k:
        raise RuntimeError(f'IG konteyner: {k}')
    boyut = os.path.getsize(dosya)
    u = requests.post(k['uri'], headers={'Authorization': f'OAuth {tok}', 'offset': '0', 'file_size': str(boyut)}, data=open(dosya, 'rb'), timeout=600).json()
    if not u.get('success'):
        raise RuntimeError(f'IG yükleme: {u}')
    bekle_ig(k['id'], tok)
    y = requests.post(f'{GRAPH}/{IG_HESAP}/media_publish', data={'creation_id': k['id'], 'access_token': tok}, timeout=120).json()
    if 'id' not in y:
        raise RuntimeError(f'IG yayın: {y}')
    return y['id']


def sayfa_jetonu(tok):
    s = requests.get(f'{GRAPH}/{FB_SAYFA}', params={'fields': 'access_token', 'access_token': tok}, timeout=60).json()
    if 'access_token' not in s:
        raise RuntimeError(f'Sayfa jetonu: {s}')
    return s['access_token']


def fb_yayinla(r, dosya, aciklama, ptok):
    b = requests.post(f'{GRAPH}/{FB_SAYFA}/video_reels', data={'upload_phase': 'start', 'access_token': ptok}, timeout=60).json()
    if 'video_id' not in b:
        raise RuntimeError(f'FB başlat: {b}')
    boyut = os.path.getsize(dosya)
    u = requests.post(b['upload_url'], headers={'Authorization': f'OAuth {ptok}', 'offset': '0', 'file_size': str(boyut)}, data=open(dosya, 'rb'), timeout=600).json()
    if not u.get('success'):
        raise RuntimeError(f'FB yükleme: {u}')
    # kaynak videolar yapay zekâyla üretildi → Meta etiketi (kullanıcı 04.11.2026)
    veri = {'upload_phase': 'finish', 'video_id': b['video_id'], 'video_state': 'PUBLISHED', 'description': aciklama, 'is_ai_generated': 'true', 'access_token': ptok}
    if r.get('konum_id'):
        veri['place'] = r['konum_id']
    f = requests.post(f'{GRAPH}/{FB_SAYFA}/video_reels', data=veri, timeout=120).json()
    if not f.get('success'):
        raise RuntimeError(f'FB yayın: {f}')
    # kapak AYRI adım (16.11.2026): video bu noktada YAYINDA — önce deftere yazılır, kapak sonra (kapak_koy). 08.11'de kapak adımı
    # "(#4) request limit" verince yayındaki video deftere yazılmamış, kayıt dışı kalmış ve sonraki koşum aynısını yeniden yayınlamıştı.
    return b['video_id']


def fb_kapak(video_id, dosya, ptok):
    # kapak = kaynak klibin İLK karesi + katmanın tam hâli (08.11.2026, kullanıcı): reels_video.py videoyla birlikte <video>_kapak.jpg üretir
    kap = os.path.splitext(dosya)[0] + '_kapak.jpg'
    if not os.path.exists(kap):
        raise RuntimeError(f'FB kapak dosyası yok: {kap}')
    for _ in range(30):   # video işlenmeden kapak yüklenirse yok sayılabilir → hazır olana dek bekle (en çok ~10 dk)
        if requests.get(f'{GRAPH}/{video_id}', params={'fields': 'status', 'access_token': ptok}, timeout=60).json().get('status', {}).get('video_status') == 'ready':
            break
        time.sleep(20)
    y = requests.post(f'{GRAPH}/{video_id}/thumbnails', data={'is_preferred': 'true', 'access_token': ptok},
                      files={'source': ('kapak.jpg', open(kap, 'rb'), 'image/jpeg')}, timeout=120).json()
    if not y.get('success'):
        raise RuntimeError(f'FB kapak: {y}')


def yt_servis():
    if os.environ.get('YT_TOKEN_JSON'):
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        c = Credentials.from_authorized_user_info(json.loads(os.environ['YT_TOKEN_JSON']))
        if not c.valid:
            c.refresh(Request())
        return build('youtube', 'v3', credentials=c, cache_discovery=False)
    sys.path.insert(0, YT_KLASOR)
    import yt  # ADEN-Kampanya/api/yt.py (youtube_token.json)
    return yt.servis()


def yt_yayinla(r, dosya, baslik, aciklama, ys):
    from googleapiclient.http import MediaFileUpload
    v = r['video']
    govde = {'snippet': {'title': baslik, 'description': aciklama, 'tags': yt_etiketler(r),
                         'categoryId': '27', 'defaultLanguage': 'tr', 'defaultAudioLanguage': 'tr'},
             'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}}
    parca = 'snippet,status'
    if r.get('lat'):
        govde['recordingDetails'] = {'location': {'latitude': float(r['lat']), 'longitude': float(r['lng'])}, 'locationDescription': r['merkez']}
        parca += ',recordingDetails'
    y = ys.videos().insert(part=parca, body=govde, media_body=MediaFileUpload(dosya, mimetype='video/mp4', resumable=True)).execute()
    return y['id']   # kapak AYRI adım: kapak_koy (fb_yayinla notu)


def yt_kapak(kimlik, dosya, ys):
    from googleapiclient.http import MediaFileUpload
    # kapak = kaynak klibin İLK karesi + katmanın tam hâli (08.11.2026, kullanıcı; FB ile aynı dosya) — reels_video.py üretir
    kap = os.path.splitext(dosya)[0] + '_kapak.jpg'
    if not os.path.exists(kap):
        raise RuntimeError(f'YT kapak dosyası yok: {kap}')
    # Shorts kapağı yalnız işleme BİTTİKTEN sonra uygulanır (developers.google.com/youtube/v3/docs/thumbnails/set, 07.12.2026 ölçüldü:
    # yüklemeden hemen sonra gönderilen kapak dikey Shorts kapağına yansımamıştı) → 'processed' olana dek bekle (en çok ~10 dk)
    for _ in range(40):
        st = ys.videos().list(part='status', id=kimlik).execute()['items'][0]['status'].get('uploadStatus')
        if st == 'processed':
            break
        time.sleep(15)
    ys.thumbnails().set(videoId=kimlik, media_body=MediaFileUpload(kap, mimetype='image/jpeg')).execute()


def kapak_koy(p, kimlik, dosya, ptok, ys):
    """Yayınlanmış videoya kapak. IG kapağı yayından ÖNCE verilir (cover_url, konteynerin parçası) — burada iş yok."""
    if p == 'fb':
        fb_kapak(kimlik, dosya, ptok)
    elif p == 'yt':
        yt_kapak(kimlik, dosya, ys)


def sil(kayit, tok, ptok, ys, platformlar):
    if 'ig' in platformlar and kayit.get('ig'):
        x = requests.delete(f"{GRAPH}/{kayit['ig']}", params={'access_token': tok}, timeout=60).json()
        if not x.get('success'):
            raise RuntimeError(f'IG silme: {x}')
    if 'fb' in platformlar and kayit.get('fb'):
        x = requests.delete(f"{GRAPH}/{kayit['fb']}", params={'access_token': ptok}, timeout=60).json()
        if not x.get('success'):
            raise RuntimeError(f'FB silme: {x}')
    if 'yt' in platformlar and kayit.get('yt'):
        ys.videos().delete(id=kayit['yt']).execute()


def canli_kimlikler(p, tok, ys):
    """Platformda ŞU AN yayında olan gönderi kimlikleri (06.11.2026, kullanıcı "otomatik yayın hangi il × meslek yayını var/yok tespit edemiyor mu?"):
    defterde kayıtlı ama platformda olmayan (silinmiş, kaldırılmış) gönderi yeniden yayınlanır. Liste okunamazsa iş DURUR — boş liste
    "hiçbiri yayında değil" sayılıp her şey yeniden yayınlanmasın.
    16.11.2026: kimlik → açıklamanın ilk satırı (sözlük) — kayıt dışı sınav duyurusu tespiti (kayitsiz_duyurular) bunu okur."""
    ids = {}
    if p in ('ig', 'fb'):
        url = f'{GRAPH}/{IG_HESAP}/media' if p == 'ig' else f'{GRAPH}/{FB_SAYFA}/videos'
        jt = tok if p == 'ig' else sayfa_jetonu(tok)
        alan = 'caption' if p == 'ig' else 'description'
        prm = {'fields': 'id,' + alan, 'limit': 50, 'access_token': jt}
        while url:
            j = requests.get(url, params=prm, timeout=60).json()
            if 'error' in j:
                raise SystemExit(f"{p.upper()} canlı gönderi listesi okunamadı: {j['error'].get('message')}")
            ids.update({x['id']: (x.get(alan) or '').split('\n')[0].strip() for x in j.get('data', [])})
            url, prm = j.get('paging', {}).get('next'), None
    else:
        yukleme = ys.channels().list(part='contentDetails', mine=True).execute()['items'][0]['contentDetails']['relatedPlaylists']['uploads']
        sayfa = None
        while True:
            j = ys.playlistItems().list(part='snippet', playlistId=yukleme, maxResults=50, pageToken=sayfa).execute()
            ids.update({x['snippet']['resourceId']['videoId']: (x['snippet'].get('description') or '').split('\n')[0].strip() for x in j['items']})
            sayfa = j.get('nextPageToken')
            if not sayfa:
                break
    if not ids:
        raise SystemExit(f'{p.upper()} canlı gönderi listesi BOŞ geldi — güvenlik için durdu')
    return ids


def main():
    # TEK PLATFORM (kullanıcı 04.11.2026 "darboğaza sokmasın"): her platform kendi işinde, kendi sınırıyla, aynı anda koşar; biri takılırsa öbürü sürer
    ap = argparse.ArgumentParser()
    ap.add_argument('--uygula', action='store_true'); ap.add_argument('--tek', default='')
    ap.add_argument('--platform', required=True, choices=['ig', 'fb', 'yt']); ap.add_argument('--en-cok', type=int, default=6)
    ap.add_argument('--sil-ara-sn', type=int, default=90, help='iki silme arası bekleme (sn)')
    ap.add_argument('--yalniz-temizlik', action='store_true', help='yalnız silme / defter temizliği; yeni yayın ve metin güncelleme YOK')
    ap.add_argument('--sure-dk', type=int, default=330, help='koşum süresi tavanı (iş akışı 350 dk): dolunca kalan iş sonraki koşuma')
    a = ap.parse_args(); p = a.platform; bas = time.time()
    # FACEBOOK REELS DURAKLATMA (kullanıcı 25.12.2026 "durdur"): Meta spam sınırı (kod 368) sürerken deneme yapılmaz; süre dolunca kendiliğinden
    # başlar, ilk gün koşum başına 10 video. Hikâye, Instagram ve YouTube etkilenmez.
    if p == 'fb' and a.uygula:
        simdi = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).replace(tzinfo=None)
        if simdi < FB_DURDUR:
            print(f'FB Reels yayını {FB_DURDUR:%d.%m.%Y %H:%M} saatine kadar durduruldu; kalan iş kuyrukta'); return
        if simdi < FB_DURDUR + dt.timedelta(days=1):
            a.en_cok = min(a.en_cok, 10)
    veri = plan_oku()
    plan = {anahtar(r): r for r in veri['satirlar'] if klip_var(r['video']['meslek'], r['video']['seviye'])}
    pencere = set(veri['pencere'])   # penceredeki tüm açık oturumlar: eski videodaki oturum burada yoksa video yanlış bilgi taşır
    defter = defter_oku()
    tok = env('META_SOSYAL_TOKEN') if p in ('ig', 'fb') else ''; ptok = sayfa_jetonu(tok) if p == 'fb' else ''
    ys = yt_servis() if p == 'yt' else None
    canli = canli_kimlikler(p, tok, ys)   # defter değil platformun kendisi: kayıtlı ama yayında olmayan = eksik
    # İŞLER (08.11.2026, kullanıcı onaylı yayın döngüsü):
    #  bayat    — görüntü değişti VE eski videoda artık geçerli olmayan oturum var → eski hemen silinir (yeni yayınlanamasa da), sonra yayinla
    #  degistir — görüntü değişti, eski hâlâ doğru → ÖNCE yeni yayınlanır, başarılıysa eski silinir (yayınlanamazsa eski yerinde kalır)
    #  metin    — görüntü aynı, yalnız açıklama/başlık değişti → FB ve YT'de yerinde düzenlenir (IG API izin vermez)
    #  eskisil  — önceki koşumda yeni yayınlanmış ama eskisi silinememiş video
    #  kaldir / unut — planda olmayan video (sınavı pencereden çıktı)
    # SİLME KAPALIYKEN (24.12.2026, kullanıcı "YAP"): geçersiz oturumlu eski video yerinde kalır, yeni sınavın videosu YİNE yayınlanır; eskinin kimliği
    # yeni kaydın 'gecmis' listesinde durur (silme açılınca 'eskisil' işler). Aynı sınav ikinci kez yayınlanmaz: yeni videonun oturumlarından biri
    # aynı anahtarın eski videosunda varsa ya da oturum kümesi yayındaki başka bir videoyla birebir aynıysa beklenir.
    # (18–24.12: 'bayat' silinemeyince yeni yayın da durmuştu; 50 video bekledi, iş yeşil bittiği için görülmedi.)
    silme_aktif = os.environ.get('REELS_SILME', '').strip().lower() == 'aktif'
    oturumlari = lambda e: set((e or {}).get('oturumlar') or ([e['oturum']] if (e or {}).get('oturum') else []))
    yayindaki = {k: oturumlari(e) for k in defter if (e := platform_kaydi(defter[k], p)) and str(e.get('id')) in canli}
    ayni_sinav = lambda k, r: bool(set(r['oturumlar']) & yayindaki.get(k, set())) or any(o and o == set(r['oturumlar']) for o in yayindaki.values())
    ayni = 0
    isler = []
    for k, r in plan.items():
        e = platform_kaydi(defter.get(k), p)
        if not e or str(e.get('id')) not in canli:
            isler.append(('yayinla', k, r))
        elif e.get('imza') != r['imza']:
            if eski_gecersiz(e, pencere):
                isler.append(('bayat', k, r))
                if silme_aktif or not ayni_sinav(k, r):
                    isler.append(('yayinla', k, r))
                else:
                    ayni += 1
            else:
                isler.append(('degistir', k, r))
        elif p in ('fb', 'yt') and e.get('metin_imza') != metin_imzasi(r, p):
            isler.append(('metin', k, r))
    for k in defter:
        e = platform_kaydi(defter[k], p)
        if e and (e.get('eski_id') or e.get('gecmis')):
            isler.append(('eskisil', k, None))
        if k not in plan and e:
            isler.append(('kaldir', k, None) if str(e.get('id')) in canli else ('unut', k, None))
        elif k in plan and e and str(e.get('id')) in canli and e.get('kapak_eksik') and e.get('imza') == plan[k]['imza']:
            isler.append(('kapak', k, plan[k]))   # yayında, kayıtlı, ama kapağı konamamıştı (sınır / geçici hata)
    # KAYIT DIŞI SINAV DUYURUSU (16.11.2026, kullanıcı "YAP"): platformda yayında, açıklaması sınav duyurusu biçiminde, ama defterin hiçbir
    # kaydında (id ya da eski_id) olmayan video — yayından sonraki bir adım (kapak, defter yazımı) düştüğü için kayda geçmemiş kopya ya da
    # eskimiş duyuru. Sistem yalnız defterdekini yönettiği için kendiliğinden hiç kalkmaz (08.11'den 16.11'e FB'de iki tane kalmıştı) → silinir;
    # plan satırı yayında değilse sonraki 'yayinla' doğru videoyu (kayıtlı) yayınlar. Duyuru dışı gönderiye (Ağustos genel videoları) dokunulmaz.
    kayitli = {str(x.get(a)) for k in defter if (x := platform_kaydi(defter[k], p)) for a in ('id', 'eski_id') if x.get(a)}
    kayitli |= {str(i) for k in defter if (x := platform_kaydi(defter[k], p)) for i in x.get('gecmis') or []}
    kayitsiz = [i for i, ilk in canli.items() if DUYURU.match(ilk) and str(i) not in kayitli]
    if kayitsiz and (not kayitli or len(kayitsiz) > KAYITSIZ_TAVAN):
        # defter boş/eksik okunduysa bütün duyurular kayıt dışı görünür — toplu silme YAPILMAZ, iş durur (insan bakar)
        raise SystemExit(f'{p.upper()} kayıt dışı duyuru {len(kayitsiz)} (tavan {KAYITSIZ_TAVAN}, defterde kayıtlı {len(kayitli)}) — '
                         'defter eksik okunmuş olabilir, silme yapılmadı, koşum durdu')
    isler += [('kayitsiz', i, None) for i in kayitsiz]
    sira = {'unut': 0, 'kaldir': 0, 'kayitsiz': 0, 'bayat': 0, 'eskisil': 0, 'metin': 1, 'kapak': 1, 'degistir': 2, 'yayinla': 3}
    # aynı oturumun il kopyaları art arda gitmesin (Meta kopya içerik dağıtımını kısar): önce ilk ilin bütün meslekleri, sonra sıradaki il
    il_sira = {}
    for r in plan.values():
        il_sira.setdefault(r['plaka'], len(il_sira))
    isler.sort(key=lambda x: (sira[x[0]], il_sira.get(x[2]['plaka'], 99) if x[2] else 0, x[2]['video']['tarih'] if x[2] else ''))
    if a.tek:
        isler = [i for i in isler if i[1] == a.tek]
    if a.yalniz_temizlik:
        isler = [i for i in isler if i[0] in ('unut', 'kaldir', 'bayat', 'eskisil')]
    # platformda EN SON yayınlanan videonun görsel içeriği (defter zamanı; yalnız hâlâ yayında olan)
    son = max(((x.get('zaman') or '', gorsel(k)) for k in defter if (x := platform_kaydi(defter[k], p)) and str(x.get('id')) in canli), default=('', None))[1]
    # yayın işleri açgözlü sıralanır: her video bir öncekinden FARKLI görsel içerikte (silme/metin işleri önde, sıraları değişmez)
    on = [i for i in isler if i[0] not in ('degistir', 'yayinla')]
    # EN YAKIN SINAV ÖNCE (06.12.2026, kullanıcı): yükleme hakkı sınırlı (YouTube ~10/gün) → yükleme harcayan işler sınav tarihine göre;
    # aynı tarihte eksik video (yayinla) eskisi hâlâ doğru olan değişimden (degistir) önce, sonra il sırası
    kalan = sorted((i for i in isler if i[0] in ('degistir', 'yayinla')),
                   key=lambda x: (x[2]['video']['tarih'], 0 if x[0] == 'yayinla' else 1, il_sira.get(x[2]['plaka'], 99)))
    # MESLEK TURU (10.12.2026, kullanıcı "TAŞIMACI KÖPRÜLÜ NEDEN HİÇ YOK · YOUTUBE'DA DA BENZER"): günlük hakkı dar platformlarda (FB ~12–30,
    #   YT ~10) tarih sırası hakkı tek meslekte bitiriyordu (13–19.12 arası 39 video, 16'sı Makine Bakımcı) → her mesleğin EN YAKIN sınavı
    #   önce (1. tur), sonra her mesleğin ikinci videosu (2. tur) …; tur içinde yine en yakın tarih önce. Instagram (100) tarih sırasında kalır.
    if p in ('fb', 'yt'):
        tur_no, gorulen = {}, {}
        for i in kalan:
            m = gorsel(i[1]); gorulen[m] = gorulen.get(m, 0) + 1; tur_no[i[1]] = gorulen[m]
        # tur içinde önce eksik video (yayinla), sonra yalnız güncelleme (degistir: eski video yayında ve hâlâ doğru); kararlı → tarih sırası korunur
        kalan.sort(key=lambda x: (tur_no[x[1]], 0 if x[0] == 'yayinla' else 1))
    yayin, onceki = [], son
    while kalan:
        # farklı görsel arayışı yalnız AYNI sınav günü içinde (tarih sırası bozulmaz; o gün hepsi aynı görselse sıradaki gider)
        j = next((n for n, i in enumerate(kalan) if i[2]['video']['tarih'] == kalan[0][2]['video']['tarih'] and gorsel(i[1]) != onceki), 0)
        yayin.append(kalan.pop(j)); onceki = gorsel(yayin[-1][1])
    isler = on + yayin
    say = {t: sum(i[0] == t for i in isler) for t in sira}
    print(f"{p.upper()} · plan {len(plan)} · defter {len(defter)} · iş {len(isler)} {say}" + (f' · aynı sınav yayında, bekleyen {ayni}' if ayni else ''))
    if not a.uygula:
        for t, k, r in isler[:80]:
            print(f"  KURU {t:9} {k:45} {r['ilk_satir'] if r else ''}")
        return

    def kayit(r, kimlik):
        return {'id': kimlik, 'imza': r['imza'], 'metin_imza': metin_imzasi(r, p), 'oturumlar': r['oturumlar'], 'ilk_satir': r['ilk_satir'],
                'zaman': dt.datetime.now().isoformat(timespec='seconds')}

    silme_engel = []

    def silmeyi_dene(kimlik, k):
        if silme_engel:   # 08.11.2026: ilk silme hatasından sonra o koşumda başka silme DENENMEZ (sınırdaki hesabı zorlamaz; 07.11'de 28 deneme)
            return False
        try:
            sil({p: kimlik}, tok, ptok, ys, [p])
            time.sleep(a.sil_ara_sn)   # silmeler aralıklı (kullanıcı 08.11.2026 "sınıra takılmadan, aralıklı")
            return True
        except Exception as x:   # 06.11.2026: Instagram günlük silme sınırı (kod 9 / 2207074) işi durdurmaz — sonraki koşu yeniden dener
            print(f'  {p.upper()} SİLİNEMEDİ, sonraki koşuma kaldı {k} — {str(x)[:160]}')
            silme_engel.append(k)
            return False

    def uret(r):
        gec = tempfile.mkdtemp(prefix='reels_yayin_')
        v = dict(r['video']); v['kaynak_video'] = kaynak_video(v['meslek'], v['seviye'])
        v['logo'] = logo_basilir(v['meslek'], v['seviye'])   # klipte ADEN markası varsa üste logo yok
        # her platformun kendi güvenli alanı ve rengi (ReelsPlani::renkler): aynı ilin üç platformu ve kümedeki iller farklı renk
        vj = os.path.join(gec, f'{p}.json'); dosya = os.path.join(gec, f'{p}.mp4')
        json.dump(dict(v, platform=p, renk=int(v['renk'][p])), open(vj, 'w', encoding='utf-8'), ensure_ascii=False)
        subprocess.run([sys.executable, os.path.join(KOK, 'tools', 'reels', 'reels_video.py'), vj, dosya], check=True)
        return dosya

    def kapagi_koy(k, kayit_, dosya):
        """Kapak yayından SONRA ve kayıt yazıldıktan SONRA: düşerse video kayıtlı kalır, defterde 'kapak_eksik' — sonraki koşum 'kapak' işiyle
        yeniden dener. Dönüş: platform sınırı mı (koşum durmalı)."""
        try:
            kapak_koy(p, kayit_['id'], dosya, ptok, ys)
        except Exception as x:
            yeni = dict(kayit_, kapak_eksik=True)
            defter_yama(k, p, yeni, f'reels {p} kapak eksik ' + k); defter.setdefault(k, {})[p] = yeni
            print(f"::warning::{p.upper()} KAPAK KONAMADI (video yayında ve kayıtlı; sonraki koşum yeniden dener) {k} — {str(x)[:200]}")
            return sinir_mi(x)
        if kayit_.get('kapak_eksik'):
            yeni = dict(kayit_); yeni.pop('kapak_eksik')
            defter_yama(k, p, yeni, f'reels {p} kapak ' + k); defter.setdefault(k, {})[p] = yeni
            print('  kapak kondu', p, k)
        return False

    # ★ SİLME KURALI PASİF (kullanıcı 18.12.2026 "BİR SÜRE FB IG YT YAYIN SİLME KURALINI PASİF MODA AL · SİLME YAPILMASIN · GOOGLE SEARCH
    #   İNDEKSLEMESİNE GİRMESİNİ GÖRELİM · AÇ DEDİĞİMDE AKTİF"): REELS_SILME (GitHub depo değişkeni) 'aktif' değilse hiçbir video SİLİNMEZ.
    #   Silme gerektiren işler beklemede kalır (defter değişmez; açılınca sırayla işlenir); 'degistir' de beklemede — eski silinmeden yenisini
    #   yayınlamak profilde aynı içeriği çoğaltır (08.11.2026 kararı). Yeni oturumun yayını ve metin güncellemesi sürer.
    if not silme_aktif:
        bekleyen = [t for t, _, _ in isler if t in ('kayitsiz', 'eskisil', 'kaldir', 'bayat', 'degistir')]
        isler = [x for x in isler if x[0] not in ('kayitsiz', 'eskisil', 'kaldir', 'bayat', 'degistir')]
        print(f'{p.upper()} SİLME KURALI PASİF: silme gerektiren {len(bekleyen)} iş beklemede '
              f'({", ".join(f"{t} {bekleyen.count(t)}" for t in sorted(set(bekleyen)))})')
    bekleyen_yayin = sum(t == 'yayinla' for t, _, _ in isler)
    yapilan = hata = art_arda = 0
    for t, k, r in isler:
        if t == 'kayitsiz':   # k = platformdaki video kimliği (defterde anahtarı yok)
            if silmeyi_dene(k, canli[k]):
                print(f'  kayıt dışı duyuru silindi {p} {k} — {canli[k]}')
            continue
        e = platform_kaydi(defter.get(k), p)
        if t == 'kapak':
            try:
                dosya = uret(r)
            except Exception as x:
                print(f'::warning::{p.upper()} kapak için video üretilemedi {k} — {str(x)[:160]}'); continue
            if kapagi_koy(k, e, dosya):
                print(f'{p.upper()} PLATFORM SINIRI (kapak) — kalan iş sonraki koşumda'); break
            continue
        if t == 'unut' and not silme_aktif and any(str(i) in canli for i in e.get('gecmis') or []):
            continue   # yayındaki eski videoların kimliği bu kayıtta duruyor; silme açılınca işlenir
        if t == 'unut':   # planda yok, platformda da yok: yalnız defter kaydı düşer
            defter_yama(k, p, None, f'reels {p} unut ' + k); print('  defterden düştü (platformda yoktu)', p, k); continue
        if t == 'eskisil':
            eskiler = [i for i in dict.fromkeys([*(e.get('gecmis') or []), e.get('eski_id')]) if i]
            kalan_eski = [i for i in eskiler if str(i) in canli and not silmeyi_dene(i, k)]
            if len(kalan_eski) < len(eskiler):
                yeni = {a_: b_ for a_, b_ in e.items() if a_ not in ('eski_id', 'gecmis')}
                if kalan_eski:
                    yeni['gecmis'] = kalan_eski
                defter_yama(k, p, yeni, f'reels {p} eski sil ' + k); defter.setdefault(k, {})[p] = yeni
                print('  eski video silindi', p, k)
            continue
        if t in ('kaldir', 'bayat'):
            if silmeyi_dene(e['id'], k):
                defter_yama(k, p, None, f'reels {p} sil ' + k); defter.setdefault(k, {})[p] = None
                print('  kaldırıldı' if t == 'kaldir' else '  geçersiz oturumlu eski video silindi', p, k)
            continue
        if t == 'metin':
            try:
                metin_guncelle(p, e['id'], r, ptok, ys)
                yeni = dict(e, metin_imza=metin_imzasi(r, p))
                defter_yama(k, p, yeni, f'reels {p} metin ' + k); defter.setdefault(k, {})[p] = yeni
                print('  metin güncellendi', p, k)
            except Exception as x:
                print(f'  {p.upper()} METİN GÜNCELLENEMEDİ {k} — {str(x)[:160]}')
            continue
        if t == 'yayinla' and silme_aktif and e and str(e.get('id')) in canli:   # 'bayat' silinemediyse eski yerinde: yeniyi yayınlamak çift video olur
            continue
        # 08.11.2026 (kullanıcı "aynı içerik defalarca yayınlanmış — MANTIKSIZ"): bu koşumda bir silme bile başarısızsa YENİ VİDEO YAYINLANMAZ —
        # eski kopyalar duruyorken yenisi eklenirse profilde aynı içerik birikir (07–08.11: silme sınırı varken 'degistir' 30 kopya bıraktı).
        if silme_engel:
            print(f'{p.upper()} silinemeyen eski video var ({len(silme_engel)}); bu koşumda yeni yayın YOK'); break
        if gorsel(k) == son:   # son kapı: aynı görsel içerik arka arkaya ASLA (sıralamada kaçan olursa atlanır, sonraki koşum)
            print(f'  {p.upper()} ATLANDI — bir önceki yayınla aynı görsel içerik: {k}'); continue
        if yapilan >= a.en_cok:
            print(f'{p.upper()} günlük sınır {a.en_cok} doldu; kalan iş kuyrukta'); break
        if time.time() - bas > a.sure_dk * 60:
            print(f'{p.upper()} süre tavanı {a.sure_dk} dk doldu; kalan iş sonraki koşumda'); break
        # 08.11.2026 (kullanıcı "UYGULA"): platform SINIRI hata değil normal duraktır (iş yeşil biter, kalan sonraki koşuma);
        # tek videodaki hata koşumu durdurmaz — video atlanır, sonraki koşum yeniden dener; üst üste 5 hata = geçici değil → dur, iş kırmızı.
        # Yayınlanamayan kayıt deftere yazılmaz; 'degistir'de eski video yerinde kalır.
        try:
            dosya = uret(r)
            fb_metin, ig_metin, yt_baslik, yt_metin = metinler(r)
            kimlik = {'ig': lambda: ig_yayinla(r, dosya, ig_metin, tok), 'fb': lambda: fb_yayinla(r, dosya, fb_metin, ptok),
                      'yt': lambda: yt_yayinla(r, dosya, yt_baslik, yt_metin, ys)}[p]()
        except Exception as x:
            if sinir_mi(x):
                print(f'{p.upper()} PLATFORM SINIRI ({str(x)[:160]}) — kalan iş sonraki koşumda'); break
            hata += 1; art_arda += 1
            print(f'::warning::{p.upper()} YAYINLANAMADI, atlandı (sonraki koşum yeniden dener) {k} — {str(x)[:300]}')
            if art_arda >= 5:
                raise SystemExit(f'{p.upper()} üst üste 5 video yayınlanamadı — sorun geçici değil, koşum durdu')
            continue
        art_arda = 0
        yeni = kayit(r, kimlik)
        if t == 'yayinla' and e:   # yayında kalan eski videolar (silme kapalı) kayıttan düşmez
            gecmis = [i for i in dict.fromkeys([*(e.get('gecmis') or []), e.get('eski_id'), e.get('id')]) if i and str(i) in canli]
            if gecmis:
                yeni['gecmis'] = gecmis
        if t == 'degistir' and not silmeyi_dene(e['id'], k):   # önce yeni yayınlandı; eski silinemezse sonraki koşumda 'eskisil'
            yeni['eski_id'] = e['id']
        defter_yama(k, p, yeni, f'reels {p} yayın ' + k); defter.setdefault(k, {})[p] = yeni
        print(f'  {p.upper()} {kimlik} YAYINLANDI {k} {r["ilk_satir"]}'); yapilan += 1; son = gorsel(k)
        if kapagi_koy(k, yeni, dosya):
            print(f'{p.upper()} PLATFORM SINIRI (kapak) — kalan iş sonraki koşumda'); break
    print(f'{p.upper()} özet: yayınlanan {yapilan} · atlanan (hata) {hata}')
    # SESSİZ DURMA YOK (24.12.2026): bekleyen yeni video varken bu koşumda hiçbiri yayınlanmadıysa ve platformdaki son yayın 36 saatten eskiyse iş
    # KIRMIZI biter (platform sınırıyla biten tek koşum hata değildir: günde iki koşum var, biri yayınlar).
    if bekleyen_yayin and not yapilan and not a.tek:
        zaman = max((x.get('zaman') or '' for k in defter if (x := platform_kaydi(defter[k], p))), default='')
        if not zaman or dt.datetime.now() - dt.datetime.fromisoformat(zaman) > dt.timedelta(hours=36):
            raise SystemExit(f'{p.upper()} YAYIN DURMUŞ: {bekleyen_yayin} yeni video bekliyor, son yayın {zaman or "yok"}')

if __name__ == '__main__':
    main()
