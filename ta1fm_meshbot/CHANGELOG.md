# Sürüm geçmişi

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
