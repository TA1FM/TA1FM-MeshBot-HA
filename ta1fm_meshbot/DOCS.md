# TA1FM MeshBot – Kurulum ve kullanım

Bu sürüm Home Assistant OS üzerinde çalışır (aarch64 / amd64). Önceden [Meshtastic UI HA](https://github.com/Daring-Designs/meshtastic-ui-ha) entegrasyonunu kurun ve radyo bağlantısını doğrulayın.

1. Home Assistant → Ayarlar → Uygulamalar/Eklentiler → Mağaza → Depolar bölümüne `https://github.com/TA1FM/TA1FM-MeshBot-HA` adresini ekleyin.
2. TA1FM MeshBot'u yükleyin ve başlatın; Web UI üzerinden ayarları açın.
3. Kendi izinli Mesh kanallarınızı seçin. TAMESH örneklerini kullanmak için komut ön ekini `/bot` yapın (paket varsayılanı `/bot`).
4. İsterseniz kendi çağrı işaretiniz, APRS-IS parolanız, ayrı Telegram bot token'ınız ve kendi grup ID'niz ile köprüleri etkinleştirin. Bunları paylaşmayın.
5. Önce `/bot ping` (veya seçtiğiniz ön ek ile `ping`) komutuyla, sonra diğer işlevlerle test edin.

Mevcut yerel eklentiden geçiyorsanız önce tam HA yedeği ve panel JSON yedeği alın. BETA9 panel yedeği token ve APRS parolasını içerir; şifrelenmemiş JSON dosyasını özel saklayın. BETA8 yedeğinde bunlar eksikse köprüler kapalı yüklenebilir. GitHub deposundan yüklenen eklenti ayrı bir örnek olabilir; yerel eklentiyi durdurun ve iki örneği aynı anda çalıştırmayın. Yeni örnekte ayarları geri yükleyin; eski yedekse eksik erişim bilgilerini girin. Test tamamlanana kadar eski örneği kaldırmayın.

- [Ayrıntılı teknik açıklamalar](https://github.com/TA1FM/TA1FM-MeshBot-HA/blob/main/ta1fm_meshbot/README.md)
- [Son kullanıcı kılavuzu](https://github.com/TA1FM/TA1FM-MeshBot-HA/blob/main/docs/Son_Kullanici_Kilavuzu.md)

Web paneli yalnızca HA Ingress üzerinden erişilir. Portu dışarı açmayın. Bu dal test sürümüdür; GitHub üzerinden kurulum canlı test edilmelidir.



### Yapay zekâ

HA'nın mevcut AI Task varlığı (ör. `ai_task.google_ai_task`) üzerinden kısa bilgi yanıtları üretir.
Yeni API anahtarı MeshBot'a girilmez. Conversation agent ve cihaz kontrolü kullanılamaz.
Panelden varlık ID, izinli düğüm ID listesi, günlük toplam istek limiti ve sorgu aralığı ayarlanır.
Varsayılan kapalıdır. AI kanalları, mesaj türü, cevap şekli ve komut ön eki genel bot ayarlarından bağımsızdır; genel ana anahtar açık olmalıdır. Özel mesaj ve özel cevap varsayılandır. Kanalda soru/cevap seçimi isteğe bağlıdır ve her iki erişim modunda da kullanılabilir. Herkese açık modda izinli ID gerekmez. Yasaklı ID’ler her iki modda, özel mesajda ve kanalda öncelikle engellenir. Liste biçimi !1234abcd,!abc12345 (en fazla 30). Eski ayarlar izinli modda kalır. Günlük kota ve 5–3600 saniyelik aralık ortaktır.
Örnek: botun düğümüne RF özel mesajı olarak `/ai APRS nedir?` (eski komut da çalışır: `/bot ai APRS nedir?`). AI ön eki panelden değiştirilebilir; genel bot ön ekiyle ve /aprs ile çakışamaz. Eski komut panelden kapatılabilir.
Doğrudan fiyat sorguları (ör. `/ai dolar kaç TL?`, `/ai gram altın fiyatı`) etkin piyasa servisini kullanır; AI sağlayıcısına gönderilmez. TCMB günlük kurları ve yaklaşık metal fiyatları kaynak/tarih bilgisiyle döner. Bu istekler de günlük bot sorgu kotasına dahildir.
Varsayılan yanıt yalnızca gönderene iletilir; kanal mesajlarına ve kanala cevap vermeye panelden ayrıca izin verilebilir. MQTT her zaman kapalıdır.
İzinli ID listesi güvenlik kimliği doğrulaması değildir; kişisel veri veya gizli bilgi göndermeyin.
Soru AI sağlayıcısına gider, sağlayıcı kullanım ücreti uygulayabilir. Her deneme (başarısız dahil) günlük kotadan düşer.


### Nöbetçi eczane (MEDPOV)
- [Developer paneli](https://eczane.medpov.com/developers) üzerinden ücretsiz hesap/API anahtarı oluşturun; anahtarı yalnız MeshBot yönetim paneline girin.
- Nöbetçi eczane ve AI servislerini etkinleştirin. Genel bot, AI kanal/düğüm/RF izinleri, günlük kota ve sorgu aralığı geçerlidir.
- `/ai nöbetçi eczane` varsayılan il/ilçe; `/ai Tekirdağ Çorlu nöbetçi eczane` belirli konum. Sadece ilçeyi yazarsanız varsayılan il kullanılır. İl belirtilip ilçe belirtilmezse il geneli sorgulanır.
- En fazla 1–3 kayıttan 200 bayta sığan kadarı gönderilir. Uzun adres ... ile kısaltılabilir; telefon, tarih ve kaynak korunur. Gitmeden önce telefonla teyit edin.
- MEDPOV nöbet günü Türkiye saati 09:00'da değişir. Eski/doğrulanamayan tarih, geçersiz anahtar, API kesintisi veya kota durumunda tahmin yapılmaz. Nöbet verisi sadece /duty API'sinden okunur.
- Anahtar tam JSON yedekte yer alır; dosyayı özel saklayın. Normal panel state ve loglarda anahtar görünmez.
