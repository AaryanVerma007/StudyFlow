"""Desktop shortcut. Reuse an existing StudyFlow instance on this port."""
import os
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

from werkzeug.serving import make_server

from app import app

port = int(os.getenv("PORT", "5050"))
url = f"http://127.0.0.1:{port}/"
try:
    with urlopen(url + "api/health", timeout=5) as response:
        running = b'"StudyFlow"' in response.read(500)
except (URLError, TimeoutError):
    running = False

if running:
    webbrowser.open(url)
else:
    with make_server("127.0.0.1", port, app, threaded=True) as server:
        print(f"StudyFlow is running at {url}  |  Press Ctrl+C to stop.")
        webbrowser.open(url)
        server.serve_forever()
