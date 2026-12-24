# Assura: 3-minute demo

பேச வேண்டிய வரிகள் English-ல், மேடைக் குறிப்புகள் தமிழில். எல்லாப் பெயர்களும் synthetic data.

## மேடை ஏறும் முன் (5 நிமிடம்)

- [ ] மூன்று tab-களில் sign in செய்து வையுங்கள்: Lotus Care hospital, Arogya Shield insurer, patient **Kavita** (logins: [CREDENTIALS.md](../CREDENTIALS.md)).
- [ ] Patient tab-ல் Voice language **தமிழ்** தேர்ந்தெடுத்து, mic permission கொடுத்து, ஒருமுறை கேட்டுப் பாருங்கள். "no Tamil voice" அறிவிப்பு வந்தால், பதிலை நீங்களே வாசியுங்கள் (அல்லது Tamil voice உள்ள phone / Edge பயன்படுத்துங்கள்).
- [ ] `data/packets/p07_room_rent_over_cap` folder-ஐத் திறந்து வையுங்கள்.
- [ ] Live site-ஐப் பயன்படுத்தினால், 5 நிமிடம் முன் ஒருமுறை திறந்து server-ஐ எழுப்புங்கள் (Render free tier தூங்கும்), Kavita-வின் rejected claim இருக்கிறதா என்று பாருங்கள்.
- [ ] **p07-ஐ ஏற்கனவே submit செய்த database-ல் மீண்டும் செய்தால் "Duplicate" என்று reject பரிந்துரை வரும்.** ஒவ்வொரு ஒத்திகைக்குப் பிறகும் local demo data-வை மீண்டும் seed செய்யுங்கள்; live site-ல் p07-ஐ மேடையில் மட்டும் பயன்படுத்துங்கள்.
- [ ] Backup: local-ல் ஓடும் app, மற்றும் ஒருமுறை முழு demo-வை screen recording.

Local-ல் demo data தயார் செய்ய (`backend/.env`-ல் production database இருக்கலாம், அதனால் **முதல் வரியைத் தவிர்க்காதீர்கள்**):

```powershell
cd backend
$env:DATABASE_URL="sqlite:///./demo.db"; $env:UPLOADS_DIR="./uploads_demo"; $env:BREVO_API_KEY=""; $env:SMTP_HOST=""
.venv\Scripts\python ..\scripts\seed_demo.py
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

## Script

### 0:00 – 0:25  பிரச்சனை

> "Kavita's claim was rejected. In most hospitals she would get one line: *claim rejected*. She doesn't know why, or what to do next. Assura fixes that, for the hospital, the insurer and the patient."

Landing page-ல் மூன்று portals-ஐக் காட்டுங்கள்.

### 0:25 – 1:30  Hospital → Insurer (live)

Lotus Care → **New claim** → Arogya Shield, policy `ASR-HLT-22-0107` → p07 files upload.

> "The hospital uploads the documents. The AI reads them and gives every value a confidence score."

Arogya Shield console-ல் அந்த claim-ஐத் திறங்கள்.

> "Twelve coverage rules ran. Rs. 65,067 of Rs. 102,630 is payable, and every rupee removed points to a policy clause."

"clause 5.1"-ஐ click செய்து quoted text-ஐக் காட்டுங்கள். **Approve** அழுத்தினால் high-risk confirmation வரும் (risk 60%):

> "The AI never decides. The rules calculate, a person approves, and because this one is risky the system asks twice. Everything is audited."

### 1:30 – 2:30  Patient, தமிழில் (உங்கள் முக்கியமான நிமிடம்)

Kavita tab → **Tap and speak** → "என் claim ஏன் நிராகரிக்கப்பட்டது?"

> "Kavita asks in Tamil, and hears the reason in Tamil, taken only from her own claim."

பிறகு claim-ஐத் திறந்து rule reason, policy clause, reviewer note காட்டுங்கள்.

### 2:30 – 3:00  முடிவு

> "AI reads and explains. Rules decide. A human finalizes. Six languages, three portals, a full audit trail. That is Assura."

## Judges கேட்கக்கூடிய கேள்விகள்

| கேள்வி | பதில் |
|---|---|
| What if the AI is wrong? | It only reads and explains. Low-confidence and scanned values are flagged for the reviewer, and no rejection is final without a person. |
| What if the AI service is down? | Status answers and patient messages fall back to built-in templates. A new document that was never read before has to be retried. |
| Is this real data? | No. All patients, policies and hospitals are synthetic. |
| Security? | Separate role tokens, each user sees only their own claims. It is demo-grade: no rate limiting or e-mail verification yet. |
| What next? | Real insurer and hospital integration, rate limiting, payment, OCR testing on real handwriting. |
