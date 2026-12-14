# សំឡេងDub AI — Vercel (Frontend) + Render (Backend)

គម្រោងនេះត្រូវបានបំបែកជា ២ ផ្នែករួចរាល់សម្រាប់ដាក់ពង្រាយ៖

## ១. ដាក់ Backend លើ Render.com (`render_backend/`)
1. បង្កើត Repository ថ្មីលើ GitHub រួច Upload ឯកសារទាំងអស់ក្នុងថត `render_backend/`។
2. ចូលទៅកាន់ [Render.com](https://render.com) → **New +** → **Web Service** → ភ្ជាប់ Repo នោះ។
3. ជ្រើសរើស **Docker** (ឬ Blueprint `render.yaml`) → Plan: **Free** → ចុច **Create Web Service**។
4. រង់ចាំ Build រួចរាល់ អ្នកនឹងទទួលបាន URL ឧទាហរណ៍៖ `https://somlengdub-api.onrender.com`។

## ២. ដាក់ Frontend លើ Vercel (`vercel_frontend/`)
1. Upload ថត `vercel_frontend/` ទៅ GitHub (ឬប្រើ `npx vercel --prod`)។
2. ពេលបើកគេហទំព័រ Vercel របស់អ្នក សូមបិទភ្ជាប់ Render URL (`https://somlengdub-api.onrender.com`) ចូលក្នុងប្រអប់ **Render Backend URL** នៅខាងលើ រួចចុច **ភ្ជាប់ (Connect)**។
3. ឥឡូវនេះអ្នកអាចបង្ហោះវីដេអូ បំប្លែងសំឡេងដោយ Whisper AI បកប្រែពិត បញ្ចេញសំឡេង **Piseth / Sreymom** និងទាញយកវីដេអូ **MP4** បានពេញលេញ!
