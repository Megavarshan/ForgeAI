import os
import sys
import uvicorn

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from forge.ui.app import app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    print(f"Starting ForgeAI server on port {port}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=port)
