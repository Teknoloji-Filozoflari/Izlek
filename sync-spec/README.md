# Ortak eşitleme örnekleri

Masaüstü ve telefon uygulamasının aynı sonucu vermesini sağlar. İki tarafın
testleri de bu dosyaları okur; bir kural değişirse önce örnek değişir.

| Dosya | Kural |
| --- | --- |
| `merge.json` | iki cihazdaki değişikliğin birleşmesi |
| `shows.json` | dizi durumu, sıradaki bölüm ve yaklaşan bölümler |
| `backup.json` | İzlek JSON yedeğinin geri yüklenmesi |
| `address.json` | yazılan sunucu adresinin anlaşılması |
| `appearance.json` | seçilen görünümün renkleri (eşitlenmez, yalnız hesap aynıdır) |

## `merge.json`

Her örnek:

- `kind`: `title`, `episode`, `list`, `tag`, `person` veya `order`
- `base`: son eşitlenen hâl, `mine`: bu cihaz, `theirs`: sunucu. `null`: kayıt yok.
- `value`: beklenen sonuç
- `conflicts`: kullanıcıya sorulacak alanlar. Bu alanlarda `value` sunucunun
  değerini taşır; uygulama cihazdaki değeri göstermeyi sürdürür.

`title` ve `episode` kayıtlarında yazılmayan alan varsayılan değerdedir;
test, karşılaştırmadan önce eksik alanları tamamlar.

Zamanlar `YYYY-MM-DDTHH:MM:SS.ffffffZ` biçiminde metindir ve metin olarak
karşılaştırılır. Mikrosaniyeler korunmalıdır.
