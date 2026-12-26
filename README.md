# Dedplay Kur'ân-ı Kerîm Çalışma

<img src="app/static/ikon.png" width="96" alt="ikon">

Merkezinde Kur'an-ı Kerîm'in olduğu, tüm meal, tefsir, hadis ve lügat çalışmalarına ulaşılabilen kişisel kaynak ve çalışma platformu (ticari olmayan proje).

## Ana gövde: yalın meal
Uygulama açılınca okunan metin **en yalın Türkçe meal**dir. Uzun açıklama gereken yerlerde numara vardır, numaraya dokununca dipnot açılır. Arapça aslı üstteki **ع Arapça** düğmesiyle açılıp kapanır (tercih hatırlanır). E-kitap (EPUB) da aynı meali verir; istenirse Arapça aslı eklenir.

### Türkçe ⇄ Osmanlıca
Başlıktaki **Türkçe ⇄ عثمانلیجه** düğmesi ana meali Osmanlıcaya çevirir (dipnotlar dahil). Osmanlıca metin Zahir'in **osmanlica-cevirici** servisinden gelir (Hayrat imlâsı):
- Değişmemiş ayetler: `mealler/zahir_osm.json` (mealin tamamı çeviriciden toplu geçirildi).
- Onaylanan/düzenlenen ayetler: uygulama Türkçe metni kendiliğinden çeviriciye gönderir (`OSM_CEVIRICI_URL`, varsayılan `http://host.docker.internal:8089`) ve sonucu saklar.
- Çeviricinin hataları denetlenip düzeltilir; düzeltilmiş Osmanlıca doğrudan `mealler/zahir_osm.json` içindedir.
E-Kitap'ta "Osmanlıca" seçilirse kitap Osmanlıca basılır (Amiri fontu gömülü).

## Bir ayete tıklayınca: çalışma paneli
Panelde ayetin Arapçası ve yalın meali (✎ ile düzenlenir), altında 5 bölüm:

| Bölüm | İçerik |
|---|---|
| **Kelime & Lügat** | Her kelimenin kökü, kalıbı ve i'râbı Türkçe terimlerle. Köke tıklayınca Lane lügat maddesi (Lisânü'l-Arab, Tâc, Kâmûs, Sıhâh derlemesi) ve kökün Kur'an'daki tüm geçişleri. Kıraat farkı varsa (8 rivayet) burada. |
| **Mealler** | "Herkes böyle mi anlamış?" Tüm mealler yan yana: ortak anlam, ayrışan kelime tercihleri (kaç meal hangisini seçmiş), parantez içi eklemeler, benzer çizgideki meal grupları, renkli vurgular. Türkçe, İngilizce, Arapça vb.; ~90 dilde 492 meal tek tıkla. |
| **Tefsir & İniş** | Üstte nerede indiği (Mekkî/Medenî), iniş sırası, sebeb-i nüzûl (Vâhidî + rivâyet tefsirleri). Altında en eskiden günümüze 123 tefsir; türe (rivâyet, dirâyet, lügat/i'râb, işârî, kıraat, modern) ve dile göre süzülür. |
| **Hadis** | Kütüb-i Sitte + Muvatta (Arapça, Türkçe, İngilizce; ~100 bin metin). Ayetin metnini içeren rivayetler otomatik bağlanır. |
| **Notlarım** | Ayet veya sure bazında etiketli notlar. Tüm notlar aranır, Markdown olarak dışa aktarılır. Tefsirden alıntıyla not alınabilir. |

Klavye: ↑ ↓ ayetler arası, Esc kapat. Arama kutusu: Arapça, Türkçe veya `68:4` gibi ayet numarası.

## Dinleme (▶ Dinle)
Başlıktaki **▶ Dinle** (okuma modunda da var) alttaki çalma çubuğunu açar. Okunan ayet vurgulanır, sayfa onu izler, sure bitince sonrakine besmeleyle geçilir.
- **Ne okunsun:** Arapça + Türkçe (her ayet önce tilavet sonra meal) · Yalnız Arapça · Yalnız Türkçe
- **Kâri:** 19 kâri arasından seçilir (Mürettel ve Mücevved). Seçim hatırlanır, değiştirilince kalınan ayetten sürer.
- Hız (0.75–1.5×), her ayeti 1/2/3/5 kez tekrar (ezber için), Boşluk tuşu oynat/duraklat, iPad kilit ekranından kumanda.
- Dinlerken bir ayete dokununca okuma oradan sürer.

Sesler sunucuda `veri/ses/` altında ayet ayet durur (`tilavet/<kâri>/SSSAAA.mp3`, `meal/SSSAAA.mp3`).
`KURAN_TILAVET` içindeki kâriler kurulumda arka planda tamamen iner; diğerleri **Ayarlar → Sesler**'den indirilir, inmemiş bir ayet çalınınca da o an indirilir.
Kaynak: everyayah.com ayet ayet kayıtları. **M** işaretli kâriler Kral Fahd Mushaf Basım Kompleksi (Mücemma) kayıtlarıdır, uygulamalarda serbest kullanıma açıktır; diğerleri kişisel kullanım içindir (bu proje ticari değildir).
Türkçe meal sesi `veri/ses/meal/` klasörüne konunca kendiliğinden kullanılır (henüz üretilmedi).

**Ahmet Deniz (Hamdi Döndüren meali):** Dinle → "Ne okunsun" listesinden seçilir; sure sure çalar, bitince sonraki sureye geçer, uzun surelerde kalınan saniye saklanır. Kaynak hasenat.net (ticari olmayan kişisel kullanım, kopyalama ve dağıtım serbest). Sunucudaki M4B'den bir kez bölünür:
`bash araclar/ahmet-deniz/bol.sh "/DATA/Media/Music/Sesli Kitap/Kuran turkce meal/Kuran Meali.m4b"` → `veri/ses/ahmetdeniz/001.m4a … 114.m4a`

**Türkçe meal, makine sesi (sure sure):** Kitap Okuma'nın ürettiği M4B aynı araçla bölünür: `bash araclar/ahmet-deniz/bol.sh "<M4B yolu>" zahir` → `veri/ses/zahir/`.
Bizim mealin sesi dinlenirken metin de akar: okunan ayet vurgulanır. Dinle çubuğundaki عربی / Türkçe / عثمانلی düğmeleriyle Arapça, Türkçe ve Osmanlıca ayrı ayrı ya da birlikte gösterilir (seçim hatırlanır). Ahmet Deniz başka bir meali okuduğu için onda yalnız Arapça metin akar (süre Arapça uzunluğuna göre paylaştırılır, yaklaşık). Ayet zamanları `veri/ses/<kaynak>/SSS.json` dosyasındaysa ({"1": 3.2, …}) ona göre, yoksa süre metnin uzunluğuna göre ayetlere paylaştırılarak (yaklaşık).

## Ezber (🧠 Ezber)
Sureleri Arapça tilavetle, tekrar ederek ezberlemek için. Yalnız Arapça metin ve tilavet; meal gizlenir.
- Sure, ayet uzunluğuna göre **gruplara** bölünür (kısa ayetlerde 4-5, uzunlarda 2-3, çok uzun ayet tek başına; istenirse sabit sayıda).
- Her **yeni grup 10 kez** okunur; bir **Mushaf sayfası** (Medine, 604 sayfa) bitince o sayfanın tamamı **pekiştirme** olarak 10 kez okunur (ör. Yâsîn: 1-12, 13-27, 28-40…). Gruplar sayfa sınırını aşmaz. İstenirse eski yöntem: her gruptan sonra önceki gruplarla birlikte.
- **Ayet ayet** yöntemi: 1. ayet 10 kez, 2. ayet 10 kez, 1–2 birlikte 10 kez, 3. ayet 10 kez, 1–3 birlikte 10 kez… (birlikte tekrar istenirse son 2/3/5 ayetle sınırlanır).
- ⚙ ile: başlangıç ayeti, grup uzunluğu, gruptaki en çok ayet, tekrar sayıları, birlikte tekrarın kapsamı (tüm gruplar / son 2-3-5 grup), tekrarlar arası bekleme. Ön izleme grupları ve tahmini süreyi gösterir.
- **👁 Metni gizle**: okunan grubun Arapçası bulanıklaşır, ayete dokununca görünür (kendini sınama).
- İlerleme her sure için cihazda saklanır; kapatıp açınca kaldığın adımdan sürer. ⏮ ⏭ adımlar arası, Boşluk oynat/duraklat.

## Öğren (🎓 Kuran Arapçası, dinleyerek)
Kuran'ı Arapçasından anlamak için, bebeklikten başlayan sırayla dinleyerek öğrenme. Her ders:
sesli açıklama, Kuran'da sık geçen 10-15 kelime (Arapça → Türkçe → Arapça), her cümle üç zamanda (geçmiş, şimdi, gelecek) ve sorularıyla,
kalıplar, bir Kuran kıssası sahnesi (karakterler ayrı seslerle) ve dersin sonunda gerçek ayetler: kelime kelime, kâri tilaveti, meal.
Ardından dersin kelimelerinin geçtiği başka kısa ayetler gelir (ders başına 8-12, her turda 6'sı; kelime, tilavet, meal).
Ezberdeki sureler (Fetih, Yasin 1-35 ve 69-83, Fecr-Nas; Yasin'in ezberlenmekte olan ortası da öncelikli; `araclar/ornekler.py` içinde `ezber`) öne alınır ve ilk turda çalar.
Ders sırası çocuğun dil edinme sırasını izler: 1) zamirler, "bu", temel isimler, 2) fiillerin her kişiyle üç zamanı, olumsuz, emir, ekler,
3) cümle bağlama (fe, ellezî, şart, lemmâ...), 4) ikil, çoğul, tamlama, sayılar, 5) kökler, fiil kalıpları, edilgen. Üretici betikler proje dışında
(araclar/ cekim_ekle.py, sirala.py, ornekler.py, pekistir.py); `ornekler` alanı mustafa0x/quran-morphology'den seçilir.
Her 10 dersin arkasında yeni kelimesiz bir **tekrar dersi** (`pekistirme`) var: o derslerin en sık kelimeleri, her dersten bir cümle ve kalıp, ilk kıssası ve ezberdeki örnek ayetleri.
Ders eklenip sıra kayınca kaldığın yer kaymaz: `durum.json` ders başlığını da tutar.
- Ders siz **✓ Öğrendim** diyene kadar sonsuz döner, her tur farklı karışır; sonraki turlarda önceki derslerden aralıklı tekrar gelir.
- Her tur sunucuda tek MP3 olur: kilit ekranında ve kulaklıkla kesintisiz çalar, kaldığı yerden sürer.
- **ع Yazıyı göster**: o an okunan kısmın harekeli Arapçası ve Türkçesi (isteğe bağlı; varsayılan kapalı).
- Dersler: `app/ogren/dersler.json`. Sesler: edge-tts (Arapça/Türkçe), ayet kelimeleri quran.com kelime sesleri, tilavet `OGREN_KARI` (varsayılan afasi, ezberle aynı kâri).

## iPhone'da kullanım
- Safari'de açıp **Paylaş → Ana Ekrana Ekle** ile uygulama gibi kullanılır.
- Telefonda alt çubuk: **Sureler · Dinle · Ezber · Arapça · Daha**. Sure listesi bir düğmeyle açılır, seçince kapanır (masaüstünde de).
- **Kilit ekranı ve kulaklık:** dinleme ve ezber ekran kilitliyken sürer; kulaklıkla/kilit ekranından oynat-duraklat, ileri-geri (ezberde adım atlar). Duraklatınca aynı yerden devam eder; uygulama kapatılıp açılınca da kaldığı ayet/adımdan sürer. Ezberdeki tekrar araları sessiz sesle yapılır (iOS kilit ekranında zamanlayıcıları durdurduğu için).
- Uygulama son açılan sureyle açılır.

## Kurulum (dedplay / ZimaOS)
1. ZimaOS → App Store → **Custom Install** → **Import** → bu depodaki `docker-compose.yml` içeriğini yapıştırın → Install.
   Komut satırından: `curl -O https://raw.githubusercontent.com/berzahbey/kuran/main/docker-compose.yml && docker compose up -d`
2. `http://dedplay:8120` açın. İlk açılışta tüm külliyat arka planda iner (~20 dk, ~2.3 GB). Durum: **Kaynaklar**.
3. İlk derlemeden sonra GitHub'da **Packages → kuran → Package settings → Change visibility → Public** yapın (yoksa sunucu imajı indiremez).

**Güncelleme:** `main`'e her gönderimde GitHub Actions yeni imajı `ghcr.io/berzahbey/kuran:latest` olarak derler.
Sunucuda `docker compose pull && docker compose up -d` (ZimaOS'ta uygulamanın "Update" düğmesi). Veriler `/DATA/AppData/kuran-calisma/veri` içinde kalır.

## Kaynaklar yerelde, eksikler internetten
Her şey uygulamanın kendi veritabanındadır, internetsiz çalışır. İnmemiş bir şey açılırsa o an internetten çekilir ve kaydedilir.

## Mealler
- **Türkçe meal** (`mealler/zahir.json`): ana gövdenin temeli. Onaylı/yeni yalın meal olmayan her ayette okunan metin budur. Parantez içindeki Arapça çeviriyazılar çıkarıldı, Türkçe açıklamalar korundu. Standart numaralamadan ayrıldığı 6 yerde (iki kısa ayetin birlikte çevrildiği yerler) standart numaraya hizalandı.
- **Osmanlıca meal (OCR taslağı)** (`mealler/osmanlica_ocr.json`): taranmış 605 sayfalık PDF'ten OCR ile çıkarıldı; ayetlerin ~%83'ü ayrı, kalanı önceki ayetle birlikte. Her ayette "kitapta s. N" ile kitabın aslı açılır; bunun için PDF'i sunucuda `veri/ozel/Kuran_Osmanlica_Meal.pdf` olarak koyun.
- Hayrat Osmanlıca meali: ayet resimleri `mealler/osm-ocr/SSS_AAA.webp` olarak depoda; PDF gerekmez.
- Yeni meal eklemek: aynı biçimde bir JSON'u `mealler/` (depo) veya `veri/ozel/` (sunucu) klasörüne koymak yeterli.

## Meal
Uygulamanın meali bu depodaki Türkçe mealdir (`mealler/zahir.json`, Osmanlıcası `mealler/zahir_osm.json`). Yapay zekâ meal yazmaz.
Düzeltmeler doğrudan bu iki dosyada yapılır; uygulama güncellenince kendiliğinden yüklenir.

## Yapay zekâ (isteğe bağlı)
Yalnız çeviri için kullanılır (ör. nüzul rivayetlerinin Türkçesi). `docker-compose.yml` içinde `YZ_ANAHTAR`'a ücretsiz bir anahtar girin (ör. https://aistudio.google.com → *Get API key*).
Desteklenenler: Gemini (varsayılan), OpenAI uyumlu her uç nokta (OpenRouter, Groq, Cerebras, yerel Ollama), Anthropic.

## Veri kaynakları
- Arapça metin, 8 kıraat, 492 meal: github.com/fawazahmed0/quran-api
- Morfoloji/kök: github.com/mustafa0x/quran-morphology (Quranic Arabic Corpus tabanlı)
- Lügat: Lane, *An Arabic-English Lexicon*: github.com/laneslexicon/xml (kamu malı)
- Tefsirler: github.com/spa5k/tafsir_api
- Hadisler: github.com/fawazahmed0/hadith-api
- Font: Amiri Quran (SIL OFL)

Mealler ve modern tefsirlerin bir kısmı telif hakkına tabidir; uygulama kişisel çalışma içindir.

## Depo yapısı
- `app/`: uygulama (FastAPI + SQLite + web arayüzü), `kur.py` veri kurulumu, `kitap.py` EPUB, `yz.py` yapay zekâ sağlayıcıları, `ses.py` tilavet ve meal sesi
- `araclar/`: komut satırı araçları
