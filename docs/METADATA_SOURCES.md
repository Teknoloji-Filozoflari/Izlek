# Meta veri kaynakları

İzlek kişisel takip verisini SQLite'ta tutar. Çevrimiçi katalog metadata'sı
yapılandırılabilir kaynaklardan gelir. **TMDb varsayılan ve zorunlu yedektir**;
Trakt, TVmaze ve OMDb Ayarlar'dan isteğe bağlı olarak açılır.

Bu belge hukuki görüş değildir; her kaynağın güncel şartları release öncesi
yeniden kontrol edilmelidir.

## Mimari

```text
QML Settings → MetadataSettingsController → MetadataSettings / CredentialStore
Service / Controller → MetadataClientRegistry.resolve(capability)
                     ↘ TmdbMetadataClient (çalışan katalog yolu)
                     ↘ Trakt (SEARCH / DETAILS — canlı HTTP)
                     ↘ OMDb (TITLE_LOOKUP — canlı HTTP, ticari olmama kapısı)
                     ↘ TVmaze (katalogda; HTTP istemcisi henüz ince)
```

- Ayarlar: `XDG_CONFIG_HOME/izlek/metadata-sources.json` (anahtar/token yok).
- TMDb token: mevcut `TokenStore` (keyring / `tmdb-token`).
- Trakt Client ID / OMDb API Key: `SourceCredentialStore` (keyring veya
  `0600` dosya). TVmaze ücretsiz genel API anahtarsızdır.
- İzleme sağlayıcısı bölgesi aynı ayar dosyasında tutulur; detay sunumu
  TMDb `watch/providers` yanıtından seçilen ISO ülke kodunu okur.

### Gerekli anahtarlar (canlı kullanım)

| Kaynak | Ayarlarda | Anahtar / onay | Ne için kullanılır |
| --- | --- | --- | --- |
| TMDb | varsayılan açık | TMDb API Read Access Token (`TokenStore`) | katalog, keşfet, detay, sağlayıcılar |
| Trakt | kaynak + `search` / `details` yetenekleri | **Trakt Client ID** (API key header) | arama; detayda Trakt puanı |
| OMDb | kaynak + `title_lookup` + **kişisel/ticari olmayan** onay | **OMDb API Key** | detayda IMDb puanı / oy sayısı |
| TVmaze | isteğe bağlı | anahtar yok | dizi zenginleştirme (sonraki dilim) |

Film/dizi detay yüklemesinde `MovieDetailService` / `TvDetailService`, etkin
kaynakları `MetadataClientRegistry` üzerinden çağırır: TMDb `external_ids` →
OMDb `title_lookup` (IMDb) ve Trakt `details_by_tmdb`. Sonuç `metadata_json.enrichment`
içinde saklanır; anahtar yoksa veya kapı kapalıysa TMDb detayı bozulmaz.

## Yetenek matrisi (uygulama ihtiyacı)

| Yetenek | TMDb | Trakt | TVmaze | OMDb |
| --- | --- | --- | --- | --- |
| Arama | ✓ | ✓ | ✓ (dizi) | — |
| Keşfet | ✓ | — | — | — |
| Detay | ✓ | ✓ | ✓ (dizi) | — |
| Sezon / bölüm | ✓ | ✓ | ✓ | — |
| Kişi / yönetmen | ✓ | kısmi | cast | — |
| Görseller | ✓ | — | — | — |
| Fragman | ✓ | — | — | — |
| Nerede izlenir | ✓ JustWatch | sınırlı | — | — |
| Başlık zenginleştirme | — | — | — | ✓ (ince) |

Ayarlar'daki anahtarlar kaynak başına yalnız bu tablodaki desteklenen
yetenekleri gösterir. Çalışma zamanında `MetadataClientRegistry` önce
etkin+uygulanan kaynağı seçer; katalog yeteneklerinde TMDb yedektir.

## OMDb — ticari olmama kapısı

OMDb API şartları kişisel / ticari olmayan kullanıma göredir (CC BY-NC tarzı
sınırlar). İzlek:

1. OMDb'yi birincil katalog yerine **yalnızca ince başlık zenginleştirme**
   yeteneği olarak listeler.
2. Kaynağı açmadan önce Ayarlar'da açık **kişisel / ticari olmayan kullanım**
   onayını zorunlu kılar.
3. Onay kaldırılırsa OMDb otomatik kapanır.
4. Anahtar keyring'de saklanır; SQLite, export ve QSettings'e yazılmaz.

Ticari dağıtım veya ürünleştirme planında OMDb kullanılmamalı; TMDb (veya
uygun lisanslı alternatif) tercih edilmelidir. Ayrıntılı alternatif karşılaştırması
proje analiz notlarındadır.

Canlı istekler yalnız `OmdbMetadataClient` üzerinden gider; onay veya API key
eksikse `TITLE_LOOKUP` yeteneği uygulanmış sayılmaz ve detay ekranı IMDb satırını
göstermez.

## JustWatch / bölge

Watch-provider verisi TMDb üzerinden JustWatch atıfı ile gelir. Bölge kodu
Ayarlar → İzleme bölgesi ile değişir (varsayılan `TR`). Uyumluluk kuralları
[TMDB_JUSTWATCH_COMPLIANCE.md](TMDB_JUSTWATCH_COMPLIANCE.md) belgesindedir.

## Kaynaklar

- [TMDB API Terms](https://www.themoviedb.org/api-terms-of-use)
- [Trakt API Use Policy](https://trakt.docs.apiary.io/)
- [TVmaze API](https://www.tvmaze.com/api)
- [OMDb API](https://www.omdbapi.com/)

## Wikidata — ödül verisi

Ödüller sayfası çevrimdışı çalışır: veri `src/izlek/resources/awards/awards.json`
dosyasındadır. Bu dosya şimdilik **örnek veridir** (`"sample": true`); 27 ödül
tanımlıdır, kayıtlar yalnız öne çıkan 8 ödül için vardır.

Gerçek veri [Wikidata](https://www.wikidata.org)'dan gelir (CC0 1.0, atıf
gerekmez ama sayfada kaynak gösterilir). Kullanıcı bütün veriyi uygulamanın
içinden indirir: **Ayarlar → Ödül verisi → Ödülleri güncelle**. İndirme arka
planda dört adımda yürür (ödüller, kategoriler, kayıtlar, adlar), durdurulabilir;
sonuç doğrulanır ve `XDG_DATA_HOME/izlek/awards.json` dosyasına tek adımda
yazılır. Ağ, veri veya yazma hatası Ayarlar'da gösterilir, eski veri kalır.

Paketteki dosyayı yenilemek için aynı kod komut satırından da çalışır:

```bash
python scripts/build_awards_snapshot.py --since 1990 \
  --output ~/.local/share/izlek/awards.json
```

- İndirme `query.wikidata.org` SPARQL uç noktasını kullanır; anahtar gerekmez.
- Kullanılan özellikler: P166 (aldığı ödül), P1411 (aday gösterildiği),
  P585 (tarih), P1686 (hangi yapım için), P805 (tören), P4947 / P4983
  (TMDb film / dizi kimliği).
- `--output` verilmezse paketteki dosyanın üzerine yazar. Veri klasöründeki
  (`XDG_DATA_HOME/izlek/awards.json`) geçerli bir dosya, `generated` tarihi
  paketteki kadar yeniyse onun yerine kullanılır.
- Kayıtta TMDb kimliği yoksa uygulama yapımı açarken veya listeye eklerken
  TMDb'de birebir başlık eşleşmesi arar; bulamazsa hata gösterir.

