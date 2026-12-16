# Job Mapping App — เอกสารออกแบบ

ติดตั้ง: `pip install -r requirements.txt` และ `npm --prefix web ci` · build หน้าเว็บ: `npm --prefix web run build` (→ `public/`) · แก้หน้าเว็บแบบ live: `npm --prefix web run dev` คู่กับ `python app.py` · Supabase: คัดลอก `.env.example` เป็น `.env` ใส่ค่า แล้วรัน SQL ใน `supabase/migrations/` · รันแอพ: `python app.py` (เปิด http://127.0.0.1:8765) · CLI: `python cli.py a.xls b.xls c.xls out.xlsx` · test: `python -m unittest -v` (ไฟล์ตัวอย่างใน `~/Downloads` หรือตั้ง `JOBMAP_SAMPLES`)

อ้างอิง: `Compare Summary Shipment Script Skill.md` (กฎเดิมทั้งหมด) + การเปลี่ยนแปลงในหัวข้อ 2

## 1. เป้าหมาย
อัปโหลด 3 ไฟล์ `.xls` (SS / IR / RR) → ได้ `.xlsx` 1 ไฟล์ :
Sheet 1-3 = สำเนาต้นฉบับ, Sheet 4 = `Job Mapping` (เทียบยอดตาม Job No + Revenue Diff + สี)

## 2. สิ่งที่เปลี่ยนจาก Skill.md

| เอกสาร | Skill.md เดิม | ใหม่ | คอลัมน์จริงในไฟล์ 11/12/2026 |
|---|---|---|---|
| SS | `Revenue` | `Revenue (THB)` | ไม่มี `Revenue (THB)` — มีแค่ `Revenue` (col AA) → ใช้ `Revenue` |
| IR | `Rec. Amt.` | **`Total` (คอลัมน์ใหม่)** = `AmtNoVat` + `AmtVat 0` + `AmtVat` | V, W, X → แทรก `Total` ต่อจาก `AmtVat` (col Y) |
| RR | `Rec. Amt.` | `Total` | col H (บรรทัดแรกของแต่ละรายการ) |

- คอลัมน์ `Total` ใน IR (Sheet 2) เป็นสูตร `=V+W+X` ของแถวนั้น; คอลัมน์เดิมที่อยู่หลัง `AmtVat` เลื่อนไปขวา 1 คอลัมน์
- แถว `Total :` / `Net Total :` ของ IR ใช้สูตรเดียวกัน `=V+W+X` ของแถวนั้น (ได้ยอดรวมเท่ากัน)
- หัวคอลัมน์ Sheet 4 คงเดิม: `SS : Revenue | IR : Revenue | RR : Revenue` (ค่าที่ดึงมาเปลี่ยนตามตารางข้างบน)
- หัวคอลัมน์ J เปลี่ยนจาก `Revenue Diff` เป็น **`Diff`** (ทั้งใน Excel และในแอพ) สูตรและสีเหมือนเดิม
- ยกเว้น (16/12/2026): Job ที่มีเอกสารเดียวและยอดเป็น 0 → Diff 0 เป็น**สีเขียว** (ทั้งช่อง Diff และช่องยอด) ไม่ใช่แดง
- Revenue Diff / สีเขียว-เหลือง-แดง / แถว Total / ลำดับแถว / Ref.Doc / INV. NO / Customer / Sales = ตาม Skill.md ทุกข้อ

### ✅ ตัดสินแล้ว (15/12/2026): IR ใช้ `Total` = AmtNoVat + AmtVat 0 + AmtVat, RR ใช้ `Total`
- IR `Total` ไม่เท่ากับ `Rec. Amt.` ได้ (ไฟล์ 11/12/2026: ไม่ตรง 409/442 แถว) เพราะ `Rec. Amt. = Total + Vat − W.H Tax`
- ไม่ใช้ `Rec. Amt.` ในการเทียบ; แอพแค่แจ้งเตือนแถวที่ `Total + Vat − W.H Tax ≠ Rec. Amt.` (ข้อมูลต้นฉบับผิดปกติ) ไม่หยุดงาน

## 3. Checksum ยอดรวมกับต้นฉบับ (ใช้ตรวจอัตโนมัติ)
| ยอด | ค่าที่ต้องได้ (รอบ 11/12/2026) |
|---|---|
| SS Revenue `Net Total` | 186,635,536.68 |
| IR Total (V+W+X ของ `Net Total`) | 3,235,340.05 + 1,770,496.60 + 3,917,637.81 = **8,923,474.46** |
| RR Total `Total Amount` (col H) | **9,286,932.25** |

## 4. โครงสร้างแอพ (เสนอ)
Python ล้วน ไม่ต้องลง LibreOffice/pandas — เครื่องมี `xlrd 2.0.2` + `openpyxl 3.1.5` อยู่แล้ว (อ่าน .xls ตรงได้)

```
MappingExcel/
├─ core/
│  ├─ readers.py      # read_ss / read_ir / read_rr  (xlrd → list ของ row dict)
│  ├─ mapping.py      # build_mapping (ยกจาก Skill.md 6.1 แทบทั้งหมด; เปลี่ยนแค่ฟิลด์ revenue)
│  ├─ writer.py       # copy 3 sheet + แทรก IR Total + เขียน Job Mapping (สูตร + สี)
│  └─ verify.py       # ตรวจซ้ำแบบอิสระ: checksum, ยอดต่อ Job, สี, จำนวนแถว
├─ app.py             # หน้าเว็บ local (stdlib http.server): อัปโหลด 3 ไฟล์ → สรุป → ดาวน์โหลด .xlsx
├─ web/               # หน้าเว็บ React 19 + Vite 7 + TypeScript (src/api.ts = type ของ API + login, src/views/*)
├─ public/            # ผล build ของ web/ (ไม่เก็บใน git; Vercel build เอง)
├─ api/index.py       # ทางเข้า Vercel (ใช้ Handler จาก app.py)
├─ vercel.json        # /api/* → api/index.py, maxDuration 60s
├─ cli.py             # python cli.py ss.xls ir.xls rr.xls out.xlsx (ใช้ทดสอบ/งานซ้ำ)
└─ tests/test_mapping.py  # รันกับไฟล์ 11/12/2026 แล้วเทียบตัวเลขหัวข้อ 3 + กรณีขอบ
```

### Flow
```
upload 3 .xls → ตรวจหัวตาราง (ระบุชนิดไฟล์จากหัว ไม่ใช่ชื่อ/ลำดับ)
  → readers → checksum vs ยอดท้ายรายงาน (ไม่ตรง = หยุด)
  → mapping → writer (.xlsx) → verify (ไม่ผ่าน = ไม่ให้ดาวน์โหลด)
  → หน้าสรุป (หัวข้อ 5) + ปุ่มดาวน์โหลด
```

### จุดเทคนิคที่พบจากไฟล์จริง
- `.xls` ต้องอ่านด้วย `encoding_override` (codepage ในไฟล์ทำให้ xlrd error) แล้วแปลงข้อความไทยกลับเป็น cp874 — ตอนนี้ไทยในคอลัมน์ CD ของ SS ออกมาเพี้ยน ต้องแก้ใน readers
- ไม่มี LibreOffice → ค่าในสูตรคำนวณด้วย Python เพื่อ verify; Excel คำนวณสูตรเองตอนเปิด
- Sheet 1-3 ต้องคัดลอก style/ความกว้าง/merge จาก .xls (xlrd `formatting_info=True`)

## 5. หน้าสรุปในแอพ
> **16/12/2026: เอาหน้าสรุปผลออกจากแอพแล้ว** — ประมวลผลเสร็จไปหน้าตารางเลย (ปุ่มดาวน์โหลด + คำเตือนอยู่บนหน้าตาราง) ตัวเลขสรุปยังคำนวณและเก็บใน Supabase (`runs.summary`) เผื่อเอากลับมา
- จำนวน Job No แยกตาม Ref.Doc, จำนวนเขียว/เหลือง/แดง
- ยอดรวม SS/IR/RR + ✓/✗ เทียบยอดท้ายรายงาน
- รายการให้ตรวจเอง: ชื่อลูกค้าไม่ตรงกัน, Sales จากหัวกลุ่ม, วันที่ไม่มีเลข Invoice, แถว IR ที่ `Total + Vat − WH ≠ Rec. Amt.`

## 5.1 หน้าตาแอพ (mockup: https://claude.ai/artifact/H5RZnd1R2DEWTDKKeseUdr)
ดีไซน์ใหม่ (ไม่ใช้ Perkin ERP design system), ฟอนต์ Taviraj (ทวิราช) + IBM Plex Mono (ตัวเลข), สีหลัก #1D4E89
1. **อัปโหลด** — การ์ด 3 ใบ (SS / IR / RR) แต่ละใบบอกชื่อไฟล์, จำนวนแถว, คอลัมน์ที่ใช้; ปุ่ม "ประมวลผล" กดได้เมื่อครบ 3 ไฟล์
2. **สรุปผล** (เน้นสิ่งที่ต้องตามต่อ):
   - บรรทัดเดียว ✓ ยอดรวมตรงท้ายรายงาน 3 ไฟล์
   - การ์ด "เรื่องที่ต้องตามต่อ" (ยอดเงิน + จำนวน Job): IR ≠ RR / มี RR ไม่มี IR / มี IR ยังไม่มี RR / SS > IR (เหลือง, ผลต่างรวม) / SS ยังไม่มีเลข Invoice
   - Job ใน SS ไปถึงไหน: SS → พบใน IR → พบใน RR (+ เตือนเรื่อง Job มีเลข Invoice ใน SS แต่ไม่พบใน IR)
   - ผลต่างสูงสุด 5 อันดับ, ตาราง IR ≠ RR
   - ข้อมูลที่ควรตรวจ (ชื่อลูกค้าไม่ตรง, วันที่ไม่มีเลข Invoice, Sales ว่าง/จากหัวกลุ่ม, เช็ก IR Rec. Amt.)
   - แยกตาม Sales: Job, ไม่ตรง, ผลต่างรวม, อยู่ใน SS อย่างเดียว + ยอด
   - ปุ่มดาวน์โหลด .xlsx
3. **ตาราง** — หน้าตาเหมือน sheet `Job Mapping` ใน Excel (ไฟล์ `2026_12_11_merged_job_mapping.xlsx`): หัวเทาตัวหนา `D9D9D9` + ลูกศร filter, เส้นตาราง `BFBFBF`, ความกว้างคอลัมน์ตาม Excel, Ref.Doc ชื่อเต็ม, สีเต็ม `92D050` / `FFFF00` / `FF5050`, ตรึงหัวตาราง + คอลัมน์ Job No, แถว Total เส้นหนา, แท็บ 4 sheet ด้านล่าง; เพิ่มปุ่มกรองตามสี + ช่องค้นหา + แบ่งหน้า

**Design system** (จาก ui-ux-pro-max: Minimalism & Swiss, density สูงแบบ dashboard, motion น้อย)
- ฟอนต์คง IBM Plex Sans Thai / IBM Plex Mono เพราะ Fira Sans/Fira Code ที่ skill แนะนำไม่มีตัวไทย
- สีหลักคง `#1D4E89` (ใกล้ `#1E40AF` ที่แนะนำ) พื้น `#F6F5F2` การ์ดขาว ตัวอักษร `#17191C` / รอง `#5E6168` (contrast ≥ 4.5:1)
- ทุกหน้า: focus ring 2px `#1D4E89` (`:focus-visible`), cursor pointer + hover 200ms บนปุ่ม/ลิงก์, ปิด transition เมื่อ `prefers-reduced-motion`
- ไอคอนเป็น SVG ไม่ใช้ emoji

ผลจริงรอบ 11/12/2026 ตามกฎใหม่ (IR Total, RR Total): เขียว 327 / เหลือง 90 / แดง 3,385 (กฎเดิมที่ใช้ Rec. Amt.: 4 / 413 / 3,385)

## 6. ประวัติใน Supabase (16/12/2026)
- เก็บทุกรอบที่ประมวลผล: ตาราง `runs` (ยอดรวม, จำนวนสี, summary ทั้งหน้า เป็น jsonb) + `run_jobs` (ทุกแถว Job Mapping)
- บันทึกด้วย function `save_run` ครั้งเดียวใน transaction เดียว (ได้ทั้งหมดหรือไม่ได้เลย) — SQL: `supabase/migrations/20261216000000_job_mapping_history.sql`
- ต่อผ่าน REST ด้วย `urllib` (ไม่เพิ่มแพ็กเกจ) ใช้ service_role key จาก `.env` ฝั่ง server เท่านั้น; เปิด RLS ไม่มี policy → anon key อ่านไม่ได้
- ไม่มี `.env` = แอพทำงานเหมือนเดิม ไม่มีเมนูประวัติ; บันทึกไม่สำเร็จ = ยังได้ไฟล์ .xlsx และหน้าสรุปแจ้งเตือน
- หน้า "ประวัติ": ดูรอบเก่า (สรุป + ตาราง) ได้ แต่ไม่ได้เก็บไฟล์ .xlsx/.xls (ดาวน์โหลดได้เฉพาะรอบล่าสุดที่ประมวลผลในเครื่อง)
- การ์ด "ยังไม่ตรงต่อจากรอบก่อน": Job ที่เป็นสีเหลืองทั้งรอบก่อนหน้าและรอบนี้

## 7. Production บน Vercel (16/12/2026)
- **ไม่เก็บ state ใน server:** หน้าเว็บส่ง 3 ไฟล์ใน request เดียว (`/api/process`, header `X-Files`) เพราะ request ถัดไปอาจไปลงเครื่องอื่น `/api/file` แค่ตรวจชนิดไฟล์แล้วตอบกลับ ไม่เก็บอะไร
- **ขนาด:** Vercel รับ body ≤ 4.5 MB → แอพจำกัด 4.4 MB และเตือนก่อนส่ง (รอบ 11/12 ใช้ ~2.5 MB) ถ้าไฟล์โตเกิน ต้องเปลี่ยนเป็นอัปโหลดตรงเข้า Supabase Storage
- **.xlsx:** เก็บใน bucket `results` (private) ดาวน์โหลดผ่าน signed link อายุ 5 นาที รอบเก่าในประวัติก็ดาวน์โหลดได้
- **Login:** Supabase Auth (อีเมล + รหัสผ่าน) หน้าเว็บขอ token จาก Supabase เอง server ตรวจ token กับ `/auth/v1/user` ทุก request และอีเมลต้องอยู่ใน `ALLOWED_EMAILS` (อีเมลหรือ `@โดเมน`; ว่าง = ห้ามทุกคน) บน Vercel บังคับ login เสมอ
- shortcut: ไม่มีหน้า "ลืมรหัสผ่าน"/รับคำเชิญ — ผู้ดูแลสร้างผู้ใช้พร้อมรหัสผ่านใน Supabase Dashboard; ทำเพิ่มถ้ามีผู้ใช้หลายคนขึ้น

### ขั้นตอน deploy
1. Supabase: SQL Editor → รัน `supabase/migrations/20261216000000_job_mapping_history.sql`
2. Supabase: Authentication → Sign In / Providers → ปิด "Allow new users to sign up"; Users → Add user → Create new user (ใส่อีเมล + รหัสผ่าน, ติ๊ก Auto Confirm)
3. เอาโฟลเดอร์ขึ้น GitHub (repo private) แล้ว Vercel → Add New Project → import repo (Framework: Other)
4. Vercel → Settings → Environment Variables: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`, `ALLOWED_EMAILS` → Deploy
5. เปิด URL ของ Vercel → login → ทดสอบ 3 ไฟล์

### Frontend (16/12/2026)
- หน้าตา (16/12/2026, ปรับตามคำขอ "ไม่ขอบเหลี่ยม ใช้งานง่าย"): มุมโค้งทั้งหมด (radius 10/14/20px, ปุ่ม/ชิป/ค้นหาแบบ pill), เงานุ่ม; สี accent #1D4E89, พื้น #F6F5F2, ฟอนต์ Taviraj (ทวิราช) เหมือนเดิม
- อัปโหลด: กดที่การ์ดตรงไหนก็เลือกไฟล์ได้, แถบความคืบหน้า 3 ช่อง, ปุ่มประมวลผลมี spinner
- ตาราง: เลิกหน้าตาแบบ Excel ในแอพ (ไฟล์ .xlsx ยังเหมือนเดิม) — Ref.Doc ย่อเป็น SS · IR · RR (ชื่อเต็มใน tooltip), Diff เป็น badge สีตามความหมายเดิม และตรึงไว้ขวาสุดตอนเลื่อน, เลิกทาสีแดงช่องยอด
- React + Vite + TS ตามที่เลือก; routing ด้วย hash (`#/table?yellow`) ไม่มี router library; ตัวกรองอยู่ใน URL จึงแชร์ลิงก์ได้
- เครื่องนี้มี Windows Application Control บล็อก binary ที่ไม่ได้ sign: Vite 8 (rolldown) build ไม่ได้ → ใช้ Vite 7 และ override `rollup` เป็น `@rollup/wasm-node` ใน `web/package.json` (esbuild รันได้)

## 8. ไม่ทำ (ยังไม่มีใครขอ)
สิทธิ์แยกตามคน (ทุกคนที่ login เห็นทุกรอบ), ลบรอบเก่า, อัปโหลดไฟล์ใหญ่กว่า 4.4 MB
