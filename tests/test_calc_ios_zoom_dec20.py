"""iPhone zooms in on any text box under 16px and stays zoomed (Dec 20,
QuantiCalc's Concrete "blew up"): the web calculators' boxes, the card
home's search and the switch-calculator list are 16px on a touch screen."""
from pathlib import Path

JS = (Path(__file__).resolve().parents[1] / "web_app/web-calc.js").read_text()


def test_touch_screens_get_16px_boxes_after_the_home_styles():
    rule = ("@media (pointer: coarse), (max-width: 699px){#qsCalc .home "
            "input.find,#qsCalc .head select,#qsCalc input,#qsCalc select,"
            "#qsCalc textarea{font-size:16px}}")
    assert rule in JS
    # it comes after the 15px search box and 14px list it overrides
    assert JS.index(rule) > JS.index("#qsCalc .home input.find{")
    assert JS.index(rule) > JS.index("#qsCalc .head select{")
