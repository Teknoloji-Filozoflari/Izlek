# İzlek gizlilik politikası

**Android uygulaması** (`io.github.teknoloji_filozoflari.izlek`) ·
Son güncelleme: 29 Aralık 2026 · [English](#izlek-privacy-policy)

İzlek'i Teknoloji-Filozoflari geliştirir. Bize hiçbir veri gelmez: uygulamada
hesap, reklam, analiz veya takip aracı yoktur ve işlettiğimiz bir sunucu yoktur.

## Telefonunda duranlar

- İzlediklerin, puanların, notların, listelerin, etiketlerin ve ayarların
- Dizi ve filmlerin adları, afişleri ve bölüm bilgileri
- Arka plan olarak seçtiysen fotoğrafının bir kopyası; hiçbir yere gönderilmez
- TMDb tokenın ve varsa sunucu anahtarın; ikisi de Android'in güvenli kasasında

Android'in bulut yedeği kapalıdır.

## Telefonundan çıkanlar

| Nereye | Ne gider | Ne zaman |
| --- | --- | --- |
| TMDb (`api.themoviedb.org`, `image.tmdb.org`) | Arama kelimelerin, açtığın ve kütüphanendeki yapımların numaraları, dil seçimin, TMDb tokenın; her bağlantıda olduğu gibi IP adresin | Token eklediysen |
| Wikidata (`query.wikidata.org`) | Ödül listeleri için hazır sorgular, uygulamanın adı ve IP adresin | Yalnız "Ödülleri güncelle" dediğinde |
| Kendi kurduğun sunucu | İzlediklerin, puanların, notların, listelerin, etiketlerin, takip ettiğin kişiler ve telefonunun modeli; bağlanırken sunucu parolan | Yalnız sunucu bağladıysan |
| Seçtiğin uygulama | Yedek dosyan | Yalnız "Dosya olarak gönder" dediğinde |

Puanların, notların ve listelerin TMDb'ye gönderilmez. Wikidata'ya kütüphanen,
aramaların ve tokenın gönderilmez. TMDb kendi
[gizlilik politikasını](https://www.themoviedb.org/privacy-policy), Wikidata ise
[Wikimedia'nınkini](https://foundation.wikimedia.org/wiki/Policy:Privacy_policy) uygular.
Fragman, TMDb ve kaynak kod düğmeleri tarayıcını ya da ilgili uygulamayı açar;
orada o sitenin kuralları geçerlidir.

TMDb'ye ve Wikidata'ya bağlantı her zaman şifrelidir (HTTPS). Kendi sunucuna
internetten yalnız HTTPS ile bağlanılır. Ev ağındaki veya VPN'deki bir adrese şifresiz HTTP ile de
bağlanılabilir.

## Saklama ve silme

- Uygulamayı kaldırınca telefondaki bütün veriler silinir.
- TMDb'den gelen görseller en geç 180 günde bir temizlenir.
- Kendi sunucundaki veriyi sen yönetirsin; nasıl silineceği
  [sunucu rehberindedir](server.md#kaldır).
- Bizde verin olmadığı için bizden silinmesini istemen gereken bir şey yoktur.

## Çocuklar

İzlek çocuklara yönelik değildir ve bilerek çocuklardan veri toplamaz.

## Değişiklikler ve iletişim

Bu metin değişirse yeni hâli bu sayfada yayımlanır; geçmişi GitHub'da görünür.
Soruların için: [GitHub Issues](https://github.com/Teknoloji-Filozoflari/Izlek/issues).
Orası herkese açıktır, kişisel bilgi yazma.

---

# İzlek privacy policy

**Android app** (`io.github.teknoloji_filozoflari.izlek`) ·
Last updated: 29 December 2026

İzlek is developed by Teknoloji-Filozoflari. We receive no data: the app has no
accounts, ads, analytics or tracking, and we run no server.

## What stays on your phone

- What you watched, your ratings, notes, lists, tags and settings
- Names, posters and episode details of shows and films
- A copy of your photo if you chose one as the background; it is never sent
- Your TMDb token and, if you use one, your server key; both in Android's secure
  key storage

Android cloud backup is turned off.

## What leaves your phone

| To | What | When |
| --- | --- | --- |
| TMDb (`api.themoviedb.org`, `image.tmdb.org`) | Your search words, the ids of titles you open or keep in your library, your language, your TMDb token and, as with any connection, your IP address | If you added a token |
| Wikidata (`query.wikidata.org`) | Ready-made queries for the award lists, the app's name and your IP address | Only when you tap "Update awards" |
| A server you set up yourself | What you watched, your ratings, notes, lists, tags, people you follow and your phone's model; your server password while connecting | Only if you connected a server |
| An app you choose | Your backup file | Only when you share it |

Your ratings, notes and lists are not sent to TMDb. Your library, searches and
token are not sent to Wikidata. TMDb applies its own
[privacy policy](https://www.themoviedb.org/privacy-policy) and Wikidata applies
[Wikimedia's](https://foundation.wikimedia.org/wiki/Policy:Privacy_policy). The trailer, TMDb and
source code buttons open your browser or the matching app, where that site's
rules apply.

Connections to TMDb and Wikidata are always encrypted (HTTPS). Your own server is reached over
the internet only with HTTPS. An address on your home network or VPN can also be
reached with unencrypted HTTP.

## Keeping and deleting

- Uninstalling the app deletes all of its data on the phone.
- Pictures from TMDb are cleared at least every 180 days.
- You control the data on your own server; the
  [server guide](server.md#kaldır) explains how to delete it.
- We hold none of your data, so there is nothing to ask us to delete.

## Children

İzlek is not directed at children and does not knowingly collect data from them.

## Changes and contact

Changes to this text are published on this page; its history is on GitHub.
Questions: [GitHub Issues](https://github.com/Teknoloji-Filozoflari/Izlek/issues).
Issues are public, so please leave out personal information.
