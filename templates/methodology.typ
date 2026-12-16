// Methodology. Generated from config/ by src/ctami/render/outputs.py.
#let data = json(sys.inputs.data)
#let navy = rgb("#100d49")
#let deep-pink = rgb("#c9184a")
#set document(title: data.title, author: if data.org == "" { () } else { data.org })
#set page(paper: "us-letter", margin: 0.7in, footer: context [
  #set text(size: 7.5pt)
  #data.copyright #h(1fr) Page #counter(page).display() of #counter(page).final().first()
])
#set text(font: "DM Sans", size: 9pt, fill: navy, lang: "en", hyphenate: false)
#set par(leading: 0.55em, spacing: 0.75em)
#show heading.where(level: 1): set text(size: 18pt, weight: "extrabold")
#show heading.where(level: 2): it => block(above: 1.5em, below: 0.8em,
  text(size: 13pt, weight: "extrabold", fill: deep-pink, it.body))
#show link: set text(size: 7.5pt)
#let item(body) = block(breakable: false, above: 1em, body)
#let small(body) = text(size: 8pt, body)

#heading(level: 1, data.title)
Flyers in this set: #data.towns.join(", ").

Every number comes from a public source, was saved unchanged with a checksum, and was turned into
the printed figure by the formulas below. The same saved files always produce identical PDFs.

== How to check a number
+ Find the small footnote number beside it on the flyer, and read that source at the bottom of the page.
+ Find the figure under "Formulas" below to see exactly how it was worked out.
+ Compare it with the source itself, using the link under "Sources" or "Statewide figures".
+ To repeat the whole process, follow the README that comes with the project files.

== Statewide figures
#for s in data.statewide [
  #item[
    *#s.label: #s.annual a year* (#s.calculation) \
    #s.applies_to \
    Where: #s.where \
    Look for: "#s.quote" \
    #link(s.url)
    #if s.archived_url != "" [ \ Saved copy: #link(s.archived_url) ]
    #if s.confirmed != "" [ \ Checked by #s.confirmed ]
  ]
]

== Formulas
#for m in data.metrics [
  #item[
    *#m.label* \
    #m.formula \
    #small[Rounding: #m.rounding. #if m.rule != "" [Left out when: #m.rule] Source: #m.sources. Spreadsheet column: #m.id]
  ]
]

== Rules and limits
#list(spacing: 0.8em, ..data.rules)

== Sources
#for s in data.sources [
  #item[
    *#s.citation* \
    #small[#s.use. #s.notes] \
    #link(s.url) \
    #small[Saved copy: #s.snapshot (source id: #s.id)]
  ]
]
