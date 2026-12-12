# AI 3D generatsiya (RunPod Serverless + Cloudflare R2)

## Qanday ishlaydi

```
Mahsulot → Variantlar (7 rasm + o'lcham) → VIDA backend (apps/ai3d) → R2
      → RunPod Serverless (min 0 worker) → Hunyuan3D + Blender → GLB → R2
      → variantga biriktiriladi va saytda ko'rsatiladi
```

| Qism | Joyi |
|---|---|
| Backend | `backend/apps/ai3d/` |
| Sahifa | firma portali → mahsulot → **Variantlar** (`frontend/src/components/Ai3dFields.jsx`) |
| Qoida | Mahsulotning 3D turi bitta: **Pro fayl** yoki **Rasmdan (AI)**; variantlar aralashmaydi (`Product.model_source`) |
| GPU worker | `2dto3d model/serverless/handler.py`, `Dockerfile` |

GPU worker R2 kalitini olmaydi: faqat 2 soatlik signed havolalar. Alohida Redis navbati
qo'shilmadi: navbatni RunPod o'zi yuritadi, holat bazada saqlanadi.

**Rasmlar haqida:** shaklni Hunyuan3D-2mv faqat **old, chap, orqa, o'ng** rasmlardan yasaydi.
Tepa va ikkita 45° rasm teksturaga haqiqiy piksel qo'shadi.

## Yoqish tartibi

### 1. Cloudflare R2
- Bucket yarating va shu bucketga cheklangan API token oling.
- CORS (brauzer 3D faylni o'qishi uchun):
  ```json
  [{"AllowedOrigins": ["https://firma.vidamarket.uz", "https://vidamarket.uz"],
    "AllowedMethods": ["GET"], "AllowedHeaders": ["*"]}]
  ```

### 2. RunPod network volume (model og'irliklari, ~16 GB)
- 30 GB volume yarating (4090 bor datacenter'da).
- Volume'ni vaqtinchalik Pod'ga ulang (u yerda `/workspace`), studio kodini qo'yib:
  ```bash
  pip install huggingface-hub==0.26.5 rembg==2.0.87 onnxruntime torchvision
  FAS_MODELS_DIR=/workspace/models python scripts/download_models.py
  ```
- Pod'ni **o'chiring** (volume qoladi).

### 3. Endpoint
- Docker image: `docker build -f serverless/Dockerfile -t <registry>/vida-ai3d .` yoki
  RunPod'ning GitHub'dan qurish imkoniyati (studio alohida **maxfiy** repoda bo'lishi kerak).

| Sozlama | Qiymat |
|---|---|
| GPU | faqat RTX 4090 24 GB |
| Min / Max workers | **0** / 1 |
| Idle timeout | 5–10 s |
| Execution timeout | 1200 s |
| Network volume | 2-qadamdagi (`/runpod-volume`) |
| Env | `VIDA_WM_KEY` = backend'dagi `AI_WATERMARK_KEY` bilan bir xil |

### 4. Backend `.env`
```
RUNPOD_API_KEY=...
RUNPOD_ENDPOINT_ID=...
R2_ACCOUNT_ID=...
R2_ACCESS_KEY_ID=...
R2_SECRET_ACCESS_KEY=...
R2_BUCKET=...
AI_WATERMARK_KEY=...
BACKEND_URL=https://<api manzili>      # https bo'lsa RunPod webhook yuboradi
```
Keyin: `pip install -r requirements.txt`, `python manage.py migrate`, frontend build.

Cron (RunPod natijani ~30 daqiqagina saqlaydi; GPU ishlatmaydi):
```
* * * * * cd /path/backend && .venv/bin/python manage.py sync_ai3d
```

R2 sozlanmagan bo'lsa rasmlar `backend/private_ai3d/` ichida saqlanadi (faqat sinov uchun).

## Cheklovlar va xarajat nazorati

| Sozlama | Sukut bo'yicha |
|---|---|
| Kim yarata oladi | firma egasi/xodimi va platforma admini (`AI3D_ALLOW_CUSTOMERS`) |
| Bir vaqtda | 1 ta topshiriq (bir foydalanuvchi) |
| Kunlik | 5 ta (`AI3D_DAILY_LIMIT`) |
| Avtomatik qayta urinish | 1 marta (rasm xato bo'lsa yo'q) |
| Yillik budjet | 3 750 000 so'm; 80% da adminga xabar, tugasa yangi ish qabul qilinmaydi |

Xarajat **taxminiy** hisoblanadi: `(bajarish vaqti + 100 s) × AI3D_GPU_USD_PER_HOUR`.
Narx (1,34 $/soat) uchinchi tomon manbalaridan olingan: `runpod.io/pricing` dan tekshiring va
haqiqiy hisobni RunPod konsoli bilan solishtiring. Holat: `GET /api/v1/ai3d/budget/` (admin).

## Production testda o'lchash kerak
- Cold start vaqti (network volume'dan model yuklash).
- VRAM: hozirgi Pod'da cho'qqi **22,1 GB / 24 GB** edi, zaxira kam.
- Bitta generatsiyaning RunPod konsolidagi haqiqiy narxi.
- Ish tugagach worker soni 0 ga tushishi.

## Litsenziya
Hunyuan3D jamoat litsenziyasi Yevropa Ittifoqi, Buyuk Britaniya va Janubiy Koreyani qamramaydi.
Ishga tushirishdan oldin litsenziyani o'qib chiqing.
