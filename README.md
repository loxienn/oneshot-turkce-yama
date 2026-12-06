# OneShot Türkçe Yama

OneShot 2016 Sürümü ve OneShot: World Machine Edition (WME) için Türkçe yama. Yalnızca Windows'taki Steam sürümlerinde çalışır.

Yama şu derlemelere göre hazırlandı:

| Oyun | Steam derlemesi | Yama dosyaları |
| --- | --- | --- |
| OneShot | 15977536 | [metinler ve görseller](Turkce-Yama-Dosyalari/Normal-OneShot) |
| WME | 18066744 | [metinler ve görseller](tr_qa/wme/stage) |

## Kurulum

Kurucuları [Releases](https://github.com/mstfkdrsz/oneshot-turkce-yama/releases/latest) sayfasından indirebilirsiniz.

Önce oyunu kapatın. Sürümünüze uygun kurucuyu(.exe dosyasını) açıp Steam’deki oyun klasörünü seçin. Gerisini kurucu halleder. Değiştirdiği dosyaların yedeğini tarihli bir klasöre alır.

OneShot 2016 sürümün'de dili ayarlardan Türkçe yapın. WME'de dil seçimi Customize → Change Language altında.

## Kendiniz derlemek isterseniz

Python 3.10 veya üstü, Windows'taki .NET Framework 4.x C# derleyicisi ve yukarıdaki derlemelerden birine ait yamasız bir Steam kurulumu gerekiyor. İki kurucu da aynı [C# kaynağını](tr_qa/full/steam_release/Installer.cs) kullanıyor.

Steam kütüphaneniz başka bir diskteyse önce PowerShell'de oyun yollarını tanımlayın:

~~~powershell
$env:ONESHOT_CLASSIC_GAME = 'D:\SteamLibrary\steamapps\common\OneShot'
$env:ONESHOT_WME_GAME = 'D:\SteamLibrary\steamapps\common\OneShot World Machine Edition'
~~~

Sonra derleyin. WME'de derlemeden önce kataloğu denetlemek isterseniz ikinci komut bunun için:

~~~powershell
python tr_qa/full/steam_release/build_installer.py
python tr_qa/wme/qa_wme.py
python tr_qa/wme/build_installer.py
~~~

Kurucular ve SHA-256 dosyaları Turkce-Yama-Kurucu klasörüne yazılır. Kurulum testleri oyunun kendisinde değil, bir kopyasında çalışır.

Kurucu kodu ve derleme betikleri [MIT lisansı](LICENSE) kapsamındadır.
