# Release süreci

İzlek'in GitHub release'i `v*` tag push workflow'u veya doğrulanmış
workflow artifact'leriyle GitHub CLI üzerinden oluşturulabilir. Release workflow'u kişisel TMDb tokenı veya başka bir kullanıcı
secret'ı kullanmaz. Test paketi gerçek TCP bağlantılarını engeller ve TMDb
yanıtlarını mock'lar.

## Tag öncesi

1. `pyproject.toml` sürümünü yayımlanacak sürümle eşleştirin ve
   `CHANGELOG.md` kaydını ve `docs/release-notes/vX.Y.Z.md` dosyasını
   tamamlayın.
2. Yerelde `python scripts/quality.py` ve
   `python -m pip wheel . --no-deps --wheel-dir dist` komutunu çalıştırın.
3. Arch yayını yapılacaksa `packaging/arch/PKGBUILD` içindeki upstream URL,
   tag kaynak adresi ve SHA-256 değerini gerçek release kaynağıyla güncelleyin
   (`SKIP` kullanmayın); `.SRCINFO` dosyasını `makepkg --printsrcinfo` ile
   yenileyin; `python scripts/verify_arch_pkgbuild.py` ile yayımlanmış
   arşivi doğrulayın.
4. Token, SQLite verisi, cache veya başka kişisel bilgi içermezken imzalı ya da
   normal bir `vX.Y.Z` git tag'i oluşturup remote'a push edin.

## Android imza anahtarı

Telefon, bir uygulamayı ancak aynı anahtarla imzalanmış yenisiyle günceller. Bu
yüzden APK yalnız kalıcı anahtar varken sürüme eklenir; anahtar yoksa derleme
`deneme-*.apk` olarak kalır ve sürüm masaüstü dosyalarıyla çıkar. Anahtar bir kez,
kendi bilgisayarında üretilir:

```bash
keytool -genkeypair -keystore izlek.jks -alias izlek \
  -keyalg RSA -keysize 4096 -validity 20000
base64 -w0 izlek.jks
```

Depodaki **Settings → Secrets and variables → Actions** altına eklenir:

| Secret | Değer |
| --- | --- |
| `ANDROID_KEYSTORE_BASE64` | `base64` komutunun çıktısı |
| `ANDROID_KEYSTORE_PASSWORD` | anahtar dosyasının parolası |
| `ANDROID_KEY_ALIAS` | `izlek` |
| `ANDROID_KEY_PASSWORD` | anahtarın parolası (PKCS12'de dosyanınkiyle aynı) |

`izlek.jks` dosyasını ve parolasını iki ayrı güvenli yerde sakla. Kaybolursa
kullanıcılar bir daha güncelleme alamaz; uygulamayı kaldırıp yeniden kurmaları
gerekir. Dosya depoya eklenmez.

Sürüm yükseltirken `mobile/app.json` içindeki `version` ile `versionCode`
(`1.5.0` → `10500`) ve `mobile/package.json` da güncellenir.

## Google Play paketi

Play, APK değil uygulama paketi (`.aab`) ister. Kalıcı anahtar tanımlıysa `v*`
tag'inin `Android` işi onu da üretir: **Actions → çalışma → play-android**
altından `izlek-X.Y.Z-play.aab` indirilir ve Play Console'a elle yüklenir. GitHub
sürümüne eklenmez.

İlk yüklemede **Play App Signing** için Google'ın yeni anahtar üretmesini değil,
kendi `izlek.jks` anahtarını kullanmayı seç. Yoksa Play'deki uygulama ile
GitHub'daki `Izlek-Android.apk` farklı imzalanır ve biri ötekinin üstüne
kurulamaz. Play'e her yüklemede `versionCode` büyümelidir.

Mağaza metni ve formlar: [play-store.md](play-store.md).

## Otomatik akış

`Release desktop artifacts` workflow'u şu derlemeleri çağırır; her biri kendi
kalite ve açılış kontrollerinden geçer:

| Workflow | Çıktı | Runner |
| --- | --- | --- |
| `appimage.yml` | AppImage (x86_64, glibc 2.35+) | ubuntu-22.04 |
| `deb.yml` | DEB (amd64) | ubuntu-22.04 |
| `rpm.yml` | RPM (Fedora 43 x86_64) | fedora:43 container |
| `windows.yml` | Inno Setup EXE (x64) | windows-2022 |
| `macos.yml` | DMG, Apple Silicon ve Intel | macos-15, macos-15-intel |
| `android.yml` | APK (Android 7+), iki öykünücüde denenir; anahtar varsa Play için AAB | ubuntu-24.04 |

Ardından `scripts/prepare_release.py`:

- tag ile `pyproject.toml` sürümünün eşleştiğini ve
  `docs/release-notes/vX.Y.Z.md` dosyasının varlığını denetler,
- derleme yanındaki `.sha256` dosyalarını doğrular,
- dosyaları **sürüm numarasız sabit adlarla** yükler
  (`Izlek-Windows-x64-Setup.exe`, `Izlek-macOS-AppleSilicon.dmg`,
  `Izlek-macOS-Intel.dmg`, `Izlek-Linux-x86_64.AppImage`,
  `Izlek-Linux-amd64.deb`, `Izlek-Linux-x86_64.rpm`,
  `Izlek-Linux-x86_64.flatpak`), kaynak arşivini ve tek bir `SHA256SUMS` ekler,
- sürüm notlarının başına boyutlarıyla bir "İndir" tablosu koyar.

Yayım işi ayrıca `scripts/update_arch_pkgbuild.py` ile o tag'e işaret eden
`PKGBUILD` ve `.SRCINFO` dosyalarını `Izlek-AUR-PKGBUILD.tar.gz` olarak ekler;
AUR'a yükleme elle yapılır ([Arch rehberi](../packaging/arch/README.md)).

Sabit adlar sayesinde README ve [kurulum rehberi](install.md)
`releases/latest/download/<ad>` bağlantılarıyla her zaman en yeni sürümü
indirir. Bir dosya adı değişirse README, `docs/install.md` ve
`scripts/prepare_release.py` birlikte güncellenmelidir (`tests/test_release_assets.py`).

PyInstaller tanımı (`packaging/izlek.spec`) uygulamanın kullanmadığı PySide6
eklentilerini (WebEngine, Multimedia/FFmpeg, 3D, PDF, Charts ...) pakete
almaz; bu, tüm kurulum dosyalarını belirgin biçimde küçültür.

Paketler imzasızdır. Windows SmartScreen ve macOS Gatekeeper uyarısını
kaldırmak ücretli kod imzalama sertifikası ve Apple Developer Program
üyeliği (notarization) gerektirir; şu an kullanılmıyor.

Tek tek derlemeler `workflow_dispatch` ile elle de başlatılabilir;
[Windows rehberi](../packaging/windows/README.md) ayrıntıları anlatır.

## Tag sonrası

GitHub release notlarını, artefact adlarını ve checksum'u gözden geçirin.
PKGBUILD, AUR'a gönderilecekse release asset'i yerine AUR repository'sindeki
doğrulanmış HTTPS tag kaynağı ve checksum ile güncel kalmalıdır.

## Snap geliştirme build'i

`Snap package` workflow'u `workflow_dispatch` ile elle başlatılır (RPM artık
tag akışına dahildir). Çıktılar Actions artifact'i olarak saklanır; mevcut tag release
akışına otomatik eklenmez. RPM için Fedora 43 x86_64, Snap için core24 amd64
hedeflenir. Başarılı build/kurulum kontrollerinden sonra RPM release asset
olarak ayrıca yüklenebilir. Snap Store yayını için ad kaydı, gerçek masaüstü
sandbox kontrolü ve uygun grade/channel gerekir; Store upload otomasyonu yok.
Snap sürümü `snap/snapcraft.yaml` ve `pyproject.toml` içinde birlikte güncellenir.

## v1.1.0 yayını

v1.0.x tag'leri korunmuştur; özellik hattı v1.1.0'tadır. Tag push
`Release desktop artifacts` ile AppImage, DEB, Windows EXE ve kaynak
arşivini GitHub release'ine yükler. RPM ve Snap `workflow_dispatch` ile
ayrı üretilir; doğrulandıktan sonra aynı release'e eklenebilir.
Nix kullanıcıları `v1.1.0` flake tag'ini kullanır.

AppImage tabanı Ubuntu 22.04 / glibc 2.35, RPM tabanı Fedora 43 / glibc 2.42'dir.
Snap GitHub'dan yerel dosyayla kurulabilir; Snap Store'a gönderilmemiştir.
AUR yayını bu işlemlere dahil değildir.

## v1.0.1 yayını (tarihsel)

v1.0.0 tag'i korunmuştur; düzeltilmiş paketler ayrı v1.0.1 sürümündedir.
AppImage, DEB, RPM ve Snap elle başlatılan build workflow'larından alındı;
doğrulanmış dosyalar, kaynak arşivi, wheel/sdist ve SHA256SUMS aynı
GitHub release'ine yüklendi.
