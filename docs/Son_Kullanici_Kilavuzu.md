# TA1FM MeshBot
## Son kullanıcı kılavuzu • V1.0.0 BETA9

Meshtastic, Telegram ve APRS arasında mesajlaşma ve bilgi sorgulama. Bu kılavuz, TA1FM sistemini kullanacak kişiler içindir; herhangi bir bot kurmanız gerekmez.

### 1. Meshtastic üzerinden bilgi almak
(NOT: CH0 TAMESH - CH1 TEKİRDAĞ - CH2 TEST , KANALLARIDIR)

Meshtastic uygulamasında **CH-TA1FM (CH2)** kanalını açın. Aşağıdaki komutlardan birini normal kanal mesajı olarak gönderin. Komutun başındaki `/` işaretini unutmayın.

| Gönderilecek mesaj | Ne işe yarar? |
|---|---|
| `/bot ping` | Bot aktif mi? RSSI, SNR ve hop bilgisi |
| `/bot hava 59` | Tekirdağ güncel hava durumu |
| `/bot hava İstanbul` | İstanbul güncel hava durumu |
| `/bot hava` | Sistemde seçili varsayılan ilin hava durumu |
| `/bot yarin 06` | Ankara için yarının hava tahmini |
| `/bot yarin` | Varsayılan il için yarın tahmini |
| `/bot piyasa` | Döviz, gram/ons altın ve gram gümüş bilgileri |
| `/bot deprem` | Türkiye ve yakın çevredeki son deprem kayıtları |
| `/bot haber` | Son haber başlıkları (servis açıksa) |
| `/bot sistem` | Bot sürümü ve çalışma durumu |
| `/bot yardim` | Kullanılabilir bilgi komutları |

81 ilin plaka kodunu (01–81) veya il adını kullanabilirsiniz. Örneğin `/bot hava 35` İzmir, `/bot yarin Bursa` Bursa içindir. Cevap, sistem ayarına göre kanala veya özel mesaj olarak gelir. Özel sorgu ancak izin verildiyse kullanılabilir.

### 2. Meshtastic ↔ Telegram sohbeti
**Meshtastic → Telegram:** CH-TA1FM kanalına `Herkese iyi akşamlar, 73!` yazın. Mesaj TAMESH Telegram grubunda gönderen adıyla görünür.

**Telegram → Meshtastic:** TAMESH grubuna aşağıdaki davet bağlantısından katılın. Gruba `Telegram üzerinden herkese selam!` yazın. Mesaj CH2 kanalına aşağıdaki gibi ulaşır:

**TAMESH Telegram grup bağlantısı:** [https://t.me/+82dIIwXkzi9hZGRk](https://t.me/+82dIIwXkzi9hZGRk)

> MeshBot | Telegram  
> Kimden: @kullanici  
> Telegram üzerinden herkese selam!

Normal mesaj modu açıksa komut gerekmez. Yönetici yalnızca komut modunu seçmişse `/mesh Herkese selam!` kullanılır. Telegram'dan `/bot` veya `/aprs` yazmak MeshBot sorgusu çalıştırmaz. Sadece kısa metinler aktarılır; fotoğraf, ses, video ve özel Mesh mesajları köprülenmez.

---
## APRS ve diğer haberleşme yolları

### 3. Meshtastic → APRS istasyonuna mesaj
CH-TA1FM (CH2) kanalına aşağıdaki biçimde yazın. Hedef çağrı işaretini ulaşmak istediğiniz istasyona göre değiştirin.

`/aprs TA1FM-9 Merhaba 73`

Bu örnekte mesaj APRS-IS üzerinden TA1FM-9 istasyonuna gönderilir. MeshBot gönderim bildirimi verir. ACK özelliği açıksa ve hedef ACK gönderirse, teslim onayı sorgunun geldiği kanala (veya özgün özel sohbete) döner. ACK gelmemesi tek başına başarısızlık anlamına gelmez.

### 4. APRS → Meshtastic / Telegram
APRS mesajlaşma uygulamanızda alıcı ve mesaj alanlarını aşağıdaki gibi doldurun:

| Alan | Girilecek değer |
|---|---|
| Alıcı (To) | `TA1FM-12` |
| Mesaj | `CH2 APRS uzerinden selam 73` |

Mesaj CH-TA1FM kanalında `MeshBot | APRS` başlığı ve gönderen çağrı işareti ile yayınlanır. MeshBot kanal cevaplarının Telegram'a aktarımı açıksa TAMESH grubunda da görünür. APRS'ten Mesh kullanıcısına özel yönlendirme yoktur; bu mesaj kanalın tamamına gider. Başka kanal ancak yönetici izin verdiyse kullanılabilir.

### 5. Ayrı APRS Telegram botu üzerinden mesaj
TA1FM APRS Telegram/QSL botuna erişiminiz varsa aşağıdaki komutları o botun sohbetinde kullanın. Bunlar TAMESH grup komutları değildir.

| Gönderilecek komut | Hedef |
|---|---|
| `/aprs TA1FM-9 Merhaba 73` | APRS istasyonu TA1FM-9 |
| `/aprs TA1FM-12 CH2 Herkese selam` | Meshtastic CH2 (APRS köprüsü üzerinden) |

Bu yolun çalışması için ayrı APRS botunda ve MeshBot APRS köprüsünde gerekli erişim izinleri açık olmalıdır.

### 6. Kullanım kuralları ve cevap gelmezse
- Arka arkaya sorgu göndermeyin. Varsayılan Mesh sorgu ve Telegram kullanıcı koruması 30 saniyedir; yoğunlukta cevap gecikebilir.
- Doğru kanalda olduğunuzu kontrol edin. CH2 kanal sırası cihazınızda farklı olabilir; CH-TA1FM ağını kullanın.
- Mesajları kısa tutun: APRS başlık dahil 67 ASCII karakter, Telegram → Mesh başlık dahil 200 UTF-8 bayt. Türkçe karakterler birden fazla bayt olabilir; uzun mesajlar reddedilebilir.
- Köprülenen kanal ve grup mesajları iki taraftaki katılımcılar tarafından okunabilir. Özel bilgi, parola veya kişisel veri göndermeyin. Amatör telsiz ağ kurallarına uyun.
- Hava ve piyasa bilgileri bilgilendirme amaçlıdır. Otomatik deprem bildirimi erken uyarı hizmeti değildir. Otomatik hava, deprem ve planlı mesajlar yönetici açtıysa kanalda kendiliğinden görünür.

Yanıt gelmezse önce `/bot ping` ile botu kontrol edin, yeterince bekleyin ve gerekiyorsa sistem yöneticisine bildirin. Her özellik, kanal ve köprü yönetici tarafından açılıp kapatılabilir.

**TA1FM • MeshBot Home Assistant Edition • BETA9**  
Örnekler mevcut CH-TA1FM / TAMESH / TA1FM-12 düzenine göre hazırlanmıştır.

### BETA9 otomatik deprem bildirimi

Yönetici deprem bildirimlerini açtıysa AFAD kayıtları, seçili eşik ve kanallar üzerinden aşağıdaki örnek biçimde gelir. Telegram aktarımı açıksa aynı içerik gruba da gönderilir. Bu bir örnek, gerçek zamanlı deprem uyarısı değildir.

```text
🚨 AFAD DEPREM
📍 Merkez (Bolu)
📈 Büyüklük: 4.3 (ML)
⬇️ Derinlik: 7 km
🕒 Saat: 08:01:58
```

`/bot deprem` komutunun kısa liste biçimi değişmemiştir.
