# R6 DNS Finder

ابزار Windows برای پیدا کردن **بهترین DNS** جهت اتصال به سرورهای **Ubisoft / Rainbow Six Siege** — مخصوص کاربران ایران.

## دانلود (بدون نصب Python)

1. برو به [Releases](../../releases)
2. فایل **`R6DnsFinder.exe`** را دانلود کن
3. **`run_r6_dns_finder.bat`** را Run as Administrator بزن (یا خود exe را)

> exe نیاز به Python ندارد. فقط Windows 10/11.

## استفاده سریع

1. برنامه را **Run as Administrator** باز کن
2. **شروع تست** را بزن
3. بهترین DNS را ببین (معمولاً Shecan، Begzar، Electro، ...)
4. **اعمال بهترین DNS** را بزن
5. Ubisoft Connect / R6 را باز کن
6. اگر مشکل داشتی → **بازگردانی DNS قبلی**

## Presetها

| Preset | توضیح |
|--------|--------|
| **گیمینگ ایران (پیشنهادی)** | DNSهای ایرانی مخصوص گیم و فیلترشکن |
| ایران + جهانی | ایرانی + Cloudflare/Google/... |
| همه منابع | همه لیست‌ها + منبع آنلاین |

## ساخت exe (برای توسعه‌دهنده)

```bat
build.bat
```

خروجی: `dist\R6DnsFinder.exe`

## CLI (اختیاری — نیاز به Python)

```powershell
py -m r6_dns.cli test --preset gaming_only
py -m r6_dns.cli auto --apply --yes
py -m r6_dns.cli restore
```

## GitHub Release

فایل‌های لازم برای Release:

- `dist/R6DnsFinder.exe`
- `run_r6_dns_finder.bat`

## محدودیت

این ابزار **DNS بهینه برای Ubisoft** پیدا می‌کند. اگر geo-block یا فیلترینگ ISP مانع باشد، ممکن است به تنهایی بازی را باز نکند.

## ساختار پروژه

```
wow/
├── r6_dns/           # هسته
├── seed_dns.json     # لیست DNS ایرانی/گیمینگ
├── r6_dns_finder.py  # GUI entry
├── build.bat         # ساخت exe
└── run_r6_dns_finder.bat
```

## لایسنس

MIT — استفاده آزاد.
