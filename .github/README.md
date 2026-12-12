<div dir="rtl">

# پروژه‌ی xv6 درس سیستم عامل

این ریپوی private تیم شماست و فقط اعضای تیم و خودمون بهش دسترسی داریم. صورت پروژه رو جدا براتون فرستادیم. این صفحه فقط خلاصه‌ی کارهای روزمره‌ست. همه‌ی دستورها رو توی پوشه‌ی اصلی ریپو بزنید.

## نصب ابزارها

اگه ubuntu 24.04 یا جدیدتر دارید (مستقیم یا روی WSL)، این دستور همه‌ی ابزارها رو نصب می‌کنه:

</div>

```sh
sudo apt-get update
sudo apt-get install -y git build-essential gdb-multiarch qemu-system-misc \
     gcc-riscv64-linux-gnu binutils-riscv64-linux-gnu bc perl python3
```

<div dir="rtl">

اگه سیستم دیگه‌ای دارید (ویندوز، مک یا ubuntu قدیمی‌تر)، از docker استفاده کنید. docker یه ubuntu کوچیک با همه‌ی ابزارهای لازم رو جدا از سیستم خودتون اجرا می‌کنه. docker desktop رو از [docs.docker.com/get-docker](https://docs.docker.com/get-docker/) نصب و باز کنید. بعد توی ترمینال بزنید (روی ویندوز توی PowerShell):

</div>

```sh
docker build -t xv6 docker                    # فقط یه بار
docker run -it --rm -v "${PWD}:/xv6" xv6      # هر بار
```

<div dir="rtl">

دستور دوم یه ترمینال ubuntu باز می‌کنه که پوشه‌ی ریپو توشه. بقیه‌ی دستورهای این صفحه رو توی همون ترمینال بزنید و آخر کار با `exit` بیاید بیرون. کد رو با ادیتور خودتون عوض کنید و git رو هم روی سیستم خودتون بزنید.

## اجرای xv6

</div>

```sh
make qemu
```

<div dir="rtl">

برای بیرون اومدن اول `Ctrl-a` و بعد `x` رو بزنید. اگه هسته گیر کرد، `Ctrl-p` فهرست پراسس‌ها رو چاپ می‌کنه. توی docker بعدش یه Enter هم بزنید.

## تست

</div>

```sh
python3 tests/run.py              # همه‌ی تست‌ها (کمتر از یه دقیقه)
python3 tests/run.py getprocs     # فقط یه بخش
```

<div dir="rtl">

لازم نیست xv6 رو خودتون اجرا کنید. این دستور xv6 رو با یه دیسک تازه build و اجرا می‌کنه. بعد دستورها رو توی shell خود xv6 تایپ می‌کنه و نتیجه‌ی هر تست رو همون لحظه نشون می‌ده. کنار هر تست `ok` یا `FAIL` میاد. `SKIP` یعنی اون قسمت رو هنوز ننوشتید. مثلا system call‌ش هنوز توی `user/usys.pl` نیست. اگه هسته panic کنه یا گیر کنه، همینو بهتون می‌گه و بخش بعدی رو با یه xv6 تازه ادامه می‌ده.

| بخش | چی رو تست می‌کنه |
|---|---|
| `pingpong` | خروجی `pingpong` |
| `getppid` | `p1test getppid` |
| `getprocs` | `p1test getprocs` |
| `ps` | خروجی `ps` |
| `waitx` | `p1test waitx` و زمان‌های پراسس |
| `timeit` | خروجی `timeit` |
| `smp` | کل `p1test` روی سه تا CPU برای پیدا کردن race |
| `usertests` | تست‌های خود xv6 روی سه تا CPU. چند دقیقه طول می‌کشه و فقط وقتی اسمش رو بیارید اجرا می‌شه |

هر چی xv6 توی آخرین اجرا چاپ کرده توی `tests/last-run.log` هست. اگه سوالی دارید، به‌جای کد همین فایل رو بفرستید.

موقع تصحیح همین تست‌ها اجرا می‌شن. چند تا تست دیگه هم روی همین قسمت‌ها داریم که دستتون نیست. پس پاس شدن همه‌ی تست‌ها خیلی خوبه ولی حالت‌های خاص رو هم خودتون امتحان کنید.

## به این فایل‌ها دست نزنید

`kernel/pstat.h` و `user/p1test.c` و `tests/run.py`. موقع تصحیح نسخه‌ی خودمون جاشون قرار می‌گیره.

## این فایل‌ها رو پر کنید

`ANSWERS.md` و `AI_USAGE.md`.

## تحویل

روی commit‌ی که می‌خواید تصحیح بشه tag `phase1` بذارید و push‌ش کنید:

</div>

```sh
git tag phase1
git push origin phase1
```
