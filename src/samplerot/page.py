"""The demo page: a fruit stall. Each example is an apple, and a slider moves through the releases."""

import json
from html import escape
from pathlib import Path

NAMES = {"scikit-learn": "scikit-learn 0.20.0 to 1.7.2", "networkx": "NetworkX 2.2 to 3.5", "scikit-image": "scikit-image 0.14.0 to 0.25.2"}


def build(study, sources):
    ex = []
    for e in study["examples"]:
        lines = sources[e["name"]].splitlines()
        seen, probs = set(), []
        for p in e["problems"]:
            if p["what"] in seen:
                continue
            seen.add(p["what"])
            c = study["causes"][p["what"]]
            code = lines[p["line"] - 1].strip()[:110]
            probs.append([p["line"], code, p["say"], c["since"], c["said"] or "", c["now"] or "", int(p["start"])])
        ex.append([e["name"], "".join(map(str, e["bad"])), probs])
    causes = sorted(study["causes"].items(), key=lambda t: (-t[1]["n"], t[0]))
    top = max(c["n"] for _, c in causes)
    rows = "".join(
        f'<li><b class="n"><i style="width:{70 * c["n"] / top:.0f}%"></i>{c["n"]}</b><div><code>{escape(w)}</code><small>first missing in {escape(c["since"])}</small>'
        f"<p>{escape(note(c))}</p></div></li>"
        for w, c in causes[:12]
    )
    sc = study["scores"]
    table = "".join(
        f'<tr><th scope="row">{NAMES[n]}{"<br><small>set aside while building</small>" if n != "scikit-learn" else "<br><small>used while building</small>"}</th>'
        f"<td>{s['flagged']} of {s['old']}</td><td>{study['at import'][n]}</td><td>{s['mypy']}, {MYPY_RIGHT[n]} right</td><td>{TRUE_ALARMS[n]} of {s['new']}</td><td>{s['mypy alarms']} of {s['new']}</td></tr>"
        for n, s in sc.items()
    )
    data = json.dumps({"rel": study["releases"], "ex": ex}, separators=(",", ":")).replace("</", "<\\/")
    n = sum(e["bad"][-1] for e in study["examples"])
    page = (Path(__file__).parent / "data" / "page.html").read_text(encoding="utf-8")
    for k, v in {"DATA": data, "BAD": str(n), "ALL": str(len(ex)), "PCT": f"{100 * n / len(ex):.0f}", "CAUSES": rows, "MORE": str(len(causes) - 12), "TABLE": table, "OTHERS": str(study["with others"]), "LAST": str(len(study["releases"]) - 1)}.items():
        page = page.replace(f"@@{k}@@", v)
    return page


# Flags on current examples that I checked by hand and found wrong. The one flag on scikit-learn is a real bug.
# mypy's flags on the old examples that I checked and found right.
MYPY_RIGHT = {"scikit-learn": 53, "networkx": 15, "scikit-image": 36}
TRUE_ALARMS = {"scikit-learn": 0, "networkx": 0, "scikit-image": 0}


def note(c):
    said = c["said"][:260] + ("..." if len(c["said"]) > 260 else "")
    return said or (c["now"][:1].upper() + c["now"][1:] + "." if c["now"] else "The releases checked gave no warning that could be found.")
