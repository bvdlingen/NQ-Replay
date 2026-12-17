"""PyInstaller entry point for the Tauri desktop backend."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from server import *  # noqa: F403,E402

if __name__ == '__main__':
    host = os.environ.get('NQ_HOST', '127.0.0.1')  # noqa: F405
    port = int(os.environ.get('PORT', '8765'))  # noqa: F405
    print(f'NQ Replay local server on {host}:{port}', flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()  # noqa: F405
