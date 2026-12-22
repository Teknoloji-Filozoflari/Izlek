#!/bin/sh
# İzlek sunucusunu kurar: adresi sorar, rastgele bir parola üretir, ayarları
# .env dosyasına yazar ve Docker ile başlatır.
#   sh Sunucu-Kur.sh                      sorarak
#   sh Sunucu-Kur.sh 192.168.1.20         evdeki ağ ya da VPN
#   sh Sunucu-Kur.sh izlek.ornek.com      internetten erişim (otomatik HTTPS)
#   --yalniz-ayar                         .env dosyasını yazar, başlatmaz
set -eu
cd "$(dirname "$0")"

start=1
host=""
for argument in "$@"; do
  case "$argument" in
    --yalniz-ayar) start=0 ;;
    -*) echo "Bilinmeyen seçenek: $argument" >&2; exit 2 ;;
    *) host=$argument ;;
  esac
done

if [ -e .env ]; then
  echo "Sunucu zaten kurulmuş (.env var); parolan değişmesin diye dokunulmadı." >&2
  echo "Başlatmak için: docker compose up -d --wait" >&2
  exit 1
fi
if [ "$start" -eq 1 ] && ! docker compose version >/dev/null 2>&1; then
  echo "Docker ve Compose gerekli: https://docs.docker.com/engine/install/" >&2
  exit 1
fi

if [ -z "$host" ]; then
  suggestion=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^(10|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.' | head -n 1 || true)
  echo "Cihazların bu sunucuya hangi adresten bağlanacak?"
  echo "  - Yalnız evdeki ağdan: sunucunun yerel adresi (ör. 192.168.1.20)"
  echo "  - İnternetten: bu sunucuya yönlendirdiğin alan adı (ör. izlek.ornek.com)"
  printf 'Adres%s: ' "${suggestion:+ [$suggestion]}"
  read -r host || true
  host=${host:-$suggestion}
fi
host=$(printf '%s' "$host" | tr '[:upper:]' '[:lower:]')
case "$host" in
  "" | *[!a-z0-9.-]* | .* | *. | -* | *..*)
    echo "Yalnız adresi yaz; http://, port ve boşluk olmadan. Ör. 192.168.1.20 ya da izlek.ornek.com" >&2
    exit 2
    ;;
esac

# Özel ağ adresleri http ile, alan adları Caddy üzerinden HTTPS ile açılır.
mode=https
case "$host" in
  *[!0-9.]*)
    case "$host" in
      *.local | *.lan | *.internal | *.home.arpa | *.ts.net) mode=http ;;
      *.*) ;;
      *) mode=http ;;
    esac
    ;;
  *)
    if ! printf '%s' "$host" | grep -Eq '^((25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])$'; then
      echo "$host geçerli bir adres değil." >&2
      exit 2
    fi
    if ! printf '%s' "$host" | grep -Eq '^(10|127|192\.168|172\.(1[6-9]|2[0-9]|3[01])|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7]))\.'; then
      echo "$host internete açık bir adres. Parolan ve notların şifresiz gitmesin diye alan adı gerekir; ya da VPN (ör. Tailscale) kullan." >&2
      exit 2
    fi
    mode=http
    ;;
esac

password=$(LC_ALL=C tr -dc 'a-hjkmnp-z2-9' </dev/urandom | head -c 20)
[ "${#password}" -eq 20 ] || { echo "Parola üretilemedi." >&2; exit 1; }
port=${IZLEK_PORT:-8095}

umask 077
{
  echo "# Sunucu-Kur.sh yazdı. Bu dosyada parolan var; paylaşma."
  echo "IZLEK_PASSWORD=$password"
  echo "IZLEK_PORT=$port"
  if [ "$mode" = https ]; then
    echo "IZLEK_DOMAIN=$host"
    echo "COMPOSE_FILE=compose.yaml:compose.https.yaml"
  else
    echo "IZLEK_BIND=0.0.0.0"
  fi
} >.env

if [ "$mode" = https ]; then address="https://$host"; else address="http://$host:$port"; fi
if [ "$start" -eq 1 ] && ! docker compose up -d --wait; then
  echo >&2
  echo "Sunucu başlatılamadı. Ayarlar .env dosyasında duruyor; sorunu giderince: docker compose up -d --wait" >&2
  exit 1
fi
echo
echo "Adres : $address"
echo "Parola: $password"
echo "Bu ikisini İzlek'te Ayarlar → Sunucu bölümüne gir. Parola .env dosyasında da duruyor."
if [ "$mode" = https ]; then
  echo "Sertifika ilk açılışta alınır: $host bu sunucuyu göstermeli, 80 ve 443 portları açık olmalı."
fi
