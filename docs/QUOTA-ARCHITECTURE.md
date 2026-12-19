# معماری سهمیه، هویت و زیرسیستم‌ها (GCAT Quota Architecture)

این سند قرارداد واقعی بین **Chat**، سرویس **quota-translator** و **Panel** را مستند می‌کند.
مرجع سخت‌گیرانهٔ سهمیه و دسترسی مدل‌ها، کلید OmniRoute هر کاربر است که Panel مدیریت می‌کند؛
Chat فقط هویت امضاشده را می‌فرستد و نمایش می‌دهد.

---

## ۱. مسیر استنتاج چت

```
Browser -> Chat backend -> quota-translator:8090 -> OmniRoute (core.gcat.ir) -> providers
                              |  Authorization: Bearer <SERVICE_BEARER_TOKEN>
                              |  X-OpenWebUI-User-Jwt: <HS256, exp=300s>
                              v
                           Panel /api/internal/v1/omniroute-key
```

- Chat با `ENABLE_FORWARD_USER_INFO_HEADERS=true` و `FORWARD_USER_INFO_HEADER_JWT_SECRET`
  برای هر درخواست کاربر، یک JWT کوتاه‌عمر (`sub`, `email`, `name`, `role`, `iss=open-webui`)
  می‌سازد و در هدر `X-OpenWebUI-User-Jwt` می‌فرستد.
- کلید اتصال OpenAI در Chat فقط `SERVICE_BEARER_TOKEN` است؛ کلید شخصی OmniRoute هرگز به
  Chat یا مرورگر نمی‌رسد.
- `quota-translator` فقط سه مسیر دارد: `GET /healthz`، `GET /readyz`، `GET /metrics`،
  `GET /v1/models` و `POST /v1/chat/completions` (شامل SSE). مسیر `/v1/embeddings` ندارد.
- هدرهای هویت ساخته‌شده توسط Chat با custom headers اتصال قابل بازنویسی نیستند.
- درخواست‌های بدون هویت معتبر (JWT نامعتبر/منقضی یا هدرهای سادهٔ `X-OpenWebUI-User-*`)
  توسط translator رد می‌شوند (`401`). پس هیچ مسیر background بدون کاربر به کلید مشترک
  admin متصل نمی‌شود.

---

## ۲. پوشش زیرسیستم‌ها

| زیرسیستم                             | وضعیت پوشش            | توضیح                                                                                                                                                                                                           |
| :----------------------------------- | :-------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Chat inference**                   | ✅ تحت سهمیه          | از طریق اتصال OpenAI به `http://quota-translator:8090/v1` با JWT کاربر.                                                                                                                                         |
| **عنوان/برچسب/خلاصهٔ گفتگو (Tasks)** | ✅ با کاربرِ همان چت  | `generate_chat_completion` با `user` همان درخواست صدا زده می‌شود. مدل task باید در `allowed_models` پلن باشد (مثلاً `gcat-1-hera`) وگرنه `403 model_not_allowed` برمی‌گردد. مصرف به کلید همان کاربر ثبت می‌شود. |
| **Embeddings / RAG**                 | ❌ خارج از translator | translator مسیر embeddings ندارد. `RAG_OPENAI_API_BASE_URL` را صریحاً به سرویس مستقیم (با کلید جدا) تنظیم کنید تا درخواست embedding به translator ارسال نشود؛ در غیر این صورت RAG خطای 404 می‌گیرد.             |
| **تولید/ویرایش تصویر**               | ❌ خارج از translator | تنظیمات `image_generation.openai.*` مستقل است و از سهمیهٔ گفتگو کسر نمی‌شود.                                                                                                                                    |
| **صدا (STT/TTS)**                    | ❌ خارج از translator | `AUDIO_STT_*` و `AUDIO_TTS_*` مستقل‌اند.                                                                                                                                                                        |
| **Realtime Voice**                   | ❌ خارج از translator | WebSocket مستقیم است و آداپتور سهمیه ندارد.                                                                                                                                                                     |
| **Tool/Function calling داخل چت**    | ✅ تحت سهمیه          | همان درخواست `/v1/chat/completions` با همان JWT و کلید کاربر است.                                                                                                                                               |

هیچ زیرسیستم خارج از جدول بالا نباید در UI به‌عنوان «تحت پوشش سهمیه» نمایش داده شود.

---

## ۳. قرارداد Panel و UI

- منبع واحد سیاست‌ها جدول `inference_policies` در Panel است:
  `allowed_models`، `five_hour_usd`، `daily_usd`، `weekly_usd` و `revision`.
- `GET /api/internal/v1/entitlement` (پشت `INTERNAL_API_SECRET`) همین سیاست را برمی‌گرداند و
  Chat از طریق `GET /api/v1/plan` (self-scoped با `get_verified_user`) آن را می‌خواند.
- پاسخ شامل `limits.*_usd` و `usage.five_hour|daily|weekly|monthly.{used_usd,limit_usd,percent,reset_at}`
  است. UI ابتدا سقف‌های دلاری را نشان می‌دهد؛ نوارهای توکنی فقط وقتی هیچ سقف دلاری تنظیم
  نشده باشد به‌عنوان اطلاعات تکمیلی نمایش داده می‌شوند.
- اگر `GCAT_INTERNAL_API_SECRET` یا `GCAT_PANEL_INTERNAL_URL` تنظیم نشده باشد،
  `/api/plan` پاسخ `{"available": false, "reason": "config"}` می‌دهد و در لاگ سرور هشدار
  بدون افشای secret ثبت می‌شود. خطاهای موقت با کش کهنه (`stale: true`) یا reason امن
  (`timeout`, `unauthorized`, `upstream`) به UI می‌رسند.
- کلیدهای خطای quota که UI ترجمه می‌کند: `five_hour_budget_exceeded`، `daily_budget_exceeded`،
  `weekly_budget_exceeded`، `monthly_budget_exceeded`، `quota_exceeded`، `rate_limited`،
  `model_not_allowed`، `entitlement_unavailable`، `key_mapping_unavailable`.

---

## ۴. متغیرهای محیطی (نام‌ها)

Chat:

```dotenv
ENABLE_FORWARD_USER_INFO_HEADERS=true
FORWARD_USER_INFO_HEADER_JWT_SECRET=<same value as translator OPENWEBUI_JWT_SECRET>
FORWARD_USER_INFO_HEADER_JWT_EXPIRES_SECONDS=300
GCAT_PLAN_ENABLED=true
GCAT_PANEL_INTERNAL_URL=<private Panel URL>
GCAT_INTERNAL_API_SECRET=<same value as Panel INTERNAL_API_SECRET>
RAG_OPENAI_API_BASE_URL=<direct provider/gateway URL, not translator>
```

quota-translator: `SERVICE_BEARER_TOKEN`، `OPENWEBUI_JWT_SECRET`، `PANEL_INTERNAL_URL`،
`PANEL_INTERNAL_SECRET`، `OMNIROUTE_BASE_URL` (جزئیات در `.env.example` همان مخزن).

Panel: `INTERNAL_API_SECRET`.

هیچ مقدار secret در git، لاگ یا پاسخ API نباید نوشته شود.
