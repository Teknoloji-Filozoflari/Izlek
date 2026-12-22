# Masaüstünde Eşitleme (3. aşama) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ayarlar → Sunucu'dan bağlanılabilen, kendi kendine eşitlenen masaüstü (1.4.0).

**Architecture:** `services/server_link.py` anahtarı, HTTP istemcisini ve `SyncEngine`'i birleştirir; Qt bilmez. `ui/controllers/sync_controller.py` işi arka iş parçacığında yürütür ve ne zaman eşitleneceğine karar verir. QML yalnız sunar.

**Spec:** `docs/superpowers/specs/2026-12-22-telefon-ve-esitleme-design.md` → Masaüstü

## Global Constraints

- Eşitleme: açılışta, son değişiklikten 5 sn sonra, pencere öne gelince, 5 dakikada bir; hata olunca 1-2-4-8-15 dk.
- Ağ, birleştirme ve anahtarlık arayüz iş parçacığında çalışmaz; kapanış en çok 3 sn bekler.
- Parola saklanmaz; adres ve cihaz anahtarı tek değer olarak anahtarlıkta (yoksa 0600 dosyada) durur.
- Yeni metinler 8 dilde.

## Review Focus

- Kütüphane yazılırken arayüz donmaz (değişiklik izleyicisi beklemez).
- Bağlantı yokken yapılan değişiklik kaybolmaz, "bekliyor" görünür.
- Sunucu cihazı çıkarmışsa tekrar tekrar denenmez; parola istenir.
- Açık detay sayfası başka cihazdaki değişikliği gösterir, yazılmakta olan not silinmez.
- Yeni gelen başlıklar "Film #603" olarak kalmaz.

### Tasks

- [x] 1. `SyncEngine.waiting() -> int`, `SyncReport.titles: frozenset[str]`; `ServerError` kodları `outdated_app` / `outdated_server`
- [x] 2. `security/token_store.py` → `ServerKeyStore`; `services/server_link.py` → `ServerLink`; test `tests/test_server_link.py`
- [x] 3. `services/metadata_fill.py` → `MetadataFillService.run(client, should_stop, progress) -> int`; test `tests/test_metadata_fill.py`
- [x] 4. `ui/controllers/sync_controller.py` → `SyncController`; test `tests/test_sync_controller.py`
- [x] 5. `components/ServerPanel.qml`, `ServerConflictsDialog.qml`, Ayarlar kartı, 8 dil, `app.py` bağlantıları
- [x] 6. Gerçek sunucuyla uçtan uca deneme, ekran görüntüsü, belgeler
