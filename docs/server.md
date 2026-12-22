# Kendi sunucun

İzlek sunucusuz da tam çalışır. Sunucu, aynı kütüphaneyi birden çok cihazda
kullanmak isteyenler içindir: her cihaz kendi tam kopyasını tutar, sunucu
aralarındaki değişiklikleri taşır. Sunucu kapalıyken de İzlek'i kullanmaya
devam edersin.

## Gerekenler

- Sürekli açık bir Linux bilgisayar: ev sunucusu, Raspberry Pi (64 bit) veya VPS
- [Docker ve Compose](https://docs.docker.com/engine/install/)

## Kur

```bash
git clone --depth 1 https://github.com/Teknoloji-Filozoflari/Izlek.git
cd Izlek/server
sh Sunucu-Kur.sh
```

Betik cihazların hangi adresten bağlanacağını sorar, rastgele bir parola
üretir, sunucuyu başlatır, adresi ve parolayı gösterir.

| Adres | Nereden erişilir | Bağlantı |
| --- | --- | --- |
| `192.168.1.20` gibi yerel adres | Yalnız ev ağı | HTTP, port 8095 |
| Tailscale gibi bir VPN adresi | VPN'deki cihazların | HTTP, VPN şifreler |
| `izlek.ornek.com` gibi alan adı | Her yer | HTTPS, sertifika otomatik |

Alan adı kullanacaksan önce adı sunucunun IP adresine yönlendir ve 80 ile 443
portlarını aç. İnternete açık çıplak bir IP adresi kabul edilmez: parolan ve
notların yolda okunabilirdi. Yerel kurulumda 8095 portunu modeminden internete
açma.

## Cihazı bağla

İzlek'te **Ayarlar → Sunucu**'ya adresi ve parolayı yaz, **Bağlan**'a bas. Her
bilgisayarda bir kez yapman yeter. Ayrıntılar:
[kullanım rehberi](user-guide.md#kendi-sunucunla-eşitleme).

## Parola

Parola `server/.env` dosyasındadır. Değiştirmek için `IZLEK_PASSWORD` satırını
düzenle (en az 8 karakter; harf, rakam ve `-` kullan) ve
`docker compose up -d --wait` çalıştır. Parola değişince bütün cihazların
bağlantısı kesilir, yeni parolayla yeniden bağlanırlar.

## Güncelle

```bash
git pull
docker compose pull
docker compose up -d --wait
```

## Yedekler

Sunucu, değişiklik olan her gün bir kopya alır ve son 14'ünü saklar.

```bash
docker compose exec izlek python -m izlek_server backups
docker compose exec izlek python -m izlek_server backup
docker compose exec izlek python -m izlek_server restore izlek-server-20260101-030000.sqlite3
```

Geri yüklemeden önce bugünkü hâlin de kopyası alınır. Cihazlar sonraki
eşitlemede kendi kayıtlarını yedektekilerle **birleştirir**; yedekte olmayan
bir kayıt cihazlardan silinmez, sunucuya yeniden eklenir.

Kopyalar sunucuyla aynı diskte durur. Başka bir yere almak için:

```bash
docker compose cp izlek:/data/yedekler ./yedekler
```

## Kaldır

`docker compose down` sunucuyu durdurur, veriyi saklar. Sonuna `--volumes`
eklersen sunucudaki veri ve yedekler de **kalıcı olarak** silinir;
cihazlarındaki kütüphaneler etkilenmez.

## Sunucuda ne durur

İzlediklerin, puanların, notların, listelerin, etiketlerin ve takip ettiğin
kişiler; ayrıca cihaz adları ve bağlantı zamanları. TMDB anahtarın gönderilmez.
Kayıtlar diskte şifrelenmez, sunucuyu yöneten kişi okuyabilir.
