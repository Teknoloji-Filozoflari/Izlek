# İzlek'i kur

Hazır paketler [en son sürüm sayfasında](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest).
Aşağıdaki bağlantılar her zaman en yeni sürümü indirir.

| Sistem | İndir |
| --- | --- |
| Windows 10 / 11 (64 bit) | [Izlek-Windows-x64-Setup.exe](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Windows-x64-Setup.exe) |
| macOS 12+ · Apple Silicon (M1–M4) | [Izlek-macOS-AppleSilicon.dmg](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-macOS-AppleSilicon.dmg) |
| macOS 12+ · Intel | [Izlek-macOS-Intel.dmg](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-macOS-Intel.dmg) |
| Linux · AppImage (çoğu dağıtım) | [Izlek-Linux-x86_64.AppImage](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-x86_64.AppImage) |
| Ubuntu / Debian / Mint | [Izlek-Linux-amd64.deb](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-amd64.deb) |
| Fedora 43+ | [Izlek-Linux-x86_64.rpm](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-x86_64.rpm) |
| Linux · Flatpak | [Izlek-Linux-x86_64.flatpak](https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/Izlek-Linux-x86_64.flatpak) |

Mac'inin hangi işlemciyi kullandığını  → **Bu Mac Hakkında** penceresinde
görürsün: "Apple M…" yazıyorsa Apple Silicon, "Intel" yazıyorsa Intel.

## Windows

1. `Izlek-Windows-x64-Setup.exe` dosyasını çalıştır. Kurulum yalnız senin
   kullanıcı hesabına yapılır, yönetici izni istemez.
2. Paket imzasız olduğu için ilk seferde **Windows bilgisayarınızı korudu**
   uyarısı çıkabilir: **Ek bilgi → Yine de çalıştır**.
3. Kaldırmak için **Ayarlar → Uygulamalar → İzlek → Kaldır**. Kişisel
   verilerin (`%LOCALAPPDATA%\izlek`) silinmez.

## macOS

1. Mac'ine uygun `.dmg` dosyasını aç ve **İzlek** simgesini **Applications**
   klasörüne sürükle.
2. Uygulama Apple tarafından onaylanmış (notarize) bir geliştirici imzası
   taşımadığı için ilk açılışta "doğrulanamadı" uyarısı çıkar. **Bitti**'ye
   bas, sonra **Sistem Ayarları → Gizlilik ve Güvenlik** sayfasının altındaki
   **Yine de Aç** düğmesine tıkla. Bu yalnız ilk açılışta gerekir.
3. Terminal kullanıyorsan aynı işi tek satırla yapabilirsin:

   ```bash
   xattr -dr com.apple.quarantine /Applications/Izlek.app
   ```

Veriler macOS'ta da `~/.local/share/izlek`, ayarlar `~/.config/izlek`
altında tutulur.

## Linux

### Hangi paket?

| Dağıtım | Önerilen | Diğer seçenek |
| --- | --- | --- |
| Ubuntu, Debian, Linux Mint, Pop!_OS, Zorin, elementary OS | DEB | Flatpak, AppImage |
| Fedora 43+ (Workstation, KDE) | RPM | Flatpak |
| Fedora Silverblue / Kinoite, Bazzite, SteamOS | Flatpak | AppImage |
| Arch Linux, Manjaro, EndeavourOS, CachyOS | PKGBUILD (Arch) | Flatpak, AppImage |
| NixOS ve Nix kullanan her sistem | Nix flake | Flatpak |
| openSUSE Tumbleweed / Leap, Gentoo, Void, Solus | Flatpak | AppImage |
| Alpine ve musl tabanlı sistemler | Flatpak | — |

Hepsi aynı uygulamayı kurar. Kütüphanen paket türüne göre farklı yerde durur
(Flatpak kendi klasörünü kullanır); paketi değiştirirsen **Ayarlar → Veriler →
Dışa Aktar** ile alıp yeni kurulumda **İçe Aktar** ile geri yükle.

### AppImage (kurulum gerektirmez)

```bash
chmod +x Izlek-Linux-x86_64.AppImage
./Izlek-Linux-x86_64.AppImage
```

FUSE yoksa `APPIMAGE_EXTRACT_AND_RUN=1 ./Izlek-Linux-x86_64.AppImage`.

### DEB (Ubuntu 22.04+, Debian 12+, Linux Mint 21+, Pop!_OS 22.04+)

```bash
sudo apt install ./Izlek-Linux-amd64.deb
```

Ubuntu'da Qt çalışma zamanı eksikse:

```bash
sudo apt install libegl1 libgl1 libfontconfig1 libx11-6 libx11-xcb1 \
  libxcb1 libxkbcommon0 libxkbcommon-x11-0
```

### RPM (Fedora 43 ve sonrası)

```bash
sudo dnf install ./Izlek-Linux-x86_64.rpm
```

RPM Fedora için derlenir; openSUSE ve eski Fedora sürümlerinde Flatpak'ı
kullan.

### Flatpak (çoğu dağıtım)

İlk seferde Flathub'ı ekle (çoğu dağıtımda zaten ekli), sonra indirdiğin
dosyayı kur:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user ./Izlek-Linux-x86_64.flatpak
flatpak run io.github.Teknoloji_Filozoflari.Izlek
```

Kurulumdan sonra İzlek uygulama menüsünde görünür. Flatpak gerekli KDE/Qt
çalışma ortamını Flathub'dan bir kez indirir. Kaldırmak için
`flatpak uninstall io.github.Teknoloji_Filozoflari.Izlek`; verilerin
`~/.var/app/io.github.Teknoloji_Filozoflari.Izlek` altında kalır.

### Arch Linux, Manjaro, EndeavourOS

```bash
git clone https://github.com/Teknoloji-Filozoflari/Izlek.git
cd Izlek/packaging/arch
makepkg -si
```

Paket Arch'ın kendi Qt ve Python paketlerini kullanır. Ayrıntılar:
[Arch rehberi](../packaging/arch/README.md).

### NixOS / Nix

Denemek için:

```bash
nix run github:Teknoloji-Filozoflari/Izlek
```

Kalıcı kurulum için kullanıcı profiline ekle
(`nix profile install github:Teknoloji-Filozoflari/Izlek`) ya da sistem
yapılandırmana flake girdisi olarak ekle. Örnek yapılandırma:
[Nix rehberi](../packaging/nix/README.md).

### Snap

[Snap rehberi](../snap/README.md) (Snap Store'da değil).

## İndirdiğin dosyayı doğrula

Her sürümde bir `SHA256SUMS` dosyası vardır. Onu da indirip aynı klasörde:

```bash
sha256sum -c SHA256SUMS --ignore-missing      # Linux
shasum -a 256 -c SHA256SUMS --ignore-missing  # macOS
```

Windows PowerShell: `Get-FileHash .\Izlek-Windows-x64-Setup.exe` çıktısını
`SHA256SUMS` içindeki satırla karşılaştır.

## Neden imzasız?

Windows'ta SmartScreen uyarısını ve macOS'taki "doğrulanamadı" uyarısını
kaldırmak için ücretli bir kod imzalama sertifikası (Windows) ve Apple
Developer Program üyeliğiyle notarization (macOS) gerekir. İzlek şu an bunları
kullanmıyor; paketler GitHub Actions'ta açık kaynaktan derlenir ve
`SHA256SUMS` ile doğrulanabilir.
