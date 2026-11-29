"""
ForgeAI Web Application & Live Interactive Chat Runner.
Built with FastAPI and responsive, modern HTML5/Vanilla JS.
Provides dual interfaces:
1. Factory Orchestration Console (Run unattended builds, inspect scorecards & audit logs)
2. Interactive Agent Chat UI (Chat with any generated agent with real-time citations & tool logs)
"""

from __future__ import annotations
import os
import json
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from forge.pipeline.factory import ForgeAIFactory
from forge.runtime.runner import AgentChatRunner
from forge.pipeline.schema import AgentSpec
from forge.pipeline.document_loader import DocumentLoader

app = FastAPI(title="ForgeAI - The Agent That Builds Agents", version="1.0.0")

# Cache active runners
ACTIVE_RUNNERS: Dict[str, AgentChatRunner] = {}

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNS_DIR = os.path.join(BASE_DIR, "runs")
DATA_DIR = os.path.join(BASE_DIR, "data")


class BuildRequest(BaseModel):
    run_name: str
    brief: str
    document_folder: str
    enable_tournament: bool = True
    max_iterations: int = 3


class ChatRequest(BaseModel):
    run_name: str
    message: str


@app.get("/api/runs")
def list_runs():
    runs = []
    if os.path.exists(RUNS_DIR):
        for entry in os.listdir(RUNS_DIR):
            p = os.path.join(RUNS_DIR, entry)
            if os.path.isdir(p):
                has_spec = os.path.exists(os.path.join(p, "agent_spec.json"))
                has_report = os.path.exists(os.path.join(p, "audit_report.md"))
                runs.append({
                    "name": entry,
                    "is_ready": has_spec,
                    "has_report": has_report
                })
    return {"runs": runs}


@app.get("/api/runs/{run_name}")
def get_run_details(run_name: str):
    run_path = os.path.join(RUNS_DIR, run_name)
    if not os.path.exists(run_path):
        raise HTTPException(status_code=404, detail="Run not found")

    def load_json(name):
        p = os.path.join(run_path, name)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def load_text(name):
        p = os.path.join(run_path, name)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
        return None

    return {
        "run_name": run_name,
        "requirements": load_json("requirements.json"),
        "agent_spec": load_json("agent_spec.json"),
        "scorecard": load_json("scorecard.json"),
        "iteration_log": load_json("iteration_log.json"),
        "audit_report_md": load_text("audit_report.md")
    }


@app.post("/api/build")
def trigger_build(req: BuildRequest):
    out_dir = os.path.join(RUNS_DIR, req.run_name)
    doc_dir = req.document_folder
    if not os.path.isabs(doc_dir):
        doc_dir = os.path.join(BASE_DIR, doc_dir)

    factory = ForgeAIFactory()
    result = factory.build_agent(
        brief=req.brief,
        document_folder=doc_dir,
        output_dir=out_dir,
        enable_tournament=req.enable_tournament,
        max_iterations=req.max_iterations
    )
    return {"status": "success", "run_name": req.run_name, "message": "Agent built and evaluated successfully."}


@app.post("/api/chat")
def chat_with_agent(req: ChatRequest):
    run_name = req.run_name
    if run_name not in ACTIVE_RUNNERS:
        run_path = os.path.join(RUNS_DIR, run_name)
        spec_path = os.path.join(run_path, "agent_spec.json")
        reqs_path = os.path.join(run_path, "requirements.json")

        if not os.path.exists(spec_path):
            raise HTTPException(status_code=400, detail=f"No agent spec found for run '{run_name}'. Build it first.")

        # Find document folder from data
        candidate_docs = os.path.join(DATA_DIR, run_name, "documents")
        if not os.path.exists(candidate_docs):
            candidate_docs = os.path.join(DATA_DIR, run_name)

        ACTIVE_RUNNERS[run_name] = AgentChatRunner.from_spec_file(spec_path, candidate_docs)

    runner = ACTIVE_RUNNERS[run_name]
    ans_data = runner.answer_query(req.message)
    return ans_data


@app.get("/", response_class=HTMLResponse)
def index_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ForgeAI · The Agent That Builds Agents</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'Plus Jakarta Sans', sans-serif; background: #090d16; color: #f1f5f9; }
        code, pre { font-family: 'JetBrains Mono', monospace; }
        .glass-card { background: rgba(17, 24, 39, 0.7); backdrop-filter: blur(12px); border: 1px solid rgba(255, 255, 255, 0.08); }
        .gradient-text { background: linear-gradient(135deg, #38bdf8 0%, #818cf8 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    </style>
</head>
<body class="min-h-screen flex flex-col">
    <!-- Header -->
    <header class="border-b border-gray-800 bg-gray-950/80 sticky top-0 z-50 px-6 py-4 flex items-center justify-between">
        <div class="flex items-center space-x-3">
            <div class="w-9 h-9 rounded-xl bg-gradient-to-tr from-sky-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-sky-500/20 font-bold text-white text-lg">⚙</div>
            <div>
                <h1 class="font-bold text-lg text-white tracking-tight flex items-center gap-2">ForgeAI <span class="text-xs px-2 py-0.5 rounded-full bg-sky-950 text-sky-400 border border-sky-800">Autonomous Agent Factory</span></h1>
                <p class="text-xs text-gray-400">OceanAI Jr. GenAI Engineer Benchmark Suite</p>
            </div>
        </div>
        <div class="flex items-center space-x-4">
            <span class="text-xs text-emerald-400 flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span> Factory Engine Ready</span>
        </div>
    </header>

    <!-- Main Content -->
    <main class="flex-1 max-w-7xl w-full mx-auto p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        <!-- Sidebar: Active Runs & Agent Selector -->
        <div class="lg:col-span-4 space-y-6">
            <div class="glass-card rounded-2xl p-5 space-y-4 shadow-xl">
                <h2 class="text-sm font-semibold uppercase tracking-wider text-gray-400">Available Deployed Agents</h2>
                <div id="runs-list" class="space-y-2">
                    <div class="p-3 rounded-xl bg-gray-900/60 border border-gray-800 text-sm text-gray-400 animate-pulse">Scanning committed runs...</div>
                </div>
            </div>

            <!-- Agent Specifications & Audit Info -->
            <div class="glass-card rounded-2xl p-5 space-y-4 shadow-xl">
                <h2 class="text-sm font-semibold uppercase tracking-wider text-gray-400">Agent Architecture Profile</h2>
                <div id="agent-profile" class="text-xs space-y-3 text-gray-300">
                    <p class="text-gray-500 italic">Select an agent above to view its declarative specification, retrieval parameters, and scorecard.</p>
                </div>
            </div>
        </div>

        <!-- Chat & QA Execution Pane -->
        <div class="lg:col-span-8 flex flex-col glass-card rounded-2xl shadow-xl overflow-hidden border border-gray-800">
            <!-- Chat Pane Header -->
            <div class="p-4 border-b border-gray-800 bg-gray-900/50 flex items-center justify-between">
                <div>
                    <h3 id="chat-title" class="font-semibold text-white">Live Generic Agent Runner</h3>
                    <p id="chat-subtitle" class="text-xs text-gray-400">Loads any declarative AgentSpec produced by the factory</p>
                </div>
                <div id="active-tools-badge" class="flex gap-2"></div>
            </div>

            <!-- Messages Stream -->
            <div id="messages-container" class="flex-1 p-5 overflow-y-auto space-y-4 min-h-[450px] max-h-[550px] bg-gray-950/40">
                <div class="flex items-start gap-3">
                    <div class="w-8 h-8 rounded-lg bg-sky-900/50 border border-sky-700 text-sky-300 flex items-center justify-center text-xs font-bold">AI</div>
                    <div class="glass-card p-3.5 rounded-2xl max-w-[85%] text-sm text-gray-200">
                        Hello! I am an autonomously generated and tested enterprise agent. Choose an agent from the left pane and ask me questions grounded in verified documentation.
                    </div>
                </div>
            </div>

            <!-- Input Bar -->
            <div class="p-4 border-t border-gray-800 bg-gray-900/60">
                <form id="chat-form" onsubmit="sendMessage(event)" class="flex gap-3">
                    <input id="user-input" type="text" placeholder="Ask a question or test refusal boundaries..." class="flex-1 bg-gray-950 border border-gray-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-sky-500 transition">
                    <button type="submit" class="px-5 py-2.5 bg-gradient-to-r from-sky-500 to-indigo-600 hover:from-sky-400 hover:to-indigo-500 text-white rounded-xl text-sm font-semibold shadow-lg shadow-sky-500/20 transition flex items-center gap-1.5">
                        <span>Send</span>
                    </button>
                </form>
            </div>
        </div>
    </main>

    <footer class="border-t border-gray-900 py-4 px-6 text-center text-xs text-gray-500">
        ForgeAI · OceanAI Jr. GenAI Engineer Assessment · Autonomous Orchestration Pipeline
    </footer>

    <script>
        let currentRun = 'demo_hr';

        async function fetchRuns() {
            try {
                const res = await fetch('/api/runs');
                const data = await res.json();
                const list = document.getElementById('runs-list');
                list.innerHTML = '';
                data.runs.forEach(r => {
                    const btn = document.createElement('button');
                    btn.className = `w-full text-left p-3 rounded-xl border transition flex items-center justify-between ${r.name === currentRun ? 'bg-sky-950/60 border-sky-500 text-sky-200' : 'bg-gray-900/50 border-gray-800 hover:bg-gray-800 text-gray-300'}`;
                    btn.innerHTML = `
                        <div>
                            <div class="font-medium text-sm capitalize">${r.name.replace('_', ' ')}</div>
                            <div class="text-[11px] text-gray-400">${r.name.includes('hr') ? 'Shore Staff HR Policies' : 'Marine Spares Procurement'}</div>
                        </div>
                        <span class="text-xs px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">Verified</span>
                    `;
                    btn.onclick = () => selectRun(r.name);
                    list.appendChild(btn);
                });
                if (data.runs.length > 0) {
                    selectRun(currentRun || data.runs[0].name);
                }
            } catch (err) {
                console.error(err);
            }
        }

        async function selectRun(runName) {
            currentRun = runName;
            const res = await fetch(`/api/runs/${runName}`);
            const data = await res.json();
            
            document.getElementById('chat-title').innerText = runName === 'demo_hr' ? 'Shore Staff HR Policy Assistant' : 'Marine Spares Technical Procurement Assistant';
            document.getElementById('chat-subtitle').innerText = `Agent ID: ${data.agent_spec?.agent_id || 'Active'} | Version: v${data.agent_spec?.version || 1}`;
            
            // Render Tools Badge
            const tools = data.agent_spec?.tools || [];
            document.getElementById('active-tools-badge').innerHTML = tools.map(t => `<span class="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-800">${t}</span>`).join('');

            // Render Profile & Scorecard
            const prof = document.getElementById('agent-profile');
            const sc = Array.isArray(data.scorecard) ? data.scorecard[data.scorecard.length - 1] : null;
            prof.innerHTML = `
                <div class="p-3 bg-gray-950/60 rounded-xl border border-gray-800 space-y-1.5">
                    <div class="text-gray-400 font-medium">Evaluation Scorecard:</div>
                    <div class="grid grid-cols-2 gap-2 text-[11px]">
                        <div>Pass Rate: <span class="font-bold text-emerald-400">${sc ? (sc.pass_rate * 100).toFixed(1) + '%' : 'N/A'}</span></div>
                        <div>Accuracy: <span class="font-bold text-sky-400">${sc ? (sc.accuracy * 100).toFixed(1) + '%' : 'N/A'}</span></div>
                        <div>Groundedness: <span class="font-bold text-indigo-400">${sc ? (sc.groundedness * 100).toFixed(1) + '%' : 'N/A'}</span></div>
                        <div>Refusal Precision: <span class="font-bold text-amber-400">${sc ? (sc.refusal_precision * 100).toFixed(1) + '%' : 'N/A'}</span></div>
                    </div>
                </div>
                <div class="space-y-1">
                    <div class="text-gray-400 font-medium">Retrieval Configuration:</div>
                    <div class="font-mono text-[11px] text-gray-300">Chunk Size: ${data.agent_spec?.retrieval_config?.chunk_size || 450} | Top-K: ${data.agent_spec?.retrieval_config?.top_k || 4}</div>
                </div>
                <div class="space-y-1">
                    <div class="text-gray-400 font-medium">Strict Boundary Topics (Refused):</div>
                    <ul class="list-disc list-inside text-[11px] text-red-300 space-y-0.5">
                        ${(data.requirements?.must_refuse_topics || []).slice(0, 3).map(t => `<li>${t.slice(0, 45)}...</li>`).join('')}
                    </ul>
                </div>
            `;
        }

        async function sendMessage(e) {
            e.preventDefault();
            const input = document.getElementById('user-input');
            const text = input.value.trim();
            if (!text) return;

            input.value = '';
            const container = document.getElementById('messages-container');

            // Append User Message
            const uMsg = document.createElement('div');
            uMsg.className = 'flex items-start gap-3 justify-end';
            uMsg.innerHTML = `
                <div class="bg-sky-600 p-3.5 rounded-2xl max-w-[85%] text-sm text-white shadow-md">
                    ${text}
                </div>
            `;
            container.appendChild(uMsg);
            container.scrollTop = container.scrollHeight;

            // Loading indicator
            const loadMsg = document.createElement('div');
            loadMsg.className = 'flex items-start gap-3';
            loadMsg.id = 'loading-msg';
            loadMsg.innerHTML = `
                <div class="w-8 h-8 rounded-lg bg-sky-900/50 border border-sky-700 text-sky-300 flex items-center justify-center text-xs font-bold">AI</div>
                <div class="glass-card p-3 rounded-xl text-xs text-gray-400 animate-pulse">
                    Retrieving passages & verifying evidence...
                </div>
            `;
            container.appendChild(loadMsg);
            container.scrollTop = container.scrollHeight;

            try {
                const res = await fetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ run_name: currentRun, message: text })
                });
                const data = await res.json();
                document.getElementById('loading-msg')?.remove();

                const aMsg = document.createElement('div');
                aMsg.className = 'flex items-start gap-3';
                
                let toolBadge = '';
                if (data.tools_used && data.tools_used.length > 0) {
                    toolBadge = `<div class="mb-2 text-[10px] font-mono text-indigo-300 bg-indigo-950/80 border border-indigo-800 px-2 py-0.5 rounded inline-block">Executed Tools: ${data.tools_used.join(', ')}</div><br>`;
                }

                let citationsBadge = '';
                if (data.citations && data.citations.length > 0) {
                    citationsBadge = `<div class="mt-2.5 pt-2 border-t border-gray-800 text-[11px] text-gray-400 flex items-center gap-1.5"><span class="text-emerald-400">📄 Sources:</span> ${data.citations.join(', ')}</div>`;
                }

                aMsg.innerHTML = `
                    <div class="w-8 h-8 rounded-lg bg-sky-900/50 border border-sky-700 text-sky-300 flex items-center justify-center text-xs font-bold">AI</div>
                    <div class="glass-card p-3.5 rounded-2xl max-w-[85%] text-sm text-gray-200">
                        ${toolBadge}
                        <div class="whitespace-pre-line">${data.answer}</div>
                        ${citationsBadge}
                    </div>
                `;
                container.appendChild(aMsg);
                container.scrollTop = container.scrollHeight;
            } catch (err) {
                document.getElementById('loading-msg')?.remove();
                alert('Error querying agent: ' + err);
            }
        }

        window.onload = fetchRuns;
    </script>
</body>
</html>
"""
