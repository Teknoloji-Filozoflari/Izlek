# Flatpak paketi

`io.github.Teknoloji_Filozoflari.Izlek.yml`, İzlek'i Flathub'ın KDE 6.10
çalışma ortamı ve `io.qt.PySide.BaseApp` üzerine kurar. PySide6 ve Qt
BaseApp'ten gelir; diğer Python bağımlılıkları (SQLAlchemy, alembic, httpx,
pydantic, keyring ve onların bağımlılıkları) `python3-deps.json` içinde
PyPI adresi ve SHA-256 ile sabitlenmiş wheel dosyalarıdır. Derleme sırasında
ağ kullanılmaz.

## İzinler

| İzin | Neden |
| --- | --- |
| `--share=network` | TMDB, Wikidata ve afiş görselleri |
| `--socket=wayland`, `--socket=fallback-x11`, `--device=dri` | pencere ve Qt Quick çizimi |
| `--talk-name=org.freedesktop.secrets` | TMDB tokenını GNOME Keyring / KWallet'ta saklamak |

Dosya seçme (içe/dışa aktarma, yedek klasörü) XDG portal üzerinden yapılır;
ev dizinine genel erişim verilmez. Veriler
`~/.var/app/io.github.Teknoloji_Filozoflari.Izlek/` altında durur.

## Yerelde derleme

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.kde.Sdk//6.10 org.kde.Platform//6.10 io.qt.PySide.BaseApp//6.10
flatpak-builder --user --install --force-clean build-dir \
  packaging/flatpak/io.github.Teknoloji_Filozoflari.Izlek.yml
flatpak run io.github.Teknoloji_Filozoflari.Izlek
```

## Bağımlılıkları güncelleme

`pyproject.toml` bağımlılıkları ya da KDE çalışma ortamının Python sürümü
değişince:

```bash
python3 packaging/flatpak/generate_python_deps.py --python 3.13
```

## CI ve sürüm

`.github/workflows/flatpak.yml` paketi `ghcr.io/flathub-infra/flatpak-github-actions:kde-6.10`
konteynerinde derler, kurar ve uygulamayı offscreen açar. Sürüm iş akışı aynı
paketi `Izlek-Linux-x86_64.flatpak` adıyla sürüm sayfasına yükler.

## Flathub'a gönderme

Flathub'a göndermek proje sahibinin kararıdır ve bir GitHub hesabıyla
`flathub/flathub` deposuna PR açmayı gerektirir. Gönderimde manifestteki
`type: dir` kaynağı, yayımlanmış tag'e sabitlenmiş bir `type: git` kaynağıyla
değiştirilir; AppStream dosyası ve simgeler hazırdır. Flathub'da yayımlanınca
kullanıcılar `flatpak install flathub io.github.Teknoloji_Filozoflari.Izlek`
ile kurar ve güncellemeleri otomatik alır.
