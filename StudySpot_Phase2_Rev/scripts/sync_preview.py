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


def buildPreviewPhotos():
    """The dedicated venue-photos folder contains only cleared public-display assets."""
    source = webDir / "venue-photos"
    target = docsDir / "assets" / "venue-photos"
    return {target / photo.name: photo.read_bytes()
            for photo in sorted(source.glob("*.webp"))}


if __name__ == "__main__":
    for target, content in buildPreview().items():
        target.write_text(content, encoding="utf-8", newline="\n")

    for target, content in buildPreviewPhotos().items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
