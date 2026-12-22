# İzlek: kendi sunucunda eşitleme ve Android uygulaması

Tarih: 2026-12-22 · Durum: onay bekliyor

## Amaç

İzlek bugün tek bilgisayarda çalışıyor. İstenen: aynı kütüphaneyi bilgisayarda
ve telefonda kullanabilmek, isteyenin kendi sunucusunu kurup cihazlarını
eşitleyebilmesi.

**Hedefler**

- Masaüstü (Windows, Linux, macOS) ve Android uygulaması sunucusuz tam çalışır.
- Sunucu isteğe bağlıdır; tek komutla kurulur.
- Her cihaz kendi kopyasını tutar. İnternet yokken yapılan değişiklik kaybolmaz,
  bağlantı gelince eşitlenir. Silmeler de eşitlenir.
- Hiçbir puan veya not sessizce ezilmez.

**Kapsam dışı**

- İzlek'in işlettiği bir bulut, hesap açma, çok kullanıcılı sunucu.
- iOS uygulaması, Play Store yayını, tarayıcıdan kullanılan web sürümü.
- Ayarların, tema/dil tercihinin, TMDB tokenının ve görsellerin eşitlenmesi.

**Olursa başarısız sayılacaklar:** eski bir cihazın silinmiş kaydı geri
getirmesi; boş bir cihazın sunucudaki kütüphaneyi silmesi; sunucusuz kullanan
birinin bu özellik yüzünden ek adım görmesi.

## Seçilen yol

| Karar | Seçilen | Diğerleri neden değil |
| --- | --- | --- |
| Telefon | React Native / Expo (Android APK) | Qt'yi Android'e taşımak: ekranlar yine yeniden tasarlanır, Python paketlerini Android'e derlemek riskli. Yalnız web: sunucusuz çalışmaz. |
| Eşitleme | Her cihazda tam kopya + son eşitlenen hâl ile karşılaştırma | English Desk'teki "tek defter sunucuda" modeli çevrimdışı kayıt yapamaz. |
| Değişiklik takibi | Eşitleme anında fark alma | Her yazma noktasına değişiklik günlüğü eklemek: içe aktarma ve geri yükleme dahil bir yol unutulursa veri sessizce eşitlenmez. |

English Desk'ten örnek alınanlar (`claude/epic-dirac-ye5s9p`, `68fd481`):
kurulum betiği, Caddy ile HTTPS, adres kuralları, APK derleme ve emülatör testi.

## Genel yapı

```text
 Masaüstü (Python/Qt)          Telefon (Expo/TypeScript)
 izlek.sqlite3 + eşitleme      yerel SQLite + eşitleme
          \                        /
           HTTPS (evde/VPN'de HTTP)
                     |
          İzlek sunucusu (Docker)
          kayıtlar + sürüm numaraları

 Her cihaz film/dizi bilgisini doğrudan TMDB'den, kendi tokenıyla alır.
```

Depo düzeni: `src/izlek/sync/` (masaüstü), `server/` (Qt'ye bağlı olmayan ayrı
Python paketi), `mobile/` (Expo), `sync-spec/` (iki istemcinin ortak test
örnekleri).

## Eşitlenen kayıtlar

Yerel satır numaraları cihazdan cihaza değişir; bu yüzden taşınabilir anahtarlar
kullanılır. Değerler JSON'dur, zamanlar UTC'dir.

| Anahtar | İçerik |
| --- | --- |
| `title:movie:603`, `title:tv:1399` | durum, elle seçildi mi, izlenme zamanı, yeniden izleme sayısı, favori, puan, not, "bir daha önerme", eklenme zamanı |
| `episode:1399:1:5` | izlendi, izlenme zamanı, favori |
| `list:<uuid>` | ad, evren mi, oluşturulma zamanı, sıralı üyeler (eklenme zamanıyla) |
| `tag:<uuid>` | ad, oluşturulma zamanı, etiketli yapımlar |
| `person:<tmdb_id>` | rol, takip zamanı |
| `order:movie`, `order:tv`, `order:lists` | elle verilmiş sıra |

- Sıralar ayrı kayıttır; çünkü bugün tek bir kartı taşımak bütün kartların
  `sort_order` değerini yeniden yazar.
- Her alanı varsayılan değerde olan yapım ve bölüm kaydı "yok" sayılır.
- Ad, özet, afiş gibi TMDB verileri gönderilmez. Sunucu TMDB verisi saklamaz,
  180 günlük kural yalnız cihazlarda geçerli kalır.
- Yeni gelen bir yapım cihazda önce mevcut yer tutucu adla (`Film #603`) oluşur,
  bilgisi arka planda TMDB'den çekilir. Bölümler için eksik sezon ve bölüm
  satırları yalnız numaralarıyla açılır.
- İstemci tanımadığı alanları korur ve geri gönderir; eski sürüm yeni alanı silmez.

### Masaüstü veritabanı (migration 0012)

- `custom_list` ve `tag` tablolarına benzersiz `sync_id` (UUID); var olan
  satırlara migration sırasında verilir.
- `sync_base`: anahtar, son eşitlenen değer, sunucu sürümü.
- `sync_pending`: gönderilip yanıtı henüz alınmamış değerler.
- `sync_conflict`: kullanıcının seçim yapmasını bekleyen alanlar.
- `sync_state`: sunucu kütüphane kimliği, son sıra numarası, son başarı zamanı.

Bu tablolar İzlek JSON yedeğine girmez.

## Eşitleme nasıl çalışır

1. Yerel kayıtlar okunur, `sync_base` ile karşılaştırılır. Değişen, eklenen ve
   silinenler bulunur.
2. Bunlar `sync_pending`'e yazılıp en çok 500'lük parçalarla sunucuya gönderilir;
   aynı istekte sunucudaki yenilikler istenir.
3. Sunucu, istemcinin bildiği sürüm güncelse kaydı yazar. Değilse yazmaz, güncel
   değeri döndürür. Aynı değer ikinci kez gelirse başarı sayar; yarıda kesilen
   istek güvenle yinelenir.
4. Gelen kayıtlar tek transaction içinde uygulanır. İstek sürerken yapılmış
   yerel değişiklikler yeniden okunur, üzerine yazılmaz.
5. Birleştirme yeni bir fark doğurduysa tur yinelenir (en çok 5 kez; kalan fark
   sonraki eşitlemeye kalır).

Sunucunun döndürdüğü değer `sync_pending`'dekiyle aynıysa bu cihazın kendi
yazdığı kabul edilir ve karşılaştırma tabanı olarak kullanılır. Böylece yanıtı
kaybolan bir istek kullanıcıya sahte çakışma göstermez.

### Birleştirme kuralları

Alan yalnız bir tarafta değiştiyse o değer alınır. İki tarafta da farklı
değiştiyse:

| Alan | Sonuç |
| --- | --- |
| Puan, not | **Kullanıcıya sorulur** |
| Durum | İzlendi > İzleniyor > İzlenecek > boş; ilgili izlenme zamanı ve "elle" bilgisi seçilen durumla gelir |
| Bölüm izlendi | İzlendi kazanır; iki tarafta da izlendiyse yeni tarih kalır |
| Favori, "bir daha önerme" | Açık olan kazanır |
| Yeniden izleme sayısı | Büyük olan |
| Eklenme / oluşturulma / takip zamanı | Eski olan |
| Liste ve etiket üyeleri | İki taraftaki ekleme ve çıkarmalar birlikte uygulanır |
| Sıra | Sunucudaki sıra; bu cihazda eklenenler sona gelir |
| Liste, etiket adı ve diğer alanlar | Sunucudaki değer |
| Silme ile düzenleme (liste, etiket, kişi) | Düzenlenen kalır |

- İki cihaz ayrı ayrı aynı adla liste veya etiket açtıysa (büyük/küçük harf
  duyarsız) üyeleri birleştirilir, alfabetik olarak küçük UUID kalır. Uygulama
  aynı ada izin vermediği için başka yolla oluşan ad çakışmasında ikinciye
  " (2)" eklenir.
- İki cihazda işaretlenen bölümler bir araya gelince dizi durumu mevcut
  `automatic_status` kuralıyla yeniden hesaplanır. Yalnız bir taraftan gelen
  bölüm değişikliğinde hesaplanmaz, gelen durum geçerlidir.

### Çakışma

Puan veya not çakışınca cihazdaki değer görünmeye devam eder; yalnız o alan
bekler, diğer her şey eşitlenir. Ayarlar'da "1 kayıt seçimini bekliyor" yazar.
Açılan pencerede iki değer yan yana görünür: **Bu cihazdakini tut** veya
**Sunucudakini al**. Seçim yapılmadan sunucudaki değer değişirse pencere yeni
değeri gösterir.

### Koruma

- İlk bağlantıda ortak geçmiş yoktur: iki kütüphane **birleştirilir**, hiçbir şey
  silinmez. Boş puan/not dolu olana yer verir, iki farklı dolu değer sorulur.
- İlk bağlantıdan önce İzlek JSON yedeği alınır; alınamazsa bağlantı kurulmaz.
- Bir eşitleme, eşitlenmiş kayıtların hem 20'sinden hem %25'inden fazlasını
  silecekse durur ve onay ister. Bu, iki yön için de geçerlidir.
- Sunucu yedekten dönerse kütüphane kimliği değişir ve cihazlar ilk bağlantıdaki
  gibi birleşir. Bu durumda yedekten sonra silinen kayıtlar geri gelebilir.
- Bağlantıyı kesmek cihazdaki veya sunucudaki kayıtları silmez.

## Sunucu

Python, SQLite, Docker. Kayıtların anlamını yorumlamaz; sürüm ve sıra numarası
verir, birleştirmeyi istemciler yapar. Silinen kayıtlar için işaret süresiz
tutulur; bu yüzden aylarca kapalı kalan cihaz silineni geri getirmez.

| İstek | İş |
| --- | --- |
| `GET /api/health` | Çalışıyor mu |
| `GET /api/v1/info` | Bunun bir İzlek sunucusu olduğu ve protokol sürümü |
| `POST /api/v1/devices` | Parola + cihaz adı karşılığında cihaz anahtarı |
| `GET`, `DELETE /api/v1/devices` | Bağlı cihazları listele, birini çıkar |
| `POST /api/v1/sync` | Değişiklikleri gönder, yenilikleri al |

- Parola yalnız bağlanırken sorulur, cihazda saklanmaz. Cihaz anahtarı masaüstünde
  sistem anahtarlığında (yoksa bugünkü token gibi korumalı dosyada), telefonda
  Android Keystore korumasında durur. Sunucu anahtarın yalnız özetini tutar.
- Parola denemesi: cihaz başına 10 dakikada 8, toplam 40.
- Bir istek en çok 5 MB, bir kayıt en çok 1 MB. Bilinmeyen kayıt türü reddedilir.
- Protokol sürümü uyuşmazsa hiçbir şey yazılmaz; hangi tarafın güncelleneceği
  söylenir.
- Sunucu her gün kendi verisinin kopyasını alır, son 14'ünü tutar. Geri yükleme
  komutu kütüphane kimliğini yeniler.
- Loglara parola, anahtar, not veya kayıt içeriği yazılmaz.
- Veri sunucuda şifrelenmez: sunucuyu yöneten kişi notları okuyabilir. Belgede
  açıkça yazar.

**Kurulum:** `sh Sunucu-Kur.sh` adresi sorar, rastgele parola üretir, sunucuyu
başlatır, adresi ve parolayı gösterir. Varsayılan port 8095.

- Ev ağı veya VPN adresi: HTTP.
- Alan adı: Caddy ile otomatik HTTPS.
- İnternete açık IP adresi: reddedilir. Uygulamalar da genel adreslere HTTP ile
  bağlanmaz.

Hazır imaj GHCR'da `ghcr.io/teknoloji-filozoflari/izlek-server` adıyla
(amd64 ve arm64) yayımlanır; Raspberry Pi'de derleme gerekmez.

## Masaüstü

**Ayarlar → Sunucu** kartı:

```text
 Sunucu                                        Bağlı ●
 https://izlek.ornek.com
 Son eşitleme: 2 dakika önce
 1 kayıt seçimini bekliyor                      [İncele]
 [Şimdi eşitle]  [Bağlı cihazlar]  [Bağlantıyı kes]
```

- Bağlı değilken adres, parola ve **Bağlan** görünür. Bağlanmadan önce adres
  denenir, sorun varsa nedeni yazılır.
- Eşitleme zamanı: açılışta, son değişiklikten 5 saniye sonra, pencere öne
  gelince ve açıkken 5 dakikada bir. Aynı anda tek eşitleme çalışır.
- Bağlantı yoksa uygulama normal çalışır; yalnız kartta "Çevrimdışı, değişiklikler
  bekliyor" yazar. Artan aralıklarla (en çok 15 dakika) yeniden denenir.
- Kod bugünkü katmanlara uyar: `sync/` servis, ayrı controller, QML yalnız sunum.
  Ağ ve birleştirme arayüz iş parçacığında çalışmaz.
- Yeni metinler 8 dilin sözlüğüne girer.

## Android uygulaması

Android 7+. Paket adı `io.github.teknoloji_filozoflari.izlek`. Alt gezinme:

```text
 ┌──────────────────────────┐
 │ Diziler                  │
 │ Devam et                 │
 │ [afiş] S02E04       (✓)  │
 │ [afiş] S01E07       (✓)  │
 │ Kütüphane  [İzleniyor ▾] │
 │ [afiş] [afiş] [afiş]     │
 ├──────────────────────────┤
 │ Diziler Filmler Ara      │
 │         Yaklaşan  Daha   │
 └──────────────────────────┘
```

**İlk sürüm:** arama, film/dizi kütüphanesi ve süzgeçler, detay, sezon ve bölüm
işaretleme, Devam Et, Yaklaşan bölümler, listeler, favori, puan, not, sunucu
bağlantısı ve çakışma seçimi, İzlek JSON yedeği alma ve geri yükleme, açık/koyu
tema, 8 dil.

**Tamamlama aşaması:** etiket düzenleme, istatistik, kişiler, seriler ve evrenler,
yeni bölüm bildirimi. Bu verilere ilk sürümde dokunulmaz, eşitlemede korunurlar.

- Eşitleme açılışta, öne gelince ve değişiklikten sonra çalışır. Uygulama
  kapalıyken arka planda eşitleme yoktur.
- TMDB tokenı telefonda bir kez girilir; ekran TMDB sayfasını açar ve panodan
  yapıştırmayı sunar.
- Dizi durumu, Devam Et, birleştirme ve JSON kuralları TypeScript'te yeniden
  yazılır. `sync-spec/` içindeki aynı örnekler hem pytest hem mobil testlerde
  çalışır; iki taraf ayrışırsa CI kırılır.

**APK yayını:** GitHub Releases'a `Izlek-Android.apk` adıyla eklenir. Android,
güncellemeyi yalnız aynı imza anahtarıyla kabul eder. Bu yüzden herkese açık
sürümden önce proje sahibi kalıcı bir anahtar oluşturup GitHub gizli değerlerine
ekler. Anahtar yoksa CI yalnız deneme APK'sı üretir, sürüme koymaz.

## Aşamalar

| Aşama | Teslim | Bitti sayılması için |
| --- | --- | --- |
| 1. Eşitleme temeli | Migration, kayıt okuma/uygulama, birleştirme, `sync-spec/` | Bellek içi sunucuyla iki veritabanı aşağıdaki senaryolarda aynı hâle gelir |
| 2. Sunucu | `server/`, Docker, kurulum betiği, `docs/server.md` | CI'da konteyner kurulur, iki istemci eşitlenir |
| 3. Masaüstü | Ayarlar → Sunucu, otomatik eşitleme, çakışma penceresi | Uçtan uca test; **1.4.0** |
| 4. Android | APK'nın ilk sürümü | Emülatörde sunucusuz kullanım ve masaüstüyle eşitleme; **1.5.0** |
| 5. Tamamlama | Telefonda kalan özellikler | **1.6.0** |

Her aşama ayrı plan ve ayrı PR olur. 1. ve 2. aşama tek başına kullanıcıya bir
şey göstermez.

## Test senaryoları

İki cihazın çevrimdışı farklı kayıtları değiştirmesi · aynı puanın değişmesi ·
silinen kaydın eski cihazla geri gelmemesi · yanıtı kaybolan istek · eşitleme
sürerken yapılan değişiklik · dolu iki kütüphanenin ilk bağlantısı · boş cihaz ·
toplu silme koruması · sunucunun yedekten dönmesi · saati yanlış cihaz · eski
istemcinin yeni alanı koruması · aynı adla açılan listeler · 10.000 bölümlük
kütüphane · migration'ın 1.3.1 veritabanında veri kaybetmemesi.

Testler gerçek token kullanmaz; mevcut `scripts/quality.py` kapısı korunur.

## Uygulayana bırakılanlar

Sunucuda kullanılacak web kütüphanesi, mobil gezinme ve durum kitaplıkları,
SQLite tablo ayrıntıları, ekranların son görsel düzeni (mevcut İzlek renkleri ve
simgeleriyle).
