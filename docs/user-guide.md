# Kullanım rehberi

[README’ye dön](../README.md)

## Global arama

Ana penceredeki her sayfadan **Ctrl+K** ile arama açılır, **Esc** ile kapanır. En az iki karakter girildiğinde 300 ms bekledikten sonra TMDb film ve dizi aramaları arka planda paralel çalışır. Sonuçlar ayrı başlıklarda orijinal ad, yıl, tür ve cache'lenmiş posterle gösterilir. Sonuca tıklamak medya detay sayfasını açar. Çevrimdışıyken açıklayıcı hata gösterilir.

## Keşfet

**Keşfet**, TMDb'nin yalnızca Discover Movie ve Discover TV uçlarını kullanır. Film veya dizi, yıl, tür, ülke ve puan aralığı seçilebilir. Sonuçlar popülerliğe (`popularity.desc`) göre sıralanır; en az oy eşiği 100'dür. Puan aralığı ve ülke filtreleri korunur. Kartlar rahat görünümle gösterilir ve önceki/sonraki düğmeleriyle sayfalanır.

Ana sayfadaki aramada ve global aramada kütüphanene kaydettiğin, favoriye
aldığın, özel listene eklediğin veya izlediğin içerikler gizlenir. Yalnızca
detayını açmış olman kaydetmek sayılmaz. Film ve dizi kimlikleri ayrıdır.
Arama sonucundan yeni içerik kaydettiğinde sonuç hemen gizlenir; sorgu korunur.

Film ve dizi detaylarının altındaki önerilerde **İzlendi** durumundaki
içerikler gösterilmez. İzlenecek veya izlenmekte olan öneriler gösterilebilir.
Önerilen içeriği açtıktan sonra **Geri** veya **Esc** bir önceki içeriğe döner;
öneri zincirinin başına gelince arama/kütüphane sayfasına dönülür.

Keşfet aramasında **Yönetmen** veya **Oyuncu** seçeneğine geçip en az iki karakterlik bir ad
yazabilirsin (ör. Christopher Nolan). Eşleşen kişilerden birini seçince
yönettiği veya oynadığı yapımlar afişli kartlarla, en yeniden eskiye gösterilir.
Soldaki **Film / Dizi** seçimi aynı kişinin ilgili yapımlarını getirir.
**Değiştir** kişi seçimine döner; **İçerik** normal ad aramasına döner.
Kişi seçildiğinde varsayılan **Yeni keşifler** görünümü kaydettiğin ve izlediğin
yapımları gizler. **Tüm yapımları** seçince bunlar da görünür; kartlarda
**İzlendi**, **İzleniyor**, **İzlenecek** rozetleri yer alır. Yalnız favori veya
özel liste kaydı olanlarda **Kayıtlı** yazısı görünür. Görünüm değişimi yeniden
internet araması yapmaz; detayda durum değiştirdiğinde rozetler güncellenir.
Film/Dizi geçişi ve detaydan geri dönüş görünüm seçimini korur. Yeni bir kişi
seçince veya yeni kişi araması yapınca Yeni keşifler ile başlanır. Normal
içerik/global aramanın kayıtlıları gizleme davranışı korunur.

Film veya dizi detayının altındaki **oyuncu kartına tıklamak**, Keşfet'i
**Oyuncu** modunda doğrudan o kişinin kimliğiyle açar. Filmden geçince filmleri,
diziden geçince dizileri görürsün; soldan kategoriyi değiştirebilirsin.
Kartlara Tab ile odaklanıp Space ile de geçebilirsin.

Hızlı kütüphaneye ekleme korunur. Kişi modunda yıl/tür/ülke/puan filtreleri
uygulanmaz; bu kontroller normal Keşfet içindir.

Kişi araması seçtiğin alanı öne alır; diğer alanlarda bilinen kişileri
dışlamaz. Yönetmen modunda yalnız TMDb'nin **Director** görevi
kullanılır. Oyunculuk, senaristlik, yapımcılık ve dizi yaratıcılığı tek başına
yeterli değildir. Dizi sonuçları TMDb'nin kişi/dizi yönetmenlik kayıtlarıyla
sınırlıdır; bütün bölüm yönetmenliklerini taramaz. Oyuncu modunda kişinin
film/dizi **cast** kayıtları kullanılır; ekip görevleri dahil edilmez.

## Film detayı ve yerel takip

Film arama sonucundan açılan ekran; TMDb detay, oyuncu/yönetmen, video, öneri ve seçilen bölgenin izleme sağlayıcısı verilerini arka planda yükler. Poster ve backdrop görsel servisini kullanır. **Kütüphaneye Ekle** filmi `PLANNED` durumuyla yerel kütüphaneye ekler; takip durumu, favori ve özel liste üyeliği SQLite'ta kalıcıdır. Film metadata'sı aynı veritabanında kişisel durumdan ayrı saklanır. Detay açıldığında kayıtlı metadata hemen gösterilir; son başarılı sync 24 saatten eskiyse arka planda yenilenir. Offline, timeout veya TMDb'de silinmiş kayıt durumunda yerel kopya korunur. **Fragmanı İzle**, uygun YouTube fragmanını sistem tarayıcısında açar. İzleme sağlayıcısı verisi [TMDb'nin JustWatch ortaklığı](https://developer.themoviedb.org/reference/movie-watch-providers) kaynaklıdır.

Dizi detayında orijinal ad, yayın tarihleri, yaratıcılar, oyuncular, yapım bilgileri, Türkiye izleme sağlayıcıları, fragman ve öneriler gösterilir. Sezon seçimi bölüm listesini açar; her bölüm ayrı işaretlenebilir. Sezonun veya dizinin tüm bölümlerini izlendi/izlenmedi yapmak için onay gerekir. Dizi detayı ve her sezonun bölüm metadata'sı kendi son başarılı sync zamanına göre 24 saatlik freshness uygular. Bölüm ilerlemesi yalnızca yerel veritabanındadır ve metadata yenilemesiyle silinmez. Daha önce indirilen metadata çevrimdışı kullanılabilir. Diziler için durum ve favori de kalıcıdır.

Film ve dizi detaylarındaki **Nerede İzlenir** bölümü Ayarlar'daki izleme bölgesinin (varsayılan TR) TMDb watch-provider yanıtını gösterir. Abonelik, kiralama ve satın alma grupları boşsa seçilen bölge için açıklayıcı bir empty state görünür; geçerli TMDb bağlantısı varsa sağlayıcı seçenekleri sistem tarayıcısında açılır. Provider metadata'sı cache'lenir ve takip durumunun parçası değildir. Bölümde JustWatch attribution'ı görünür.

İlk izlenen bölüm otomatik olarak `WATCHING`, bütün bilinen yayınlanmış bölümler izlendiğinde durum `WATCHED` olur. Manuel status seçimi korunur; sonradan gelen yeni bölüm `WATCHED` durumunu sessizce değiştirmez. Ayrıntılar [durum otomasyonu kurallarında](status-automation.md).

## Yaklaşan bölümler

Kenar çubuğundaki **Yaklaşanlar** (`Ctrl+7`) takip ettiğin dizilerin (İzleniyor ve İzlendi; istersen İzlenecek de) önümüzdeki 7, 30 veya 90 gündeki bölümlerini güne göre gösterir. Kartta sezon ve bölüm, ilk platform (Ayarlar'daki izleme bölgesine göre) ve işaretler bulunur: sezonun ilk bölümü, sezon finali, yayınlanmış ama izlemediğin bölüm sayısı ve başlamadığın dizi. Tarihi henüz belli olmayan devam eden diziler **Devamı gelecek** altında listelenir; Ended veya Canceled durumundaki diziler sorgulanmaz.

Sayfa önce yerel veritabanındaki tarihleri gösterir. Bir dizinin son kontrolü 24 saatten eskiyse TMDb'den dizinin sıradaki bölümü ve o sezonun bölüm listesi arka planda alınır; **Yenile** bunu beklemeden yapar. Kontrol bilgisi dizinin metadata'sındaki `upcoming` alanında tutulur ve detay sayfasının 24 saatlik yenileme zamanını değiştirmez. Çevrimdışıyken kayıtlı tarihler gösterilmeye devam eder.

## Favoriler

Film ve dizi favorileri SQLite içindeki `user_media.favorite` alanından okunur. Detay sayfalarında ve kütüphane kartlarında kalp düğmesi kullanılır. İstatistikler sayfasında Favorilerim bölümü bulunmaz. Favori ekleme ve çıkarma takip durumunu değiştirmez; durum olmadan da favori tutulabilir.

## Kişisel puan ve not

Film veya dizi detayında **Listeye Ekle** yanındaki **Puan ve not** düğmesine
basarak formu aç. Form işlem düğmelerinin altında görünür.
Form varsayılan olarak kapalıdır; aynı düğmeyle tekrar kapatabilirsin.
Kapatıp açmak yazdığın taslağı korur, otomatik kaydetmez.
**Puanım ve notum** bölümünden 1–10 arasında kendi
puanını ve en fazla 2000 karakterlik notunu girip **Kaydet** düğmesine bas.
**Puan yok** ve boş notla kaydetmek bu bilgileri temizler. TMDb puanı ayrı
kalır; kişisel puanın kütüphane kartında **Ben: 8/10** gibi görünür. Puan/not
vermek içeriği otomatik kütüphaneye eklemez ve izleme durumunu değiştirmez.
Notlar yalnız SQLite'ta tutulur; metadata yenilenince silinmez ve JSON
yedeğine dahil edilir. Notu değiştirdiğinde çıkmadan önce Kaydet'e bas.

## Kütüphane filtreleri ve toplu işlem

Filmler veya Diziler sayfasında **Filtreler** düğmesiyle izleme durumu, tür,
ilk/son yıl, en fazla süre ve en düşük TMDb puanını birlikte seçebilirsin.
**Uygula** sonuçları daraltır; **Temizle** bütün filtreleri kaldırır. Filtreler
yerelde kayıtlı bilgileri kullanır, ağdan bütün kütüphaneyi indirmez. Bilgisi
eksik bir içerik, o alanın etkin filtresiyle eşleşmez. Dizilerde süre,
kayıtlı bölüm sürelerinin en büyüğüdür; bilinmeyen süre uydurulmaz.

**Seç** düğmesine basıp kartları veya seçim kutularını işaretle. **Görünenlerin
tümü**, mevcut filtreyle eşleşen bütün kartları seçer; ekran dışında kalan
eşleşmeler de dahildir. **Toplu işlem** penceresinde izleme durumu değiştirme,
favorilere ekleme/çıkarma veya mevcut listeye ekleme seçilebilir. İzleme
durumunu değiştirmeden önce seçili içerik sayısını gösteren onay açılır.
Dizilerde toplu durum değişimi bölüm işaretlerini değiştirmez. İşlem aynı
transaction'da tamamlanır; bir kayıt geçersizse kısmi değişiklik yapılmaz.
Filtre değişince seçim temizlenir. Filtre veya seçim açıkken sürükleyerek
sıralama kapalıdır; özel sıran korunur. Ana grid filtrelenir; Diziler'de
**Devam Et** ızgaranın üstünde yatay şerit olarak kalır, Favoriler altta
bağımsızdır.

## Bir daha önerme

Keşfet'te normal öneri kartının sağ üstündeki **⊘** düğmesi veya detayın
kişisel puan/not bölümündeki **Bir daha önerme**, içeriği Keşfet ve film/dizi
önerilerinden gizler. Bu işlem takip durumunu, favoriyi veya listeleri
değiştirmez. **Ayarlar → Önerilerden gizlediklerim → Yeniden göster** ile ya
da detayda **Önerilerde yeniden göster** ile geri açabilirsin. Kendi
kütüphanen ve açık ad/oyuncu/yönetmen araması bu gizleme tercihinden etkilenmez;
aramadaki mevcut kayıtlıları gizleme kuralı ve Tüm yapımları seçimi korunur.

## Film ve dizi kartlarını sıralama

**Filmler** ve **Diziler** sayfalarında afişin veya başlığın üzerinden sol
fare tuşuyla kartı tutup başka bir kartın üzerine bırak. Ayrı sürükleme
tutamacı yoktur. Kısa tıklama detayı açar; hareket sürükleme eşiğini geçince
detay açılmadan sıralama başlar. Küçük bir afiş önizlemesi fareyi izler.
Görünen sıra kaydedilir ve **Özel Sıram** seçilir. Alanın üst/alt kenarına
yaklaşınca içerik otomatik kayar; fare tekerleği normal kaydırmayı sürdürür.
İki kategorinin sırası ayrıdır; uygulamayı kapatıp açınca korunur ve JSON
yedeğine dahil edilir. Sıralamayı başlık, yıl veya puan olarak değiştirmek
kaydettiğin özel sırayı silmez; **Özel Sıram** ile geri dönebilirsin.
Favori ve seçim düğmeleri bağımsız çalışır. Filtreler veya çoklu seçim modu
açıkken sıralama kapalıdır. Alanın dışına bırakmak sırayı değiştirmez.

## Özel listeler

**Listeler** sayfasında akıllı listeler ve özel listeler bir arada görünür. Akıllı listeler (ör. **İzlenmemiş favoriler**, **İzleniyor**, **Yüksek puanlı** ve etiket listeleri) yerel duruma göre otomatik dolar; üyelikleri elle düzenlenmez. Özel listeleri oluşturabilir, yeniden adlandırabilir ve silebilirsin. Sol panelde listeleri, sağ panelde seçilen listenin film ve dizilerini görürsün. Yerel veritabanında bilinen medyayı özel listelere ekleyebilir, çıkarabilir; ok düğmeleriyle liste ve medya sırasını değiştirebilirsin. Aynı medya birden fazla özel listede bulunabilir. Film ve dizi detayındaki **Listeye Ekle**, mevcut liste adıyla eşleşir veya yeni liste oluşturur. Film bir TMDb koleksiyonuna/seriye bağlıysa **Seriyi / koleksiyonu listeye ekle**, koleksiyon adıyla özel liste oluşturur veya günceller ve parçaları (liste-only; otomatik izleme durumu yazmaz) ekler; sonradan elle çıkarabilir veya ekleyebilirsin. **Puan ve not** panelinden etiket ekleyip kaldırabilirsin; etiketler akıllı liste olarak Listeler'de görünür. Bütün liste ve etiket verileri SQLite'ta kalır; TMDb liste API'si kullanılmaz. Etiketler henüz JSON yedeğe dahil edilmez.

**+ İçerik Ekle** afişli bir seçim penceresi açar. Yerelde bilinen film ve
diziler arasında ara, birden çok içeriği işaretle ve **Seçilenleri Ekle**
düğmesine bas. Başka bir arama yaptığında önceki seçimlerin korunur;
**Seçimi temizle** hepsini kaldırır. Aynı içerik iki kez eklenmez ve listede
zaten bulunanlar seçim penceresinde gösterilmez. **Esc** veya **Vazgeç**
eklemeden kapatır. Liste adlarını ve liste içindeki içerikleri **⠿**
tutamacından sürükleyerek de sıralayabilirsin; ok düğmeleri korunur.

Liste satırlarında **İzlendi**, **İzleniyor**, **İzlenecek** veya
**İzlenmedi** etiketi yerel takip durumunu gösterir. Takip durumu olmayan
kayıtlar İzlenmedi olarak gösterilir. Durumu detay ekranında değiştirdikten
sonra listene döndüğünde etiket güncellenir.

## Kişiler

Kenar çubuğundaki **Kişiler** (`Ctrl+9`) takip ettiğin oyuncu ve yönetmenleri
toplar. Takip etmek için oyuncu ya da yönetmen sonuçlarındaki, veya film
detayında yönetmenin yanındaki **Takip et** düğmesine bas.

- Her kartta kaç yapımını izlediğin ve sıradaki izlenmemiş ya da yaklaşan
  yapımı yazar.
- **Takip ettiklerinden yeni** şeridi, son 90 günde çıkan ve yaklaşan
  yapımları gösterir; **+ İzlenecek** ile listene ekleyebilirsin.
- Kişiye tıklayınca filmografisi açılır. **Tümü / İzlemediklerim / Yakında**
  süzgeçleri arasında geç; filmleri **İzledim** ile işaretle.
- **Önerilenler** sekmesi, izlediğin yapımlarda en az üç kez geçen kişileri
  önerir. Bu sayım yalnızca detayı bir kez açılmış yapımlara bakar.
- Filmografiler üç günde bir veya dil değişince TMDb'den yenilenir.
  Takip listesi JSON yedeğine dahildir.
## Seriler ve evrenler

Sol menüdeki **Seriler** sayfası (`Ctrl+8`) iki sekmeden oluşur.

**Seriler** sekmesi, kütüphanendeki (durumu veya favorisi olan) filmlerin
TMDb koleksiyonlarını kendiliğinden toplar. Her kart serideki çıkmış
filmlerden kaçını izlediğini, sıradaki filmi ve yaklaşan parçaları gösterir.
**Devam edenler**, **Başlamadıklarım**, **Bitenler** ve **Tümü** süzgeçleri kartları ayırır.
Seri bilgileri yerelde önbelleğe alınır; **Yenile** TMDb'den tazeler. Detayını
hiç açmadığın filmlerin seri bilgisi arka planda, sınırlı sayıda istekle
tamamlanır.

**Evrenler** sekmesinde MCU, Orta Dünya ve Büyücülük Dünyası hazır gelir.
Bir evreni açınca **Çıkış sırası** ile **Hikâye sırası** arasında geçebilirsin.
MCU'nun hikâye sırası yaklaşıktır, sayfa bunu not olarak gösterir.
**İzlediklerimi gizle** yalnızca kalanları listeler. Satırdaki düğmeyle bir
filmi izlendi olarak işaretleyebilir veya işareti kaldırabilirsin (işaret
kalkınca film İzlenecek'e döner). Diziler işaretlenmez, dizinin sayfası
açılır.

**Kendi evrenini kur** kartı yeni bir özel liste oluşturur veya var olan bir
listeyi evren olarak işaretler. Bu evrenin sırası listenin sırasıdır;
sırayı **Listeler** sayfasında değiştirirsin. Evren işareti JSON yedeğe
dahildir.

Film detayında, film en az iki parçalı bir seriye aitse seri ilerlemesi ve
sıradaki film bir şerit olarak görünür; **Seriyi aç** bu sayfaya götürür.
## Yılın özeti

**İstatistikler** sayfasının üstündeki "2026 özetin hazır" kartında **Özeti
aç** düğmesi yılın özetini açar. Ocak ayı boyunca kart bir önceki yılı
gösterir. Sayfanın üstünden kayıtlı başka bir yılı seçebilirsin.

Özet yalnızca bilgisayarındaki kayıtlardan hesaplanır: izleme tarihi o yıla
düşen filmler ve bölümler sayılır. Tarihleri bilgisayarının saat dilimine
göre gruplanır. Süresi bilinmeyen yapımlar saatlere eklenmez; izleme tarihi
olmayan kayıtlar hiç sayılmaz. İkisi de sayfanın altında yazılır. En çok
izlenen oyuncu ve yönetmen, detayını en az bir kez açtığın yapımların
oyuncu bilgisinden gelir ve en az iki yapımda görünen kişi gösterilir;
yönetmen yalnızca filmlerden sayılır.

**Paylaşım kartı** düğmesi yılın kartını gösterir. Kart dikey (4:5,
1080×1350) ya da hikâye (9:16, 1080×1920) boyutunda olabilir. **Resim olarak
kaydet** kartı Resimler klasörüne `izlek-2026.png` adıyla yazar (aynı adda
dosya varsa sonuna sayı eklenir). **Panoya kopyala** kartı panoya koyar.
Kart hiçbir yere kendiliğinden gönderilmez.

## İçe ve dışa aktarma

**Ayarlar → Görünüm** bölümünde seçtiklerin hemen uygulanır:

- **Koyu / açık tema** ve 8 **hazır görünüm**.
- **Vurgu rengi**: 16 renk ya da kendi rengin. Okunması zor bir renk seçersen
  tonu kendiliğinden açılır ya da koyulaşır.
- **Zemin tonu**: pencerenin ve panellerin 8 temel tonu.
- **Arka plan**: 8 çizim ya da kendi fotoğrafın. **Karartma** yazıları
  belirginleştirir, **Panel saydamlığı** arka planı panellerin içinden gösterir.
  Fotoğrafı ayrıca bulanıklaştırabilirsin.
- **Köşeler** ve **kenar çizgisi**: panellerin, düğmelerin ve kutuların çerçevesi.

**Varsayılana dön** ilk görünümü geri getirir. Seçimler `window.ini` içinde
durur. Fotoğrafının küçültülmüş bir kopyası uygulamanın kendi klasörüne konur;
eşitlenmez, yedeğe girmez ve **Fotoğrafı sil** ile kalkar.

### Menüdeki bölümler

**Ayarlar → Menü** bölümünde kapattığın sayfa soldaki menüde görünmez; içindeki
kayıtlar silinmez ve `Ctrl` kısayolu çalışmaya devam eder. Ana Sayfa ve Ayarlar
hep görünür. Seçim yalnızca bu cihazda kalır.

**Ayarlar → Cache** kartı mevcut görsel önbellek boyutunu gösterir; **Yenile**
ölçümü günceller, **Cache Temizle** yeniden indirilebilir görselleri siler.
Kütüphane görselleri ve kişisel takip verisi korunur.

**Ayarlar → İçe / Dışa Aktarma** bölümünden tüm taşınabilir İzlek durumunu tek bir JSON dosyasına aktarabilirsin. Dosya film/dizi metadata'sını, takip durumlarını, bölüm ilerlemesini, favorileri ve özel listeleri içerir; TMDb tokenı ile indirilen görsel cache yollarını içermez. Aynı ekrandan **Trakt** dışa aktarma JSON dizileri (izlenen film/dizi, geçmiş, puan, izleme listesi) ve **Letterboxd** CSV dosyaları da içe aktarılabilir; Letterboxd satırlarında çevrimdışı eşleşme için `tmdbID` / `tmdb_id` sütunu gerekir.

**IMDb** dosyalarını almak için IMDb'de Puanların, İzleme listen ya da bir listenin sayfasında üç noktaya basıp **Dışa aktar**'ı seç, hazır olunca CSV dosyasını IMDb'nin Dışa aktarılanlar sayfasından indir. İzlek her IMDb kimliğini TMDb'de bir kez eşleştirir; bunun için TMDb tokenı gerekir. Eşleştirme sürerken ilerleme gösterilir, **Vazgeç** dersen hiçbir şey eklenmez ve tekrar denediğinde kaldığı yerden devam eder. Puanlar dosyasındaki film ve diziler İzledim olur, IMDb puanın kişisel puanın olur, puan verdiğin bölümler izlendi işaretlenir. İzleme listesi İzlenecek olur. Başka bir IMDb listesi için İzlenecekler'e mi yoksa yeni bir listeye mi ekleneceğini seçersin. IMDb içe aktarma bir durumu asla geri almaz ve kendi puanını ya da notunu silmez. TMDb'de karşılığı bulunmayan satırlar özette listelenir ve kopyalanabilir; video oyunu, podcast ve müzik videosu satırları atlanır.

Import öncesinde dosya doğrulanır ve medya/liste özeti gösterilir. Aynı TMDb kimliği ve medya türü birleştirilir; izlenmiş bölüm ilerlemesi ile mevcut liste üyelikleri kaybolmaz. İzlek biçimi ve sürüm stratejisi [İzlek JSON belgesinde](izlek-json.md) açıklanır.

**Ayarlar → Otomatik yedek** kartı varsayılan olarak açıktır: kütüphanen her gün (ya da haftada bir) kendiliğinden İzlek JSON dosyasına yedeklenir. Uygulama açıldıktan kısa süre sonra ve açık kaldıkça saatte bir son yedeğin tarihine bakılır. Son 5, 10 ya da 30 yedek tutulur; daha eskisi yeni yedek alınınca silinir. Klasör varsayılan olarak veri dizinindeki `yedekler` klasörüdür; **Değiştir** ile bulutla eşitlenen bir klasör seçersen yedekler diğer cihazlarına da gider. Kütüphane son yedekten beri değişmediyse yeni dosya yazılmaz, son yedeğin tarihi güncellenir. Her içe aktarmadan hemen önce ayrı bir yedek alınır (sayıya dahil değildir, en yeni 3'ü tutulur); bu yedek alınamazsa içe aktarma yapılmaz. **Şimdi yedekle** ile istediğin an yedek alabilir, listedeki **Geri yükle** ile bir yedeğin özetini görüp kütüphanenle birleştirebilirsin; geri yükleme bir şey silmez. Yalnız İzlek'in yazdığı `izlek-yedek-*.json` dosyaları silinir, klasördeki başka dosyalara dokunulmaz.

## Kendi sunucunla eşitleme

İsteğe bağlıdır. Önce [sunucuyu kur](server.md), sonra **Ayarlar → Sunucu**'ya
adresi ve parolayı yazıp **Bağlan**'a bas. İlk bağlantıda önce yedek alınır,
ardından iki kütüphane birleştirilir; hiçbir şey silinmez.

- Uygulama açılınca, bir değişiklikten birkaç saniye sonra, pencere öne gelince
  ve 5 dakikada bir eşitlenir. **Şimdi eşitle** beklemeden başlatır.
- Sunucuya ulaşılamazsa İzlek çalışmaya devam eder; değişiklikler bekler.
- Aynı puan ya da not iki cihazda farklı değiştiyse kartta **İncele** çıkar.
  Seçene kadar ikisi de korunur.
- Bir seferde çok sayıda kayıt silinecekse eşitleme durur ve sana sorar.
- Diğer cihazdan gelen başlıkların adı ve afişi TMDB'den tamamlanır; bunun için
  bu cihazda da TMDB anahtarın kayıtlı olmalı.
- Not yazarken otomatik eşitleme, sen kaydedene kadar bekler.
- **Bağlı cihazlar** listesinden kaybettiğin bir cihazı çıkarabilirsin.
  **Bağlantıyı kes** yalnız eşitlemeyi durdurur, kayıtları silmez.

Tema, dil, TMDB anahtarı ve yedek ayarları eşitlenmez; her cihazın kendisine
aittir.

Telefon uygulaması aynı sunucuya bağlanır: [telefonda İzlek](android.md).

## Meta veri kaynakları ve izleme bölgesi

**Ayarlar → İzleme bölgesi** Nerede İzlenir verisinin ülke kodunu seçer (varsayılan Türkiye). **Ayarlar → Meta veri kaynakları** TMDb'yi varsayılan katalog olarak tutar; Trakt, TVmaze ve OMDb isteğe bağlıdır. Her kaynakta yalnız uygulamanın ihtiyaç duyduğu yetenekler (arama, keşfet, detay, sezon, kişi, görsel, fragman, sağlayıcı, başlık zenginleştirme) açılıp kapatılabilir. OMDb yalnızca kişisel / ticari olmayan kullanım onayıyla etkinleştirilir. Ayrıntılar [METADATA_SOURCES.md](METADATA_SOURCES.md) belgesindedir.

## Verilerin nerede?

| Veri | Varsayılan konum (Linux, macOS) |
| --- | --- |
| Kütüphane, listeler, ilerleme, puan/not, etiketler, sıralar | `~/.local/share/izlek/izlek.sqlite3` |
| Pencere / görünüm ayarları | `~/.config/izlek/window.ini` |
| Arka plan fotoğrafın | `~/.local/share/izlek/appearance/` |
| Meta veri kaynağı ayarları | `~/.config/izlek/metadata-sources.json` |
| İndirilen görseller | `~/.cache/izlek/images` |
| Loglar | `~/.local/state/izlek/logs` |

`XDG_*` değişkenleri tanımlıysa ilgili dizinler kullanılır. Snap yolları
[Snap rehberinde](../snap/README.md). Windows'ta ayarlar `%APPDATA%\izlek`,
veri `%LOCALAPPDATA%\izlek` altındadır; EXE kaldırma kişisel klasörleri
silmez.

Token önce sistem anahtarlığında tutulur; yoksa `~/.config/izlek/tmdb-token`
dosyasına yalnız kullanıcıya açık izinlerle yazılır. Token veritabanına,
loglara ve JSON dışa aktarmaya girmez. Kişisel takip verisi bir İzlek
sunucusuna gönderilmez; arama ve meta veri istekleri seçili sağlayıcılara
gider.
