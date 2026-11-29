"""
Root entrypoint for Hugging Face Spaces (Gradio SDK), Render, or local execution.
Automatically starts the ForgeAI FastAPI server on port 7860 (Hugging Face default) or $PORT.
"""

import os
import sys
import uvicorn

# Ensure the root directory is on the Python path
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from forge.ui.app import app

# ZeroGPU safeguard in case the Space hardware was initialized with ZeroGPU
try:
    import spaces
    @spaces.GPU
    def _zerogpu_init():
        return True
    _zerogpu_init()
except Exception:
    pass

# For Hugging Face Spaces running with Gradio SDK:
# Mount a minimal Gradio interface to satisfy Gradio Space hooks while keeping our custom UI on /
try:
    import gradio as gr
    with gr.Blocks(title="ForgeAI - The Agent That Builds Agents") as demo:
        gr.HTML("""
        <div style="font-family: sans-serif; text-align: center; padding: 2rem;">
            <h2>⚡ ForgeAI is running!</h2>
            <p><a href="/" style="color: #38bdf8; font-weight: bold; font-size: 1.2rem;">👉 Click here if the dashboard did not redirect automatically</a></p>
            <script>window.location.href = '/';</script>
        </div>
        """)
    app = gr.mount_gradio_app(app, demo, path="/gradio")
except Exception:
    pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    host = os.environ.get("HOST", "0.0.0.0")
    print(f"Starting ForgeAI server on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)
