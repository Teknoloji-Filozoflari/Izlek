# Arch Linux paketi

`PKGBUILD`, uygulamanın Arch standartlarındaki adı olan `izlek` paketini
kaynak koddan üretir. Qt ve Python bağımlılıkları Arch'ın kendi paketlerinden
gelir (`pyside6`, `python-sqlalchemy` …); PyInstaller kullanılmaz. Masaüstü
kaydı `/usr/share/applications`, simgeler `hicolor` tema yoluna, AppStream
bilgisi `/usr/share/metainfo` altına kurulur. Böylece İzlek, GNOME Yazılım ve
KDE Discover gibi uygulama mağazalarında da adıyla ve açıklamasıyla görünür.

PKGBUILD, `Teknoloji-Filozoflari/Izlek` deposundaki `v1.2.0` tag arşivini
kullanır. `sha256sums` yayımlanmış GitHub tag arşivinin gerçek SHA-256
değeridir (`SKIP` değildir).

## Depodan kurulum (AUR'dan önce)

```bash
git clone https://github.com/Teknoloji-Filozoflari/Izlek.git
cd Izlek/packaging/arch
makepkg -si
```

`makepkg` gerekli paketleri `pacman` ile kurar, testleri çalıştırır ve paketi
kurar. Kaldırmak için `sudo pacman -R izlek`. Pacman yalnız sistem dosyalarını
kaldırır; `~/.local/share/izlek` ve `~/.config/izlek` altındaki kütüphane,
ayarlar ve yedekler silinmez.

## Yeni sürümde güncelleme

Tag yayımlandıktan sonra tek komut:

```bash
python scripts/update_arch_pkgbuild.py 1.2.1
python scripts/verify_arch_pkgbuild.py
```

Betik tag arşivini indirir, `pkgver`, `pkgrel=1` ve `sha256sums` değerlerini
`PKGBUILD` ile `.SRCINFO` içinde günceller. Sürüm iş akışı aynı dosyaları her
sürümde `Izlek-AUR-PKGBUILD.tar.gz` adıyla sürüm sayfasına da ekler.

## AUR'a yükleme

AUR'a yüklemek bir AUR hesabı ve o hesaba eklenmiş SSH anahtarı ister; proje
sahibinin kararıdır. İlk yüklemede:

```bash
git clone ssh://aur@aur.archlinux.org/izlek.git aur-izlek
cp packaging/arch/PKGBUILD packaging/arch/.SRCINFO aur-izlek/
cd aur-izlek && git add PKGBUILD .SRCINFO
git commit -m "izlek 1.2.0" && git push
```

Sonraki sürümlerde aynı iki dosyayı kopyalayıp yeniden commit etmek yeterli.
Yüklendikten sonra kullanıcılar `yay -S izlek` ya da `paru -S izlek` ile kurar.

## Doğrulama

`.github/workflows/arch.yml` her değişiklikte gerçek bir `archlinux:latest`
konteynerinde `makepkg` çalıştırır: bir kez yayımlanmış tag arşiviyle (AUR
kullanıcısının alacağı paket), bir kez de o commit'in kaynak ağacıyla. Paket
kurulur, `namcap` ile incelenir, masaüstü dosyası doğrulanır ve uygulama
offscreen açılır.
