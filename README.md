# Job Mapping

เว็บแอพเทียบยอดเงินตาม **Job No** จาก 3 รายงาน แล้วสร้างไฟล์ Excel สรุปผลพร้อมสี

| รายงาน | ย่อ | ยอดที่ใช้ |
|---|---|---|
| Summary Shipment | SS | `Revenue` |
| Invoice Report | IR | `Total` = `AmtNoVat` + `AmtVat 0` + `AmtVat` (แอพเพิ่มคอลัมน์ให้ต่อจาก `AmtVat`) |
| Receipt Report | RR | `Total` |

**ผลลัพธ์:** ไฟล์ `.xlsx` 4 sheet
- Sheet 1-3: สำเนาต้นฉบับ SS / IR / RR
- Sheet 4 `Job Mapping`: ยอดของแต่ละ Job จาก 3 รายงาน + คอลัมน์ `Diff` และสี
  - 🟢 เขียว: ยอดตรงกันครบ
  - 🟡 เหลือง: มีครบแต่ยอดไม่ตรง
  - 🔴 แดง: มีรายงานเดียว (ถ้ายอดเป็น 0 → Diff 0 → เขียว)

รายละเอียดกฎทั้งหมดอยู่ใน [DESIGN.md](DESIGN.md)

## วิธีใช้

1. เปิดแอพ แล้วลากไฟล์ `.xls` ทั้ง 3 ไฟล์มาวางในช่องเดียว (ลำดับไหนก็ได้ แอพแยกชนิดให้เอง)
2. กด **ประมวลผล**
3. ดูผลในตาราง กรองตามสี / ค้นหา Job No ได้
4. กด **ดาวน์โหลด** เพื่อเอาไฟล์ `.xlsx`
5. หน้า **ประวัติ** เปิดดูรอบเก่าได้ (ต้องตั้ง Supabase)

## รันในเครื่อง

ต้องมี Python 3.12+ และ Node.js 20+

```powershell
python -m pip install -r requirements.txt
npm --prefix web ci
npm --prefix web run build
python app.py
```

แอพเปิดที่ http://127.0.0.1:8765 (เปลี่ยนพอร์ตด้วย `$env:PORT=8766`)

> เครื่องที่ Windows Application Control บล็อก `pip.exe` ให้ใช้ `python -m pip` แทน

### แก้หน้าเว็บแบบเห็นผลทันที

รัน 2 หน้าต่างคู่กัน แล้วเปิด http://localhost:5173

```powershell
python app.py --no-browser
```
```powershell
npm --prefix web run dev
```

### ใช้แบบไม่มีหน้าเว็บ (CLI)

```powershell
python cli.py ss.xls ir.xls rr.xls output.xlsx
```

## ตั้งค่า (`.env`)

คัดลอก `.env.example` เป็น `.env` แล้วใส่ค่า ถ้าไม่ตั้ง แอพยังใช้ได้ แต่ไม่มีประวัติและไม่มี login

| ตัวแปร | ค่า | ต้องใช้เมื่อ |
|---|---|---|
| `SUPABASE_URL` | Project URL จาก Supabase → Project Settings → Data API | เก็บประวัติ |
| `SUPABASE_SERVICE_KEY` | key `service_role` (Legacy API Keys) **ห้ามเปิดเผย** | เก็บประวัติ |
| `SUPABASE_ANON_KEY` | key `anon` | login |
| `ALLOWED_EMAILS` | อีเมลหรือ `@โดเมน` คั่นด้วย `,` เช่น `@perkin.local` (ว่าง = ไม่มีใครเข้าได้) | login |
| `REQUIRE_LOGIN` | `1` = บังคับ login ในเครื่องด้วย (บน Vercel บังคับเสมอ) | ทดสอบ login |

`.env` อยู่ใน `.gitignore` แล้ว ห้าม commit

## ตั้งค่า Supabase (ครั้งเดียว)

1. **SQL Editor** → วางไฟล์ [supabase/migrations/20261216000000_job_mapping_history.sql](supabase/migrations/20261216000000_job_mapping_history.sql) แล้วกด Run
   จากนั้นรัน [supabase/migrations/20261225000000_oversea_columns.sql](supabase/migrations/20261225000000_oversea_columns.sql) ต่อ แล้วตามด้วย [supabase/migrations/20261225010000_cost_column.sql](supabase/migrations/20261225010000_cost_column.sql) (โปรเจคเดิมรันสองไฟล์นี้ **ก่อน deploy**)
   จะได้ตาราง `runs`, `run_jobs`, bucket `results` และสิทธิ์ของ `service_role`
2. **Authentication → Sign In / Providers** → ปิด **Allow new users to sign up**
3. **Authentication → Users → Add user** → ใส่อีเมล/รหัส และติ๊ก **Auto Confirm User** ทีละคน

## Deploy บน Vercel

1. push โค้ดขึ้น GitHub (repo แบบ private)
2. Vercel → **Add New Project** → import repo
   - Application Preset: **Other**
   - Root Directory: `./`
   - ไม่ต้อง Override build settings (ใช้ค่าจาก `vercel.json`)
3. **Environment Variables:** ใส่ `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`, `ALLOWED_EMAILS`
4. กด **Deploy** แล้วเปิด `https://<โปรเจค>.vercel.app/api/config` ถ้าเห็น JSON แปลว่า API ทำงาน

แก้ Environment Variables แล้วต้อง **Redeploy** ทุกครั้ง

## โครงสร้าง

```
app.py            server ในเครื่อง (http.server) + API
cli.py            ประมวลผลจาก command line
api/index.py      entry ของ Vercel (ใช้ Handler เดียวกับ app.py)
core/
  readers.py      อ่าน .xls SS / IR / RR และแก้ภาษาไทย
  mapping.py      จับคู่ตาม Job No, คำนวณ Diff และสี
  writer.py       เขียน .xlsx 4 sheet
  verify.py       ตรวจไฟล์ผลลัพธ์เทียบต้นฉบับ
  store.py        Supabase: ประวัติ, Storage, ตรวจ login
web/              หน้าเว็บ React + Vite + TypeScript → build ไป public/
supabase/         SQL migration
tests/            unit test
```

## Test

```powershell
python -m unittest discover tests
```
