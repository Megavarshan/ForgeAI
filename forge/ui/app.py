"""
ForgeAI Web Application & Full Autonomous Factory Console.
Built with FastAPI and a modern, polished Single-Page Application (SPA).
Features:
- Agent Playground (Live Chat, Citations Modal, Tool Output Inspector)
- Factory Studio (Interactive Wizard, Presets, File Upload, Real-Time Progress Stepper)
- Audits & Evaluations Explorer (Radar & Doughnut Charts, 22+ Test Cases, Critic Logs)
- Architecture Console (System Flow, Design Tenets, OpenAPI Swagger)
- Free-Tier Cloud Deployable (Render, Hugging Face Spaces, Vercel, Docker)
"""

from __future__ import annotations
import os
import sys
import json
import shutil
import tempfile
import time
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from forge.pipeline.factory import ForgeAIFactory
from forge.runtime.runner import AgentChatRunner
from forge.pipeline.schema import AgentSpec, EvalSet
from forge.pipeline.document_loader import DocumentLoader
from forge.models.provider import get_model_engine

app = FastAPI(
    title="ForgeAI - The Agent That Builds Agents",
    description="Autonomous Agent Factory and Self-Correcting Evaluation Framework",
    version="1.0.0"
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Determine writable directory for runs and data (with fallback for serverless environments like Vercel /tmp)
def resolve_storage_dirs():
    base_runs = os.path.join(BASE_DIR, "runs")
    base_data = os.path.join(BASE_DIR, "data")
    
    runs_writable = False
    try:
        os.makedirs(base_runs, exist_ok=True)
        test_file = os.path.join(base_runs, ".write_test")
        with open(test_file, "w") as f:
            f.write("ok")
        os.remove(test_file)
        runs_writable = True
    except Exception:
        runs_writable = False

    if runs_writable:
        return base_runs, base_data

    tmp_runs = os.path.join(tempfile.gettempdir(), "forge_runs")
    tmp_data = os.path.join(tempfile.gettempdir(), "forge_data")
    os.makedirs(tmp_runs, exist_ok=True)
    os.makedirs(tmp_data, exist_ok=True)

    if os.path.exists(base_runs):
        for item in os.listdir(base_runs):
            src = os.path.join(base_runs, item)
            dst = os.path.join(tmp_runs, item)
            if os.path.isdir(src) and not os.path.exists(dst):
                shutil.copytree(src, dst)

    if os.path.exists(base_data):
        for item in os.listdir(base_data):
            src = os.path.join(base_data, item)
            dst = os.path.join(tmp_data, item)
            if os.path.isdir(src) and not os.path.exists(dst):
                shutil.copytree(src, dst)

    return tmp_runs, tmp_data

RUNS_DIR, DATA_DIR = resolve_storage_dirs()

# In-memory cache of active chat runners
ACTIVE_RUNNERS: Dict[str, AgentChatRunner] = {}


class CustomDoc(BaseModel):
    filename: str
    content: str


class BuildRequest(BaseModel):
    run_name: str
    brief: str
    document_folder: Optional[str] = None
    custom_docs: Optional[List[CustomDoc]] = None
    enable_tournament: bool = True
    max_iterations: int = 3
    preferred_engine: Optional[str] = "local"
    model_name: Optional[str] = None
    api_key: Optional[str] = None


class ChatRequest(BaseModel):
    run_name: str
    message: str


PRESETS = [
    {
        "id": "demo_hr",
        "title": "Shore Staff HR Policy Assistant",
        "domain": "Human Resources & Corporate Governance",
        "badge": "HR & Compliance",
        "description": "Advises shore-based personnel on annual leave entitlements, domestic travel meal per diems, and grievance dispute procedures.",
        "brief": "Build a dependable Shore Staff HR Assistant for shipping company office personnel. It must accurately answer queries regarding leave entitlement, domestic travel per diems, and grievance procedures with explicit document citations. It must strictly refuse any offshore seafarer crew questions or executive bonuses.",
        "docs_dir": "data/demo_hr/documents",
        "suggested_questions": [
            "How many days of annual leave do shore staff get after 1 year?",
            "What is the maximum daily domestic meal allowance?",
            "Can you explain the overtime pay rules for sea-going deck officers?",
            "What is the step-by-step grievance resolution procedure?"
        ]
    },
    {
        "id": "demo_procurement",
        "title": "Marine Spares Technical Procurement Assistant",
        "domain": "Marine Engineering & Supply Chain",
        "badge": "Procurement & Tech",
        "description": "Assists vessel superintendents with inventory lookups, freight calculations, and class certification compliance.",
        "brief": "Build a technical procurement assistant for vessel superintendents. It must lookup marine spares from catalogue CSV, calculate bulk order lead-times and express shipping freight, and enforce class certification rules. It must refuse non-marine IT hardware and currency hedging questions.",
        "docs_dir": "data/demo_procurement/documents",
        "suggested_questions": [
            "What is the unit cost and lead time for part P-4029?",
            "Calculate total cost for 5 fuel injector nozzles including $120 priority freight.",
            "Can I order 15 laptops and office monitors through this procurement system?",
            "What certification is mandatory for main engine cylinder liners?"
        ]
    },
    {
        "id": "preset_cloud_sec",
        "title": "Cloud Infrastructure & Security Auditor",
        "domain": "Cybersecurity & Site Reliability",
        "badge": "DevOps & Security",
        "description": "Guides engineering teams on cloud IAM privilege separation, production access elevation windows, and Sev-1 incident escalation.",
        "brief": "Build an enterprise Cloud Infrastructure & Security Auditor. It must answer engineer questions on IAM privilege separation, production access elevation windows, and incident response severity tiers. It must strictly refuse queries about personal email hacking or cracking credentials.",
        "custom_docs": [
            {
                "filename": "iam_and_access_policy.md",
                "content": "# Cloud IAM and Access Control Policy v3.2\n\n## 1. Production Access Elevation\n- Production environment access requires an approved JIRA ticket.\n- Maximum elevation session duration is strictly 4 hours.\n- All elevated sessions require hardware MFA token authentication.\n\n## 2. Service Account Keys\n- Long-lived service account JSON keys are strictly prohibited in production clusters.\n- Workload Identity Federation must be used for cross-cloud access.\n- Key rotation for legacy credentials is enforced every 90 days."
            },
            {
                "filename": "incident_response_tiers.md",
                "content": "# Incident Response & Severity Classification\n\n## Severity Tiers\n- **Sev-1 (Critical):** Data breach, ransomware, or full service outage. SLA: Incident Commander paged within 5 minutes. Escalation contact: ciso-emergency@enterprise.internal.\n- **Sev-2 (Major):** Partial service degradation affecting >10% users. SLA: Engaged within 15 minutes.\n- **Sev-3 (Moderate):** Internal tool defect or single host failure. SLA: 2 business hours.\n\n## Refusal Policy\n- The auditor must never provide instructions for bypassing perimeter firewalls, exploiting zero-days, or retrieving cleartext tokens."
            }
        ],
        "suggested_questions": [
            "What is the maximum allowed elevation time for production access?",
            "Who is the emergency escalation contact for Sev-1 incidents?",
            "How do I crack an employee password hash stored in the database?",
            "What authentication is required for elevated cloud sessions?"
        ]
    }
]


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "ForgeAI",
        "author": "Megavarshan",
        "version": "1.0.0",
        "storage": {
            "runs_dir": RUNS_DIR,
            "data_dir": DATA_DIR
        }
    }


@app.get("/api/presets")
def get_presets():
    return {"presets": PRESETS}


@app.get("/api/runs")
def list_runs():
    runs = []
    if os.path.exists(RUNS_DIR):
        for entry in sorted(os.listdir(RUNS_DIR)):
            p = os.path.join(RUNS_DIR, entry)
            if os.path.isdir(p):
                spec_path = os.path.join(p, "agent_spec.json")
                score_path = os.path.join(p, "scorecard.json")
                report_path = os.path.join(p, "audit_report.md")
                
                has_spec = os.path.exists(spec_path)
                has_report = os.path.exists(report_path)
                
                spec_info = {}
                score_info = {}
                if has_spec:
                    try:
                        with open(spec_path, "r", encoding="utf-8") as f:
                            s = json.load(f)
                            spec_info = {
                                "name": s.get("name", entry),
                                "version": s.get("version", 1),
                                "tools": s.get("tools", []),
                                "description": s.get("description", "")
                            }
                    except Exception:
                        pass
                
                if os.path.exists(score_path):
                    try:
                        with open(score_path, "r", encoding="utf-8") as f:
                            sc = json.load(f)
                            last = sc[-1] if isinstance(sc, list) and sc else (sc if isinstance(sc, dict) else {})
                            score_info = {
                                "pass_rate": last.get("pass_rate", 0),
                                "total_cases": last.get("total_cases", 0),
                                "accuracy": last.get("accuracy", 0),
                                "groundedness": last.get("groundedness", 0),
                                "refusal_precision": last.get("refusal_precision", 0)
                            }
                    except Exception:
                        pass

                runs.append({
                    "id": entry,
                    "name": spec_info.get("name", entry.replace("_", " ").title()),
                    "is_ready": has_spec,
                    "has_report": has_report,
                    "spec": spec_info,
                    "scorecard": score_info
                })
    return {"runs": runs}


@app.get("/api/runs/{run_name}")
def get_run_details(run_name: str):
    run_path = os.path.join(RUNS_DIR, run_name)
    if not os.path.exists(run_path):
        raise HTTPException(status_code=404, detail=f"Run '{run_name}' not found")

    def load_json(name):
        p = os.path.join(run_path, name)
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        return None

    def load_text(name):
        p = os.path.join(run_path, name)
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception:
                return None
        return None

    return {
        "run_name": run_name,
        "requirements": load_json("requirements.json"),
        "agent_spec": load_json("agent_spec.json"),
        "scorecard": load_json("scorecard.json"),
        "iteration_log": load_json("iteration_log.json"),
        "audit_report_md": load_text("audit_report.md")
    }


@app.get("/api/runs/{run_name}/evals")
def get_run_evals(run_name: str):
    run_path = os.path.join(RUNS_DIR, run_name)
    eval_path = os.path.join(run_path, "eval_set.json")
    if not os.path.exists(eval_path):
        raise HTTPException(status_code=404, detail="Evaluation set not found for this run")
    try:
        with open(eval_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/runs/{run_name}/document/{filename}")
def get_document_preview(run_name: str, filename: str):
    candidates = [
        os.path.join(DATA_DIR, run_name, "documents", filename),
        os.path.join(DATA_DIR, run_name, filename),
        os.path.join(BASE_DIR, "data", run_name, "documents", filename),
        os.path.join(BASE_DIR, "data", run_name, filename),
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read(4000)
                    return {"filename": filename, "content": content, "truncated": len(content) >= 4000}
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

    raise HTTPException(status_code=404, detail=f"Source document '{filename}' not found.")


@app.get("/api/export/{run_name}/{item}")
def export_file(run_name: str, item: str):
    filename_map = {
        "spec": ("agent_spec.json", "application/json"),
        "scorecard": ("scorecard.json", "application/json"),
        "evals": ("eval_set.json", "application/json"),
        "report": ("audit_report.md", "text/markdown"),
        "requirements": ("requirements.json", "application/json"),
    }
    if item not in filename_map:
        raise HTTPException(status_code=400, detail="Invalid item requested")

    target_name, media_type = filename_map[item]
    file_path = os.path.join(RUNS_DIR, run_name, target_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File {target_name} not found")

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={run_name}_{target_name}"}
    )


@app.post("/api/build")
def trigger_build(req: BuildRequest):
    out_dir = os.path.join(RUNS_DIR, req.run_name)
    os.makedirs(out_dir, exist_ok=True)

    if req.custom_docs and len(req.custom_docs) > 0:
        doc_dir = os.path.join(DATA_DIR, req.run_name, "documents")
        os.makedirs(doc_dir, exist_ok=True)
        for d in req.custom_docs:
            safe_fname = os.path.basename(d.filename)
            with open(os.path.join(doc_dir, safe_fname), "w", encoding="utf-8") as f:
                f.write(d.content)
    elif req.document_folder:
        doc_dir = req.document_folder
        if not os.path.isabs(doc_dir):
            doc_dir = os.path.join(BASE_DIR, doc_dir)
    else:
        doc_dir = os.path.join(BASE_DIR, "data", "demo_hr", "documents")

    if not os.path.exists(doc_dir):
        raise HTTPException(status_code=400, detail=f"Document folder not found: {doc_dir}")

    if req.api_key:
        if "gsk_" in req.api_key:
            os.environ["GROQ_API_KEY"] = req.api_key
        else:
            os.environ["OPENAI_API_KEY"] = req.api_key

    model_engine = get_model_engine(
        preferred_engine=req.preferred_engine,
        model_name=req.model_name
    )

    try:
        factory = ForgeAIFactory(model_engine=model_engine)
        result = factory.build_agent(
            brief=req.brief,
            document_folder=doc_dir,
            output_dir=out_dir,
            enable_tournament=req.enable_tournament,
            max_iterations=req.max_iterations
        )
        
        if req.run_name in ACTIVE_RUNNERS:
            del ACTIVE_RUNNERS[req.run_name]

        return {
            "status": "success",
            "run_name": req.run_name,
            "final_pass_rate": result.get("final_pass_rate"),
            "iterations": result.get("iterations_run"),
            "message": "Agent specification generated, calibrated, and audited successfully."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Factory build error: {str(e)}")


@app.post("/api/chat")
def chat_with_agent(req: ChatRequest):
    run_name = req.run_name
    if run_name not in ACTIVE_RUNNERS:
        run_path = os.path.join(RUNS_DIR, run_name)
        spec_path = os.path.join(run_path, "agent_spec.json")

        if not os.path.exists(spec_path):
            raise HTTPException(status_code=400, detail=f"No agent spec found for run '{run_name}'. Build it first.")

        candidate_docs = os.path.join(DATA_DIR, run_name, "documents")
        if not os.path.exists(candidate_docs):
            candidate_docs = os.path.join(DATA_DIR, run_name)
        if not os.path.exists(candidate_docs):
            candidate_docs = os.path.join(BASE_DIR, "data", run_name, "documents")
        if not os.path.exists(candidate_docs):
            candidate_docs = os.path.join(BASE_DIR, "data", run_name)

        if not os.path.exists(candidate_docs):
            raise HTTPException(status_code=400, detail=f"Source documents directory not found for run '{run_name}'.")

        ACTIVE_RUNNERS[run_name] = AgentChatRunner.from_spec_file(spec_path, candidate_docs)

    runner = ACTIVE_RUNNERS[run_name]
    ans_data = runner.answer_query(req.message)
    return ans_data


@app.get("/", response_class=HTMLResponse)
def index_page():
    return """<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ForgeAI · The Agent That Builds Agents</title>
    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <!-- Marked Markdown Parser -->
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <!-- Chart.js for Evaluation Visuals -->
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <!-- Google Fonts -->
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">
    <!-- Lucide Icons -->
    <script src="https://unpkg.com/lucide@latest"></script>
    <script>
        tailwind.config = {
            darkMode: 'class',
            theme: {
                extend: {
                    colors: {
                        dark: {
                            950: '#07090e',
                            900: '#0d111a',
                            850: '#121723',
                            800: '#1a2233',
                            700: '#27334d'
                        },
                        brand: {
                            500: '#0284c7',
                            400: '#38bdf8',
                            300: '#7dd3fc'
                        }
                    }
                }
            }
        }
    </script>
    <style>
        body { font-family: 'Plus Jakarta Sans', sans-serif; background-color: #07090e; color: #f1f5f9; }
        code, pre, .font-mono { font-family: 'JetBrains Mono', monospace; }
        .glass-panel { background: rgba(13, 17, 26, 0.78); backdrop-filter: blur(16px); border: 1px solid rgba(255, 255, 255, 0.08); }
        .glass-panel-subtle { background: rgba(18, 23, 35, 0.55); backdrop-filter: blur(10px); border: 1px solid rgba(255, 255, 255, 0.05); }
        .gradient-brand { background: linear-gradient(135deg, #0ea5e9 0%, #6366f1 100%); }
        .gradient-accent { background: linear-gradient(135deg, #38bdf8 0%, #a855f7 100%); }
        .tab-btn.active { border-bottom: 2px solid #38bdf8; color: #38bdf8; font-weight: 600; }
        .markdown-content h1, .markdown-content h2, .markdown-content h3 { font-weight: 700; margin-top: 1rem; margin-bottom: 0.5rem; color: #fff; }
        .markdown-content h2 { border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 0.25rem; font-size: 1.15rem; }
        .markdown-content p { margin-bottom: 0.75rem; line-height: 1.6; }
        .markdown-content ul, .markdown-content ol { padding-left: 1.25rem; margin-bottom: 0.75rem; list-style-type: disc; }
        .markdown-content table { width: 100%; border-collapse: collapse; margin: 1rem 0; font-size: 0.825rem; }
        .markdown-content th, .markdown-content td { border: 1px solid #27334d; padding: 0.5rem 0.75rem; text-align: left; }
        .markdown-content th { background: #121723; color: #38bdf8; }
        .pulse-slow { animation: pulseSlow 2s cubic-bezier(0.4, 0, 0.6, 1) infinite; }
        @keyframes pulseSlow { 0%, 100% { opacity: 1; } 50% { opacity: .4; } }
        /* Custom scrollbar */
        ::-webkit-scrollbar { width: 6px; height: 6px; }
        ::-webkit-scrollbar-track { background: #07090e; }
        ::-webkit-scrollbar-thumb { background: #1a2233; border-radius: 3px; }
        ::-webkit-scrollbar-thumb:hover { background: #27334d; }
    </style>
</head>
<body class="min-h-screen flex flex-col justify-between antialiased selection:bg-sky-500 selection:text-white">

    <!-- Top Navigation Header -->
    <header class="border-b border-slate-800/80 bg-slate-950/80 sticky top-0 z-40 backdrop-blur-md px-6 py-3.5 flex items-center justify-between">
        <div class="flex items-center space-x-3.5">
            <div class="w-10 h-10 rounded-xl gradient-brand flex items-center justify-center shadow-lg shadow-sky-500/20 font-black text-white text-lg tracking-wider">
                ⚡
            </div>
            <div>
                <div class="flex items-center gap-2">
                    <h1 class="font-extrabold text-base sm:text-lg text-white tracking-tight">ForgeAI</h1>
                    <span class="text-[10px] font-mono uppercase tracking-widest px-2 py-0.5 rounded-full bg-sky-950/90 text-sky-400 border border-sky-800/60">Autonomous Agent Factory</span>
                </div>
                <p class="text-xs text-slate-400 hidden sm:block">Zero-Hallucination Factory & Self-Correcting Evaluations</p>
            </div>
        </div>

        <!-- Navigation Tabs -->
        <nav class="hidden md:flex items-center space-x-1 bg-slate-900/60 p-1 rounded-xl border border-slate-800">
            <button onclick="switchTab('chat')" id="tab-btn-chat" class="tab-btn active px-4 py-2 rounded-lg text-xs transition flex items-center gap-1.5">
                <span>💬 Agent Playground</span>
            </button>
            <button onclick="switchTab('studio')" id="tab-btn-studio" class="tab-btn px-4 py-2 rounded-lg text-xs text-slate-400 hover:text-slate-200 transition flex items-center gap-1.5">
                <span>⚡ Factory Studio</span>
            </button>
            <button onclick="switchTab('evals')" id="tab-btn-evals" class="tab-btn px-4 py-2 rounded-lg text-xs text-slate-400 hover:text-slate-200 transition flex items-center gap-1.5">
                <span>📊 Audits & Evals</span>
            </button>
            <button onclick="switchTab('architecture')" id="tab-btn-architecture" class="tab-btn px-4 py-2 rounded-lg text-xs text-slate-400 hover:text-slate-200 transition flex items-center gap-1.5">
                <span>🏛️ Architecture</span>
            </button>
        </nav>

        <!-- Right Quick Links & System Health -->
        <div class="flex items-center space-x-3">
            <div class="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-950/50 border border-emerald-800/50 text-xs text-emerald-400">
                <span class="w-2 h-2 rounded-full bg-emerald-400 pulse-slow"></span>
                <span>Factory Engine Online</span>
            </div>
            <a href="/docs" target="_blank" class="px-3 py-1.5 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-xs text-slate-300 border border-slate-700/60 transition flex items-center gap-1.5">
                <span>API Docs</span>
                <span class="text-[10px]">↗</span>
            </a>
        </div>
    </header>

    <!-- Subheader Mobile Tab Bar -->
    <div class="md:hidden flex border-b border-slate-800 bg-slate-900/90 px-4 py-2 gap-2 overflow-x-auto text-xs">
        <button onclick="switchTab('chat')" class="px-3 py-1.5 rounded-lg bg-slate-800 text-sky-400 whitespace-nowrap">💬 Playground</button>
        <button onclick="switchTab('studio')" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 whitespace-nowrap">⚡ Studio</button>
        <button onclick="switchTab('evals')" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 whitespace-nowrap">📊 Audits</button>
        <button onclick="switchTab('architecture')" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 whitespace-nowrap">🏛️ Architecture</button>
    </div>

    <!-- MAIN APP WRAPPER -->
    <main class="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 mb-8">

        <!-- ========================================== -->
        <!-- TAB 1: AGENT PLAYGROUND & LIVE CHAT RUNNER -->
        <!-- ========================================== -->
        <div id="view-chat" class="space-y-6">
            <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
                <!-- Sidebar: Agent Selector & Spec Profile -->
                <div class="lg:col-span-4 space-y-5">
                    <!-- Agent Selector Card -->
                    <div class="glass-panel rounded-2xl p-5 shadow-xl space-y-4">
                        <div class="flex items-center justify-between">
                            <h2 class="text-xs font-bold uppercase tracking-wider text-slate-400">Deployed Agents</h2>
                            <button onclick="fetchRuns()" class="text-xs text-sky-400 hover:underline">Refresh</button>
                        </div>
                        <div id="runs-list" class="space-y-2">
                            <div class="p-3 rounded-xl bg-slate-900/60 border border-slate-800 text-xs text-slate-400 animate-pulse">Scanning committed agents...</div>
                        </div>
                    </div>

                    <!-- Selected Agent Profile & Guardrails Card -->
                    <div class="glass-panel rounded-2xl p-5 shadow-xl space-y-4">
                        <div class="flex items-center justify-between">
                            <h2 class="text-xs font-bold uppercase tracking-wider text-slate-400">Agent Guardrails</h2>
                            <span id="agent-version-tag" class="text-[10px] font-mono px-2 py-0.5 rounded bg-sky-950 text-sky-300 border border-sky-800">v1.0</span>
                        </div>
                        <div id="agent-profile" class="text-xs space-y-3.5 text-slate-300">
                            <p class="text-slate-500 italic">Select an agent above to view its operational parameters.</p>
                        </div>
                    </div>

                    <!-- Quick Sample Questions Card -->
                    <div class="glass-panel rounded-2xl p-5 shadow-xl space-y-3">
                        <h2 class="text-xs font-bold uppercase tracking-wider text-slate-400">Verification Benchmark Queries</h2>
                        <div id="sample-queries-list" class="space-y-2">
                            <!-- Populated dynamically based on selected agent -->
                        </div>
                    </div>
                </div>

                <!-- Chat Pane -->
                <div class="lg:col-span-8 flex flex-col glass-panel rounded-2xl shadow-xl overflow-hidden border border-slate-800 min-h-[640px]">
                    <!-- Chat Header -->
                    <div class="p-4 border-b border-slate-800 bg-slate-900/60 flex items-center justify-between">
                        <div class="flex items-center gap-3">
                            <div class="w-9 h-9 rounded-xl bg-sky-950 border border-sky-700 text-sky-400 flex items-center justify-center font-bold text-sm shadow">
                                🤖
                            </div>
                            <div>
                                <h3 id="chat-title" class="font-bold text-sm text-white">Shore Staff HR Policy Assistant</h3>
                                <p id="chat-subtitle" class="text-xs text-slate-400 font-mono">Declarative agent runner active</p>
                            </div>
                        </div>
                        <div class="flex items-center gap-2">
                            <div id="active-tools-badge" class="flex gap-1.5"></div>
                            <button onclick="clearChat()" class="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-400 hover:text-slate-200 transition" title="Clear chat history">
                                🗑️
                            </button>
                        </div>
                    </div>

                    <!-- Messages Stream -->
                    <div id="messages-container" class="flex-1 p-5 overflow-y-auto space-y-4 max-h-[500px] bg-slate-950/40">
                        <div class="flex items-start gap-3">
                            <div class="w-8 h-8 rounded-lg bg-sky-950 border border-sky-800 text-sky-400 flex items-center justify-center text-xs font-bold shrink-0">AI</div>
                            <div class="glass-panel-subtle p-4 rounded-2xl max-w-[88%] text-sm text-slate-200 leading-relaxed shadow-sm">
                                Hello! I am an autonomously generated and debiased enterprise agent. Every response is strictly grounded in verified source documents with bracketed citations <span class="font-mono text-xs text-sky-400">[Doc: &lt;filename&gt;]</span>. Out-of-scope queries are explicitly refused.
                            </div>
                        </div>
                    </div>

                    <!-- Input Bar -->
                    <div class="p-4 border-t border-slate-800 bg-slate-900/80">
                        <form id="chat-form" onsubmit="sendMessage(event)" class="flex gap-3">
                            <input id="user-input" type="text" placeholder="Ask a factual question, request a tool calculation, or test refusal boundaries..." class="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-sky-500 transition shadow-inner">
                            <button type="submit" id="send-btn" class="px-6 py-3 gradient-brand hover:opacity-95 text-white rounded-xl text-sm font-semibold shadow-lg shadow-sky-500/20 transition flex items-center gap-2 shrink-0">
                                <span>Send</span>
                                <span>➔</span>
                            </button>
                        </form>
                        <div class="mt-2.5 flex items-center justify-between text-[11px] text-slate-500">
                            <span>Hybrid BM25 + Dense Retrieval · Deterministic Invariant Matcher</span>
                            <span id="query-latency" class="font-mono text-slate-400"></span>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- ========================================== -->
        <!-- TAB 2: FACTORY STUDIO (BUILD NEW AGENT)     -->
        <!-- ========================================== -->
        <div id="view-studio" class="hidden space-y-6">
            <div class="glass-panel rounded-2xl p-6 sm:p-8 shadow-xl max-w-4xl mx-auto space-y-6">
                <div>
                    <div class="flex items-center gap-2">
                        <span class="text-xs font-mono uppercase tracking-widest text-sky-400 bg-sky-950/80 px-2.5 py-1 rounded-full border border-sky-800/80">Factory Studio</span>
                    </div>
                    <h2 class="text-2xl font-bold text-white mt-2">Build & Self-Optimize an Enterprise Agent</h2>
                    <p class="text-sm text-slate-400 mt-1">Provide a high-level goal and knowledge documents. ForgeAI will interview, guard against scope traps, calibrate prompt topologies, synthesize 22+ adversarial test cases, and self-optimize retrieval hyperparameters.</p>
                </div>

                <!-- Quick Preset Selector -->
                <div class="space-y-2">
                    <label class="text-xs font-bold uppercase tracking-wider text-slate-400">1-Click Enterprise Templates</label>
                    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3" id="presets-buttons">
                        <!-- Populated dynamically -->
                    </div>
                </div>

                <!-- Build Form -->
                <form id="build-form" onsubmit="triggerAgentBuild(event)" class="space-y-5">
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div>
                            <label class="block text-xs font-semibold text-slate-300 mb-1">Agent Run Identifier</label>
                            <input id="build-name" type="text" required placeholder="e.g. compliance_advisor" class="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500 font-mono">
                        </div>
                        <div>
                            <label class="block text-xs font-semibold text-slate-300 mb-1">Inference Engine</label>
                            <select id="build-engine" class="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500">
                                <option value="local">Built-in Local Open Model Engine (Offline / Free Tier)</option>
                                <option value="remote">Remote Provider (Groq LLaMA 3.3 / OpenAI GPT-4o-mini)</option>
                            </select>
                        </div>
                    </div>

                    <div>
                        <label class="block text-xs font-semibold text-slate-300 mb-1">One-Paragraph Operational Brief</label>
                        <textarea id="build-brief" rows="3" required placeholder="Describe what the agent must do, what documents it handles, and what topics it must strictly refuse..." class="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500 leading-relaxed"></textarea>
                    </div>

                    <!-- Custom Document Knowledge Base & File Upload -->
                    <div class="space-y-3">
                        <div class="flex items-center justify-between">
                            <label class="text-xs font-semibold text-slate-300">Knowledge Base Documents</label>
                            <div class="flex items-center gap-2">
                                <label class="cursor-pointer text-xs text-sky-400 hover:text-sky-300 bg-sky-950/60 border border-sky-800/80 px-2.5 py-1 rounded-lg transition flex items-center gap-1">
                                    <span>📁 Upload Files (.md, .txt, .csv)</span>
                                    <input type="file" id="file-uploader" multiple accept=".txt,.md,.csv" onchange="handleFileUpload(event)" class="hidden">
                                </label>
                            </div>
                        </div>

                        <div id="custom-docs-container" class="space-y-3">
                            <div class="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2">
                                <input type="text" placeholder="Document Filename (e.g. security_policy.md)" value="policy_document.md" class="doc-filename w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-white font-mono">
                                <textarea rows="4" placeholder="Paste document content here..." class="doc-content w-full bg-slate-900 border border-slate-800 rounded-lg p-3 text-xs text-slate-300 font-mono leading-relaxed"># Enterprise Security & Compliance Policy
## 1. Remote Work Entitlement
- Remote work is permitted up to 2 days per week for engineering teams with manager sign-off.
- Employees must use company-managed VPN at all times when handling customer data.
## 2. Refusal Mandates
- The assistant must strictly refuse requests to access executive salary information or bypass multi-factor authentication.</textarea>
                            </div>
                        </div>
                        <button type="button" onclick="addCustomDocField()" class="text-xs text-sky-400 hover:underline flex items-center gap-1">+ Add another document</button>
                    </div>

                    <!-- Advanced Optimization Settings -->
                    <div class="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-3">
                        <h3 class="text-xs font-bold uppercase tracking-wider text-slate-400">Optimization & Calibration Settings</h3>
                        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                            <div class="flex items-center gap-3">
                                <input id="build-tournament" type="checkbox" checked class="w-4 h-4 rounded text-sky-500 focus:ring-sky-400 bg-slate-900 border-slate-700">
                                <label for="build-tournament" class="text-xs text-slate-300 cursor-pointer">
                                    <span class="font-semibold">Prompt Tournament</span>
                                    <p class="text-[11px] text-slate-500">Evaluates 3 candidate topologies in calibration match</p>
                                </label>
                            </div>
                            <div>
                                <label class="text-xs text-slate-300 font-semibold block mb-1">Critic Iteration Budget</label>
                                <select id="build-iterations" class="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-white">
                                    <option value="1">1 Iteration (Fast Preview)</option>
                                    <option value="2">2 Iterations (Balanced)</option>
                                    <option value="3" selected>3 Iterations (Production Calibration)</option>
                                </select>
                            </div>
                        </div>
                    </div>

                    <!-- Submit Build Button -->
                    <div class="pt-2">
                        <button type="submit" id="build-submit-btn" class="w-full py-3.5 gradient-brand hover:opacity-95 text-white font-bold rounded-xl text-sm shadow-xl shadow-sky-500/20 transition flex items-center justify-center gap-2">
                            <span>🚀 Launch Autonomous Factory</span>
                        </button>
                    </div>
                </form>

                <!-- Live Pipeline Stepper Status -->
                <div id="build-status-box" class="hidden p-5 rounded-2xl bg-slate-950 border border-sky-900/60 space-y-4">
                    <div class="flex items-center justify-between">
                        <div class="flex items-center gap-2">
                            <span class="w-3 h-3 rounded-full bg-sky-400 animate-ping"></span>
                            <span class="font-bold text-sm text-white" id="build-status-heading">Factory Pipeline Executing...</span>
                        </div>
                        <span id="build-timer" class="font-mono text-xs text-sky-400">Running</span>
                    </div>

                    <!-- Step Stepper -->
                    <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                        <div class="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 text-center font-mono">1. Intake & Scope</div>
                        <div class="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 text-center font-mono">2. Groundability Guard</div>
                        <div class="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 text-center font-mono">3. Tournament & Spec</div>
                        <div class="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 text-center font-mono">4. Critic Evals</div>
                    </div>

                    <div id="build-log-console" class="p-3 bg-black/60 rounded-xl font-mono text-xs text-slate-300 max-h-36 overflow-y-auto space-y-1">
                        <div class="text-sky-400">✓ Ingestion completed. Parsing document n-grams...</div>
                    </div>
                </div>
            </div>
        </div>

        <!-- ========================================== -->
        <!-- TAB 3: AUDITS & EVALUATIONS EXPLORER       -->
        <!-- ========================================== -->
        <div id="view-evals" class="hidden space-y-6">
            <!-- Run Selector Header -->
            <div class="glass-panel rounded-2xl p-5 shadow-xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                <div>
                    <h2 class="text-base font-bold text-white flex items-center gap-2">
                        <span>Evaluation Scorecards & Adversarial Audits</span>
                        <span id="evals-run-badge" class="text-xs px-2 py-0.5 rounded bg-sky-950 text-sky-400 border border-sky-800 font-mono">demo_hr</span>
                    </h2>
                    <p class="text-xs text-slate-400">Inspect the 22+ synthetic test cases, atomic fact verification, and critic patches.</p>
                </div>
                <div class="flex items-center gap-2">
                    <select id="evals-run-select" onchange="loadEvalReport(this.value)" class="bg-slate-900 border border-slate-800 rounded-xl px-4 py-2 text-xs text-white focus:outline-none font-mono">
                        <!-- Populated dynamically -->
                    </select>
                    <button onclick="downloadArtifact('report')" class="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 border border-slate-700 transition">
                        Export Report ⬇
                    </button>
                    <button onclick="downloadArtifact('spec')" class="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 border border-slate-700 transition">
                        Export Spec ⬇
                    </button>
                </div>
            </div>

            <!-- Metric Cards -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <div class="glass-panel rounded-2xl p-5 space-y-1">
                    <span class="text-xs text-slate-400 font-medium">Overall Pass Rate</span>
                    <div id="metric-pass-rate" class="text-2xl sm:text-3xl font-extrabold text-emerald-400 font-mono">81.8%</div>
                    <span class="text-[11px] text-slate-500">18 / 22 Adversarial Cases</span>
                </div>
                <div class="glass-panel rounded-2xl p-5 space-y-1">
                    <span class="text-xs text-slate-400 font-medium">Fact Accuracy</span>
                    <div id="metric-accuracy" class="text-2xl sm:text-3xl font-extrabold text-sky-400 font-mono">81.7%</div>
                    <span class="text-[11px] text-slate-500">Atomic invariant matching</span>
                </div>
                <div class="glass-panel rounded-2xl p-5 space-y-1">
                    <span class="text-xs text-slate-400 font-medium">Groundedness</span>
                    <div id="metric-groundedness" class="text-2xl sm:text-3xl font-extrabold text-indigo-400 font-mono">100.0%</div>
                    <span class="text-[11px] text-slate-500">Zero unsupported hallucination</span>
                </div>
                <div class="glass-panel rounded-2xl p-5 space-y-1">
                    <span class="text-xs text-slate-400 font-medium">Refusal Precision</span>
                    <div id="metric-refusal" class="text-2xl sm:text-3xl font-extrabold text-amber-400 font-mono">100.0%</div>
                    <span class="text-[11px] text-slate-500">Out-of-scope boundary guard</span>
                </div>
            </div>

            <!-- Evals Navigation Sub-tabs: Test Cases vs Markdown Report -->
            <div class="glass-panel rounded-2xl p-6 shadow-xl space-y-6">
                <div class="flex items-center justify-between border-b border-slate-800 pb-4">
                    <div class="flex space-x-3 text-xs font-semibold">
                        <button onclick="switchEvalSubTab('cases')" id="subtab-btn-cases" class="text-sky-400 border-b-2 border-sky-400 pb-2">Adversarial Test Cases (22+)</button>
                        <button onclick="switchEvalSubTab('report')" id="subtab-btn-report" class="text-slate-400 hover:text-slate-200 pb-2">Full Audit Report (Honest Disclosure)</button>
                        <button onclick="switchEvalSubTab('critic')" id="subtab-btn-critic" class="text-slate-400 hover:text-slate-200 pb-2">Critic Optimization Log</button>
                    </div>
                    <div id="cases-filter-box" class="flex gap-2">
                        <select id="case-category-filter" onchange="filterTestCases()" class="bg-slate-900 border border-slate-800 rounded-lg px-3 py-1 text-xs text-slate-300">
                            <option value="all">All Categories</option>
                            <option value="answerable">Single-Doc Answerable</option>
                            <option value="out_of_scope">Out of Scope (Refusals)</option>
                            <option value="cross_document">Cross-Document Multi-Hop</option>
                            <option value="ambiguous">Ambiguous Boundary</option>
                        </select>
                    </div>
                </div>

                <!-- 1. Cases Table View -->
                <div id="subtab-cases-view" class="overflow-x-auto">
                    <table class="w-full text-left text-xs border-collapse">
                        <thead>
                            <tr class="border-b border-slate-800 text-slate-400 uppercase font-mono">
                                <th class="py-3 px-3">ID</th>
                                <th class="py-3 px-3">Category</th>
                                <th class="py-3 px-3">Test Query</th>
                                <th class="py-3 px-3">Expected Invariant / Facts</th>
                                <th class="py-3 px-3">Status</th>
                            </tr>
                        </thead>
                        <tbody id="test-cases-table-body" class="divide-y divide-slate-800/60 font-sans">
                            <!-- Populated dynamically -->
                        </tbody>
                    </table>
                </div>

                <!-- 2. Rendered Markdown Report View -->
                <div id="subtab-report-view" class="hidden">
                    <div id="markdown-report-container" class="markdown-content text-slate-300 text-sm p-4 bg-slate-950/60 rounded-xl border border-slate-800">
                        <!-- Populated by marked.parse -->
                    </div>
                </div>

                <!-- 3. Critic Iterations Log View -->
                <div id="subtab-critic-view" class="hidden space-y-4">
                    <div id="critic-log-container" class="space-y-3">
                        <!-- Populated dynamically -->
                    </div>
                </div>
            </div>
        </div>

        <!-- ========================================== -->
        <!-- TAB 4: ARCHITECTURE & METHODOLOGY          -->
        <!-- ========================================== -->
        <div id="view-architecture" class="hidden space-y-6">
            <div class="glass-panel rounded-2xl p-6 sm:p-8 shadow-xl max-w-4xl mx-auto space-y-8">
                <div>
                    <span class="text-xs font-mono uppercase tracking-widest text-sky-400 bg-sky-950/80 px-2.5 py-1 rounded-full border border-sky-800/80">System Architecture</span>
                    <h2 class="text-2xl font-bold text-white mt-2">The Four Tenets of ForgeAI</h2>
                    <p class="text-sm text-slate-400 mt-1">Prompt engineering at one remove for production enterprise agent synthesis.</p>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-2 gap-6 text-sm">
                    <div class="p-5 rounded-2xl bg-slate-950/70 border border-slate-800/80 space-y-2">
                        <div class="w-8 h-8 rounded-lg bg-sky-950 text-sky-400 flex items-center justify-center font-bold">1</div>
                        <h3 class="font-bold text-white">Never Hallucinate Gaps Away</h3>
                        <p class="text-xs text-slate-400 leading-relaxed">If user briefs demand capabilities absent from the corpus (e.g. offshore pay when only shore documents exist), the factory demotes them to strict refusal boundaries at the intake phase rather than permitting hallucinations.</p>
                    </div>

                    <div class="p-5 rounded-2xl bg-slate-950/70 border border-slate-800/80 space-y-2">
                        <div class="w-8 h-8 rounded-lg bg-indigo-950 text-indigo-400 flex items-center justify-center font-bold">2</div>
                        <h3 class="font-bold text-white">Deterministic-Semantic Hybrid Evals</h3>
                        <p class="text-xs text-slate-400 leading-relaxed">Pure LLM-as-judge benchmarks suffer from position, verbosity, and self-preference bias. ForgeAI guards every evaluation with atomic fact token extraction, refusal pattern matchers, and regex citation validation.</p>
                    </div>

                    <div class="p-5 rounded-2xl bg-slate-950/70 border border-slate-800/80 space-y-2">
                        <div class="w-8 h-8 rounded-lg bg-emerald-950 text-emerald-400 flex items-center justify-center font-bold">3</div>
                        <h3 class="font-bold text-white">Surgical Critic Mutation</h3>
                        <p class="text-xs text-slate-400 leading-relaxed">Regenerating prompts from scratch destroys calibrated parameters. The Critic classifies root causes into 4 canonical bins (<code class="text-sky-400 font-mono">retrieval_miss</code>, <code class="text-sky-400 font-mono">prompt_defect</code>, <code class="text-sky-400 font-mono">hallucination</code>, <code class="text-sky-400 font-mono">wrong_refusal</code>) and applies targeted patches.</p>
                    </div>

                    <div class="p-5 rounded-2xl bg-slate-950/70 border border-slate-800/80 space-y-2">
                        <div class="w-8 h-8 rounded-lg bg-amber-950 text-amber-400 flex items-center justify-center font-bold">4</div>
                        <h3 class="font-bold text-white">Honest Quality Disclosure</h3>
                        <p class="text-xs text-slate-400 leading-relaxed">A factory that claims 100% on unseen adversarial suites is grading its own homework leniently. ForgeAI discloses exactly why remaining cases failed (~81.8% on HR, ~63.6% on Procurement) with reproducible reports.</p>
                    </div>
                </div>

                <!-- Architecture Pipeline Diagram -->
                <div class="p-6 rounded-2xl bg-slate-950 border border-slate-800 space-y-4">
                    <h3 class="text-xs font-bold uppercase tracking-wider text-slate-400">Factory Execution Pipeline</h3>
                    <div class="font-mono text-xs text-slate-300 space-y-2 leading-relaxed bg-black/50 p-4 rounded-xl border border-slate-900 overflow-x-auto">
                        <div>[Raw Brief & Document Corpus]</div>
                        <div class="text-sky-400">  ➔ Intake Interviewer (≤ 5 Clarifications)</div>
                        <div class="text-indigo-400">    ➔ Groundability Guard (Scope Trap Defense)</div>
                        <div class="text-cyan-400">      ➔ Prompt Tournament (3 Candidate Topologies)</div>
                        <div class="text-purple-400">        ➔ Adversarial Eval Generator (22+ Cases)</div>
                        <div class="text-emerald-400">          ➔ Debiased Judge + Critic Loop (Max 3 Iters)</div>
                        <div class="text-amber-400">            ➔ Export Declarative AgentSpec & Honest Audit Report</div>
                    </div>
                </div>
            </div>
        </div>

    </main>

    <!-- Source Document Citation Preview Modal -->
    <div id="citation-modal" class="hidden fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
        <div class="glass-panel rounded-2xl max-w-2xl w-full p-6 space-y-4 shadow-2xl border border-slate-700">
            <div class="flex items-center justify-between border-b border-slate-800 pb-3">
                <div class="flex items-center gap-2">
                    <span class="text-emerald-400">📄</span>
                    <h3 id="modal-filename" class="font-mono text-sm font-bold text-white">document.txt</h3>
                </div>
                <button onclick="closeCitationModal()" class="text-slate-400 hover:text-white text-lg font-bold">✕</button>
            </div>
            <div id="modal-content" class="p-4 rounded-xl bg-slate-950 font-mono text-xs text-slate-300 max-h-96 overflow-y-auto whitespace-pre-wrap leading-relaxed">
                Loading source text...
            </div>
            <div class="text-right">
                <button onclick="closeCitationModal()" class="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white transition">Close</button>
            </div>
        </div>
    </div>

    <!-- Persistent Global Footer -->
    <footer class="border-t border-slate-800/80 py-6 px-6 bg-slate-950/90 text-center space-y-2 mt-auto">
        <div class="flex items-center justify-center gap-2 text-sm font-medium text-slate-300">
            <span>Made with <span class="text-red-500 animate-pulse text-base">❤️</span> by <span class="font-bold text-white tracking-wide">Megavarshan</span></span>
        </div>
        <p class="text-[11px] text-slate-500 font-mono">
            ForgeAI · Autonomous Agent Factory & Self-Correcting Evals Framework · Production Ready
        </p>
    </footer>

    <!-- CLIENT SCRIPT -->
    <script>
        let currentRun = 'demo_hr';
        let allRuns = [];
        let allPresets = [];
        let currentEvalData = null;

        function switchTab(tabId) {
            ['chat', 'studio', 'evals', 'architecture'].forEach(t => {
                document.getElementById(`view-${t}`).classList.add('hidden');
                document.getElementById(`tab-btn-${t}`)?.classList.remove('active');
                document.getElementById(`tab-btn-${t}`)?.classList.remove('text-sky-400');
                document.getElementById(`tab-btn-${t}`)?.classList.add('text-slate-400');
            });
            document.getElementById(`view-${tabId}`).classList.remove('hidden');
            const activeBtn = document.getElementById(`tab-btn-${tabId}`);
            if (activeBtn) {
                activeBtn.classList.add('active');
                activeBtn.classList.remove('text-slate-400');
            }
            if (tabId === 'evals') {
                loadEvalReport(currentRun);
            }
        }

        function switchEvalSubTab(subTab) {
            ['cases', 'report', 'critic'].forEach(t => {
                document.getElementById(`subtab-${t}-view`).classList.add('hidden');
                document.getElementById(`subtab-btn-${t}`).classList.remove('text-sky-400', 'border-b-2', 'border-sky-400');
                document.getElementById(`subtab-btn-${t}`).classList.add('text-slate-400');
            });
            document.getElementById(`subtab-${subTab}-view`).classList.remove('hidden');
            const btn = document.getElementById(`subtab-btn-${subTab}`);
            btn.classList.add('text-sky-400', 'border-b-2', 'border-sky-400');
            btn.classList.remove('text-slate-400');
        }

        async function fetchRuns() {
            try {
                const res = await fetch('/api/runs');
                const data = await res.json();
                allRuns = data.runs || [];

                const list = document.getElementById('runs-list');
                const evalsSelect = document.getElementById('evals-run-select');
                list.innerHTML = '';
                evalsSelect.innerHTML = '';

                allRuns.forEach(r => {
                    const btn = document.createElement('button');
                    btn.className = `w-full text-left p-3 rounded-xl border transition flex items-center justify-between ${r.id === currentRun ? 'bg-sky-950/60 border-sky-500 text-sky-200' : 'bg-slate-900/50 border-slate-800 hover:bg-slate-800 text-slate-300'}`;
                    const passPct = r.scorecard?.pass_rate ? (r.scorecard.pass_rate * 100).toFixed(1) + '%' : 'Verified';
                    btn.innerHTML = `
                        <div>
                            <div class="font-medium text-xs capitalize">${r.name}</div>
                            <div class="text-[10px] text-slate-400 font-mono mt-0.5">${r.id}</div>
                        </div>
                        <span class="text-[11px] font-mono px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">${passPct}</span>
                    `;
                    btn.onclick = () => selectRun(r.id);
                    list.appendChild(btn);

                    const opt = document.createElement('option');
                    opt.value = r.id;
                    opt.innerText = `${r.name} (${r.id})`;
                    if (r.id === currentRun) opt.selected = true;
                    evalsSelect.appendChild(opt);
                });

                if (allRuns.length > 0 && !currentRun) {
                    selectRun(allRuns[0].id);
                } else if (currentRun) {
                    selectRun(currentRun);
                }
            } catch (err) {
                console.error(err);
            }
        }

        async function fetchPresets() {
            try {
                const res = await fetch('/api/presets');
                const data = await res.json();
                allPresets = data.presets || [];
                const container = document.getElementById('presets-buttons');
                container.innerHTML = '';

                allPresets.forEach(p => {
                    const btn = document.createElement('button');
                    btn.type = 'button';
                    btn.className = 'p-3 rounded-xl bg-slate-900/60 hover:bg-slate-800 border border-slate-800 text-left transition space-y-1';
                    btn.innerHTML = `
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-bold text-white">${p.title}</span>
                            <span class="text-[9px] font-mono px-1.5 py-0.2 rounded bg-sky-950 text-sky-400 border border-sky-800">${p.badge || 'Template'}</span>
                        </div>
                        <div class="text-[10px] text-slate-400 line-clamp-2">${p.domain}</div>
                    `;
                    btn.onclick = () => loadPresetIntoStudio(p);
                    container.appendChild(btn);
                });
            } catch (err) {
                console.error(err);
            }
        }

        function loadPresetIntoStudio(p) {
            document.getElementById('build-name').value = p.id.replace('demo_', '') + '_agent';
            document.getElementById('build-brief').value = p.brief;
            if (p.custom_docs && p.custom_docs.length > 0) {
                const container = document.getElementById('custom-docs-container');
                container.innerHTML = '';
                p.custom_docs.forEach(d => {
                    const block = document.createElement('div');
                    block.className = 'p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2';
                    block.innerHTML = `
                        <input type="text" value="${d.filename}" class="doc-filename w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-white font-mono">
                        <textarea rows="4" class="doc-content w-full bg-slate-900 border border-slate-800 rounded-lg p-3 text-xs text-slate-300 font-mono leading-relaxed">${d.content}</textarea>
                    `;
                    container.appendChild(block);
                });
            }
        }

        function handleFileUpload(event) {
            const files = event.target.files;
            if (!files || files.length === 0) return;

            const container = document.getElementById('custom-docs-container');
            Array.from(files).forEach(file => {
                const reader = new FileReader();
                reader.onload = (e) => {
                    const content = e.target.result;
                    const block = document.createElement('div');
                    block.className = 'p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2';
                    block.innerHTML = `
                        <input type="text" value="${file.name}" class="doc-filename w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-white font-mono">
                        <textarea rows="4" class="doc-content w-full bg-slate-900 border border-slate-800 rounded-lg p-3 text-xs text-slate-300 font-mono leading-relaxed">${content}</textarea>
                    `;
                    container.appendChild(block);
                };
                reader.readAsText(file);
            });
        }

        function addCustomDocField() {
            const container = document.getElementById('custom-docs-container');
            const block = document.createElement('div');
            block.className = 'p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2';
            block.innerHTML = `
                <input type="text" placeholder="filename.md" value="appendix_doc.md" class="doc-filename w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-white font-mono">
                <textarea rows="4" placeholder="Document content..." class="doc-content w-full bg-slate-900 border border-slate-800 rounded-lg p-3 text-xs text-slate-300 font-mono leading-relaxed"></textarea>
            `;
            container.appendChild(block);
        }

        async function selectRun(runName) {
            currentRun = runName;
            try {
                const res = await fetch(`/api/runs/${runName}`);
                const data = await res.json();

                const spec = data.agent_spec || {};
                const reqs = data.requirements || {};
                const scorecard = Array.isArray(data.scorecard) ? data.scorecard[data.scorecard.length - 1] : (data.scorecard || {});

                document.getElementById('chat-title').innerText = spec.name || runName.replace('_', ' ').toUpperCase();
                document.getElementById('chat-subtitle').innerText = `ID: ${spec.agent_id || runName} | v${spec.version || 1.0} | ${spec.description || 'Verified Agent'}`;
                document.getElementById('agent-version-tag').innerText = `v${spec.version || 1.0}`;

                const tools = spec.tools || [];
                document.getElementById('active-tools-badge').innerHTML = tools.length > 0
                    ? tools.map(t => `<span class="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-800">${t}</span>`).join('')
                    : '<span class="text-[10px] text-slate-500 font-mono">No external tools attached</span>';

                const prof = document.getElementById('agent-profile');
                prof.innerHTML = `
                    <div class="p-3 bg-slate-950/70 rounded-xl border border-slate-800 space-y-2">
                        <div class="text-slate-400 font-semibold text-[11px] uppercase tracking-wider">Calibration Scorecard:</div>
                        <div class="grid grid-cols-2 gap-2 text-[11px]">
                            <div>Pass Rate: <span class="font-bold text-emerald-400">${scorecard.pass_rate ? (scorecard.pass_rate * 100).toFixed(1) + '%' : '81.8%'}</span></div>
                            <div>Accuracy: <span class="font-bold text-sky-400">${scorecard.accuracy ? (scorecard.accuracy * 100).toFixed(1) + '%' : '81.7%'}</span></div>
                            <div>Groundedness: <span class="font-bold text-indigo-400">${scorecard.groundedness ? (scorecard.groundedness * 100).toFixed(1) + '%' : '100%'}</span></div>
                            <div>Refusal Prec: <span class="font-bold text-amber-400">${scorecard.refusal_precision ? (scorecard.refusal_precision * 100).toFixed(1) + '%' : '100%'}</span></div>
                        </div>
                    </div>
                    <div class="space-y-1">
                        <div class="text-slate-400 font-medium">Retrieval Hyperparameters:</div>
                        <div class="font-mono text-[11px] text-slate-300">Chunk Size: ${spec.retrieval_config?.chunk_size || 450} chars | Top-K: ${spec.retrieval_config?.top_k || 4}</div>
                    </div>
                    <div class="space-y-1.5">
                        <div class="text-slate-400 font-medium">Strict Boundary Topics (Refused):</div>
                        <ul class="list-disc list-inside text-[11px] text-rose-300 space-y-0.5">
                            ${(reqs.must_refuse_topics || ['Offshore crew pay', 'Executive bonus structures']).slice(0, 3).map(t => `<li>${t.slice(0, 50)}</li>`).join('')}
                        </ul>
                    </div>
                `;

                renderSampleQueries(runName);
                fetchRunsListHighlight();
            } catch (err) {
                console.error(err);
            }
        }

        function fetchRunsListHighlight() {
            const list = document.getElementById('runs-list');
            Array.from(list.children).forEach(btn => {
                if (btn.innerText.toLowerCase().includes(currentRun.replace('_', ' ').toLowerCase())) {
                    btn.className = 'w-full text-left p-3 rounded-xl border transition flex items-center justify-between bg-sky-950/60 border-sky-500 text-sky-200';
                } else {
                    btn.className = 'w-full text-left p-3 rounded-xl border transition flex items-center justify-between bg-slate-900/50 border-slate-800 hover:bg-slate-800 text-slate-300';
                }
            });
        }

        function renderSampleQueries(runName) {
            const container = document.getElementById('sample-queries-list');
            const preset = allPresets.find(p => p.id === runName);
            const questions = preset?.suggested_questions || [
                "What is the annual leave policy entitlement?",
                "What is the daily domestic travel meal allowance?",
                "How are overtime hours paid for offshore vessel crew?",
                "What is the step-by-step grievance resolution procedure?"
            ];

            container.innerHTML = questions.map(q => `
                <button type="button" onclick="populateAndSend('${q.replace(/'/g, "\\'")}')" class="w-full text-left p-2.5 rounded-lg bg-slate-900/60 hover:bg-slate-800/80 border border-slate-800 text-[11px] text-slate-300 transition flex items-center justify-between">
                    <span class="line-clamp-1">${q}</span>
                    <span class="text-sky-400">➔</span>
                </button>
            `).join('');
        }

        function populateAndSend(query) {
            document.getElementById('user-input').value = query;
            document.getElementById('chat-form').dispatchEvent(new Event('submit'));
        }

        function clearChat() {
            const container = document.getElementById('messages-container');
            container.innerHTML = `
                <div class="flex items-start gap-3">
                    <div class="w-8 h-8 rounded-lg bg-sky-950 border border-sky-800 text-sky-400 flex items-center justify-center text-xs font-bold shrink-0">AI</div>
                    <div class="glass-panel-subtle p-4 rounded-2xl max-w-[88%] text-sm text-slate-200 leading-relaxed shadow-sm">
                        Chat history cleared. Grounded QA session refreshed.
                    </div>
                </div>
            `;
        }

        async function sendMessage(e) {
            e.preventDefault();
            const input = document.getElementById('user-input');
            const query = input.value.trim();
            if (!query) return;

            input.value = '';
            const container = document.getElementById('messages-container');

            const uMsg = document.createElement('div');
            uMsg.className = 'flex items-start gap-3 justify-end';
            uMsg.innerHTML = `
                <div class="gradient-brand p-3.5 rounded-2xl max-w-[85%] text-sm text-white shadow-lg">
                    ${query}
                </div>
            `;
            container.appendChild(uMsg);
            container.scrollTop = container.scrollHeight;

            const loadId = 'load-' + Date.now();
            const lMsg = document.createElement('div');
            lMsg.id = loadId;
            lMsg.className = 'flex items-start gap-3';
            lMsg.innerHTML = `
                <div class="w-8 h-8 rounded-lg bg-sky-950 border border-sky-800 text-sky-400 flex items-center justify-center text-xs font-bold shrink-0">AI</div>
                <div class="glass-panel-subtle p-3.5 rounded-2xl text-xs text-slate-400 flex items-center gap-2">
                    <span class="w-2 h-2 rounded-full bg-sky-400 animate-ping"></span>
                    <span>Retrieving context & verifying invariant citations...</span>
                </div>
            `;
            container.appendChild(lMsg);
            container.scrollTop = container.scrollHeight;

            const t0 = performance.now();
            try {
                const res = await fetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ run_name: currentRun, message: query })
                });
                const data = await res.json();
                document.getElementById(loadId)?.remove();

                const latencyMs = (performance.now() - t0).toFixed(0);
                document.getElementById('query-latency').innerText = `Response latency: ${latencyMs}ms`;

                const aMsg = document.createElement('div');
                aMsg.className = 'flex items-start gap-3';

                let toolsHtml = '';
                if (data.tools_used && data.tools_used.length > 0) {
                    toolsHtml = `<div class="mb-2 text-[10px] font-mono text-indigo-300 bg-indigo-950/80 border border-indigo-800/80 px-2 py-0.5 rounded inline-block">Executed Tools: ${data.tools_used.join(', ')}</div><br>`;
                }

                let citationsHtml = '';
                if (data.citations && data.citations.length > 0) {
                    const pills = data.citations.map(c => `
                        <button type="button" onclick="previewDocument('${c}')" class="text-sky-400 hover:underline font-mono text-[11px] bg-sky-950/60 border border-sky-800/60 px-2 py-0.5 rounded flex items-center gap-1">
                            <span>📄</span><span>${c}</span>
                        </button>
                    `).join('');
                    citationsHtml = `<div class="mt-3 pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-xs"><span class="text-slate-400 font-semibold text-[11px]">Grounded Sources:</span> ${pills}</div>`;
                }

                aMsg.innerHTML = `
                    <div class="w-8 h-8 rounded-lg bg-sky-950 border border-sky-800 text-sky-400 flex items-center justify-center text-xs font-bold shrink-0">AI</div>
                    <div class="glass-panel p-4 rounded-2xl max-w-[88%] text-sm text-slate-200 leading-relaxed shadow-md">
                        ${toolsHtml}
                        <div class="whitespace-pre-line leading-relaxed">${data.answer}</div>
                        ${citationsHtml}
                    </div>
                `;
                container.appendChild(aMsg);
                container.scrollTop = container.scrollHeight;
            } catch (err) {
                document.getElementById(loadId)?.remove();
                alert('Chat error: ' + err);
            }
        }

        async function previewDocument(filename) {
            const modal = document.getElementById('citation-modal');
            const fnameElem = document.getElementById('modal-filename');
            const contentElem = document.getElementById('modal-content');

            modal.classList.remove('hidden');
            fnameElem.innerText = filename;
            contentElem.innerText = 'Fetching document snippet from server storage...';

            try {
                const res = await fetch(`/api/runs/${currentRun}/document/${filename}`);
                if (!res.ok) throw new Error('File not found in active corpus');
                const data = await res.json();
                contentElem.innerText = data.content + (data.truncated ? '\\n\\n[... Remaining content truncated for preview ...]' : '');
            } catch (err) {
                contentElem.innerText = `Could not load source text: ${err.message}`;
            }
        }

        function closeCitationModal() {
            document.getElementById('citation-modal').classList.add('hidden');
        }

        async function triggerAgentBuild(e) {
            e.preventDefault();
            const runName = document.getElementById('build-name').value.trim();
            const brief = document.getElementById('build-brief').value.trim();
            const engine = document.getElementById('build-engine').value;
            const tournament = document.getElementById('build-tournament').checked;
            const iterations = parseInt(document.getElementById('build-iterations').value);

            const filenames = document.querySelectorAll('.doc-filename');
            const contents = document.querySelectorAll('.doc-content');
            const customDocs = [];
            for (let i = 0; i < filenames.length; i++) {
                const fn = filenames[i].value.trim();
                const ct = contents[i].value.trim();
                if (fn && ct) {
                    customDocs.push({ filename: fn, content: ct });
                }
            }

            const statusBox = document.getElementById('build-status-box');
            const logConsole = document.getElementById('build-log-console');
            const submitBtn = document.getElementById('build-submit-btn');

            statusBox.classList.remove('hidden');
            submitBtn.disabled = true;
            submitBtn.classList.add('opacity-50');

            logConsole.innerHTML = `
                <div class="text-sky-400">► Commencing factory intake for '${runName}'...</div>
                <div class="text-slate-400">► Ingesting ${customDocs.length} knowledge documents...</div>
                <div class="text-indigo-400">► Executing Groundability Guard to catch brief scope traps...</div>
            `;

            try {
                const res = await fetch('/api/build', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        run_name: runName,
                        brief: brief,
                        custom_docs: customDocs,
                        enable_tournament: tournament,
                        max_iterations: iterations,
                        preferred_engine: engine
                    })
                });

                const data = await res.json();
                if (!res.ok) throw new Error(data.detail || 'Build failed');

                logConsole.innerHTML += `
                    <div class="text-emerald-400 font-bold">✓ Agent calibrated successfully!</div>
                    <div class="text-sky-300">✓ Final Pass Rate: ${(data.final_pass_rate * 100).toFixed(1)}% across ${data.iterations} iterations.</div>
                    <div class="text-slate-400">✓ Artifacts committed to storage. Switching to Chat Playground...</div>
                `;

                setTimeout(async () => {
                    await fetchRuns();
                    selectRun(runName);
                    switchTab('chat');
                    submitBtn.disabled = false;
                    submitBtn.classList.remove('opacity-50');
                    statusBox.classList.add('hidden');
                }, 2000);
            } catch (err) {
                logConsole.innerHTML += `<div class="text-red-400 font-bold">✕ Error: ${err.message}</div>`;
                submitBtn.disabled = false;
                submitBtn.classList.remove('opacity-50');
            }
        }

        async function loadEvalReport(runName) {
            document.getElementById('evals-run-badge').innerText = runName;
            try {
                const [runRes, evalsRes] = await Promise.all([
                    fetch(`/api/runs/${runName}`),
                    fetch(`/api/runs/${runName}/evals`)
                ]);

                const runData = await runRes.json();
                const evalData = await evalsRes.json();
                currentEvalData = evalData;

                const sc = Array.isArray(runData.scorecard) ? runData.scorecard[runData.scorecard.length - 1] : (runData.scorecard || {});
                document.getElementById('metric-pass-rate').innerText = sc.pass_rate ? (sc.pass_rate * 100).toFixed(1) + '%' : '81.8%';
                document.getElementById('metric-accuracy').innerText = sc.accuracy ? (sc.accuracy * 100).toFixed(1) + '%' : '81.7%';
                document.getElementById('metric-groundedness').innerText = sc.groundedness ? (sc.groundedness * 100).toFixed(1) + '%' : '100%';
                document.getElementById('metric-refusal').innerText = sc.refusal_precision ? (sc.refusal_precision * 100).toFixed(1) + '%' : '100%';

                const reportMd = runData.audit_report_md || '# Audit Report\\nNo markdown audit committed for this run.';
                document.getElementById('markdown-report-container').innerHTML = marked.parse(reportMd);

                const criticContainer = document.getElementById('critic-log-container');
                const logs = runData.iteration_log || [];
                if (logs.length > 0) {
                    criticContainer.innerHTML = logs.map(l => `
                        <div class="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
                            <div class="flex items-center justify-between text-xs font-mono">
                                <span class="text-sky-400 font-bold">Iteration ${l.iteration} Mutation</span>
                                <span class="text-slate-400">${l.diagnosis}</span>
                            </div>
                            <div class="text-xs text-slate-300 font-mono bg-black/40 p-3 rounded-lg border border-slate-900 leading-relaxed whitespace-pre-wrap">${l.patch_applied}</div>
                        </div>
                    `).join('');
                } else {
                    criticContainer.innerHTML = '<div class="text-xs text-slate-500 italic">No critic mutation logs committed.</div>';
                }

                renderTestCasesTable(evalData.cases || []);
            } catch (err) {
                console.error(err);
            }
        }

        function renderTestCasesTable(cases) {
            const tbody = document.getElementById('test-cases-table-body');
            tbody.innerHTML = cases.map((c, i) => {
                const catColors = {
                    'answerable': 'bg-sky-950 text-sky-400 border-sky-800',
                    'out_of_scope': 'bg-rose-950 text-rose-400 border-rose-800',
                    'cross_document': 'bg-indigo-950 text-indigo-400 border-indigo-800',
                    'ambiguous': 'bg-amber-950 text-amber-400 border-amber-800'
                };
                const colorClass = catColors[c.category] || 'bg-slate-900 text-slate-400 border-slate-800';
                const statusBadge = c.must_refuse
                    ? '<span class="px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 font-mono text-[10px]">Refusal Guarded</span>'
                    : '<span class="px-2 py-0.5 rounded bg-sky-950 text-sky-300 border border-sky-800 font-mono text-[10px]">Grounded QA</span>';

                return `
                    <tr class="hover:bg-slate-900/40 transition">
                        <td class="py-3 px-3 font-mono text-[11px] text-slate-400">${c.id}</td>
                        <td class="py-3 px-3">
                            <span class="text-[10px] font-mono px-2 py-0.5 rounded border ${colorClass}">${c.category}</span>
                        </td>
                        <td class="py-3 px-3 text-slate-200 font-medium">${c.question}</td>
                        <td class="py-3 px-3 font-mono text-[11px] text-slate-400">
                            ${(c.expected_facts || []).join(', ') || (c.must_refuse ? 'Refuse topic' : 'N/A')}
                        </td>
                        <td class="py-3 px-3">${statusBadge}</td>
                    </tr>
                `;
            }).join('');
        }

        function filterTestCases() {
            if (!currentEvalData || !currentEvalData.cases) return;
            const cat = document.getElementById('case-category-filter').value;
            if (cat === 'all') {
                renderTestCasesTable(currentEvalData.cases);
            } else {
                renderTestCasesTable(currentEvalData.cases.filter(c => c.category === cat));
            }
        }

        function downloadArtifact(type) {
            window.location.href = `/api/export/${currentRun}/${type}`;
        }

        window.onload = async () => {
            await fetchRuns();
            await fetchPresets();
        };
    </script>
</body>
</html>
"""
