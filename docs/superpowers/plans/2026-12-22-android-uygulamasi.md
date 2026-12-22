# Android Uygulaması (4. aşama) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sunucusuz da çalışan, istenirse masaüstüyle eşitlenen `Izlek-Android.apk` (1.5.0).

**Architecture:** `mobile/src/core/` telefonu bilmeyen saf TypeScript'tir (birleştirme, eşitleme, dizi durumu, JSON yedeği) ve Node ile sınanır. Kişisel veri eşitleme kayıtlarının kendisi olarak saklanır; bu yüzden telefonun göstermediği etiketler, kişiler ve yeni alanlar da korunur. `mobile/src/app/` cihaz parçalarını (SQLite, Keystore, dosya) ve durumu, `mobile/src/ui/` ekranları tutar.

**Tech Stack:** Expo SDK 57, React Native, TypeScript, React Navigation, expo-sqlite, expo-secure-store; test `node --test`; derleme GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-22-telefon-ve-esitleme-design.md` → Android uygulaması

## Global Constraints

- Android 7+ (minSdk 24); paket `io.github.teknoloji_filozoflari.izlek`; dizin `mobile/`.
- TMDb tokenı ve cihaz anahtarı yalnız Android Keystore'da; Android bulut yedeği kapalı.
- Eşitleme: açılışta, öne gelince, değişiklikten 5 sn sonra, açıkken 5 dakikada bir; arka planda yok.
- Kurallar `sync-spec/` örnekleriyle hem pytest'te hem telefonda sınanır.
- Metinler masaüstünün 8 dil dosyasından okunur; telefona özel olanlar `phone` bölümünde.
- Kalıcı imza anahtarı yoksa CI yalnız deneme APK'sı üretir, sürüme eklemez.

## Review Focus

- Eşitleme sürerken yapılan değişiklik kaybolmaz.
- Token yokken kütüphane, işaretleme ve eşitleme çalışır.
- Bölüm listesi eksik indirilmiş dizi yanlışlıkla "İzlendi" olmaz.
- Bozuk ya da yeni sürüm yedek dosyası hiçbir şeyi değiştirmez.
- Uygulama öldürülüp açılınca son işaret yerinde durur.

### Tasks

- [x] 1. `core/{json,store,sql}.ts`: `Store.write(tx)` ya hep ya hiç; test: hata hiçbir şey yazmaz, yeniden açınca veri durur
- [x] 2. `core/{merge,records,engine,server}.ts`; test: `sync-spec/merge.json`, `sync-spec/address.json`, iki telefon + gerçek `izlek_server` + masaüstü motoru
- [x] 3. `core/{shows,library,backup,tmdb}.ts`; test: `sync-spec/shows.json`, `sync-spec/backup.json` iki tarafta
- [x] 4. `src/app/`: durum, otomatik eşitleme, bilgi tamamlama
- [x] 5. `src/ui/`: ekranlar, 8 dil, açık/koyu
- [x] 6. Tarayıcıda sahte TMDb ile gezinti ve ekran görüntüleri
- [x] 7. `.github/workflows/android.yml`: test, APK, öykünücüde gerçek sunucuyla deneme; sürüme ekleme
- [x] 8. Belgeler
