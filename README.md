# TA1FM MeshBot – Home Assistant Edition

**V1.0.0 BETA19 Test** · Meshtastic ↔ APRS ↔ Telegram · AI

TA1FM MeshBot, Home Assistant üzerinden Meshtastic kanalında bilgi servisleri sunan ve APRS-IS ile Telegram arasında çift yönlü mesajlaşmayı sağlayan amatör telsiz projesidir.

## TAMESH ağına katılın

- Meshtastic: **CH-TA1FM (CH2)**
- APRS köprü çağrı işareti: **TA1FM-12**
- Telegram: [TAMESH grubuna katılın](https://t.me/+82dIIwXkzi9hZGRk)

Kanal ile Telegram grubu arasında mesajlar karşılıklı aktarılabilir. Özel bilgi paylaşmayın ve amatör telsiz ağ kurallarına uyun.

## Kullanım kılavuzu

- [Son kullanıcı kılavuzu – GitHub üzerinden okuyun](docs/Son_Kullanici_Kilavuzu.md)
- [Son kullanıcı kılavuzu – PDF (BETA8; temel komutlar geçerli)](docs/Son_Kullanici_Kilavuzu.pdf)

## Bilgi komutları

CH-TA1FM kanalına aşağıdaki komutları normal metin mesajı olarak gönderin:

| Komut | Açıklama |
|---|---|
| `/bot ping` | Bağlantı, RSSI, SNR ve hop bilgisi |
| `/bot hava 59` | Tekirdağ hava durumu |
| `/bot yarin 34` | İstanbul için yarının hava tahmini |
| `/bot piyasa` | Döviz, altın ve gümüş bilgileri |
| `/bot deprem` | Türkiye ve yakın çevresindeki son depremler |
| `/bot haber` | Haber başlıkları (servis açıksa) |
| `/bot sistem` | Sürüm ve çalışma durumu |
| `/bot yardim` | Yardım menüsü |

TAMESH ağında bilgi komutu ön eki `/bot` olarak ayarlanmıştır. Diğer kurulumlarda yönetici tarafından değiştirilebilir. İller plaka kodu veya ad ile sorgulanabilir.

## Mesajlaşma örnekleri

| Nereden | Nereye | Gönderilecek mesaj |
|---|---|---|
| Meshtastic CH2 | Telegram TAMESH | `Herkese selam 73` |
| Telegram TAMESH | Meshtastic CH2 | `Herkese selam 73` |
| Meshtastic CH2 | APRS TA1FM-9 | `/aprs TA1FM-9 Merhaba 73` |
| APRS | Meshtastic CH2 | Alıcı: `TA1FM-12`, mesaj: `CH2 Merhaba 73` |
| Ayrı APRS Telegram botu | Meshtastic CH2 | `/aprs TA1FM-12 CH2 Merhaba 73` |

Köprülerin ve ilgili kanal izinlerinin açık olması gerekir. Telegram komut modu etkinse normal sohbet yerine `/mesh Mesaj` kullanılır. TAMESH grubunda `/bot` veya `/aprs` yazmak doğrudan bilgi sorgusu veya APRS komutu çalıştırmaz. Ayrı APRS Telegram botuna erişim ayrıca yetkilendirilir.

## Özellikler

- Open-Meteo hava tahminleri, AFAD deprem bilgileri, TCMB ve Gold-API piyasa verileri, RSS haber başlıkları.
- İsteğe bağlı otomatik hava/deprem yayınları ve zamanlanmış kanal mesajları.
- APRS-IS köprüsü, isteğe bağlı ACK ve özgün kanal/DM yönlendirmesi.
- Telegram grup köprüsü; iki yön bağımsız açılıp kapatılabilir.
- İsteğe bağlı MEDPOV nöbetçi eczane sorguları (API anahtarı gerekli; il/ilçe, kaynak ve tarih).
- İsteğe bağlı AI bilgi sorguları (HA AI Task), izinli kanal/düğüm ayarları ve kota.
- TX kuyruğu, kullanıcı süre koruması, tekrar/döngü önleme, loglar ve ayar yedeği.

## Kurulum notları

Home Assistant OS üzerinde yerel eklenti olarak çalışır. BETA9 paketinde aarch64 ve amd64 mimarileri belirtilmiştir. Mevcut [Meshtastic UI HA](https://github.com/Daring-Designs/meshtastic-ui-ha) entegrasyonunun v1.2.0-rc.1 veya uyumlu sürümü kullanılır. Paket içindeki README yönetici kurulum ve güncelleme adımlarını içerir.

**Yeni kurulum:** BETA9 varsayılan ön eki `/bot` olarak kullanır; mevcut kurulumların kayıtlı ön eki korunur. Kendi Telegram bot token'ınızı ve grup ID'nizi, APRS çağrı işaretinizi ve gerekli erişim bilgilerini kullanın. Bunları herkese açık depoya yüklemeyin.

## Home Assistant mağazası üzerinden kurulum

**Dağıtım durumu:** Bu dal AI test eklentisi içindir. Mevcut test eklentisinde 1.0.0-beta19 sürümünü güncelleyin; ana dalın eklentisi ayrı kalır. Canlı HAOS/RF testi ayrıca gereklidir.

Kurulum adımları:

1. Home Assistant → Ayarlar → Uygulamalar/Eklentiler → Mağaza → Depolar bölümünü açın.
2. Bu test dalına ait mevcut depo kaydını kullanın (ana dalı veya ikinci bir eklentiyi kurmanız gerekmez).
3. Mevcut TA1FM MeshBot Test eklentisini güncelleyin ve başlatın.
4. Web UI üzerinden kanal ve komut ön eki ayarlarını yapın. TAMESH için ön ek `/bot` olmalıdır.

Yerel eklentiden geçişte önce HA ve panel ayar yedeği alın. Yerel kurulum ile depo kurulumu ayrı örnekler olabilir; eskisini durdurun, iki botu aynı anda çalıştırmayın. BETA9 tam JSON ayar yedeği Telegram token'ı ve APRS passcode'u içerir; dosya şifrelenmemiştir, özel saklayın ve GitHub'a yüklemeyin. BETA8 yedeğinde eksik olan bilgiler kayıtlıysa korunur; aksi halde ilgili köprü kapalı yüklenir. Eski eklentiyi test tamamlanmadan kaldırmayın.

## Sürüm durumu

Güncel test sürümü: **1.0.0-beta19**. Değişiklikler: [CHANGELOG](ta1fm_meshbot/CHANGELOG.md).

Sürüm numarası sadece `ta1fm_meshbot/version.py` içindeki `RELEASE` değerinden yönetilir. `python ta1fm_meshbot/package.py --sync-only` ile HA manifestleri ve README dosyaları güncellenir; `--check` ile doğrulanır.

BETA10: İsteğe bağlı AFAD deprem objeleri, ayarlanabilir süre, tekrar aralığı, büyüklük, bölge ve kalıcı Kill Object takibi. Yeni özellik varsayılan kapalı; canlı HAOS/APRS-IS testi bekleniyor.

BETA9.1: yardım mesajı düzenlendi; hava ve yarin için il plakası gösterimi, ayrı plaka notu kaldırıldı. Haber servisi açıksa haber komutu listelenir.

BETA9: emojili AFAD bildirimi (derinlik, ölçüm türü, saniyeli Türkiye saati; MeshBot etiketi yok), tam ayar yedeği, eski yedek uyumu ve varsayılan `/bot`. Yerel testler başarılı; HAOS otomatik güncellemesi kullanıcı tarafından doğrulandı.

BETA8: Telegram ↔ Meshtastic iki yönlü canlı test, kullanıcı tarafından başarıyla doğrulanmıştır. APRS köprüsü önceki canlı testlerde çalışmıştır; BETA8 ACK değişiklikleri ve uzun süreli kararlılık için testler devam etmektedir. Bu bir beta sürümdür. Deprem servisi erken uyarı sistemi değildir; RF teslimi garanti edilmez.

**TA1FM · 73!**

