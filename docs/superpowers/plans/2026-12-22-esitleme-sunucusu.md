# Eşitleme Sunucusu (2. aşama) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tek komutla kurulan, parolalı bir İzlek sunucusu ve masaüstünün ona bağlanan HTTP istemcisi.

**Architecture:** `server/` Qt'siz ayrı bir Python paketidir; kayıtların anlamını yorumlamaz, SQLite'ta sürüm numarasıyla saklar. `src/izlek/sync/http.py`, 1. aşamadaki `Transport` arayüzünü bu sunucuya bağlar.

**Tech Stack:** Python 3.13, Starlette, uvicorn, SQLite, Docker Compose, Caddy; istemcide mevcut httpx.

**Spec:** `docs/superpowers/specs/2026-12-22-telefon-ve-esitleme-design.md`

## Global Constraints

- Port 8095; imaj `ghcr.io/teknoloji-filozoflari/izlek-server` (amd64, arm64).
- İstek en çok 5 MB, kayıt en çok 1 MB, bir gönderimde en çok 500 kayıt.
- Parola 8–256 karakter; 10 dakikada cihaz başına 8, toplam 40 hatalı deneme.
- Günlük kopya, son 14'ü; geri yükleme kütüphane kimliğini yeniler.
- Loglara parola, anahtar, not veya kayıt içeriği yazılmaz.
- HTTP yalnız özel ağ adreslerine; genel IP adresine kurulum reddedilir.

## Review Focus

- Veri dosyası elle eskisiyle değiştirilirse: cihazlar sessizce ayrışmaz, yeniden birleşir.
- Parola değişirse: eski cihaz anahtarları çalışmaz.
- Geri yüklenen kopyada çıkarılmış bir cihaz varsa: o cihaz yeniden yetki kazanmaz.
- `10.ornek.com` gibi rakamla başlayan alan adı: yerel ağ sanılıp şifresiz açılmaz.
- Aynı anda iki cihaz aynı kaydı yazarsa: yalnız biri kabul edilir.

### Task 1: Depo — `server/izlek_server/store.py`, test `server/tests/test_store.py`

**Produces:** `Store(path)`: `exchange(library_id, cursor, changes) -> dict`, `add_device(name) -> str`, `device_for(token)`, `devices()`, `remove_device(id)`, `apply_password(password)`; `backup_if_due(store, folder)`, `restore(data, name)`

- [x] Testler, uygulama, commit

### Task 2: HTTP — `server/izlek_server/app.py`, `__main__.py`, test `server/tests/test_app.py`

**Produces:** `create_app(store, password, trust_proxy=False, clock=time.monotonic) -> Starlette`; komutlar `serve`, `backup`, `backups`, `restore`, `healthcheck`

- [x] Testler, uygulama, commit

### Task 3: İstemci — `src/izlek/sync/http.py`, test `tests/test_sync_http.py`

**Produces:** `parse_address(text) -> str`, `connect(address, password, device_name) -> str` (cihaz anahtarı), `HttpTransport(address, token)`; `ServerError.code`

- [x] Testler, uygulama, commit

### Task 4: Kurulum — `server/Dockerfile`, `compose.yaml`, `compose.https.yaml`, `Caddyfile`, `Sunucu-Kur.sh`, `docs/server.md`, `.github/workflows/server.yml`

- [x] Betik testleri, gerçek konteynerde iki cihazın eşitlenmesi, commit

## 3. aşamaya kalanlar

Ayarlar arayüzü, anahtarın anahtarlıkta saklanması, zamanlama, yer tutucu adların tamamlanması.
