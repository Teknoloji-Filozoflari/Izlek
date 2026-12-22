# Ortak eşitleme örnekleri

`merge.json`, masaüstünün (`src/izlek/sync/merge.py`) ve telefon uygulamasının
aynı birleştirme sonucunu vermesini sağlar. İki tarafın testleri de bu dosyayı
okur; bir kural değişirse önce örnek değişir.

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
