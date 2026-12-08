"""Sert ce dossier sur 127.0.0.1:8765 et enregistre dans captures/ les PNG que la page lui envoie (POST /capture/<nom>)."""
import http.server
import os
import re

ICI = os.path.dirname(os.path.abspath(__file__))


class Gestionnaire(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ICI, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")        # la page change souvent pendant les essais
        super().end_headers()

    def do_POST(self):
        nom = re.sub(r"[^A-Za-z0-9_.-]", "", self.path.rsplit("/", 1)[-1])
        if not self.path.startswith("/capture/") or not nom.endswith(".png"):
            self.send_error(404)
            return
        os.makedirs(os.path.join(ICI, "captures"), exist_ok=True)
        with open(os.path.join(ICI, "captures", nom), "wb") as fichier:
            fichier.write(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204)
        self.end_headers()


http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Gestionnaire).serve_forever()
