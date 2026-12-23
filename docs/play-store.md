# Google Play yayını

Play Console'a girilecek metinler ve cevap taslakları. Formlardaki beyanlardan
hesabın sahibi sorumludur; göndermeden önce uygulamanın o günkü hâliyle karşılaştır.

## Sıra

1. Geliştirici hesabını aç ve kimlik doğrulamasını bitir. Hesap türü ve adı
   mağazada görünür.
2. Kalıcı imza anahtarını oluştur: [releases.md](releases.md#android-imza-anahtarı).
3. `izlek-X.Y.Z-play.aab` dosyasını al ve **kapalı test** kanalına yükle.
   Anahtar seçimi: [releases.md](releases.md#google-play-paketi).
4. Yeni kişisel hesaplarda en az 12 kişiyle kesintisiz 14 gün kapalı test yap.
5. Aşağıdaki formları doldur, sonra üretim erişimi iste.

## Mağaza metni

**Türkçe ad (en çok 30 karakter):** İzlek: Film ve Dizi Takibi

**Türkçe kısa açıklama (en çok 80):** Kaldığın bölümü, puanlarını ve listelerini telefonunda tut. Hesap ve reklam yok.

**Türkçe açıklama:**

> İzlek, izlediğin ve izleyeceğin film ve dizilerin kişisel defteridir.
>
> • Hangi bölümde kaldığını gör, bölümleri tek dokunuşla işaretle
> • Yaklaşan bölümleri takip et
> • Puan ver, not yaz, kendi listelerini oluştur
> • Kütüphanen telefonunda durur, internet yokken de çalışır
> • Yedeğini dosya olarak al ve geri yükle
> • İstersen kendi kurduğun sunucuyla bilgisayarındaki İzlek'le eşitle
> • Koyu ve açık tema, 8 dil
>
> Hesap, reklam ve takip aracı yoktur. Kaynak kodu açıktır (GPL-3.0).
>
> Arama, afişler ve bölüm bilgileri için ücretsiz bir TMDb hesabından alacağın
> token gerekir. İzlek film veya dizi oynatmaz.
>
> Bu ürün TMDB API'sini kullanır ancak TMDB tarafından onaylanmamış veya
> sertifikalandırılmamıştır.

**English name:** İzlek: Movie & TV Tracker

**English short description:** Keep your episodes, ratings and lists on your phone. No account, no ads.

**English description:**

> İzlek is a personal notebook for the films and shows you watch.
>
> • See where you left off and mark episodes with one tap
> • Follow upcoming episodes
> • Rate titles, write notes and make your own lists
> • Your library stays on your phone and works offline
> • Save a backup as a file and restore it
> • Optionally sync with İzlek on your computer through a server you run
> • Dark and light themes, 8 languages
>
> No accounts, no ads, no tracking. Open source (GPL-3.0).
>
> Search, posters and episode details need a token from a free TMDb account.
> İzlek does not play films or shows.
>
> This product uses the TMDB API but is not endorsed or certified by TMDB.

**Gizlilik politikası:**
`https://github.com/Teknoloji-Filozoflari/Izlek/blob/main/docs/privacy.md`

**Görseller:** 512×512 simge, 1024×500 tanıtım görseli ve uygulama içinden en az
iki ekran görüntüsü. Afişler telif hakkına tabidir; mağaza görsellerinde
kullanmadan önce hakkını kontrol et.

## Uygulama erişimi

"Uygulamanın bir bölümü kısıtlı" seçilir. Arama, TMDb tokenı olmadan çalışmaz.
İnceleme için ayrı bir TMDb hesabından token üret ve **yalnız Play Console'a** yaz;
bu depoya ekleme. İnceleme bitene kadar iptal etme.

> No account is needed. Search, posters and episode details need a TMDb token:
> 1. Open the app and tap More (last tab) → TMDb.
> 2. Paste this token into the token field and tap the save button: [TOKEN]
> 3. Go to Search and type, for example, "Dark".
> 4. Tap + to add a title, then open it to mark episodes, rate it or write a note.
>
> "Server" under More is optional. It connects to a server that users host
> themselves; we do not run one. Everything else works without it.

## Veri güvenliği formu (taslak)

Temkinli seçimler. Geliştiriciye veri gelmese de Play, telefondan çıkan veriyi
"toplama" sayabildiği için TMDb ve sunucu trafiği beyan edilir.

| Soru | Taslak cevap | Neden |
| --- | --- | --- |
| Kullanıcı verisi topluyor mu? | Evet | Arama kelimeleri TMDb'ye, notlar isteğe bağlı sunucuya gider |
| Uygulama içi arama geçmişi | Toplanır; isteğe bağlı; uygulama işlevi | Arama TMDb'de yapılır |
| Kullanıcının oluşturduğu diğer içerik | Toplanır; isteğe bağlı; uygulama işlevi | Not, puan ve listeler yalnız kullanıcının kendi sunucusuna gider |
| Ödül verisi indirme (Wikidata) | Ayrıca beyan edilmez | Yalnız düğmeye basınca hazır ödül sorguları gider; kütüphane, arama ve token gitmez |
| Aktarımda şifreleniyor mu? | **Hayır** | Ev ağındaki sunucuya HTTP ile bağlanılabilir |
| Hesap oluşturuluyor mu? | Hayır | Hesap yok |
| Reklam veya analiz amacı | Hayır | Böyle bir araç yok |

TMDb'ye giden aramanın "paylaşım" sayılıp sayılmadığını formdaki güncel tanıma göre
seç: kullanıcının kendi başlattığı aktarım istisnası uygulanabilir.

## Diğer formlar

- **Reklam:** yok.
- **İçerik derecelendirmesi:** anketi uygulama için doldur. Film ve dizi bilgisi
  ile afiş gösterir, video oynatmaz; aramada yetişkin içerik kapalıdır.
- **Hedef kitle:** çocuklara yönelik değildir; yaş gruplarını buna göre seç.
- **Geliştirici doğrulaması:** paket adının Play Console'da kayıtlı göründüğünü
  kontrol et.
