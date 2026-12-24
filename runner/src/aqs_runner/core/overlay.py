"""On-screen guidance drawn OVER the app: a narration banner and a highlight box.

Both are new elements added to the page. The app's own elements are never edited (no style or
attribute changes on them); the only side effect on the app is scrolling the target into view.

The JavaScript below is fixed text owned by this module. Values (narration text, the element)
are passed as arguments, never glued into the script, and nothing from a manifest is executed.
"""

from __future__ import annotations

_NARRATION_JS = """
let box = document.getElementById('aqs-narration');
const text = arguments[0];
if (!text) { if (box) { box.remove(); } return; }
if (!box) {
  box = document.createElement('div');
  box.id = 'aqs-narration';
  box.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;padding:14px 24px;' +
    'background:rgba(20,20,60,0.92);color:#fff;font:18px/1.4 sans-serif;pointer-events:none;';
  document.documentElement.appendChild(box);
}
box.textContent = text;
"""

_HIGHLIGHT_JS = """
const el = arguments[0];
el.scrollIntoView({block: 'center', inline: 'center'});
let h = document.getElementById('aqs-highlight');
if (!h) {
  h = document.createElement('div');
  h.id = 'aqs-highlight';
  h.style.cssText = 'position:absolute;z-index:2147483646;pointer-events:none;box-sizing:border-box;' +
    'border:3px solid #ff9800;border-radius:6px;box-shadow:0 0 0 4px rgba(255,152,0,0.35);';
  document.documentElement.appendChild(h);
}
const r = el.getBoundingClientRect();
h.style.left = (r.left + window.pageXOffset - 4) + 'px';
h.style.top = (r.top + window.pageYOffset - 4) + 'px';
h.style.width = (r.width + 8) + 'px';
h.style.height = (r.height + 8) + 'px';
"""

_CLEAR_HIGHLIGHT_JS = """
const h = document.getElementById('aqs-highlight');
if (h) { h.remove(); }
"""


def show_narration(driver, text: str | None) -> None:
    """Show `text` in the banner at the bottom of the page. None or empty removes the banner."""
    driver.execute_script(_NARRATION_JS, text or "")


def highlight(driver, element) -> None:
    """Draw the highlight box around `element` (an overlay; the element itself is untouched)."""
    driver.execute_script(_HIGHLIGHT_JS, element)


def clear_highlight(driver) -> None:
    driver.execute_script(_CLEAR_HIGHLIGHT_JS)
