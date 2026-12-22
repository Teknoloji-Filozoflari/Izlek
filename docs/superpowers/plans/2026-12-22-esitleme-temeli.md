# Eşitleme Temeli (1. aşama) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** İki İzlek veritabanını, bellek içi bir sunucu üzerinden veri kaybetmeden eşitlemek.

**Architecture:** Her eşitlemede yerel kayıtlar okunur ve son eşitlenen hâl (`sync_base`) ile karşılaştırılır. Tur önce çeker ve birleştirir, sonra gönderir. Birleştirme saf fonksiyondur; ağ, `Transport` arayüzünün arkasındadır.

**Tech Stack:** Python 3.11, SQLAlchemy 2, Alembic, Pydantic 2, pytest. Yeni bağımlılık yok.

**Spec:** `docs/superpowers/specs/2026-12-22-telefon-ve-esitleme-design.md`

## Global Constraints

- `src/izlek/sync/` PySide6 ve httpx içe aktarmaz.
- Bir gönderimde en çok 500 kayıt, bir eşitlemede en çok 5 tur.
- Toplu silme eşiği: hem 20'den fazla hem %25'ten fazla, iki yönde.
- Zamanlar `YYYY-MM-DDTHH:MM:SS.ffffffZ` biçiminde metindir.
- TMDB verisi (ad, özet, görsel yolu) kayıtlara girmez.
- `python scripts/quality.py` geçer.

## Review Focus

- Başka cihazda iki etiketin adı yer değiştirirse: benzersiz ad kısıtı patlamaz.
- Sunucudan bozuk değer (puan 99) gelirse: hiçbir şey uygulanmaz, açık hata çıkar.
- Eşitleme sürerken yerel kayıt değişirse: değişiklik korunur ve sonraki turda gider.
- Bekleyen puan çakışması varken puan yeniden değiştirilirse: yeni puan ezilmez.
- Kütüphaneden çıkarılmış dizinin bölümleri eşitlenince: dizi kütüphaneye geri dönmez.

### Task 1: Şema

**Files:** Create `src/izlek/db/migrations/versions/0012_sync.py`; modify `src/izlek/db/models.py`, `tests/test_database.py`; test `tests/test_sync_records.py`

**Produces:** `CustomList.sync_id`, `Tag.sync_id` (UUID metni, benzersiz); `SyncBase(key, value, version)`, `SyncPending(key, value)`, `SyncConflict(key, field)`, `SyncState(id=1, library_id, cursor, last_success_at)`

- [x] 0011'deki liste ve etiketlerin adını koruyup farklı `sync_id` aldığını sınayan test; kaldığını gör
- [x] Migration ve modeller; testler geçer; commit

### Task 2: Birleştirme

**Files:** Create `src/izlek/sync/merge.py`, `sync-spec/merge.json`, `sync-spec/README.md`; test `tests/test_sync_merge.py`

**Produces:** `merge(kind: str, base, mine, theirs) -> Merged(value: dict | None, conflicts: tuple[str, ...])`

Çakışan alanda `value` sunucunun değerini taşır; cihazdaki değeri göstermeyi sürdürmek uygulayan katmanın işidir.

- [x] Belgedeki kural tablosunun her satırı için `merge.json` örneği ve bunları gezen test; kaldığını gör
- [x] `merge`; testler geçer; commit

### Task 3: Kayıt okuma ve uygulama

**Files:** Create `src/izlek/sync/records.py`; test `tests/test_sync_records.py`

**Produces:** `read_records(session) -> dict[str, dict]`, `apply_records(session, changes: dict[str, dict | None], keep: set[tuple[str, str]]) -> None`, `validate(key, value) -> None` (`SyncDataError`), `kind_of(key) -> str | None`

- [x] Dolu veritabanını okuyup boş veritabanına uygulayınca kayıtların aynı kaldığını; silme, ad değiş tokuşu ve bozuk değer durumlarını sınayan testler; kaldığını gör
- [x] Uygula; testler geçer; commit

### Task 4: Eşitleme turu

**Files:** Create `src/izlek/sync/protocol.py`, `src/izlek/sync/engine.py`, `tests/sync_support.py`; modify `src/izlek/services/tv_detail.py` (`sync_status` örneksiz çağrılabilir); test `tests/test_sync_engine.py`

**Produces:** `Transport.exchange(SyncRequest) -> SyncResponse`; `SyncEngine(factory, transport, backup)` ile `sync(allow_mass_delete=False) -> SyncReport`, `conflicts()`, `resolve(key, field, keep)`, `disconnect()`

- [x] Belgedeki "Test senaryoları" ve Review Focus satırları için testler; kaldığını gör
- [x] Uygula; testler geçer; `quality.py` geçer; commit

## Sonraki aşamalara kalanlar

HTTP istemcisi, sunucu (2. aşama), Ayarlar arayüzü, zamanlama ve yer tutucu adlı yapımların bilgisini TMDB'den çekme (3. aşama).
