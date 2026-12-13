import os
import shutil
import socket
import subprocess
import sys

# Ensure we run with the clean Python 3.13 environment if anaconda3 is first on PATH
PY313 = r"C:\Users\91837\AppData\Local\Programs\Python\Python313\python.exe"
if os.path.exists(PY313) and os.path.normcase(sys.executable) != os.path.normcase(PY313):
    sys.exit(subprocess.call([PY313, __file__] + sys.argv[1:]))

# Bridge pure-python / abi3 packages (imageio_ffmpeg, instagrapi, Cryptodome) from anaconda3 if missing in Python 3.13
try:
    ana_site = r"C:\Users\91837\anaconda3\Lib\site-packages"
    py313_site = os.path.join(os.path.dirname(sys.executable), "Lib", "site-packages")
    if os.path.exists(ana_site) and os.path.exists(py313_site):
        for pkg_folder in ("imageio_ffmpeg", "instagrapi", "Cryptodome", "yt_dlp"):
            src = os.path.join(ana_site, pkg_folder)
            dst = os.path.join(py313_site, pkg_folder)
            if os.path.exists(src) and not os.path.exists(dst):
                shutil.copytree(src, dst)
except Exception as e:
    print("Note: optional package sync skipped:", e)

import uvicorn


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8088"))
    lan_ip = _get_lan_ip()
    print(f"Starting ReelCraft AI (Android PWA + Desktop) on:")
    print(f"  Desktop: http://127.0.0.1:{port}")
    print(f"  Android Phone (same Wi-Fi): http://{lan_ip}:{port}")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        timeout_keep_alive=5,
    )
