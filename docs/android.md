# Telefonda İzlek

Android 7 ve üstü telefon ve tabletler içindir. Sunucu gerekmez: kütüphanen
telefonda durur ve internet yokken de çalışır. Bilgisayarındakiyle aynı
kütüphaneyi kullanmak istersen [kendi sunucunu](server.md) kurarsın.

## Kurulum

1. Sürüm sayfasındaki `Izlek-Android.apk` dosyasını telefona indir ve aç.
2. Telefon "bilinmeyen kaynak" için izin isterse indirdiğin tarayıcıya izin ver.
3. İzlek'i aç, **TMDb** kartından tokenını ekle. Ad ve afişler için gerekir;
   kütüphanen onsuz da çalışır.

Güncellemek için yeni APK'yı üstüne kur, verilerin kalır. Uygulama kendini
güncellemez.

`deneme-*.apk` dosyaları geliştirme denemesidir ve herkesin bildiği bir
anahtarla imzalanır. Yayımlanan sürüm bunların üstüne kurulamaz: önce **Daha →
Veriler → Dosya olarak gönder** ile yedek al, denemeyi kaldır, sürümü kur ve
yedeği geri yükle.

## Kütüphaneni telefona taşımak

- **Sunucuyla:** **Daha → Sunucu**'ya masaüstünde kullandığın adresi ve parolayı
  yaz. İki kütüphane birleşir, hiçbir şey silinmez.
- **Dosyayla:** masaüstünde **Ayarlar → Veriler → Dışa Aktar**, telefonda
  **Daha → Veriler → Dosyadan geri yükle**. Ters yönde de çalışır.

## Eşitleme

Uygulama açılınca, öne gelince, bir değişiklikten birkaç saniye sonra, arka plana
geçerken ve açık durdukça 5 dakikada bir eşitlenir. Kapalıyken eşitlenmez.
Sunucuya ulaşılamazsa değişiklikler telefonda bekler. Aynı puanı ya da notu iki
cihazda farklı değiştirdiysen hangisinin kalacağını sana sorar.

Evdeki sunucuya `http://` ile, internetteki sunucuya yalnızca `https://` ile
bağlanır.

## Arama ve ödüller

- **Ara** açılınca popüler yapımlar gelir. **Filtreler** ile tür, ülke, yıl ve
  puana göre daraltırsın. **Oyuncuya göre** ve **Yönetmene göre** kişileri arar;
  kişiye dokununca yapımları açılır. Yapım sayfasındaki oyunculara da dokunulur.
- **Daha → Ödüller** ödül alan yapımları gösterir. Uygulamayla küçük bir örnek
  gelir; tamamı için **Ödülleri güncelle**'ye bas. Veri Wikidata'dan iner, hesap
  gerekmez ve birkaç dakika sürebilir. Bitene kadar uygulamayı açık tut.

## Görünüm

**Daha → Ayarlar → Görünüm**'den vurgu rengini, zemin tonunu, arka planı,
köşeleri ve kenar çizgisini seçebilirsin. Seçenekler masaüstüyle aynıdır ama
eşitlenmez: her cihazın görünümü kendisinindir. Fotoğraf seçmek için izin
gerekmez; seçtiğin resmin bir kopyası uygulamanın içinde durur.

## Telefonda olmayanlar

Etiketler, kişi takibi, istatistikler ve seriler masaüstündedir. Etiketlerin ve
takip ettiğin kişiler telefonda da saklanır, eşitlemede ve yedekte kaybolmaz.
Trakt, Letterboxd ve IMDb dosyaları masaüstünden içe aktarılır.

## Verilerin nerede

Kütüphane uygulamanın kendi veritabanındadır. TMDb tokenı ve sunucu anahtarı
Android'in güvenli kasasında tutulur; sunucu parolası saklanmaz. Android'in bulut
yedeği kapalıdır, bu yüzden **uygulamayı kaldırınca veriler silinir**. Telefondaki
otomatik yedekler de uygulamayla birlikte gider; önemli olanı dosya olarak gönder.

Neyin nereye gönderildiği: [gizlilik politikası](privacy.md).
