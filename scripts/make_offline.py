"""Build the same site as one offline HTML file. Run with an output path."""
import base64
import re
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "public"


def data_uri(path):
    media = {".svg": "image/svg+xml", ".webp": "image/webp", ".woff2": "font/woff2"}[path.suffix]
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{media};base64,{data}"


def build(target):
    html = (SOURCE / "index.html").read_text(encoding="utf-8")
    def stylesheet(match):
        return "<style>" + (SOURCE / match[1]).read_text(encoding="utf-8") + "</style>"

    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', stylesheet, html)

    def script(match):
        code = (SOURCE / match[1]).read_text(encoding="utf-8").replace("</script", r"<\/script")
        return f"<script>{code}</script>"

    html = re.sub(r'<script src="([^"]+)"></script>', script, html)
    embedded = {}

    def embed(match):
        reference = match[0]
        if reference not in embedded:
            embedded[reference] = data_uri(SOURCE / reference)
        return embedded[reference]

    html = re.sub(r"assets/[A-Za-z0-9_.-]+\.(?:webp|svg|woff2)\b", embed, html)
    font_license = (SOURCE / "licenses/LXGW-WenKai-OFL.txt").read_text(encoding="utf-8")
    html = html.replace("</body>", '<script type="text/plain" id="chalk-font-license">' + font_license + "</script></body>")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    destination = Path(sys.argv[1]) if len(sys.argv) == 2 else SOURCE.parent / "artifacts/offline/鼠尾草咖啡厅.html"
    build(destination)
