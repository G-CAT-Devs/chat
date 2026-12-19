# راهنمای سوئیچ Chat به quota-translator و انتشار کاناری (Issue #38)

این سند جایگزین مسیر قدیمی «اتصال مستقیم به `ai.gcat.ir/v1`» است. مرجع کامل قرارداد در
`docs/QUOTA-ARCHITECTURE.md` آمده است.

---

## ۱. پیش‌نیازها و تنظیمات محیطی

### Chat (`/opt/stacks/chat/.env.production`)

```dotenv
ENABLE_FORWARD_USER_INFO_HEADERS=true
FORWARD_USER_INFO_HEADER_JWT_SECRET=<same value as translator OPENWEBUI_JWT_SECRET>
FORWARD_USER_INFO_HEADER_JWT_EXPIRES_SECONDS=300
GCAT_PLAN_ENABLED=true
GCAT_PANEL_INTERNAL_URL=<private Panel URL reachable from the chat container>
GCAT_INTERNAL_API_SECRET=<same value as Panel INTERNAL_API_SECRET>
# RAG/embeddings are NOT covered by quota-translator; keep them on a direct provider.
RAG_OPENAI_API_BASE_URL=<direct provider/gateway URL>
```

### quota-translator (`.env`)

```dotenv
SERVICE_BEARER_TOKEN=<random shared service credential>
OPENWEBUI_JWT_SECRET=<same value as Chat FORWARD_USER_INFO_HEADER_JWT_SECRET>
OPENWEBUI_JWT_ISSUER=open-webui
PANEL_INTERNAL_URL=<private Panel URL>
PANEL_INTERNAL_SECRET=<same value as Panel INTERNAL_API_SECRET>
OMNIROUTE_BASE_URL=<OmniRoute base URL>
```

- هر دو سرویس باید روی شبکهٔ داخلی/خصوصی به هم برسند؛ translator نباید از اینترنت عمومی قابل
  دسترسی باشد. `expose: 8090` در compose کافی است و نباید `ports` عمومی اضافه شود.
- مقدار `SERVICE_BEARER_TOKEN` فقط در تنظیمات اتصال OpenAI در Chat استفاده می‌شود؛ این کلید
  adapter است و کلید OmniRoute کاربران نیست.
- چرخش secret: ابتدا مقدار جدید را در translator ست کنید و همزمان در Chat؛ چون JWT فقط
  ۳۰۰ ثانیه زنده است، پنجرهٔ اختلاف کوتاه است. در صورت نیاز به چرخش بدون قطعی، ابتدا JWT
  جدید را در Chat و translator مشترک کنید، سپس مقدار قدیمی را حذف کنید.

---

## ۲. اتصال OpenAI در Chat

از **Admin -> Settings -> Connections** (نه فقط `.env`) اتصال اصلی را روی translator تنظیم کنید:

- **Base URL:** `http://quota-translator:8090/v1` (یا نام سرویس/شبکهٔ داخلی معادل)
- **API Key:** همان `SERVICE_BEARER_TOKEN`
- اتصال مستقیم قبلی را حذف نکنید، اما دسترسی آن را در طول کاناری فقط برای گروه `canary`
  یا ادمین نگه دارید. کاربران عادی نباید بتوانند از آن استفاده کنند چون سهمیه را دور می‌زند.

> TCP/شبکه: اگر Chat روی network جداگانه‌ای است، translator را به همان شبکهٔ خصوصی وصل کنید
> یا آن را روی loopback همان هاست expose کنید؛ پورت عمومی باز نکنید.

---

## ۳. کاناری

1. یک گروه `canary` با حداقل دو کاربر از دو tier مختلف بسازید (مثلاً `Free` و `Pro`).
2. برای هر کاربر یک گفتگوی streaming و یک درخواست غیر-streaming بفرستید.
3. در OmniRoute analytics بررسی کنید که مصرف به دو کلید مجزا attributed شده باشد.
4. برای یک کاربر آزمایشی سقف بسیار کم (مثلاً `daily_usd=0.01`) در
   **Panel -> Chat Quotas & Access** بگذارید و بعد از مصرف، خطای `429`/`quota_exceeded` را
   در Chat ببینید؛ پیام باید فارسی و دارای لینک `/subscription` باشد.
5. در **Settings -> Plan & Quota** مقادیر USD مصرف/سقف/باقی‌مانده و زمان ریست را با پاسخ
   `GET /api/v1/plan` مقایسه کنید و حالت `stale`/خطا را تست کنید.
6. تست منفی: ارسال درخواست با JWT دستکاری‌شده یا هدر `X-OpenWebUI-User-Id` جعلی باید
   `401` بگیرد؛ درخواست مدل خارج از `allowed_models` باید `403 model_not_allowed` بگیرد.
7. لاگ‌های Chat و translator را بررسی کنید: نباید prompt، completion، JWT یا کلید در لاگ
   باشد.

---

## ۴. انتشار عمومی

پس از تأیید کاناری:

1. دسترسی اتصال translator را برای همهٔ کاربران فعال کنید.
2. دسترسی اتصال مستقیم قدیمی را برای کاربران عادی غیرفعال/محدود نگه دارید.
3. مانیتورینگ `/healthz`، `/readyz`، نرخ خطاهای 401/403/429/5xx و سلامت stream را فعال کنید.

---

## ۵. بازگشت سریع (Rollback)

- **قطع موقت translator:** ابتدا سرویس translator را با نسخهٔ سالم قبلی restart/rollback کنید؛
  Chat همچنان به همان URL اشاره می‌کند و نیازی به تغییر تنظیمات نیست.
- **بازگشت به اتصال مستقیم:** فقط به‌عنوان break-glass و برای گروه ادمین/کاناری، اتصال مستقیم
  قدیمی را موقتاً فعال کنید. این کار برای کاربران عادی **نباید** فعال شود چون سهمیهٔ Panel را
  دور می‌زند. اگر لازم است همهٔ کاربران موقتاً مستقیم بروند، باید سقف‌ها/کلیدهای مستقیم در
  همان مسیر مستقیم اعمال شوند یا پذیرش ریسک موقت به‌صورت صریح ثبت شود.
- پس از رفع مشکل، اتصال translator را دوباره برای همه فعال و اتصال مستقیم را محدود کنید.
