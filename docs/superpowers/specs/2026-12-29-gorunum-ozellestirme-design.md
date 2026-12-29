# İzlek: görünümü kendine göre ayarlama

Tarih: 2026-12-29 · Durum: onaylandı

## Amaç

Kullanıcı Sahife'nin görünüm ayarlarını beğendi ve İzlek'in iki uygulamasında
da rengi, arka planı ve çerçeveleri kendisi seçmek istiyor.

**Hedefler**

- Masaüstü ve telefonda aynı seçenekler: vurgu rengi (16 hazır ve kendi rengin),
  zemin tonu (8), arka plan (8 çizim ya da kendi fotoğrafın; karartma,
  bulanıklık), köşeler (4), kenar çizgisi (3), panel saydamlığı, hazır görünümler.
- Seçim hemen uygulanır. "Varsayılana dön" bugünkü görünümü geri getirir.
- Hiç dokunmayan için uygulama bugünküyle aynı kalır.

**Kapsam dışı**

- Ayarların ya da fotoğrafın cihazlar arasında eşitlenmesi ve yedeğe girmesi.
- Uyarı, hata, başarı ve istatistik renkleri; yıl özeti paylaşım kartı.
- Yazı tipi ve sayfa düzeni.

**Olursa başarısız sayılacaklar:** okunmayan yazı; fotoğrafın cihazdan çıkması;
Sahife'den (BookOrbit, ek şartlı AGPL) kod ya da çizim alınması.

## Yollar

1. **Her uygulamada ayrı renk listesi.** Basit ama 16 × 8 × 2 birleşim elle
   yazılamaz ve iki uygulama zamanla ayrışır.
2. **Ortak kural, iki uygulama (seçilen).** Seçenekler
   `resources/appearance/appearance.json` dosyasında durur. Renkler OKLCH ile
   hesaplanır. Hesap Python ve TypeScript'te ayrı yazılır, ikisi de
   `sync-spec/appearance.json` örnekleriyle sınanır.
3. **Çizimleri canlı üretmek.** Telefonda tuval yok; iki ayrı çizim kodu gerekir.
   Bunun yerine `scripts/make_backgrounds.py` maskeleri bir kez üretir, iki
   uygulama aynı maskeleri seçilen renge boyar.

## Kurallar

- Vurgu rengi panel ve vurgu yüzeyi üstünde en az 4,5:1 karşıtlık tutana kadar
  açılır ya da koyulaşır. Varsayılan turkuaz olduğu gibi kalır.
- Arka plan ilk kez seçilince paneller %20 saydamlaşır; yoksa görsel görünmez.
  Pencereler, menüler ve listeler hep opak kalır.
- Fotoğraf uygulamanın kendi klasörüne kopyalanır. Yenisi seçilince eskisi silinir.
- Bozuk ya da tanınmayan bir ayar varsayılana döner.

## Sıra

Ortak kurallar → çizimler → masaüstü → telefon → metinler ve belgeler.
