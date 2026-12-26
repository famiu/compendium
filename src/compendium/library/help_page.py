"""The Help page: the document pages/help.md, with a link to the student's current term and an example of a request in class notes."""
import re

from compendium import document
from compendium.library import views
from compendium.library.addresses import EDIT, NEW
from compendium.library.forms import word

EXAMPLE = "EXAMPLE"  # a paragraph that the example takes the place of, as a document holds no HTML


def help_page(lib) -> str:
    terms = lib.addresses.visible
    text = views.fill("help.md", {"TERM": f"{'Edit' if terms else 'Add'} your {word(lib)}", "TERM_HREF": f"{EDIT}/{terms[0].slug}" if terms else NEW,
                                  "EXAMPLE": EXAMPLE})
    content = document.render_text(text)
    with lib.renderer.turn():  # its maths is drawn by the engine, which one thread uses at a time
        transcribed = document.render_fragment(views.part("help-example.md"))
    example = views.fill("help-example.html", {"TRANSCRIBED": transcribed})
    content["BODY"] = re.sub(f"<p[^>]*>{EXAMPLE}</p>", lambda _: example, content["BODY"])
    style = f'<style>\n{views.fill("help.css", {"HAND": views.FONT_PREFIX + "reenie-beanie.woff2"})}</style>'
    around = style + views.bar(lib, "help") + views.fill("search-dialog.html", {}) + views.ask_panel(lib)
    return lib.renderer.page(content, (around, ""))
