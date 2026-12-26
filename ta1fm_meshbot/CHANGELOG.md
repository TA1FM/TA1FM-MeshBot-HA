# Sürüm geçmişi

## 1.0.0-beta19
- AI nöbetçi eczane sorguları için isteğe bağlı MEDPOV veri servisi, il/ilçe ve ortak AI izinleri/kotası.
- 09:00 nöbet günü geçişi, tarih ve konum doğrulaması, güncel verisi olmayan isteklerde güvenli cevap ve 429 Retry-After koruması.
- Panelde anahtar, varsayılan konum, kayıt sayısı, önbellek ve servis durumu; anahtar normal state/log verisinden gizlenir.
- 200 UTF-8 bayt içinde tarih, kaynak ve telefonla teyit uyarısı; sığan kayıtlar gösterilir.

## 1.0.0-beta18
- Panelde yanlış bağlantı uyarısına neden olan tanımsız JavaScript değişkeni kaldırıldı.
- Panel API, HA bağlantısı ve görüntüleme hataları ayrıldı; son başarılı veri zamanı ve otomatik yeniden deneme eklendi.
- Merkezi RELEASE değeri mağaza/panel başlıklarını, depo adını, manifestleri, README ve ZIP sürümünü senkronize eder. Test slug ve ayarlar korunur.
- Panel ve sürüm senkronizasyon testleri eklendi.

## 1.0.0-beta17
- /ai günün önemli haber başlıkları nelerdir: panelde seçili RSS akışından en yeni başlıklar. 200 bayt, en fazla iki başlık.

## 1.0.0-beta16
- /ai son depremler: AFAD listesinden son 24 saat, Türkiye ve çevresi. Panel eşiği ve kayıt sayısı geçerlidir.

## 1.0.0-beta15
- AI hava soruları mevcut hava servisini kullanır. İl belirtilmezse paneldeki varsayılan il kullanılır. Ortak kota geçerlidir.

## 1.0.0-beta14 (test)
- Günlük ortak AI sorgu limiti panelden 1–1000 arasında ayarlanabilir. Kayıtlı sayaç korunur.

## 1.0.0-beta13 (test)
- AI için herkese açık mod, iki modda da öncelikli yasaklı ID listesi ve 5 sn alt sınır. Eski ayarlar izinli modda korunur.

## 1.0.0-beta12 (test)
- Bağımsız AI komut ön eki, kanal listesi, RX mesaj türü, cevap hedefi ve eski komut uyumluluğu.
- Piyasa sorgusu yönlendirmesi panelden seçilebilir.
- Varsayılan özel cevap, izinli düğümler, RF zorunluluğu; MQTT ve ev kontrolü kapalı.

## 1.0.0-beta11.1 (test)
- /ai Soru kısa komutu; mevcut ön ek + ai Soru korunur.
- Doğrudan kur ve metal fiyatı soruları, mevcut piyasa servisine yönlendirilir; kaynak ve tarih korunur.
- AI özel mesaj, RF, izinli düğüm, sorgu aralığı ve günlük kota kuralları aynı.

## 1.0.0-beta11 (geliştirme)
- HA AI Task üzerinden Türkçe kısa bilgi sorgusu: /bot ai Soru.
- AI varsayılan kapalı; yalnızca izinli düğümlerden RF özel mesajı, ayrı sorgu aralığı ve kalıcı günlük kota.
- AI çağrısı mevcut TX kuyruğunu bekletmez; cihaz kontrolü veya ev durumu aktarımı yok.
- AI soru/yanıt içeriği MeshBot loguna yazılmaz. HA ve sağlayıcı kendi kayıtlarını tutabilir.

## 1.0.0-beta9.1
- Yardım mesajında hava ve yarin komutları için il plakası gösterimi; ayrı 01-81 açıklaması kaldırıldı.
- Haber servisi açıksa haber komutu listede kalır. Uzun özel komut ön eklerinde kısa yardım biçimi korunur.
- Merkezi sürüm ve paketleme doğrulaması noktalı beta sürümünü destekler.

## 1.0.0-beta9
- Otomatik AFAD deprem bildirimi: emoji, derinlik, ölçüm türü, saniyeli Türkiye saati; MeshBot etiketi yok.
- Tam JSON yedek: token ve passcode dahil; eski yedeklerde eksik bilgiler için köprü kapatma ve uyarı.
- Yeni kurulum varsayılan komut ön eki /bot; kayıtlı ayarlar korunur.
- HA Ingress erişim koruması, normal panelde gizli bilgiler gösterilmez.

## 1.0.0-beta8
- Meshtastic ↔ Telegram grup köprüsü, bağımsız yön anahtarları, kanal ve kullanıcı izinleri, tekrar ve döngü koruması.
- APRS ACK bildirimi özgün kanal veya özel mesaj üzerinden; kapalıyken ACK bekleme metni yok.
- GitHub dağıtımına hazırlık: proje URL'si, HA mağaza belgeleri ve Ingress bağlantısında gerçek kaynak IP denetimi.

## 1.0.0-beta7
- Meshtastic ↔ APRS-IS mesaj köprüsü.

## 1.0.0-beta6
- Çoklu otomatik yayın kanalları, zamanlanmış mesajlar, RSS haber sorgusu, merkezi sürüm bilgisi.


## BETA10
- AFAD deprem koordinatlarında APRS-IS Object yayınlama (deprem sembolü).
- Bağımsız etkinleştirme, büyüklük, süre, tekrar, kontrol, bölge sınırları ve kapasite ayarları.
- Kalıcı aktif obje ve tekrar önleme kaydı; Kill Object, mevcut APRS bağlantısıyla ortak TX aralığı.
- Yeni özellik varsayılan kapalıdır.

