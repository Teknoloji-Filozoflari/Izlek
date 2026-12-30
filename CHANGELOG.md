# Değişiklik Günlüğü

Bu dosya [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) yaklaşımını
izler ve proje [Semantic Versioning](https://semver.org/) kullanır.

## [Unreleased]

## [1.7.1] - 2026-12-30

1.7.0'ın dosyaları yayımlanmadı; içindeki yenilikler bu sürümle geliyor.

### Fixed

- **Kapalı menü**: Linux'un AppImage ve deb paketlerinde ikonlar hâlâ biraz
  soldaydı; artık onlarda da ortada.

## [1.7.0] - 2026-12-30

### Added

- **Menüyü sadeleştir**: masaüstünde Ayarlar → Menü'den kullanmadığın bölümleri
  (Yaklaşanlar, Seriler, Ödüller…) kapatabilirsin; soldaki menüde görünmezler.
  İçlerindeki kayıtlar silinmez.

### Changed

- **Kaydırma çubukları**: masaüstünde her yerde seçtiğin renklere uyan ince,
  yuvarlak bir çubuk var. Windows'un beyaz, oklu çubuğu artık görünmüyor.
- **Kutular ve düğmeler**: masaüstünde dil ve arama türü listeleri, açma/kapama
  düğmeleri, onay kutuları, ilerleme çubuğu, yükleniyor göstergesi ve ipuçları
  sistemin beyaz stiliyle değil, seçtiğin renklerle çiziliyor.

### Fixed

- **Kapalı menü**: masaüstünde logo ve ikonlar sola kaymıştı; artık ortada.
- **Açılır listeler**: masaüstünde ok tuşları ve Enter ile seçim yapılamıyordu.
- **Arama penceresi**: masaüstünde `Ctrl+K` ile açılan arama kutusu beyaz
  çiziliyordu.

## [1.6.0] - 2026-12-29

### Added

- **Görünümünü kendin seç**: masaüstünde ve telefonda Ayarlar → Görünüm'den
  vurgu rengini, zemin tonunu, köşeleri ve kenar çizgisini değiştirebilirsin.
  Arka plana 8 çizimden birini ya da kendi fotoğrafını koyabilir, karartmasını
  ve panellerin saydamlığını ayarlayabilirsin. 8 hazır görünüm de var. Hiçbir
  şey seçmezsen uygulama eskisi gibi görünür.

### Fixed

- **Açık tema**: masaüstünde menü ve arama ikonları neredeyse görünmüyordu.

## [1.5.0] - 2026-12-23

### Added

- **Android uygulaması**: dizilerin, filmlerin, listelerin ve yaklaşan bölümler
  telefonunda. Bölüm, puan ve not işaretlemek için sunucu ya da internet
  gerekmez. Yapımları ada, oyuncuya ya da yönetmene göre arayabilir, popüler
  olanları süzebilir ve ödüllere bakabilirsin. Kendi sunucuna bağlarsan masaüstüyle eşitlenir; bağlamazsan yedek
  dosyasıyla taşınır. Android 7 ve üstü. Rehber: [docs/android.md](docs/android.md)
- **Gizlilik politikası**: telefonda Daha → Hakkında'dan açılır.
  Metin: [docs/privacy.md](docs/privacy.md)

### Fixed

- **Ödüller**: bir filmi kütüphaneye ekleyip TMDb'den yanıt gelmeden sayfadan
  çıkınca film eklenmiyordu.

## [1.4.0] - 2026-12-22

### Added

- **Kendi sunucunla eşitleme**: Ayarlar → Sunucu'dan kendi kurduğun sunucuya
  bağlan, kütüphanen bilgisayarların arasında kendiliğinden eşitlensin. Sunucu
  kapalıyken de çalışmaya devam edersin; değişiklikler bağlantı gelince gider.
  Aynı puanı ya da notu iki cihazda farklı değiştirdiysen hangisinin kalacağını
  sen seçersin. Sunucu isteğe bağlıdır. Kurulum: [docs/server.md](docs/server.md)

### Fixed

- **Kaybolan işaretler**: sayfa yenilenirken bir filmi izlendi işaretleyip ya da
  bir kişiyi takip edip hemen sayfadan çıkınca değişiklik kaydedilmiyordu. Favori,
  hızlı ekleme ve Devam Et işaretleri de uygulama hemen kapatılırsa
  kaybolabiliyordu. Art arda iki kişi takip edince ilki de silinebiliyordu.

## [1.3.1] - 2026-12-22

Ayrı paket olarak yayınlanmadı; düzeltmeleri 1.4.0 ile geldi.

### Fixed

- **Keşfet ve kütüphane ızgaraları**: listenin sonuna kaydırınca son satırın
  altında kocaman boş bir alan kalıyordu. Kaydırma yine tam satırlarda
  duruyor, ama en sonda son satır pencerenin altına oturuyor.
- **Seriler ve evrenler**: kartlar pencerenin tüm genişliğini dolduruyor,
  sağda boşluk kalmıyor.

## [1.3.0] - 2026-12-19

### Added

- **Yeni bölüm listesi**: dizi sayfasında her bölüm tek satırda görünür:
  bölüm kodu (S01E05), ad ve yayın tarihi, altında satırın genişliği kadar
  bölüm özeti, TMDb bölüm puanı, süre, favori kalbi ve izlendi işareti.
  Satıra tıklayınca özetin tamamı açılır.
- **Sezon sekmeleri**: her sezon kaç bölümünün izlendiğini gösterir; özel
  bölümler sona gelir. "Tüm sezonlar" sekmesi bütün bölümleri tek listede
  sezon başlıklarıyla gösterir.
- **Filtre ve arama**: Tümü, İzlenenler ve İzlenmeyenler filtresi; ada veya
  bölüm koduna göre arama.
- **Özet paneli**: izlenen bölüm sayısı, kalan ve izlenen süre, ortalama
  TMDb bölüm puanı, en yüksek puanlı bölüm ve favori bölüm sayısı.
- **Favori bölümler**: bölümleri favoriye ekleyebilirsin; favoriler JSON
  yedeğine girer (şema 6).
- **Flatpak paketi**: Linux Mint, openSUSE, Fedora Silverblue, elementary
  ve Flatpak destekleyen diğer dağıtımlar için `Izlek-Linux-x86_64.flatpak`
  her sürümle birlikte gelir.
- **Arch Linux**: PKGBUILD 1.2.0'a güncellendi; logo simgeleri ve AppStream
  bilgisi de kurulur. Her sürümde AUR'a hazır `PKGBUILD` ve `.SRCINFO`
  (`Izlek-AUR-PKGBUILD.tar.gz`) sürüm sayfasına eklenir. Paket CI'da gerçek
  Arch Linux'ta derlenip denenir.
- **AppStream bilgisi**: İzlek GNOME Yazılım ve KDE Discover'da adı,
  açıklaması ve ekran görüntüleriyle görünür (Arch, Nix ve Flatpak paketleri).
- **Kurulum rehberi**: dağıtıma göre hangi paketin seçileceğini gösteren
  tablo; Flatpak, Arch ve NixOS adımları.

### Changed

- **Keşfet sayfa boyutu**: her sayfa pencereye sığan sütun sayısına göre tam
  satırlarla dolar (6 sütunda 24, 7 sütunda 21 yapım). Son satırda yarım
  kalan boşluk görünmez.
- **Kişiler**: takip ettiğin yönetmen ve oyuncuların filmleri listede
  gösterilmez; filmler kişiye tıklayınca açılan sayfada görünür. "Takip
  ettiklerinden yenilikler" şeridi kaldırıldı.

### Fixed

- **Windows'ta bölüm işareti**: sarı yuvarlak işaretin üstünde ikinci bir
  onay kutusu görünmez.
- **Bölüm işaretleme hızı**: bir bölümü işaretledikten sonra diğerleri
  beklemeden işaretlenir; kayıt arka planda sırayla yapılır, kütüphane ve
  istatistikler kısa bir gecikmeyle bir kez yenilenir.
- **Sezon geçişi**: daha önce açılan sezonlar anında gelir; bölüm listesi
  her değişiklikte baştan kurulmaz, kaydırma yeri korunur.
- **Arama ve metin kutuları**: Windows'ta yer tutucu yazı ("Film ara ·
  Ctrl+K") ve yazılan metin kutunun ortasında durur, yukarı kaymaz.
- **Listeye Ekle penceresi**: yazdığın liste adı koyu temada okunur, pencere
  başlığı temaya uyar, Vazgeç düğmesi, Esc ve dışına tıklama pencereyi
  kapatır. Liste adı ve evren adı pencereleri de aynı görünümü alır.
- **Uygulama logosu**: pencerede, Windows görev çubuğunda, `.exe` dosyasında
  ve kurulum sihirbazında İzlek logosu görünür.
- **Afiş ızgaraları**: afişler inerken Keşfet sayfası başa sıçramaz ve kartlar
  yeniden kurulmaz; kaydırma yerinde kalır. Aynı düzeltme detay sayfalarındaki
  film şeritlerinde de geçerli. "Bir daha önerme" ile bir kart kaldırılınca da
  sayfa başa dönmez.
- **Yarım kartlar**: Keşfet, Filmler ve Diziler ızgaraları kaydırınca satır
  başında durur; en üstte afişi kesik, yalnız adı görünen kart kalmaz.

### Removed

- **Ana sayfadaki "Sana göre" şeridi** ve onu açıp kapatan ayar. Öneriler
  yalnızca film ve dizi detay sayfasının en altında gösterilir.

## [1.2.0] - 2026-12-16

### Added

- **macOS paketi**: Apple Silicon ve Intel için sürükle-bırak `.dmg`
  (macOS 12+). Tag yayınında Windows, Linux (AppImage, DEB, RPM) ve macOS
  paketleri birlikte üretilir.
- **Tek tıkla indirme**: sürüm dosyaları numarasız sabit adlarla yüklenir
  (`Izlek-Windows-x64-Setup.exe`, `Izlek-macOS-AppleSilicon.dmg` ...);
  README ve [kurulum rehberi](docs/install.md) hep en yeni sürümü indirir.
  Her sürümde tek bir `SHA256SUMS` ve notların başında indirme tablosu olur.
- **IMDb'den içe aktarma** (Ayarlar → Veriler → İçe aktar): IMDb'nin
  puanlar, izleme listesi ve liste CSV dosyaları okunur. Her IMDb kimliği
  TMDb'de bir kez eşleştirilir (ilerleme çubuğu ve Vazgeç ile); eşleşmeler
  yerel önbellekte tutulur, yeniden denemede baştan sorulmaz. Puan verdiğin
  film ve diziler İzledim olur, IMDb puanın kişisel puanın olur, puan
  verdiğin bölümler izlendi işaretlenir. İzleme listesi İzlenecek olur; başka
  bir liste İzlenecekler'e ya da adını seçtiğin yeni bir listeye eklenir.
  IMDb içe aktarma hiçbir durumu geri almaz (izlediğin bir film İzlenecek'e
  dönmez) ve kendi puanını ya da notunu silmez. Eşleşmeyen satırlar
  listelenir ve kopyalanabilir; oyun, podcast ve müzik videosu satırları
  atlanır. TMDb tokenı gerekir.
- **Otomatik yedek** (Ayarlar → Otomatik yedek, varsayılan açık): kütüphane
  her gün ya da haftada bir kendiliğinden İzlek JSON dosyasına yedeklenir;
  uygulama açıldıktan kısa süre sonra ve açık kaldıkça saatte bir bakılır.
  Son 5, 10 (varsayılan) ya da 30 yedek tutulur. Klasör varsayılan olarak
  veri dizinindeki `yedekler`; değiştirilebilir ve açılabilir. Kütüphane
  değişmediyse yeni dosya yazılmaz, son yedeğin tarihi güncellenir. Her
  içe aktarmadan hemen önce ayrı bir yedek alınır (sayıya dahil değil, en
  yeni 3'ü tutulur); yedek alınamazsa içe aktarma yapılmaz. **Şimdi yedekle**
  ve son yedekler listesinden **Geri yükle** (önce özet, sonra birleştirme)
  eklendi. Yalnız İzlek'in yazdığı `izlek-yedek-*.json` dosyaları silinir.
- **Kişiler** sayfası (kenar çubuğunda, `Ctrl+9`): sevdiğin oyuncu ve
  yönetmenleri takip et. Kartta kaç yapımını izlediğin ve sıradaki ya da
  yeni çıkan yapımı görünür; **Takip ettiklerinden yeni** şeridi yaklaşan ve
  son 90 günde çıkan yapımları toplar. Kişiye tıklayınca filmografisi
  Tümü / İzlemediklerim / Yakında süzgeçleriyle açılır; filmler buradan
  izlendi işaretlenir, her yapım İzlenecek listesine eklenir.
- **Takip et** düğmesi oyuncu/yönetmen sonuçlarında ve film detayındaki
  yönetmenin yanında. Önerilenler sekmesi izlediklerinde en az üç kez geçen
  kişileri önerir. Takip listesi JSON yedeğine yazılır ve geri yüklenir.

- **Seriler ve evrenler** sayfası (`Ctrl+8`): kütüphanendeki filmlerin
  TMDb serileri kendiliğinden toplanır; her kartta kaç tanesini izlediğin,
  sıradaki film ve yaklaşan parçalar görünür. **Evrenler** sekmesinde MCU,
  Orta Dünya ve Büyücülük Dünyası çıkış sırası veya hikâye sırasıyla
  izlenir (MCU hikâye sırası yaklaşıktır); herhangi bir özel liste
  **evren** olarak işaretlenip kendi sırasıyla takip edilebilir. Film
  detayında seri ilerlemesi şerit olarak görünür. Evren işareti JSON
  yedeğe dahildir.
- **Yılın özeti** (İstatistikler'in üstündeki "2026 özetin hazır" kartından
  açılır): seçilen yılın toplam saati, film, bölüm ve dizi sayıları, ay ay
  grafik, en çok izlenen diziler, en yüksek puanlı filmler, yılın ilk ve son
  filmi, türler, en çok izlenen oyuncu ve yönetmen ile en uzun maraton, üst
  üste izlenen günler ve farklı diller. Her şey yerel veriden hesaplanır;
  izleme tarihi olmayan kayıtlar sayılmaz ve bu açıkça yazılır. **Paylaşım
  kartı** dikey (4:5) veya hikâye (9:16) boyutunda PNG olarak Resimler
  klasörüne kaydedilir ya da panoya kopyalanır; hiçbir yere gönderilmez.
- **Yaklaşan Bölümler** sayfası (kenar çubuğunda Diziler'in altında,
  `Ctrl+7`): takip ettiğin dizilerin önümüzdeki 7, 30 veya 90 gün içindeki
  bölümleri güne göre (Bugün, Yarın, gün adı) gruplanır. Kartta sezon ve
  bölüm, izleme platformu ve "sezon başlıyor", "sezon finali", "N bölüm
  geridesin" işaretleri görünür. İstersen başlamadığın diziler de eklenir.
  Tarihi henüz belli olmayan, devam eden diziler ayrıca listelenir. Veri
  TMDb'den günde bir kez arka planda yenilenir; çevrimdışıyken kayıtlı
  tarihler gösterilir.
- **Ödüller** sayfası (kenar çubuğunda Anasayfa'nın altında, `Ctrl+6`):
  Oscar, Altın Küre, Emmy, BAFTA, Cannes, Berlin, Venedik, Altın Portakal ve
  dünyanın öbür önemli film/dizi ödülleri. Ödül seçici bölgelere göre
  gruplu ve aranabilir; kategori, ödül türü, kazananlar/adaylar ve
  "izlediklerimi gizle" süzgeçleri anında uygulanır. Sonuçlar yeniden
  eskiye sıralanır; kartta tören, tarih, adaylar ve aynı yapımın öbür
  ödülleri görünür. **Bana öner** izlemediğin üç ödüllü yapım seçer;
  yapım TMDb'de açılabilir veya İzlenecek listesine eklenebilir.
- Sol menü açılır/kapanır: alttaki menü düğmesi kenar çubuğunu etiketli
  geniş görünüme açar; seçim kalıcıdır (varsayılan dar).
- **Ayarlar → Ödül verisi → Ödülleri güncelle**: uygulama bütün ödül
  geçmişini Wikidata'dan (CC0) kendisi indirir, ilerlemeyi gösterir,
  durdurulabilir ve veri klasörüne yazar. Gelen `awards.json` örnek veridir;
  Ödüller sayfası bu durumda Ayarlar'a giden bir düğme gösterir.
- `scripts/build_awards_snapshot.py`: aynı indirmeyi komut satırından yapar
  (paketteki dosyayı yenilemek için).
- `scripts/install_user.py`: kaynaktan kullanıcı kurulumu ve güncellemesi için
  sistem paketlerinden yalıtılmış sanal ortam kurar, `pip check` ve ekransız
  açılış denemesi geçmeden etkin kurulumu değiştirmez.

### Changed

- Kurulum paketleri küçüldü: İzlek'in kullanmadığı Qt eklentileri
  (WebEngine, Multimedia/FFmpeg, 3D, PDF, Charts ...) artık pakete girmiyor.
- README baştan yazıldı: kapak görseli, her sistem için tek tıklık indirme
  tablosu, özellik özeti, güncel ekran görüntüleri ve sık sorulanlar.
  Görseller `scripts/demo_screenshots.py` ile uydurma bir demo
  kütüphaneden üretilir; veri konumları kullanım rehberine taşındı.

### Fixed

- Açılışta bir bağımlılık yüklenemediğinde (ör. sistemden gelen `pydantic` ile
  `pydantic-core` sürüm uyuşmazlığı) uygulama artık sessizce
  kapanmıyor: hata pencere/bildirimle gösteriliyor ve
  `izlek/logs/startup-error.log` dosyasına yazılıyor.

## [1.1.1] - 2026-12-06

1.1.1 ayrı bir GitHub sürümü olarak yayımlanmadı; değişiklikleri 1.2.0
paketlerinde yer alır.

### Added

- JSON yedek şeması 5: kullanıcı etiketleri ve etiketli içerikler artık
  dışa/içe aktarılıyor. Etiketler adla, büyük/küçük harfe duyarsız
  birleştirilir; şema 4 ve öncesi yedekler aynen içe aktarılır.
- Uygulama artık dönen bir log dosyası tutuyor (XDG state altında
  `izlek/logs/izlek.log`); yakalanmamış hatalar da buraya yazılıyor.
- Filmler sayfasında **Kaldığın yerden** şeridi: İzleniyor durumundaki
  filmler, tek tıkla "İzlendi yap".
- Filmler / Diziler'de sayılı durum filtresi (Tümü · İzlenecek · İzleniyor ·
  İzlendi).
- Ayarlar'da Keşfet'teki "Sana özel" şeridini gizleme seçeneği.

### Changed

- Rafine Gece Mavisi tasarımı: koyu tema `#0C1018` zemin / `#151B28` yüzey
  ve marka turkuazı `#62C7B4` vurgu; kenar çubuğu 76 px ikon şeridi
  (etiketler ipucu olarak); afiş kartlarında ince çerçeve ve alt kenarda
  bölüm ilerlemesi.

### Fixed

- Özel bölümler (Sezon 0) dizinin otomatik "İzlendi" kararını engelliyordu;
  artık yalnız normal sezonlar tamamlanmaya sayılıyor ve özel bölümler
  "yayınlanmış izlenmemiş bölüm" uyarısı vermiyor.
- Fragmanlar yalnız arayüz dilinde isteniyordu; artık arayüz dili, İngilizce ve
  dilsiz videolar isteniyor, arayüz dilindeki fragman öncelikli seçiliyor.
- Arayüz dilinde özeti olmayan film/dizilerde İngilizce özet gösteriliyor.
- Arama alt sınırı 3'ten 2 karaktere indi; "Up", "It", "Us" gibi yapımlar
  aranabiliyor.
- TMDb metadata ve görsel saklama süresi 180 günle sınırlandı.
- Kütüphane sıralama menüsü ve Devam Et şeridi geri getirildi; Filmler /
  Diziler araç çubuğu tek satırda kalıyor.
- Koleksiyon listeleri yıla göre sıralanıyor; detay ve liste ekranlarındaki
  gereksiz yeniden çizimler ve oyuncu görsellerinin geç görünmesi giderildi.
- Diziler kart sürükleme testinin Continue Watching busy şeridi kapanırken
  offscreen Qt altında tıklamayı iptal etmesi (main CI flake); TV detay /
  dizi kütüphanesi UI beklemeleri uzatıldı; CI quality pytest çökmesinde
  bir kez yeniden deneniyor.
- Arch `PKGBUILD` artık yayımlanmış `v1.1.0` tag arşivinin gerçek SHA-256
  değerini kullanıyor (`SKIP` kaldırıldı); `.SRCINFO` / README senkronu ve
  kaynak doğrulama testi eklendi.

## [1.1.0] - 2026-10-27

### Added

- Yapılandırılabilir meta veri kaynakları (TMDb varsayılan; Trakt / TVmaze /
  OMDb) ve izleme bölgesi; canlı OMDb/Trakt zenginleştirme.
- Trakt / Letterboxd içe aktarma; Keşfet için DiscoverService ve sana özel
  öneri şeridi; sağlayıcı grupları.
- Akıllı listeler ve kullanıcı etiketleri; etiketler detay panelinden yönetilir.
- Ayarlar'da koyu/açık tema; çok dilli arayüz (tr/en ve ek yerel paketler).
- Film/dizi `watched_at` ve `rewatch_count`; JSON şema v4; film aktivitesi,
  son 12 ay grafiği ve son izlemeler günlüğü.
- TMDb koleksiyon/seri → özel liste (`belongs_to_collection`, liste-only).
- Windows 10/11 x64 EXE kurulum paketi ve tag tabanlı release akışı.
- Ayarlar cache kartında ölçülen önbellek boyutu (`cacheSizeLabel`).
- Oyuncu/yönetmen araması; kişi yapımlarında Yeni keşifler/Tüm yapımları.
- Kişisel puan/not, birleşik kütüphane filtreleri, toplu işlemler ve öneri
  gizleme/geri açma.
- Afişli çoklu liste seçimi, kalıcı özel sıralar, karttan doğrudan sürükleme.

### Changed

- Keşfet / Filmler / Diziler'deki Rahat–Sıkı seçici kaldırıldı; sunum sabit
  rahat (`compact: false`) düzene kilitlendi.
- SECURITY.md, 1.1.x kararlı destek hattı ve yanıt süreciyle hizalandı.
- README ve paket rehberleri kaynak kod ile yayımlanan indirmeleri aynı
  sürümde tutacak şekilde güncellendi.

### Fixed

- Detaylar arası geri geçmişi, sayfa geçişinde kişisel yazımların korunması
  ve bozuk metadata/token hata durumları.
- Nix paket CI'de özel liste sürükle-bırak testinin offscreen Qt altında
  kararsız kalması; CI'nin committed `flake.lock` kullanması.

## [1.0.1] - 2026-10-04

### Fixed

- Sekme geçişlerindeki sayfa çakışması, gereksiz model/afiş yenilemeleri
  ve görsel hazırlığının arayüzü bekletmesi.
- Devam Et yalnız kütüphanedeki dizileri gösterir; bilinmeyen süreler
  istatistik toplamlarına katılmaz.
- Film/dizi detaylarında oyuncu fotoğrafları ve ekranı kullanan bilgi düzeni;
  benzer içerik bölümü kaldırıldı, yalnız öneriler kaldı.

- Keşfet filtre seçeneklerinin metin/hover bağları ve açılır menü açıkken
  Escape'in genel gezinme kısayolu yerine menüyü kapatması.
- Kütüphane kartları model/görünürlük değişimlerinde eksik posterlerini yeniden
  ister; görsel servisi anahtarlık/HTTP hazırlığını UI thread'i dışında yapar.
  Geçici ağ/CDN hatalarında görseller bir kez yeniden indirilir.
  Poster indirilirken "Poster yok" yerine yükleme görünümü gösterilir.
- Ana sayfa aramasından detaya girerken odak geri yüklemesinin modal pencereyi
  yeniden açıp karartma katmanıyla tıklamaları engellemesi. Arama alanı yalnız
  tıklama, Enter veya Space ile açılır; yalnız odak almak pencere açmaz.
- Eski JSON yedeklerinin güncel bölüm metadata'sını ezmesi; tutarsız export
  snapshot'ları, geçersiz metadata/kimliklerin önizlemeden geçmesi ve büyük
  dizi import'larında bölüm listesinin tekrar tekrar okunması.
- Veritabanı hatalarında açık kalan detay/sezon yükleme ve kaydetme durumu,
  film değiştirirken kilitli aksiyonlar ve yenilemede sıfırlanan sezon seçimi.
- Menüde kalan detay geçmişi, geri düğmesinin iş iptalini atlaması, kütüphane
  filtrelerinin yanlış gösterilmesi ve Keşfet'in 500 sayfa sınırı.
- Worker bitmeden kapatılan veritabanı kaynakları, eşzamanlı ilk kullanımda
  birden fazla engine oluşturulması ve token değişiminde görsel kaynak sızıntısı.
- Gerçek kullanıcı verisine erişebilen test/smoke ortamları, eşzamanlı cache
  silme/ölçüm yarışı, eksik sdist kaynakları ve Arch arşiv dizini adı.

### Added

- Nix/NixOS için kaynak tabanlı Python/Qt paket tanımı, flake çıktıları,
  sistem/kullanıcı kurulum rehberi ve Nix build/smoke workflow'u.

- PyInstaller bundle üzerinden RPM üretimi, core24 strict Snap tanımı ve
  iki biçim için elle başlatılabilir GitHub Actions build/smoke workflow'ları.

- Listeye medya eklerken yerel kütüphanede arama, detaydan kütüphaneden
  kaldırma ve kütüphane görsellerini indirip yerelde koruma.

- Keşfet ve arama ilk açılan Ana Sayfa'da; ayrı İstatistikler menüsü altında
  toplam süre kartı, sayaçlar, son 12 ay bölüm grafiği, tür dağılımı ve en çok
  zaman ayrılan diziler. Devam Et Diziler sekmesindedir; İstatistikler yalnız istatistikleri gösterir.
- Yazısız yuvarlak bölüm tikleri, dizi detayında ve kütüphane kartlarında
  izlenen/toplam bölüm sayacı ile sarı ilerleme çubukları.
- Global aramada Film ve Dizi / Film / Dizi tür seçimi; tür değişiminde eski
  istek sonuçları yok sayılır ve yalnız seçili kategorinin sorgusu çalışır.
- Resmî TMDB SVG logosu ve kişisel verileri koruyan 180 günlük metadata/görsel
  temizliği; başarısız opsiyonel endpoint'ler kendi eski sync tarihini korur.
- Kod denetimi bulguları regresyon testleriyle doğrulandı.

## [1.0.0] - 2026-10-04

### Added

- Linux öncelikli PySide6/Qt Quick masaüstü arayüzü, koyu tema, klavye
  kısayolları ve responsive film/dizi görünümleri.
- Film ve dizi araması, ayrıntılar, öneriler, fragmanlar, TMDB Discover ve
  Türkiye için JustWatch kaynaklı izleme sağlayıcıları.
- Yerel takip durumları, favoriler, özel listeler, bölüm ilerlemesi, toplu
  sezon/dizi işlemleri ve Devam Et akışı.
- Yerel istatistikler ile sürümlü, doğrulanan İzlek JSON import/export desteği.
- Sistem anahtarlığı öncelikli TMDB token saklama ve güvenli dosya fallback'i.
- AppImage, Debian/Ubuntu ve Arch paket tanımları; desktop entry ve uygulama
  simgesi.
- Ruff/pytest kalite kapısı, mock TMDB testleri ve tag tabanlı GitHub Release
  workflow'u.
- Açık kaynak proje belgeleri, katkı/güvenlik politikaları ve issue/PR
  şablonları.

### Security

- Takip verisi, favoriler, listeler ve bölüm ilerlemesi yalnızca kullanıcının
  yerel SQLite veritabanında tutulur; hesap, analytics veya cloud backend yoktur.
- TMDB tokenı loglara, SQLite'a, export dosyalarına veya CI secret'larına
  yazılmaz.
- İndirilen görseller XDG cache altında tutulur ve 180 günlük retention
  uygulanır.

### Known issues

- Resmî onaylı TMDB logosunun About/Credits ekranına eklenmesi ve prominence
  doğrulaması tamamlanmamıştır.
- SQLite'taki uzak TMDB metadata/provider cache'i için kişisel veriyi koruyan
  180 günlük fiziksel retention henüz uygulanmamıştır.
- İlk binary yayın yalnızca x86_64 AppImage ve amd64 Debian/Ubuntu hedefler.

[1.7.1]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.7.1
[1.7.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.7.0
[1.6.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.6.0
[1.5.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.5.0
[1.4.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.4.0
[1.3.1]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.4.0
[1.3.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.3.0
[1.2.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.2.0
[1.1.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.1.0
[1.0.1]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.0.1
[1.0.0]: https://github.com/Teknoloji-Filozoflari/Izlek/releases/tag/v1.0.0
