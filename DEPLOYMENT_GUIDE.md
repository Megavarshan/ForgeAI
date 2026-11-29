# ForgeAI · Free-Tier Cloud Deployment Guide

This guide details how to deploy **ForgeAI** to free cloud hosting platforms.

---

## 1. Hosting Comparison Matrix: Where Should You Host?

| Platform | Free Tier Specs | Serverless vs Continuous | Build & Execution Timeout | Best For | Recommendation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Render.com** | 512 MB RAM, 0.1 vCPU, 750 free hrs/mo | **Continuous Web Service** | No execution timeout; full ASGI streaming | Python / FastAPI Web Apps | ⭐️ **Top Pick for Free Web Apps** |
| **Hugging Face Spaces** | **16 GB RAM**, 2 vCPUs, 50 GB disk | **Continuous Container** | No timeout; full Docker support | AI/Agent Portfolio & Demos | ⭐️ **Top Pick for AI/Agent Projects** |
| **Vercel** | 1024 MB RAM, Ephemeral | **Serverless Lambdas** | **15s function timeout limit**, read-only disk | Next.js & Frontend static sites | ⚠️ **Good for Chat/UI, Limited for Deep Builds** |
| **Koyeb** | 512 MB RAM, 0.1 vCPU | **Continuous Micro-Instance** | No timeout; global edge | Lightweight container / Python | **Strong Alternative** |

### Why Render or Hugging Face Spaces over Vercel?
- **Vercel** is designed for frontend frameworks (Next.js, React) and lightweight serverless functions. Free-tier Python functions on Vercel have a strict **15-second execution timeout** and a read-only filesystem (except `/tmp`). While ForgeAI's chat and report viewer will work on Vercel, long-running agent calibration (such as prompt tournaments or 3-iteration critic optimizations) will be cut off by Vercel's 15s limit.
- **Render.com** and **Hugging Face Spaces** provide **persistent, continuous server environments** where FastAPI and Uvicorn run without execution timeout constraints.

---

## Option 1: Deploy to Render.com (Recommended — 100% Free)

Render automatically detects `render.yaml` or you can configure it via the web dashboard.

### Steps:
1. Push your ForgeAI project to a GitHub repository:
   ```bash
   git init
   git add .
   git commit -m "feat: ForgeAI full web app & deployment configs"
   git branch -M main
   git remote add origin https://github.com/<your-username>/ForgeAI.git
   git push -u origin main
   ```
2. Go to [Render.com](https://render.com) and log in (or sign up with GitHub).
3. Click **New +** ➔ **Web Service**.
4. Select your **ForgeAI** repository.
5. Fill in the settings:
   - **Name:** `forge-ai`
   - **Environment:** `Python 3`
   - **Region:** Pick the closest region (e.g., Frankfurt, Oregon, Singapore)
   - **Branch:** `main`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn forge.ui.app:app --host 0.0.0.0 --port $PORT`
   - **Instance Type:** `Free`
6. Click **Create Web Service**.
7. In ~2 minutes, your app will be live at `https://forge-ai-xxxx.onrender.com`!

---

## Option 2: Deploy to Hugging Face Spaces (Best for AI Showcases — 16GB RAM Free)

Hugging Face Spaces offers **16 GB RAM** and **2 vCPUs** on its completely free community tier.

### Steps:
1. Go to [Hugging Face](https://huggingface.co/spaces) and click **Create new Space**.
2. Space Name: `forge-ai`
3. Space SDK: Select **Docker** ➔ **Blank**.
4. Public / Private: Public.
5. In your local repository, add the Hugging Face space as a remote:
   ```bash
   git remote add hf https://huggingface.co/spaces/<your-hf-username>/forge-ai
   git push hf main --force
   ```
6. Hugging Face will automatically build the `Dockerfile` and launch your live agent factory at:
   `https://huggingface.co/spaces/<your-hf-username>/forge-ai`

---

## Option 3: Deploy to Vercel (Free Serverless)

We have included `vercel.json` and `api/index.py` so ForgeAI can run on Vercel out of the box.

### Prerequisites:
Install the Vercel CLI:
```bash
npm install -g vercel
```

### Steps:
1. In the project root, run:
   ```bash
   vercel
   ```
2. Follow the interactive prompts:
   - Set up and deploy: **Yes**
   - Which scope: Select your personal account
   - Link to existing project: **No**
   - Project name: `forge-ai`
   - In which directory: `./`
3. For production deployment:
   ```bash
   vercel --prod
   ```
4. Your app is live at `https://forge-ai-xxxx.vercel.app`!

*Note on Vercel:* The live chat, audit report explorer, and pre-built agents (`demo_hr`, `demo_procurement`) will run smoothly. When building brand-new agents in the Factory Studio on Vercel, keep optimization iterations to 1 so the job finishes well within the 15-second serverless window.

---

## Option 4: Run via Docker (Any Host / Self-Hosted)

Build and run locally or on any VPS:
```bash
docker build -t forge-ai .
docker run -p 8000:8000 forge-ai
```
Visit `http://localhost:8000`.

---

## Environment Variables (Optional)

ForgeAI is 100% self-contained and operates offline with its built-in open-model engine (zero API keys required). If you wish to enable remote cloud LLMs (e.g. Groq or OpenAI):
- `GROQ_API_KEY`: For fast, free-tier LLaMA 3.3 70B / 8B inference on GroqCloud.
- `OPENAI_API_KEY`: For GPT-4o-mini inference.
- `PORT`: Set automatically by cloud providers (Render, Koyeb, etc.).

---

<p align="center">
  <b>Made with ❤️ by Megavarshan</b><br>
  <sub>ForgeAI · Autonomous Agent Factory & Self-Correcting Evals Framework</sub>
</p>

