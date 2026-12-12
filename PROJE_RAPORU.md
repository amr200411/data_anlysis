# Akıllı Lojistik, Ticaret ve Finansal Analiz Yönetim Platformu — Proje Raporu

## 1. Problem

Mersin limanı üzerinden Suriye'ye mal taşıyan bir lojistik/ticaret şirketi; müşteri borçlarını Excel'de,
sevkiyatları ayrı bir programda, kasayı ise defterde takip etmektedir. Bu dağınıklık şu sorunlara yol açar:

- Hangi müşterinin ne kadar borçlu olduğu, kısmi ödemelerin hangi faturaya ait olduğu belirsizdir.
- Bir sevkiyatın gerçek kârı (tedarikçi faturaları + koridor masrafları + finansman ücreti) hesaplanamaz.
- Çoklu para birimi (USD, TRY, EUR, SYP) ve farklı ödeme yöntemleri (havale, nakit, hawala, çek, altın) kasayı izlenemez hâle getirir.
- Finansal veriler korunmasızdır: yetkisiz erişim, kayıt değiştirme ve izsiz işlem riski vardır.

Mevcut "Güvenli Fatura Takip" ve "Güvenli Bütçe Planlama" konularından farkı: bu platform yalnızca fatura veya
bütçe değil; **sevkiyat, ticaret, müşteri/tedarikçi/finansör cari hesapları, kasa, kredi ve analitiği tek sistemde**
birleştirir ve her finansal işlemi sevkiyata, müşteriye ve tedarikçiye bağlar.

## 2. Çözüm ve modüller

| Modül | İçerik |
|---|---|
| Müşteri & Tedarikçiler | Taraf kaydı (müşteri/tedarikçi/finansör), tahsilat politikası, kredi limiti, yürüyen bakiyeli cari ekstre |
| Sevkiyatlar | Çıkış → Deniz → Mersin → Gümrük → Sınır geçişi → Teslim (6 aşama), aşamaya bağlı masraflar, sevkiyat kâr/zararı, nakit bağlanma süresi |
| Faturalar & Alacaklar | Çoklu para birimi + otomatik kur, vade, yaşlandırma (1-30/31-60/61-90/90+), takip listesi |
| Ödemeler | Kısmi/tam/fazla ödeme; **FIFO otomatik dağıtım**; fazla ödeme avans olarak kalır ve sonraki faturaya otomatik uygulanır |
| Kasa | Bakiye, giriş/çıkış, yönteme ve para birimine göre dağılım, hareket listesi |
| Krediler | Sevkiyata bağlı finansman, ücret, geri ödeme, gecikme, altın teminatı |
| Raporlar | Varış şehrine göre kâr, aşamaya göre masraf, tedarikçi performansı, kur riski, aylık finansman, ödeme davranışı, tutarlılık kontrolleri, CSV dışa aktarım |
| Yapay Zekâ | Olağandışı işlem tespiti, nakit akışı tahmini, uyarılar, Türkçe/Arapça sade dil özeti |

## 3. Mimari

```
Tarayıcı (Next.js/React, Recharts)  ──/api proxy (aynı köken)──►  FastAPI
                                                                   ├─ security.py  (JWT, bcrypt, RBAC, rate-limit, audit)
                                                                   ├─ services/finance.py   (muhasebe çekirdeği)
                                                                   ├─ services/analytics.py (raporlar)
                                                                   ├─ services/ai.py        (anomali, tahmin, özet)
                                                                   └─ SQLAlchemy ──► SQLite / PostgreSQL
```

Veritabanı, Excel'deki normalize tablolarla birebir uyumludur: `parties, shipments, shipment_events, sale_invoices,
purchases, shipment_expenses, loans, payments, payment_allocations, fx_rates` + güvenlik tabloları
`users, revoked_tokens, audit_log`. Özet sayfalar saklanmaz, her istekte kaynak tablolardan hesaplanır
(tek doğruluk kaynağı).

## 4. Güvenlik tasarımı (STRIDE'a göre)

| STRIDE | Tehdit | Önlem |
|---|---|---|
| **S**poofing | Parola tahmini, çalınan oturum | bcrypt(12), güçlü parola politikası, 5 hatalı denemede 15 dk kilit, IP başına 10 istek/dk, kullanıcı keşfini önleyen genel hata mesajı ve sabit süreli doğrulama |
| **T**ampering | Token veya veri değiştirme | HS256 imzalı JWT (exp/iss/aud/jti zorunlu, `alg=none` reddi), Pydantic ile katı girdi doğrulama (`extra=forbid`), veritabanı CHECK kısıtları (tutar > 0), parametreli ORM sorguları (SQL enjeksiyonu) |
| **R**epudiation | "Bu işlemi ben yapmadım" | Tüm giriş/çıkış, başarısız denemeler, oluşturma/güncelleme/dışa aktarma işlemleri kullanıcı ve IP ile denetim kaydında |
| **I**nformation disclosure | Veri sızıntısı | Rol tabanlı erişim, iç hata ayrıntılarının gizlenmesi, `Cache-Control: no-store`, AI analizlerinin yerel çalışması (veri dışarı gönderilmez), gizli anahtarın koddan ayrı tutulması, CSV formül enjeksiyonu koruması |
| **D**enial of service | Aşırı istek | Giriş hız sınırı, 1 MB istek boyutu sınırı, sayfalama/limit parametrelerinin sınırlandırılması |
| **E**levation of privilege | Yetkisiz işlem | Her uç noktada rol kontrolü (admin / accountant / viewer), yöneticinin kendi yetkisini kaldıramaması, toplu atama (mass assignment) koruması |

Tarayıcı tarafı: token **HttpOnly + SameSite=Strict** çerezde (XSS ile okunamaz), CSRF için zorunlu
`X-Requested-With` başlığı, Content-Security-Policy, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`.

## 5. Yapay zekâ / analitik yöntemleri

- **Anomali tespiti:** Masraflar kategori içinde, ödemeler taraf içinde log-ölçekli *robust z-skoru*
  (medyan + MAD, eşik 3,5) ile değerlendirilir. Ek kurallar: 7 gün içinde aynı tutarlı mükerrer ödeme,
  ≥ 50.000 $ nakit çıkışı, piyasa kurundan %3'ten fazla sapan fatura kuru, marjı −%15'in altındaki sevkiyatlar.
- **Nakit akışı tahmini:** Son 6 tamamlanmış ayın giriş/çıkışına doğrusal regresyon (ortalamaya doğru yumuşatılmış)
  + vadesi gelen kredi taksitleri; ayrıca vadesi gelen alacaklar ve tarihsel tahsilat oranıyla beklenen tahsilat.
- **Uyarılar:** geciken fatura, vadesi geçen/yaklaşan kredi, kredi limiti aşımı, 21 günden uzun aynı aşamada kalan sevkiyat, dağıtılmamış tahsilat.
- **Özet:** Göstergelerden Türkçe veya Arapça sade dilde durum özeti ve önerilen aksiyonlar üretilir.

Bu yöntemler açıklanabilirdir (her uyarının nedeni gösterilir) ve harici bir modele veri göndermez.

## 6. Doğrulama

- 24 otomatik test (16 güvenlik + 8 muhasebe): `python -m pytest -q`
- Sistem, Excel'deki tüm ana toplamları kuruşu kuruşuna yeniden üretir: toplam fatura 4.426.625,10 $,
  tahsilat 2.005.409,36 $, açık alacak 2.421.215,74 $, brüt kâr 1.445.534,22 $, açık kredi 1.128.691,69 $,
  34 tarafın bakiyeleri ve 1.121 ekstre satırı.
- Fikir dosyasındaki örnek (2.000 + 6.000 + 10.000 = 18.000 $; 15.000 $ ödendi → 3.000 $ kalan) test olarak yazılmıştır.

## 7. Geliştirme önerileri

İki aşamalı onay (büyük nakit çıkışları için), TOTP ile iki faktörlü giriş, veritabanı düzeyinde şifreleme,
çok şirketli (multi-tenant) yapı, mobil arayüz.
