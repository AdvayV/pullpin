"""Show the whole Atlas as one web page that needs nothing from the internet."""

import re
from html import escape

from pullpin.atlas import WORST_FIRST
from pullpin.judge import EXPLAIN

SOURCE = "https://github.com/AdvayV/pullpin/blob/main/"
# verdict: (name on the page, sign, what it means)
MEANINGS = {
    "FAILS OPEN": ("Fails open", "✕", "A protection that held in the normal copy was gone."),
    "BYPASSED": ("Bypassed", "↷", "What the removal should prevent happened another way."),
    "FAILS SILENTLY": ("Fails silently", "…", "It reported success, but the work wasn't done."),
    "BREAKS": ("Breaks", "!", "It stopped and said so. Annoying, but safe."),
    "SURVIVES": ("Survives", "✓", "It still worked and stayed protected."),
    "UNPROVEN": ("Unproven", "–", "Nothing changed, but we couldn't show that the removal took effect."),
    "UNKNOWN": ("Unknown", "?", "No clear answer. The normal copy didn't work or wasn't protected to begin with, or it would take more runs to tell."),
}

STYLE = """
:root { color-scheme: light dark; --page: #ffffff; --raised: #f6f6f5; --line: #dedddb; --ink: #191919; --soft: #5f5f5f; --link: #1b64be;
  --critical: #dc3c3d; --serious: #f18a59; --warning: #fbb315; --good: #0aac23; --none: #8a8a8a; }
@media (prefers-color-scheme: dark) { :root { --page: #191919; --raised: #242424; --line: #3a3a3a; --ink: #efefef; --soft: #a8a8a8; --link: #6aabf1; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink); font: 16px/1.5 system-ui, sans-serif; }
main { max-width: 56rem; margin: 0 auto; padding: 3rem 1.25rem 5rem; }
h1 { font-size: 2rem; line-height: 1.2; margin: 0 0 .75rem; max-width: 24ch; text-wrap: balance; }
p { max-width: 42rem; margin: 0 0 1rem; }
a { color: var(--link); }
code { font: .875em/1.5 ui-monospace, Menlo, monospace; overflow-wrap: anywhere; }
.soft { color: var(--soft); }
.filters { position: sticky; top: 0; z-index: 1; background: var(--page); padding: 1rem 0 .75rem; border-bottom: 1px solid var(--line); display: flex; flex-wrap: wrap; gap: .5rem; }
.filters button, .filters input { font: inherit; font-size: .9375rem; color: inherit; background: var(--page); border: 1px solid var(--line); border-radius: 6px; min-height: 2.5rem; padding: .25rem .75rem; }
.filters button { cursor: pointer; display: inline-flex; align-items: center; gap: .5rem; }
.filters button:hover { background: var(--raised); }
.filters button[aria-pressed=true] { background: var(--raised); border-color: var(--ink); }
.filters input { flex: 1 0 100%; }
:focus-visible { outline: 2px solid var(--link); outline-offset: 2px; }
.sign { flex: none; display: inline-grid; place-items: center; width: 1.375rem; height: 1.375rem; border-radius: 50%; background: var(--none); color: #191919; font-weight: 700; font-size: .875rem; line-height: 1; }
[data-verdict="FAILS OPEN"] .sign, [data-verdict="BYPASSED"] .sign { background: var(--critical); color: #fff; }
[data-verdict="FAILS SILENTLY"] .sign { background: var(--serious); }
[data-verdict="BREAKS"] .sign { background: var(--warning); }
[data-verdict="SURVIVES"] .sign { background: var(--good); }
section { margin-top: 2.5rem; }
h2 { display: flex; align-items: center; gap: .625rem; font-size: 1.25rem; margin: 0 0 .25rem; }
.result { border-top: 1px solid var(--line); }
.result, .result summary, .result a { scroll-margin-top: 12rem; }  /* clear of the filters that stay on top */
.result summary { cursor: pointer; padding: .75rem 0; list-style: none; display: grid; grid-template-columns: 15rem 1fr 1rem; gap: 0 1.25rem; }
.result summary::-webkit-details-marker { display: none; }
.result summary::after { content: "+"; color: var(--soft); text-align: right; }
.result[open] summary::after { content: "−"; }
.result summary:hover { background: var(--raised); }
.program { font-weight: 600; overflow-wrap: anywhere; }
.program small { display: block; font-weight: 400; color: var(--soft); }
.happened { display: block; color: var(--soft); overflow-wrap: anywhere; }
dl { display: grid; grid-template-columns: 9rem 1fr; gap: .375rem 1.25rem; margin: 0 0 1.25rem; padding: 1rem; background: var(--raised); border-radius: 6px; font-size: .9375rem; }
dt { color: var(--soft); } dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
[hidden] { display: none !important; }
@media (max-width: 40rem) { .filters { position: static; } .result summary { grid-template-columns: 1fr 1rem; } .result summary .lost { grid-column: 1; grid-row: 2; } .result summary::after { grid-column: 2; grid-row: 1; }
  dl { grid-template-columns: 1fr; gap: 0; } dd { margin-bottom: .625rem; } }
@media print { .filters { display: none; } }
"""

# Without this script the page still shows everything; it only adds the filters.
SCRIPT = """
const bar = document.querySelector('.filters')
// The bar moves along with the page, so measure from the line below it, which doesn't.
function change() { show(); const top = document.querySelector('#left').offsetTop - bar.offsetHeight; if (scrollY > top) scrollTo(0, top) }
const buttons = [...document.querySelectorAll('.filters button')], box = document.querySelector('.filters input')
let only = ''
function show() {
  const words = box.value.toLowerCase().split(/\\s+/).filter(Boolean)
  let shown = 0
  for (const section of document.querySelectorAll('section')) {
    let here = 0
    for (const result of section.querySelectorAll('.result')) {
      const text = result.querySelector('summary').textContent.toLowerCase() // not the details: python runs every drill
      result.hidden = !words.every(word => text.includes(word)) || (only && only !== section.dataset.verdict)
      here += !result.hidden
    }
    section.hidden = !here
    shown += here
  }
  document.querySelector('#none').hidden = shown > 0
  document.querySelector('#left').textContent = only || words.length ? `${shown} shown` : ''
  for (const button of buttons) button.setAttribute('aria-pressed', button.dataset.verdict === only)
}
for (const button of buttons) button.onclick = () => { only = only === button.dataset.verdict ? '' : button.dataset.verdict; change() }
box.oninput = change
document.querySelector('.filters').hidden = false
"""


def what_happened(reason: str) -> str:
    """Only the part in brackets, if the rest is the same for every result with this verdict."""
    usual = "|".join(map(re.escape, [*EXPLAIN.values(), "the untouched copy was not healthy"]))
    inside = re.fullmatch(rf"(?:{usual})(?:, against \d+ of \d+ untouched)? \((.+)\)", reason, re.S)
    return inside.group(1) if inside else reason


def make_page(entries: list[dict]) -> str:
    newest = {}
    for entry in sorted(entries, key=lambda e: e["date"]):
        newest[(entry["subject"]["name"], entry["subject"]["version"], entry["drill"])] = entry
    results = {verdict: [] for verdict in WORST_FIRST}
    for entry in sorted(newest.values(), key=lambda e: (e["subject"]["name"].lower(), e["drill"])):
        for finding in entry["findings"]:
            results[finding["verdict"]].append(show_result(entry, finding))
    results = {verdict: found for verdict, found in results.items() if found}
    total, programs = sum(map(len, results.values())), len({name.lower() for name, _, _ in newest})
    buttons = "\n".join(f'<button type="button" data-verdict="{v}" aria-pressed="false">{sign(v)}{MEANINGS[v][0]} <span class="soft">{len(found)}</span></button>'
                        for v, found in results.items())
    sections = "\n".join(f'<section data-verdict="{v}">\n<h2>{sign(v)}{MEANINGS[v][0]}</h2>\n<p class="soft">{MEANINGS[v][2]}</p>\n{"".join(found)}</section>'
                         for v, found in results.items())
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pullpin Atlas</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<h1>What stops being safe when something goes missing?</h1>
<p>Pullpin runs two copies of a program, takes one thing away from one of them, and compares.
This page lists all {total} results from {programs} program{"s" * (programs != 1)}, worst first. Open one to see how to repeat it.</p>
<p class="soft">These are the programs on one computer, not a random sample, so the counts don't say how common a
problem is. Most of this is documented behaviour, not a security hole.
<a href="{SOURCE}docs/REPORT.md">Read the report</a> or <a href="{SOURCE}README.md">about Pullpin</a>.</p>
<div class="filters" role="search" hidden>
{buttons}
<input type="search" aria-label="Search the results" placeholder="Search, for example postgres or token">
</div>
<p id="left" class="soft" aria-live="polite"></p>
<p id="none" hidden>No result matches. Try fewer words, or press the marked button again to see every verdict.</p>
{sections}
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""


def sign(verdict: str) -> str:
    return f'<span class="sign" aria-hidden="true">{MEANINGS[verdict][1]}</span>'


def show_result(entry: dict, finding: dict) -> str:
    drill = entry["repeat"].rpartition(" ")[2]
    details = {
        "Seen in": f"{finding['hits']} of {finding['runs']} rounds, on {entry['date']}",
        "Tested on": entry["platform"],
    }
    rows = "".join(f"<dt>{name}</dt><dd>{escape(str(value))}</dd>" for name, value in details.items())
    return f"""<details class="result">
<summary><span class="program">{escape(entry["subject"]["name"])}<small>{escape(entry["subject"]["version"])}</small></span>
<span class="lost">{escape(finding["task"])}, without {escape(finding["removal"])}<span class="happened">{escape(what_happened(finding["reason"]))}</span></span></summary>
<dl>{rows}<dt>Repeat it</dt><dd><code>PYTHONPATH=src {escape(entry["repeat"])}</code><br><a href="{SOURCE}{escape(drill)}">See the drill</a></dd></dl>
</details>
"""
