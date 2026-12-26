"""The Help page: the document pages/help.md, with a link to the student's current term."""
from compendium import document
from compendium.library import views
from compendium.library.addresses import EDIT, NEW
from compendium.library.forms import word


def help_page(lib) -> str:
    terms = lib.addresses.visible
    text = views.fill("help.md", {"TERM": f"{'Edit' if terms else 'Add'} your {word(lib)}", "TERM_HREF": f"{EDIT}/{terms[0].slug}" if terms else NEW})
    around = views.bar(lib, "help") + views.fill("search-dialog.html", {}) + views.ask_panel(lib)
    return lib.renderer.page(document.render_text(text), (around, ""))
