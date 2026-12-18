# -*- coding: utf-8 -*-
"""FACEBOOK ETKİNLİKLERİ — GitHub tarafı (08.11.2026; sunucu App\\Services\\Sosyal\\FbEtkinlik, panel /yonetim/fb-etkinlikleri).
Meta API sayfa etkinliği açtırmaz (yalnız okur): etkinliği yetkili panelden kopyalayarak açar. Bu betik iki iş yapar:
    python tools/reels/etkinlik.py --esle      # sayfadaki etkinlikleri okur → veri dalı etkinlik/fb.json (sunucu çekip eşler)
    python tools/reels/etkinlik.py --kapak     # kapağı eksik / değişmiş oturumların kapağını üretir (1920×1005) → sürüm eki + etkinlik/kapak.json
    python tools/reels/etkinlik.py --gerek     # kapak gerekiyor mu (GITHUB_OUTPUT kapak=1|0) — Playwright yalnız gerekince kurulur
06.12.2026: sunucuya bağlanılmaz — plan veri dalı plan/etkinlik.json (sunucu yazar), çıktılar aynı dala / sürüm eklerine (veri_dali.py).
Anahtarlar reels_yayin ile aynı (META_SOSYAL_TOKEN, META_FB_SAYFA, VERI_TOKEN; ortam ya da .env)."""
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path
import requests
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reels_yayin as R   # kaynak_video, env, sayfa_jetonu, GRAPH, FB_SAYFA, logo_basilir
from reels_video import JS_SABLON, AY

KOK = os.path.dirname(os.path.abspath(__file__))
V = R.V   # veri dalı (veri_dali.py)


def plan():
    """Başvurusu açık oturumların etkinlik alanları (sunucu FbEtkinlik::plan; bugünün değilse hata)."""
    return V.plan('etkinlik')['plan']


def esle():
    pt = R.sayfa_jetonu(R.env('META_SOSYAL_TOKEN'))
    url, prm, hepsi = f'{R.GRAPH}/{R.FB_SAYFA}/events', {'fields': 'id,name,start_time,is_canceled', 'time_filter': 'upcoming', 'limit': 100, 'access_token': pt}, []
    while url:
        j = requests.get(url, params=prm, timeout=60).json()
        if 'error' in j:
            raise SystemExit('FB etkinlik listesi okunamadı: ' + j['error'].get('message', ''))
        hepsi += j.get('data', [])
        url, prm = j.get('paging', {}).get('next'), None
    # zaman alanı her koşuda dosyayı değiştirir → sunucu her koşudan sonra yeniden eşler (eskiden saatlik imzalı POST ile aynı sıklık)
    V.guncelle('etkinlik/fb.json', lambda _: {'zaman': V.dt.datetime.now(V.TR).isoformat(timespec='seconds'), 'etkinlikler': hepsi},
               f'fb etkinlikleri {len(hepsi)}', bos={})
    print(f"sayfada {len(hepsi)} yaklaşan etkinlik → veri dalı etkinlik/fb.json (sunucu en geç 10 dk içinde eşler; panel açılınca hemen)")


def kapak_html(p, kare, logo, hareketli=False):
    t = open(os.path.join(KOK, 'EtkinlikKapak.dc.html'), encoding='utf-8').read()
    govde = t[t.index('<x-dc>') + 6:t.index('</x-dc>')]
    import re, datetime
    stil = re.search(r'<helmet>(.*?)</helmet>', govde, re.S).group(1)
    govde = re.sub(r'<helmet>.*?</helmet>', '', govde, flags=re.S)
    d = datetime.date.fromisoformat(p['tarih'])
    props = {'meslek': p['meslek_ad'], 'seviye': p['seviye'], 'il': p['sehir'], 'gun': f'{d.day:02d}', 'ay': AY[d.month - 1], 'gunAdi': p['gun_adi'],
             'saat': p['saat'], 'toplam': p['toplam_tl'] or '', 'ucretNot': 'sınav + belge basım · KDV dahil' + (' · başlangıç fiyatı' if p['baslangic'] else ''), 'kare': Path(kare).resolve().as_uri(), 'logoAdres': Path(logo).resolve().as_uri(), 'logo': R.logo_basilir(p['meslek_ad'], p['seviye']), 'hareketli': hareketli}
    kod = re.search(r'<script type="text/x-dc" data-dc-script[^>]*>(.*?)</script>', t, re.S).group(1)
    calis = ('<script>class DCLogic{constructor(p){this.props=p}}\n' + kod + '\nconst v=new Component(' + json.dumps(props, ensure_ascii=False)
             + ').renderVals();\n' + JS_SABLON + '</script>')
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8">{stil}<style>html,body{{margin:0}}</style></head>'
            f'<body><template id="sablon">{govde}</template>{calis}</body></html>')


def kapak_temizle(acik):
    """Plandan düşen oturumların (başvurusu kapanan, tarihi yaklaşan/geçen) kapak kaydı ve sürüm ekleri silinir — panel kapağı yalnız plandaki
    oturum için gösterir; ekler birikmesin."""
    dusen = {}
    def ayikla(d):
        dusen.clear(); dusen.update({u: k for u, k in d.items() if u not in acik})
        return {u: k for u, k in d.items() if u in acik}
    if not any(u not in acik for u in V.json_oku('etkinlik/kapak.json', bos={})):
        return
    V.guncelle('etkinlik/kapak.json', ayikla, 'etkinlik kapak temizliği', bos={})
    for k in dusen.values():
        for uz in ('mp4', 'jpg'):
            if k.get(uz):
                V.kapak_sil(k[uz])
    print(f'plandan düşen {len(dusen)} oturumun kapağı silindi')


def kapak(sadece_gerek=False):
    pl = plan()
    kapak_temizle({p['uuid'] for p in pl})
    kayit = V.json_oku('etkinlik/kapak.json', bos={})   # uuid → {imza, jpg, mp4 ek kimliği}
    eksik = [p for p in pl if (kayit.get(p['uuid']) or {}).get('imza') != p['kapak_imza'] and R.klip_var(p['meslek_ad'], p['seviye'])]
    if sadece_gerek:
        out = os.environ.get('GITHUB_OUTPUT')
        if out:
            open(out, 'a').write(f"kapak={1 if eksik else 0}\n")
        print(f'kapak gereken {len(eksik)}'); return
    if not eksik:
        print('kapak gereken yok'); return
    from playwright.sync_api import sync_playwright
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    gec = tempfile.mkdtemp(prefix='etk_')
    with sync_playwright() as pw:
        b = pw.chromium.launch(); sayfa = b.new_page(viewport={'width': 1920, 'height': 1005})
        for p in eksik:
            kaynak = R.kaynak_video(p['meslek_ad'], p['seviye'])
            kare = os.path.join(gec, 'kare.jpg')   # seçilmiş kapak karesi (<klip>_kapak.jpg, 08.12.2026) yoksa kaynak klibin ilk karesi, dikey 1080×1920
            secili = os.path.splitext(kaynak)[0] + '_kapak.jpg'
            subprocess.run([ff, '-loglevel', 'error', '-y', '-i', secili if os.path.exists(secili) else kaynak, '-vf', 'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920',
                            '-frames:v', '1', '-q:v', '2', kare], check=True)
            logo = os.path.join(KOK, 'logo-beyaz.png')
            jpg, katman, mp4 = (os.path.join(gec, a) for a in ('kapak.jpg', 'katman.png', 'kapak.mp4'))
            for hareketli, cikti in ((False, jpg), (True, katman)):
                yol = os.path.join(gec, 'k.html'); open(yol, 'w', encoding='utf-8').write(kapak_html(p, kare, logo, hareketli))
                sayfa.goto(Path(yol).as_uri()); sayfa.wait_for_load_state('load'); sayfa.evaluate('document.fonts.ready.then(() => document.fonts.size)')
                if hareketli:
                    sayfa.screenshot(path=cikti, omit_background=True)   # zemin + fotoğraf yeri saydam katman
                else:
                    sayfa.screenshot(path=cikti, type='jpeg', quality=90)
            # HAREKETLİ KAPAK (08.11.2026, kullanıcı "8 saniyelik hareketli video · sessiz"; Facebook etkinliğinde yüklenen fotoğraf kapağı kaydedilmiyor,
            # video kaydediliyor — ölçüldü): yazılar sabit; fotoğraf yerinde (x 1070, 380×1005, object-position 50% 25%) mesleğin klibi, kenarlarda aynı
            # klip bulanık + koyu (durağan kapağın zemini gibi). İlk kare = durağan kapak (Facebook oynatmazsa da bilgi okunur). Ses kanalı YOK.
            fc = ('[0:v]fps=30,split=2[a][b];'
                  '[a]scale=2000:-2,crop=2000:1085,gblur=sigma=28,eq=brightness=-0.25,crop=1920:1005,drawbox=x=0:y=0:w=iw:h=ih:color=0x14213D@0.55:t=fill[zem];'
                  '[b]scale=-2:1005,crop=380:1005:(iw-380)/2:0[foto];'
                  '[zem][foto]overlay=1070:0[z2];[z2][1:v]overlay=0:0,crop=1920:1004:0:0,format=yuv420p[v]')
            subprocess.run([ff, '-loglevel', 'error', '-y', '-i', kaynak, '-i', katman, '-filter_complex', fc, '-map', '[v]', '-an', '-t', '8',
                            '-c:v', 'libx264', '-crf', '20', '-preset', 'medium', '-movflags', '+faststart', mp4], check=True)
            # iki dosya sürüm eki olarak yüklenir, kayıt (etkinlik/kapak.json) ancak ikisi de yüklenince yazılır; eski kapağın ekleri sonra silinir
            u, im = p['uuid'], p['kapak_imza']
            yeni = {'imza': im, 'mp4': V.kapak_ekle(f'{u}-{im}.mp4', open(mp4, 'rb').read(), 'video/mp4'),
                    'jpg': V.kapak_ekle(f'{u}-{im}.jpg', open(jpg, 'rb').read(), 'image/jpeg')}
            eski = {}
            def kaydet(d, u=u, yeni=yeni):
                eski.update(d.get(u) or {})
                return {**d, u: yeni}
            V.guncelle('etkinlik/kapak.json', kaydet, f'etkinlik kapak {u}', bos={})
            for uz in ('mp4', 'jpg'):
                if eski.get(uz) and eski.get(uz) != yeni[uz]:
                    V.kapak_sil(eski[uz])
            print('kapak yüklendi', p['ad'], p['tarih_str'], p['saat'])
        b.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--esle', action='store_true'); ap.add_argument('--kapak', action='store_true'); ap.add_argument('--gerek', action='store_true')
    a = ap.parse_args()
    if a.esle:
        esle()
    if a.gerek:
        kapak(sadece_gerek=True)
    if a.kapak:
        kapak()
