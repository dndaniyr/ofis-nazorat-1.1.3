# Ofis Nazorat

[English](README.md) | **O'zbekcha** | [Русский](README.ru.md)

Ofis kameralarini kuzatib, xodimlarni taniydigan va har birining ish vaqtini hisoblaydigan Windows dasturi. Hammasi o'z kompyuteringizda ishlaydi: bulut ham, hisob ochish ham kerak emas.

![Jonli ekran](docs/live_light_uz.png)

## Imkoniyatlari

- **Kameralar:** web-kamera, IP kamera, DVR (RTSP), telefon (IP Webcam ilovasi) yoki video fayl.
- **Xodimlarni tanish:** har bir xodimning bir nechta rasmi yetadi.
- **Ish vaqti:** kelish, ketish, ishlagan, ishlamagan va tushlik vaqti, kun lentasi, Excel hisobot.
- **Ishlayotganini aniqlashning uch usuli:** o'z rasm va videolaringiz namunasida, chizilgan ish joyi bo'yicha yoki avtomatik (kompyuter oldidagi odam).
- **Obyektlar:** 365 turdagi narsa. Faqat xodimlar, hammasi yoki tanlangan ro'yxat ko'rsatiladi.
- **Voqealar:** kechikish, uzoq ishlamaslik, notanish odam kadri bilan.
- O'zbek, rus va ingliz tillari. Qorong'i va yorug' mavzu.

## O'rnatish

Repozitoriyning **Releases** sahifasidan `OfisNazorat_Setup_*.exe` faylini yuklab oling va oching. Windows 10 yoki 11, 64-bit. O'rnatuvchi raqamli imzolanmagan, shuning uchun Windows SmartScreen ogohlantirishini ko'rsatishi mumkin.

## Manba koddan ishga tushirish

Windows'da Python 3.12 bilan:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python tools/get_models.py
python main.py
```

`get_models.py` Hugging Face'dan taxminan 240 MB model yuklaydi va SHA-256 bilan tekshiradi. Modellar repozitoriyda saqlanmaydi.

## O'rnatuvchini yig'ish

Linux'da `python3`, `go`, `nsis`, `curl` va `unzip` bilan:

```
./packaging/build.sh
```

Natija: `dist/OfisNazorat_Setup_<versiya>.exe`. GitHub'da `v1.1.3` kabi teg qo'yilsa, o'rnatuvchi o'zi yig'ilib, Releases'ga qo'shiladi.

## Shaxsiy ma'lumotlar

Yuz ma'lumoti biometrik ma'lumot hisoblanadi. Dasturni ishlatishdan oldin xodimlarni xabardor qiling, qonun talab qilsa roziligini oling va mamlakatingiz qoidalariga amal qiling. Ish vaqti video asosida taxminan hisoblanadi, odamlar haqida faqat shunga qarab qaror qilmang.

Rasmlar, baza va jurnal `%LOCALAPPDATA%\OfisNazoratData` papkasida turadi. Ular shifrlanmagan, kamera parollari ham ochiq matnda saqlanadi, shuning uchun Windows hisobingizni himoyalang.

## Litsenziya

[MIT](LICENSE). Modellar, kutubxonalar va rasmlarning o'z litsenziyalari bor: [THIRD_PARTY.txt](THIRD_PARTY.txt).
