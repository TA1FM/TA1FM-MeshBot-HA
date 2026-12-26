# TA1FM MeshBot – Home Assistant Edition V1.0.0 BETA19

Güncel test sürümü: 1.0.0-beta19. Ayrıntılar için CHANGELOG.md dosyasına bakın. Panel ve HA bağlantı durumları ayrı gösterilir; son başarılı veri zamanı izlenebilir.

Mevcut AI test eklentisi üzerine güncelleme. Mevcut Daring-Designs Meshtastic UI v1.2.0-rc.1 veya uyumlu sonraki sürüm üzerinden HA olayları/eylemleri ile çalışır; ikinci radyo bağlantısı açmaz. SUPERVISOR_TOKEN otomatik sağlanır.

## Mevcut test eklentisini yükseltme (HAOS, aarch64 / amd64)
GitHub mağazasından yükleyenler, HA mağazasından güncellemeyi doğrudan uygulayabilir; aşağıdaki ZIP yöntemi yerel kurulum içindir.
1. HA yedeği alın. Eski eklentiyi durdurun; kaldırmayın. Eski ZIP'i geri dönüş için saklayın.
2. ZIP içindeki `ta1fm_meshbot` klasörünün dosyalarını mevcut yerel test eklentisinin `/addons/` altındaki dizinine üzerine yazın. Mevcut test slug değeri (`ta1fm_meshbot_beta11_test`) korunmalıdır; yeni slug oluşturmayın. `/data/settings.json` eklentinin kalıcı verisidir; dosya aktarımı bu dizine yapılmaz.
3. HA uygulama/eklenti mağazasında sağ üst menüden güncellemeleri kontrol edin/yeniden yükleyin. Mevcut TA1FM MeshBot Test uygulamasında 1.0.0-beta19 güncellemesini uygulayın ve başlatın. Tarayıcıda paneli yenileyin.
4. Ayarların korunduğunu doğrulayın: CH2 (CH-TA1FM ise), yalnızca kanal, geldiği kanal/özel mesaj, MQTT RX tercihi mevcut ayara göre; varsayılan kapalı. Yeni kurulum varsayılanı da CH2 ve kanal cevabıdır. BETA1 PING TEST otomasyonu kapalı kalmalıdır. Otomatik deprem bildirimi varsayılan kapalıdır.
5. Komutları sırayla test edin; aynı kullanıcı için varsayılan 30 sn ara bırakın. Diğer kanallardan gelen sorgulara cevap verilmemelidir.

## Komutlar
- `/bot ping` – PONG, sorgu paketinin RSSI, SNR ve hop sayısı (son RF atlamasının sinyal değerleri; yoksa N/A).
- `/bot hava 59`, `/bot yarin 59` – 81 il merkezi; il adı da kullanılabilir. Open-Meteo model tahmini. Hava cevabı Türkiye saatinde rapor zamanı, sıcaklık, hissedilen, nem, deniz seviyesi basıncı, bulutluluk, rüzgâr hızı/Türkçe yönü ve önceki API aralığındaki toplam yağışı gösterir. Yağış son bot raporundan beri ölçüm değildir. Eksik değer YOK; rüzgâr komutu kaldırıldı.
- `/bot piyasa` – seçilebilir USD/EUR/GBP gösterge satış kurları, gram altın ve gram gümüş yaklaşık TL hesabı, ons altın USD. TCMB günlük kuru ve Gold-API spot fiyatı kullanılır; kuyumcu/banka alış-satış fiyatı değildir. Kaynak tarihleri cevapta yer alır. Gold-API tarih sırası altın/gümüş (seçili kalemlere göre); 72 saatten eski metal verileri ve 7 günden eski TCMB kuru kullanılmaz. Hafta sonu ve tatilde son yayın tarihi görünebilir. Eksik fiyatlar YOK; önbellek 5 dk.
- `/bot deprem` – AFAD son depremler, varsayılan minimum büyüklük 2.5 (ayarlanabilir alt sınır 2.0), en fazla 3 kayıt, yaklaşık coğrafi kutu 34–43.5°K / 24–47°D (Türkiye ve çevresi; tüm komşu ülkelerin tamamı değil). AFAD UTC zamanları Türkiye saatine çevrilir. Önbellek 60 sn. AFAD kataloğunda yer alan olaylarla sınırlıdır.
- `/bot sistem`, `/bot yardim`.
- `/bot saat` kaldırıldı; 5gun/gunes eklenmedi.

## Panel
Panel: Genel, Hava, Deprem ve Piyasa ayrı bölümlerde, TX kuyruğu ve loglar ayrı kartlarda. Panel sürümü Python VERSION değerinden gelir; HTML önbelleği kapalı. Otomatik deprem bildirimi hariç bot cevapları MeshBot başlığı ile başlar ve alanlar ayrı satırlardadır. Depremde konum 35 baytla sabit kesilmez; 200 UTF-8 bayt sınırı için yalnızca gerektiğinde konumlar açık üç nokta ile kısaltılır; her kaydın tarih ve büyüklüğü korunur.
TX geri sayımı, bekleyen ve işlenen sorgular, kuyruk temizleme, atlama nedenleri, servis/kalem seçimleri, JSON ayar yedeği ve geri yükleme. Tam JSON yedek son kaydedilmiş ayarları, APRS passcode ve Telegram token dahil içerir; şifrelenmemiştir. Güvenli saklayın, GitHub’a yüklemeyin. Eski yedekte eksik erişim bilgisi varsa kayıtlı bilgi korunur; yoksa ilgili köprü kapalı yüklenir ve uyarı gösterilir. Loglar ve sayaçlar dahil değildir. Değişen ayarların kaydı ve kuyruk temizliği bekleyen sorguları iptal eder; değişikliksiz kayıt kuyruğu korur, başlamış TX geri alınamaz. 12 bekleyen sorgu + 1 işlenen sorgu, 120 sn maksimum yaş, 200 UTF-8 bayt sınırı. TX sayacı HA eylemi başarısını sayar, RF teslim garantisi değildir.

## İsteğe bağlı otomatik deprem bildirimi

BETA9: 🚨 AFAD DEPREM başlığı, konum, büyüklük ve tür, derinlik ve Türkiye saati (SS:dd:ss); MeshBot etiketi eklenmez. Sorgu listesinin kısa biçimi korunur. Eksik derinlik YOK, eksik ölçüm türü gösterilmez.
Varsayılan kapalı, eşik M4.5 (ayarlanabilir alt sınır M2.0), kanal 2 (izinli kanallar içinde olmalı). Tek radyo varsa radyo ID boş bırakılır; çok radyolu kurulumda config_entry_id girilmelidir. İlk başarılı kontrolde eski olaylar kaydedilir ve yayınlanmaz; sonradan yeni ve 10 dk içinde gerçekleşmiş olaylar aynı TX kuyruğuna alınır. Yeniden başlatma veya bildirimle ilgili ayarlar değiştiğinde yeniden başlangıç yapılır, eski bildirimler tekrar gönderilmez. Bağlantı/API kesintisi veya kuyruk doluluğu bildirimlerin kaçmasına yol açabilir. Bu sistem erken uyarı veya güvenlik amaçlı kullanılmaz. Kanal kimlikleri doğrulanmış kabul edilmez; ev kontrolü veya özel bilgi sunulmaz. TX aralığı mevzuat/duty-cycle uyumluluğunu garanti etmez.

## Otomatik hava raporu (BETA4)
Varsayılan kapalı; il plakası 59, 60 dk, CH2. Plaka 01–81, aralık 1–1440 dk. Normal kullanımda 30–60 dk önerilir; 1 dk kısa test içindir. Seçilen kanal botun izinli kanallarından biri olmalı; hava servisi açık olmalı. Tek radyo varsa radyo ID boş bırakılır. İlk rapor seçilen aralık dolunca kuyruğa alınır; normal ayar kaydı ve kuyruk temizliği süreyi korur; yeniden başlatma, otomatik hava tekrar etkinleştirme veya aralık değişikliği süreyi baştan başlatır. Raporlar kanal mesajıdır, özel mesaj cevap ayarından bağımsızdır. Ortak TX koruması ve 200 bayt sınırı geçerlidir. Bağlantı yoksa, kuyruk doluysa veya API başarısızsa bu periyot atlanır, geçmiş raporlar birikmez. Panelde sonraki planlanan rapora kalan süre gösterilir. Ayarlar JSON yedeğine dahildir. Her iki deprem eşiği en az 2.0 olmalıdır; eski 0–2 arası sorgu eşiği açılışta 2.0'a yükseltilir. BETA3'e dönüşte özellikle bildirim eşiği 2.5 altına indirildiyse BETA3 yedeğini geri yükleyin.

## Kaynaklar
- https://github.com/Daring-Designs/meshtastic-ui-ha/tree/v1.2.0-rc.1
- https://open-meteo.com/en/docs
- https://deprem.afad.gov.tr/event-service
- https://www.tcmb.gov.tr/kurlar/today.xml
- https://gold-api.com/faqs

## MQTT
Botun cevapları geldiği kanal üzerinden veya seçilen özel mesaj yöntemiyle gönderilir; bağımsız MQTT yayıncısı yoktur. CH0 dahil yalnızca izin verilen kanallar kullanılır. MQTT aktarımı mevcut radyo ve kanal Uplink ayarlarına bağlıdır; HA gönderim başarısı MQTT teslimini kanıtlamaz. RX logunda MQTT veya RF/yerel kaynak görünür. Özel kanaldaki cevaplar CH0'a kopyalanmaz.

## Test durumu
BETA9: yerel Python/JavaScript sözdizimi, tam/eksik yedek dönüşü, AFAD örnek verisi, mesaj boyutu ve köprüye aktarım testleri. Canlı HAOS, API ve RF teslimi ayrıca doğrulanmalıdır.

## Çoklu TX kanalları
Hava raporu ve deprem bildirimi alanlarına `0,1,2` gibi bir liste yazılabilir. Eski tek kanal sayıları otomatik metne çevrilir. Sıra korunur, tekrarlar ayıklanır; bütün hedefler genel izinli kanallar içinde olmalıdır. Her kanal ortak TX kuyruğunda ayrı iş oluşturur. Kuyruk dolu veya 120 sn yaş sınırı aşılırsa kalan işler atlanabilir; loga yazılır. Normal sorgular sadece geldiği kanala veya özel mesaj olarak cevaplanır.

## Haber
Varsayılan kapalı. `/bot haber` açıkken seçilen TRT Haber veya NTV RSS akışından en fazla iki başlık, tarihe göre sıralı olarak gösterilir. İkincisi sığmazsa yalnızca ilk başlık gönderilir. Tek başlık aşırı uzunsa kısaltılır. Kaynak, başlık sayısı ve 1–60 dk önbellek ayarlanabilir. Otomatik yayın yoktur.

## Zamanlanmış mesajlar
Varsayılan kapalı. En fazla 20 mesaj; her biri için etkinlik, saat (Türkiye), haftanın günleri, metin, TX kanalları ve gerekirse radyo ID. Başlık dahil 200 bayt. Aynı mesaj ID/gün için deneme kaydı `/data/schedule_done.json` dosyasında, kuyruğa almadan önce saklanır; yeniden başlatma tekrar yayın oluşturmaz. Kaçırılmış saatler telafi edilmez. Bağlantı/kuyruk/yeniden başlatma nedeniyle yayın kaçabilir; kesin teslim garantisi yoktur. Ayar yedeği planları içerir ancak gönderim geçmişini içermez.

## Sürüm oluşturma
Yalnızca `version.py` içindeki RELEASE değerini değiştirin. `python package.py` manifestleri ve README dosyalarını senkronize eder, ardından ZIP üretir. Yalnızca senkronizasyon için `python package.py --sync-only`, kontrol için `python package.py --check` kullanın. HA sürümü, mağaza/panel ve depo adları, README ve ZIP adı bu değerden üretilir. Panel HTML, API, log ve /bot sistem aynı Python VERSION değerini kullanır. Geçmiş sürüm notları ve kalıcı test slug değeri değiştirilmez.

## BETA7 – APRS köprüsü
Varsayılan kapalı; boşta olan kendi çağrı işaretiniz/SSID ve APRS-IS passcode girin. Ayrı TCP bağlantısı, varsayılan euro.aprs2.net:14580. Diğer APRS botuna dokunmaz. APRS-IS login doğrulaması olmadan TX yok. Passcode açık TCP ile sunucuya gider; yerel ayarlarda saklanır, panel durumunda gösterilmez; tam JSON yedeğine dahildir. İlk testte yalnızca kendi çağrılarınızı izinli listeye yazın ve özel CH2'yi seçin. Çağrı listesi kriptografik doğrulama değildir. Genel erişim kayıt gerektirmez. `/aprs HEDEF Mesaj` Mesh üzerinden gönderir (ASCII dönüşümü, başlık dahil 67 karakter; uzun metin reddedilir). APRS tarafından köprü çağrısına `CH2 Merhaba` gönderilir; sadece izinli kanala yayınlanır. Normal APRS cevaplarını Mesh'e özel olarak yönlendirme yoktur. ACK/REJ yalnızca gelen protokol cevabını bildirir; Mesh yayınında ACK başarılı HA eylemini gösterir, tüm radyoların teslim aldığını değil. Otomatik APRS yeniden deneme yok; kopuşta bekleyen ACK kayıtları silinir. Tekrar koruması çalışma süresince bellektedir. Genel kanal mesajları herkese açık olabilir. Kullanımın yerel mevzuata ve ağ kurallarına uygunluğunu doğrulayın.
Haber sorgusunda en fazla iki başlık, ikincisi sığmazsa bir tam başlık; tek başlık bile sığmazsa kısaltılır. Eski 3 ayarı 2'ye taşınır.

## APRS ACK yönlendirmesi
ACK kapalıyken Mesh → APRS mesajı numarasız gönderilir, ACK bekleniyor yazısı ve bekleyen ACK kaydı oluşturulmaz. ACK açıkken gelen ACK/REJ bildirimi özgün Mesh sorgusunun kanalına (DM ise gönderene özel) yönlendirilir; genel cevap ayarından bağımsızdır. ACK yoksa yalnızca logda teslim bilinmiyor bilgisi vardır, otomatik yeniden TX yoktur.

## Telegram kanal/grup köprüsü
Varsayılan kapalı; Mesh → Telegram ve Telegram → Mesh ayrı anahtarlar (ters yön varsayılan kapalı). BotFather üzerinden **ayrı** bot oluşturun, mevcut APRS Telegram botu tokenını kullanmayın. Botu gruba ekleyin ve grup ID'yi girin. Özel sohbet de kullanılabilir. Tüm grup metinlerini almak için BotFather /setprivacy Disable ardından botu gruptan çıkarıp yeniden ekleyin. Bot admin olmak zorunda değildir; mesaj gönderme izni gerekir. ID negatif olabilir; supergroup mesaj bağlantısında t.me/c/1234567890/123 ise ID -1001234567890. Basit grup için yeni botun getUpdates cevabındaki message.chat.id alanı kullanılabilir. Tokenı kimseyle paylaşmayın.
İlk test: CH2, sadece Mesh → Telegram, grup ID doğrula, başka Mesh cihazından test mesajı. Sonra Telegram → Mesh açın ve grupta kısa mesaj yazın. İsteğe göre sadece /mesh Mesaj komutunu aktarın. İzinli Telegram kullanıcı ID listesi boşsa seçilen sohbetin bütün gerçek kullanıcıları yetkilidir. Bot mesajları, anonim kanal adına gönderiler, korumalı içerik, medya ve eski güncellemeler RF'ye aktarılmaz. Özel Mesh DM Telegram'a gönderilmez. MeshBot'un başarıyla HA'ya gönderdiği kanal cevapları isteğe bağlı aktarılır; Telegram kaynaklı RF yankıları tekrar Telegram'a aktarılmaz. Ayrı RX ve TX kuyrukları sınırlıdır, Telegram RX eski mesajları başlatırken atlar, Telegram TX 429 retry_after'a uyar, belirsiz timeout durumunda çift mesajı önlemek için otomatik tekrar göndermez. Telegram → Mesh ortak LoRa TX kuyruğu ve 200 UTF-8 bayt sınırı kullanır; uzun metin reddedilir, bölünmez. HA TX başarısı RF teslim garantisi değildir. Telegram bot token yerel ayarlarda saklanır, panel durumunda gösterilmez; tam JSON yedeğine dahildir. Grup ve Mesh kullanıcılarına karşılıklı aktarımı bildirin; özel bilgi göndermeyin.
Telegram belgeleri: https://core.telegram.org/bots/api ve https://core.telegram.org/bots/features#privacy-mode


## APRS deprem objeleri (BETA10)

Panelde **APRS deprem objeleri** bölümünü açın. APRS bağlantısı doğrulanmış ve deprem servisi açık olmalıdır. Mesh → APRS mesaj çıkışının veya otomatik Mesh deprem bildiriminin açılması gerekmez. Varsayılan: kapalı, M3.0, 24 saat, 30 dakikada tekrar, 60 saniyede kontrol, 20 obje, Kill Object etkin. Bölge sınırları AFAD sorgusunun Türkiye ve yakın çevresi kutusu içinde daraltılabilir.

Objeler etkinleştirmeden sonraki AFAD olayları için üretilir; olay zamanı UTC olarak yorumlanır (mevcut AFAD işleyişi). Açıklamada AFAD, büyüklük, varsa derinlik, UTC saat ve sığdığı kadar yer adı bulunur. Obje ömrü deprem zamanından itibaren hesaplanır. Kayıt /data/quake_objects.json içinde korunur. APRS bağlantısı kesilirse bekleyen yayınlar süre dolmamışsa tekrar denenir; Kill paketleri özgün çağrı işareti tekrar bağlandığında gönderilir. Aynı olay tekrar aktif edilmez. APRS özelliğini kapatmadan veya çağrı işaretini değiştirmeden önce obje servisini kapatıp bekleyen objelerin pasifleştirilmesini bekleyin. Kill paketi alıcının geçmiş kayıtlarını silmez; aprs.fi harita görünümü kendi filtrelerine bağlıdır. Veri paylaşımı bilgilendirme amaçlıdır, resmi erken uyarı değildir.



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
