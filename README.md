# OneShot Türkçe Yama

OneShot 2016 Sürümü ve OneShot: World Machine Edition (WME) için Türkçe yama. Yalnızca Windows'taki Steam sürümlerinde çalışır.

Yama şu derlemelere göre hazırlandı:

| Oyun | Steam derlemesi | Yama dosyaları |
| --- | --- | --- |
| OneShot | 15977536 | [metinler ve görseller](Turkce-Yama-Dosyalari/Normal-OneShot) |
| WME | 18066744 | [metinler ve görseller](tr_qa/wme/stage) |

## Kurulum

Kurucuları [Releases](https://github.com/mstfkdrsz/oneshot-turkce-yama/releases/latest) sayfasından indirebilirsiniz.

Önce oyunu kapatın. Sürümünüze uygun kurucuyu (`.exe` dosyasını) açıp Steam'deki oyun klasörünü seçin. Gerisini kurucu halleder. Değiştirdiği özgün dosyaları `.oneshot-tr-backup\inno-orig` klasörüne yedekler ve Windows **Ayarlar → Uygulamalar** üzerinden tek tıkla temiz biçimde kaldırılabilir.

OneShot 2016 sürümünde dili **Ayarlar** bölümünden Türkçe yapın. WME'de dil seçimi **Customize → Change Language** altında.

## Kurucuyu kendiniz derlemek isterseniz

### 1. Kaynak kodu indirin

[Releases](https://github.com/mstfkdrsz/oneshot-turkce-yama/releases) sayfasında derlemek istediğiniz sürümü açın. **Assets → Source code (zip)** dosyasını indirip bir klasöre çıkartın. `README.md` ve `tr_qa` klasörünü yan yana gördüğünüz yerde PowerShell açın. Aşağıdaki komutları bu pencerede çalıştırın.

### 2. Gerekenleri kontrol edin

Windows'ta Python 3.10 veya üstü, [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`ISCC.exe`) ve hangi kurucuyu derleyecekseniz o oyunun uyumlu Steam kurulumu gerekiyor. Desteklenen Steam derlemeleri yukarıdaki tabloda. Python için ek paket gerekmiyor. İki kurucu da ortak [Inno Setup oluşturucusunu](tr_qa/inno/inno_builder.py) kullanıyor.

~~~powershell
python --version
(Test-Path "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") -or (Test-Path 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe')
~~~

İlk komutta Python sürümünü görmelisiniz. Inno Setup 6 kurulu değilse PowerShell'de `winget install --id JRSoftware.InnoSetup -e` komutuyla kurabilirsiniz.

### 3. Oyun klasörünü gösterin

Steam oyunlarınız `C:\Program Files (x86)\Steam\steamapps\common` altındaysa bu adımı geçin. Başka bir kütüphane kullanıyorsanız kendi sürümünüzün satırındaki yolu değiştirip çalıştırın.

~~~powershell
$env:ONESHOT_CLASSIC_GAME = 'D:\SteamLibrary\steamapps\common\OneShot'
$env:ONESHOT_WME_GAME = 'D:\SteamLibrary\steamapps\common\OneShot World Machine Edition'
~~~

### 4. Kurucuyu derleyin

**OneShot 2016** için tek komut yeterli.

~~~powershell
python .\tr_qa\full\steam_release\build_installer.py
~~~

**World Machine Edition** için önce Türkçe metinleri ve dil dosyalarını kontrol edin.

~~~powershell
python .\tr_qa\wme\qa_wme.py
~~~

Sonuçta `"errors": 0` görürseniz kurucuyu derleyin. Hata çıkarsa ayrıntıları `tr_qa/wme/qa_issues.tsv` içinde bulabilirsiniz.

~~~powershell
python .\tr_qa\wme\build_installer.py
~~~

Her iki betik de Türkçe metinleri ve görselleri ilgili Inno Setup 6 kurucusuna ekler. Sonra ayrı bir geçici test klasöründe kurulum, yeniden kurulum, kaldırma ve sürüm koruması testlerini çalıştırır. Testler geçince çıktıda `PASS` görünür.

### 5. Çıktıyı kontrol edin

Derlediğiniz kurucu ve SHA-256 dosyası `Turkce-Yama-Kurucu` klasöründe olur.

| Sürüm | Kurucu | SHA-256 dosyası |
| --- | --- | --- |
| OneShot 2016 | `OneShot-Turkce-Yama-Kur.exe` | `SHA256.txt` |
| WME | `OneShot-WME-Turkce-Yama-Kur.exe` | `WME-SHA256.txt` |

Kendi EXE'nizin SHA-256 değerini görmek için aşağıdaki komutu çalıştırın. Çıkan değeri aynı klasördeki ilgili TXT dosyasıyla karşılaştırabilirsiniz. Derleme sırasında yazılan zaman bilgileri nedeniyle GitHub'daki hazır EXE'nin özeti farklı olabilir.

~~~powershell
Get-FileHash .\Turkce-Yama-Kurucu\*.exe -Algorithm SHA256
~~~

Kurucu kodu ve derleme betikleri [MIT lisansı](LICENSE) kapsamındadır.
