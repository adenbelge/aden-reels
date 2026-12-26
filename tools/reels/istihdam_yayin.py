# -*- coding: utf-8 -*-
"""YURT DIŞI İSTİHDAM — HAFTALIK ORGANİK YAYIN (kullanıcı 07.12.2026: "HER HAFTA PAZARTESİ GÜNÜ (TEK) YAYIN GITHUB ACTIONS yurtdisi_istihdam_916";
"BENCE İLK İŞ OLMALI · İSTİHDAM YAYINI ÖNCELİKLİ"): reels.yml pazartesi koşusunda Reels yayınından ÖNCE çalışır (yayin işi istihdam işini bekler).

Her pazartesi TEK yayın: Instagram Reels + Facebook Reels + YouTube Shorts. Video sürümleri özel kaynak deposunun istihdam/ klasöründe
(s1.mp4 + s1_kapak.jpg, s2…); sürüm sırayla döner. KURAL (memory reels-ayni-icerik-yok): aynı video bir platformda arka arkaya iki kez
yayınlanmaz — tek sürüm varken ikinci hafta YAYIN YOK (yeni sürüm eklenince döner). Aynı ISO haftasında bir platforma ikinci yayın yok (idempotent).
Açıklama GENEL (kullanıcı 07.12.2026 "GENEL OLMALI, TEK MESLEK ÖZELİNDE OLMAMALI") — her sürümde aynı; MYK/belge/sınav YOK, ülke adı YOK
(memory yurtdisi-istihdam-kampanyasi). Defter: özel deponun 'veri' dalında istihdam.json.

    python tools/reels/istihdam_yayin.py --platform ig|fb|yt            # KURU: ne yayınlanacağını yazar
    python tools/reels/istihdam_yayin.py --platform ig --uygula         # yayınlar
"""
import argparse, datetime as dt, os, sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veri_dali as V  # noqa: E402
import reels_yayin as R  # noqa: E402 — IG/FB/YT yükleme işlevleri (kapak dahil) tek sahip

KLASOR = os.path.join(os.environ.get('REELS_KAYNAK') or 'C:/aden_play/reels_kaynak_depo', 'istihdam')
DEFTER = 'istihdam.json'
BAGLANTI = 'https://aden-hr.com/tr/is'   # 21.12.2026 kullanıcı: istihdam bağlantısı aden-hr, takip eki YOK
BASLIK = 'Yurt Dışında Sana İş Var'
# reklam metniyle AYNI (tools/meta_yurtdisi_istihdam_kur.py METIN) — genel meslek listesi, tek meslek öne çıkmaz
GOVDE = ('Yurt dışında sana iş var. Bilgi için: 0424 237 33 18\n\n'
         'Forklift operatörü, kaynakçı, CNC operatörü, elektrikçi, tesisatçı, montajcı, boyacı, sıvacı, duvarcı, kalıpçı, betonarme demircisi, '
         'iskele kurulumcusu, çatı ustası, seramik ustası, şoför, depo, fabrika, paketleme, lojistik, inşaat, tarım, temizlik ve mutfak işçisi '
         'başta olmak üzere birçok meslekte yurt dışı iş imkânları.\n\n'
         'ADEN HR · Özel İstihdam Bürosu')
ETIKET = '#YurtDışındaİş #YurtDışıİşİlanı #YurtDışıİş #İşİlanı #ADENHR'
YT_ETIKET = ['yurt dışında iş', 'yurt dışı iş ilanı', 'yurt dışı iş', 'iş ilanı', 'ADEN HR']


def surumler():
    return sorted(f[:-4] for f in os.listdir(KLASOR) if f.endswith('.mp4')) if os.path.isdir(KLASOR) else []


def aciklama(p):
    return f'{GOVDE}\n\n{BAGLANTI}\n\n{ETIKET}'


def hafta_kodu():
    return '%04d-W%02d' % dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date().isocalendar()[:2]


def deftere(kayit):
    def ekle(x):
        x.setdefault('yayinlar', []).append(kayit); return x
    V.guncelle(DEFTER, ekle, f"istihdam {kayit['platform']} {kayit['hafta']} {kayit['surum']}", bos={})


def reels(p, s, uygula):
    d = dict(V.json_oku(DEFTER, bos={}))
    gecmis = [y for y in d.get('yayinlar', []) if y['platform'] == p]
    hafta = hafta_kodu()
    if any(y['hafta'] == hafta for y in gecmis):
        print(f'{p}: bu hafta ({hafta}) yayın zaten var — atlandı'); return
    son = gecmis[-1]['surum'] if gecmis else None
    sira = s[(s.index(son) + 1) % len(s)] if son in s else s[0]
    if sira == son:
        print(f'::warning::{p}: tek sürüm var ({son}) ve geçen yayın da oydu — aynı video arka arkaya yayınlanmaz, yeni sürüm bekleniyor'); return
    dosya = os.path.join(KLASOR, sira + '.mp4')
    if not os.path.exists(os.path.splitext(dosya)[0] + '_kapak.jpg'):
        sys.exit(f'kapak yok: {sira}_kapak.jpg')
    print(f'{p}: hafta {hafta} · sürüm {sira} (önceki {son or "-"}) · {len(s)} sürüm')
    if not uygula:
        print('--- açıklama ---\n' + aciklama(p) + '\nKURU — yayınlanmadı (--uygula).'); return
    tok = R._ayar('META_SOSYAL_TOKEN') if p != 'yt' else None
    ptok = R.sayfa_jetonu(tok) if p == 'fb' else None
    ys = R.yt_servis() if p == 'yt' else None
    if p == 'ig':
        kimlik = R.ig_yayinla({}, dosya, aciklama(p), tok)
    elif p == 'fb':
        kimlik = R.fb_yayinla({}, dosya, aciklama(p), ptok)
    else:
        from googleapiclient.http import MediaFileUpload
        govde = {'snippet': {'title': f'{BASLIK} #Shorts', 'description': aciklama(p), 'tags': YT_ETIKET, 'categoryId': '22',
                             'defaultLanguage': 'tr', 'defaultAudioLanguage': 'tr'},
                 'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}}
        kimlik = ys.videos().insert(part='snippet,status', body=govde, media_body=MediaFileUpload(dosya, mimetype='video/mp4', resumable=True)).execute()['id']
    deftere({'hafta': hafta, 'tarih': dt.datetime.now().isoformat(timespec='seconds'), 'platform': p, 'surum': sira, 'id': kimlik})   # önce defter, kapak sonra
    print(f'{p}: yayınlandı {kimlik}')
    try:
        R.kapak_koy(p, kimlik, dosya, ptok, ys)
    except Exception as x:
        print(f'::warning::{p} kapak konamadı: {str(x)[:200]}')


# HİKÂYE (kullanıcı 07.12.2026 "EVET HİKAYEYE DE EKLE"): pazartesi FB + IG hikâyesi, haftada bir. Hikâye 24 saatte kalkar → tek sürüm her hafta
# yayınlanabilir (aynı içerik tekrar kuralı kalıcı Reels içindir). Sürüm = bu hafta Reels'te yayınlanan sürüm, yoksa en son yayınlanan / ilk sürüm.
def hikaye(p, s, uygula):
    import hikaye as H
    d = dict(V.json_oku(DEFTER, bos={}))
    hafta = hafta_kodu(); ad = p + '_hikaye'
    if any(y['platform'] == ad and y['hafta'] == hafta for y in d.get('yayinlar', [])):
        print(f'{ad}: bu hafta yayın zaten var — atlandı'); return
    reels_kayit = [y for y in d.get('yayinlar', []) if y['platform'] == p]
    sira = reels_kayit[-1]['surum'] if reels_kayit and reels_kayit[-1]['surum'] in s else s[0]
    dosya = os.path.join(KLASOR, sira + '.mp4')
    print(f'{ad}: hafta {hafta} · sürüm {sira}')
    if not uygula:
        print('KURU — hikâye yayınlanmadı (--uygula).'); return
    tok = R._ayar('META_SOSYAL_TOKEN')
    kimlik = H.ig_hikaye(tok, dosya) if p == 'ig' else H.fb_hikaye(R.sayfa_jetonu(tok), dosya)
    deftere({'hafta': hafta, 'tarih': dt.datetime.now().isoformat(timespec='seconds'), 'platform': ad, 'surum': sira, 'id': kimlik})
    print(f'{ad}: yayınlandı {kimlik}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--platform', required=True, choices=['ig', 'fb', 'yt']); ap.add_argument('--uygula', action='store_true')
    ap.add_argument('--pazartesi', action='store_true', help='yalnız pazartesi (TSİ) yayınlar; reels.yml her koşuda çağırır')
    a = ap.parse_args(); p = a.platform
    if a.pazartesi and dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).isoweekday() != 1:
        print(f'{p}: bugün pazartesi değil — istihdam yayını yok'); return
    s = surumler()
    if not s:
        sys.exit(f'sürüm yok: {KLASOR}')
    reels(p, s, a.uygula)
    if p in ('ig', 'fb'):
        hikaye(p, s, a.uygula)


if __name__ == '__main__':
    main()
