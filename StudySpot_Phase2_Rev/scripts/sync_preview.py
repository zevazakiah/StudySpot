"""Regenerate the static GitHub Pages preview (docs/) from web/. Run after editing web/."""
from pathlib import Path
import re

appRoot = Path(__file__).resolve().parents[1]
webDir, docsDir = appRoot / "web", appRoot.parent / "docs"


def buildPreview():
    page = (webDir / "index.html").read_text(encoding="utf-8")
    page = page.replace('href="/assets/', 'href="./assets/').replace('href="/manifest', 'href="./manifest')
    page = page.replace('<script src="/assets/app.js" defer></script>',
                        '<script src="./assets/local-data.js" defer></script>\n<script src="./assets/app.js" defer></script>')
    page = re.sub(r'<details id="ml-discovery".*?</details>\n', "", page, flags=re.S)
    page = page.replace("AoL development build", "AoL browser preview")
    return {docsDir / "index.html": page,
            docsDir / "assets" / "app.js": (webDir / "app.js").read_text(encoding="utf-8"),
            docsDir / "assets" / "styles.css": (webDir / "styles.css").read_text(encoding="utf-8")}


if __name__ == "__main__":
    for target, content in buildPreview().items():
        target.write_text(content, encoding="utf-8", newline="\n")
