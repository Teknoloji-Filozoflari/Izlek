<div align="center">

<img src="src/izlek/resources/icons/izlek.svg" width="88" alt="İzlek simgesi">

# İzlek

**Film ve dizilerin için kişisel takip defteri.**<br>
Kaldığın bölüm, listelerin ve notların bulutta değil, kendi bilgisayarında kalır.

[![Son sürüm](https://img.shields.io/github/v/release/Teknoloji-Filozoflari/Izlek?label=S%C3%BCr%C3%BCm&color=62C7B4)](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest)
[![İndirme](https://img.shields.io/github/downloads/Teknoloji-Filozoflari/Izlek/total?label=%C4%B0ndirme&color=62C7B4)](https://github.com/Teknoloji-Filozoflari/Izlek/releases)
[![Platform](https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux%20%C2%B7%20Android-62C7B4)](#hemen-indir)
[![CI](https://github.com/Teknoloji-Filozoflari/Izlek/actions/workflows/ci.yml/badge.svg)](https://github.com/Teknoloji-Filozoflari/Izlek/actions/workflows/ci.yml)
[![Lisans](https://img.shields.io/badge/Lisans-GPL--3.0--or--later-blue)](LICENSE)

[**İndir**](#hemen-indir) · [Neler yapabilir?](#neler-yapabilir) ·
[Ekran görüntüleri](#ekran-görüntüleri) · [Sık sorulanlar](#sık-sorulanlar)

</div>

<p align="center">
  <img src="docs/screenshots/hero.png" alt="İzlek: dizi kütüphanesi ve film detayı" width="100%">
</p>

İzlek, izlediğin ve izleyeceğin film ve dizileri tek yerde toplayan ücretsiz
bir masaüstü uygulamasıdır. Hangi bölümde kaldığını, yaklaşan yeni bölümleri
ve yıl boyunca ne kadar izlediğini gösterir. Hesap açman gerekmez; reklam ve
analytics yoktur, kütüphanen yalnız senin bilgisayarında durur.

## Hemen indir

Bağlantılar her zaman en yeni sürümü indirir:

| Sistem | İndir |
| --- | --- |
| **Windows** 10 / 11 (64 bit) | [⬇ Windows kurulumu (.exe)](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Windows-x64-Setup.exe) |
| **Android** 7+ | [⬇ Android uygulaması (.apk)](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Android.apk) |
| **macOS** 12+ · Apple Silicon (M1–M4) | [⬇ macOS Apple Silicon (.dmg)](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-macOS-AppleSilicon.dmg) |
| **macOS** 12+ · Intel | [⬇ macOS Intel (.dmg)](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-macOS-Intel.dmg) |
| **Linux** · çoğu dağıtım | [⬇ AppImage](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-x86_64.AppImage) |
| **Ubuntu / Debian / Mint** | [⬇ DEB paketi](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-amd64.deb) |
| **Fedora** 43+ | [⬇ RPM paketi](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-x86_64.rpm) |
| **Linux** · Flatpak (Mint, openSUSE, Silverblue, elementary…) | [⬇ Flatpak](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-x86_64.flatpak) |
| **Arch / Manjaro / EndeavourOS** | [PKGBUILD ile kur](packaging/arch/README.md) |
| **NixOS / Nix** | `nix run github:Teknoloji-Filozoflari/Izlek` |

Dağıtımına göre hangi paketi seçeceğin, adım adım kurulum ve dosya doğrulama:
[kurulum rehberi](docs/install.md). Tüm sürümler ve notları:
[Releases](https://github.com/Teknoloji-Filozoflari/Izlek/releases).

### İlk açılış

1. Ücretsiz bir [TMDB](https://www.themoviedb.org/) hesabı aç ve hesap
   ayarlarındaki API sayfasından **API Read Access Token** al.
2. İzlek'te tokenı yapıştır, **Tokenı Test Et**, sonra **Kaydet**.
3. Ara, keşfet ve izlediklerini işaretlemeye başla.

## Neler yapabilir?

| | |
| --- | --- |
| 🎬 **Kütüphanen** | Film ve dizileri İzlenecek, İzleniyor ve İzlendi olarak düzenle; favori seç, kendi sıranı sürükleyerek kur. |
| ▶️ **Kaldığın yer** | Bölümleri işaretle, sezon ilerlemesini gör, **Devam Et** kartından tek tıkla sürdür. |
| 📅 **Yaklaşan bölümler** | Takip ettiğin dizilerin önümüzdeki 7, 30 veya 90 gündeki bölümleri güne göre; sezon başı ve finaller işaretli. |
| 📋 **Listeler** | Kendi listelerini yap, afişli aramayla toplu ekle; "izlenmemiş favoriler" gibi akıllı listeler kendiliğinden dolar. |
| 🧭 **Seriler ve evrenler** | Bir film serisinde kaçını izlediğini ve sıradakini gör; büyük evrenleri çıkış ya da hikâye sırasıyla izle. |
| 👤 **Kişiler** | Oyuncu ve yönetmenleri takip et, yeni ve yaklaşan yapımlarını kaçırma. |
| ⭐ **Puan ve not** | 1–10 arası kendi puanın, 2000 karaktere kadar not ve etiketler. |
| 📊 **İstatistik ve yılın özeti** | Toplam izleme süren, aylık grafik, en çok izlediğin diziler; paylaşılabilir yıl sonu kartı. |
| 🏆 **Ödüller** | Oscar'dan Altın Portakal'a ödüllü yapımlar, kategori ve kazanan süzgeciyle. |
| 🔁 **Taşı ve yedekle** | Trakt, Letterboxd ve IMDb'den içe aktar; otomatik JSON yedeği, tek tıkla geri yükleme. |
| 🌙 **Sana göre** | Kendi rengin, arka planın ve çerçevelerin; koyu ve açık tema; Türkçe, İngilizce ve 6 dil daha. Kayıtlı kütüphanen internetsiz de açılır. |

Tüm ayrıntılar: [kullanım rehberi](docs/user-guide.md).

## Ekran görüntüleri

Görseller uydurma bir demo kütüphaneyle alındı; tıklayınca tam boyutta açılır.

<table>
  <tr>
    <td width="50%"><strong>Diziler ve Devam Et</strong><br>Kaldığın bölümden sürdür.<br><a href="docs/screenshots/shows.png"><img src="docs/screenshots/shows.png" alt="Dizi kütüphanesi ve Devam Et şeridi" width="100%"></a></td>
    <td width="50%"><strong>Film kütüphanesi</strong><br>Durum, puan ve favoriler bir arada.<br><a href="docs/screenshots/movies.png"><img src="docs/screenshots/movies.png" alt="Film kütüphanesi" width="100%"></a></td>
  </tr>
  <tr>
    <td width="50%"><strong>Yaklaşan bölümler</strong><br>Bu hafta ne çıkıyor, kaç bölüm gerisin.<br><a href="docs/screenshots/upcoming.png"><img src="docs/screenshots/upcoming.png" alt="Yaklaşan bölümler takvimi" width="100%"></a></td>
    <td width="50%"><strong>Dizi detayı</strong><br>Sezonlar, bölümler ve ilerleme.<br><a href="docs/screenshots/tv-detail.png"><img src="docs/screenshots/tv-detail.png" alt="Dizi detay sayfası" width="100%"></a></td>
  </tr>
  <tr>
    <td width="50%"><strong>İstatistikler</strong><br>Ne kadar izlediğin, ay ay.<br><a href="docs/screenshots/statistics.png"><img src="docs/screenshots/statistics.png" alt="İstatistik paneli" width="100%"></a></td>
    <td width="50%"><strong>Yılın özeti</strong><br>Yılını tek sayfada gör, kartını paylaş.<br><a href="docs/screenshots/year-review.png"><img src="docs/screenshots/year-review.png" alt="Yılın özeti" width="100%"></a></td>
  </tr>
  <tr>
    <td width="50%"><strong>Keşfet</strong><br>Tür, yıl ve puana göre süz.<br><a href="docs/screenshots/home.png"><img src="docs/screenshots/home.png" alt="Ana sayfa ve keşfet" width="100%"></a></td>
    <td width="50%"><strong>Listeler</strong><br>Kendi listelerin ve akıllı listeler.<br><a href="docs/screenshots/lists.png"><img src="docs/screenshots/lists.png" alt="Özel listeler" width="100%"></a></td>
  </tr>
  <tr>
    <td width="50%"><strong>Kişiler</strong><br>Takip ettiğin oyuncu ve yönetmenler.<br><a href="docs/screenshots/people.png"><img src="docs/screenshots/people.png" alt="Takip edilen kişiler" width="100%"></a></td>
    <td width="50%"><strong>Seriler</strong><br>Serinin neresindesin, sırada ne var.<br><a href="docs/screenshots/series.png"><img src="docs/screenshots/series.png" alt="Film serileri" width="100%"></a></td>
  </tr>
</table>

## Sık sorulanlar

**Windows "bilgisayarınızı korudu" diyor.**
Paket imzasız olduğu için ilk açılışta çıkar: **Ek bilgi → Yine de çalıştır**.

**macOS "doğrulanamadı" diyor.**
**Bitti**'ye bas, sonra **Sistem Ayarları → Gizlilik ve Güvenlik** sayfasının
altındaki **Yine de Aç** düğmesine tıkla. Yalnız ilk açılışta gerekir.

**Neden imzalı değil?**
İmza için ücretli bir Windows sertifikası ve Apple geliştirici üyeliği
gerekiyor. Paketler GitHub Actions'ta açık kaynaktan derlenir; her sürümdeki
`SHA256SUMS` ile doğrulayabilirsin.

**Verilerim nereye gidiyor?**
Hiçbir İzlek sunucusuna gitmez. Kütüphanen bilgisayarındaki bir SQLite
dosyasında durur; yalnız arama ve film bilgisi için TMDB'ye (istersen Trakt,
TVmaze, OMDb'ye) istek atılır. TMDB tokenın sistem anahtarlığında saklanır.
Dosya yerleri: [kullanım rehberi](docs/user-guide.md#verilerin-nerede).

**Telefonda var mı?**
Evet, Android 7 ve üstü için [APK](#hemen-indir); sunucusuz da çalışır. Ayrıntılar:
[telefonda İzlek](docs/android.md).

## Kaynak koddan çalıştır

Python **3.11+** gerekir.

```bash
git clone https://github.com/Teknoloji-Filozoflari/Izlek.git
cd Izlek
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
python scripts/run_dev.py
```

`run_dev.py` ayrı bir `.dev-data/` klasörü kullanır, kurulu uygulamanın
verisine dokunmaz. Lint ve testler için `python scripts/quality.py` (gerçek
token gerekmez).

Birden çok cihaz için: [kendi sunucun](docs/server.md) ·
[telefonda İzlek](docs/android.md)

Geliştirici belgeleri: [geliştirme](docs/development.md) ·
[mimari](docs/architecture.md) · [QML bileşenleri](docs/components.md) ·
[meta veri kaynakları](docs/METADATA_SOURCES.md) ·
[sürüm süreci](docs/releases.md) · [CHANGELOG](CHANGELOG.md)

README görselleri `scripts/demo_screenshots.py` ile uydurma verilerden
yeniden üretilir.

## Katkı

Hata ve öneriler için [issue aç](https://github.com/Teknoloji-Filozoflari/Izlek/issues).
Kod katkısı: [CONTRIBUTING.md](CONTRIBUTING.md) · Güvenlik: [SECURITY.md](SECURITY.md)

## TMDB ve JustWatch

Film, dizi, kişi, puan ve görseller **TMDB** kaynaklıdır. İzleme sağlayıcısı
bilgisi TMDB'nin **JustWatch** ortaklığından gelir.

> This product uses the TMDB API but is not endorsed or certified by TMDB.

[TMDB / JustWatch uyumluluk notu](docs/TMDB_JUSTWATCH_COMPLIANCE.md)

## Lisans

İzlek, [GNU GPL v3 veya sonrası](LICENSE) altında yayımlanır.
