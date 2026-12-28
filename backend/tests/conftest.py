import sys
from pathlib import Path

# Let tests import main.py and markov.py the same way uvicorn does from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
