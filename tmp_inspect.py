import urllib.request
import traceback

try:
    with urllib.request.urlopen('http://127.0.0.1:4000/api/signal', timeout=30) as r:
        data = r.read()
        print('status', r.status)
        print('headers', r.getheaders())
        print('content', data.decode('utf-8', errors='replace'))
except Exception:
    traceback.print_exc()
