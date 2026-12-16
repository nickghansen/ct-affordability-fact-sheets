// Two-page town fact sheet. Layout only: all words and numbers come from the JSON
// written by src/ctami/render/factsheet.py.
#let data = json(sys.inputs.data)

// ---- Look and feel: change these first ----
#let navy = rgb("#100d49")
#let cyan = rgb("#29e0f5")
#let pink = rgb("#ff6b8e")
#let deep-pink = rgb("#c9184a") // darker pink for text, for contrast
#let pale = rgb("#e5f4f7")
#let rung-color(pct) = {
  if pct >= 130 { rgb("#00c064") } else if pct >= 110 { rgb("#7fdc58") }
  else if pct == 100 { rgb("#ffd20a") } else if pct == 90 { rgb("#fbc4c4") }
  else if pct >= 60 { rgb("#f0a8a8") } else if pct == 50 { rgb("#ec9292") }
  else { rgb("#dd8080") }
}

#set document(
  title: "Income & Affordability Breakdown: " + data.town + ", CT (" + str(data.year) + ")",
  author: if data.branding.org_name == "" { () } else { data.branding.org_name },
)
#set page(paper: "us-letter", margin: (x: 0.6in, top: 0.45in, bottom: 0.4in))
#set text(font: "DM Sans", size: 11pt, fill: navy, lang: "en", hyphenate: false)
#set par(leading: 0.55em, spacing: 0.8em)
#set list(indent: 4pt, body-indent: 7pt, spacing: 0.62em)

#let rich(pieces) = for p in pieces {
  if p.kind == "bold" { strong(p.text) }
  else if p.kind == "note" { super(typographic: false, size: 0.62em, text(weight: "regular", p.text)) }
  else { p.text }
}

#let header(title) = block(width: 100%, fill: pale, inset: (x: 16pt, y: 15pt), {
  let words = {
    show heading: set text(size: 19pt, weight: "extrabold")
    set par(leading: 0.4em)
    heading(level: 1, title)
  }
  let brand = if data.branding.logos.len() > 0 {
    stack(dir: ltr, spacing: 8pt, ..data.branding.logos.map(f => image("assets/" + f, height: 46pt)))
  } else if data.branding.org_name != "" {
    text(size: 15pt, weight: "extrabold", data.branding.org_name)
  }
  if brand == none { words } else {
    grid(columns: (150pt, 1fr), column-gutter: 14pt, align: horizon, brand, words)
  }
})

#let footer(notes) = {
  set text(size: 6.6pt)
  set par(leading: 0.45em, spacing: 0.5em)
  line(length: 100%, stroke: 0.5pt + navy)
  v(1pt)
  for n in notes [#super(typographic: false, size: 0.8em, n.marker) #n.text #h(4pt)]
  parbreak()
  data.branding.copyright_line
}

// ================= Page 1 =================
#let one = data.page1
#header[Income & Affordability Breakdown \ #data.town, CT]
#v(1fr)
#text(size: 15.5pt, weight: "extrabold", rich(one.headline))
#v(3pt)
#text(size: 15.5pt, weight: "extrabold", rich(one.ami))
#v(3pt)
#strong(rich(one.low_income_intro))
#list(..one.low_income.map(rich))
#v(1fr)
#grid(columns: (1fr, 176pt), column-gutter: 16pt,
  [
    #show heading: set text(size: 16pt, weight: "extrabold", fill: deep-pink)
    == Who Can Afford to Live Here?
    Governments, developers, and housing organizations use *Area Median Income (AMI)* to define
    what "affordable" means in a region. AMI is the midpoint of family incomes in an area: half
    of families earn more and half earn less. The U.S. Department of Housing and Urban
    Development (HUD) sets it each year, along with the income limits used to decide who counts
    as low-income. Those limits start from 80% of AMI and are adjusted for household size and
    local conditions.
  ],
  block(fill: cyan, inset: 12pt, width: 100%)[
    *Affordable:* housing that costs no more than 30% of a household's income

    *Low-income:* a household earning no more than HUD's low-income limit, based on 80% of area
    median income
  ],
)
#v(1fr)
#block(width: 100%, fill: pale, inset: 12pt, list(..one.burdens.map(rich)))
#v(1fr)
#{
  show heading: set text(size: 13pt, weight: "extrabold", fill: deep-pink)
  heading(level: 2)[Fast Facts]
}
#list(..one.facts.map(rich))
#if data.branding.call_to_action != "" [
  #v(1fr)
  #strong(data.branding.call_to_action)
  #data.branding.call_to_action_detail
  #if data.branding.call_to_action_url != "" {
    link(data.branding.call_to_action_url, strong(data.branding.call_to_action_url))
  }
]
#v(1fr)
#text(size: 7.6pt, rich(one.area))
#footer(one.notes)

#pagebreak()

// ================= Page 2 =================
#let two = data.page2
#let pt(s) = float(s) * 1pt
#header[Salaries Relative to AMI for Single Adults \ #data.town, CT]
#v(4pt)

#let band-w = 86pt
#let rung-x = 94pt
#let pct-w = 46pt
#let income-w = 162pt
#let rung-right = rung-x + pct-w + 4pt + income-w
#let label-x = rung-right + 17pt
#let row-h = pt(two.row_height)

#block(width: 100%, height: pt(two.chart_height), {
  for (i, band) in two.bands.enumerate() {
    let dark = calc.even(i)
    place(top + left, dy: pt(band.top), block(
      width: band-w, height: pt(band.bottom) - pt(band.top),
      fill: if dark { navy } else { pale }, stroke: 0.7pt + navy, inset: 4pt,
      align(center + horizon, text(fill: if dark { white } else { navy }, size: 9.5pt)[
        *#band.label* \ #text(size: 8pt, band.limit)
      ]),
    ))
  }
  for rung in two.rungs {
    let cell(x, w, body) = place(top + left, dx: x, dy: pt(rung.y) - row-h / 2 + 2pt, block(
      width: w, height: row-h - 4pt, fill: rung-color(rung.pct),
      align(center + horizon, body),
    ))
    cell(rung-x, pct-w, strong(str(rung.pct) + "%"))
    cell(rung-x + pct-w + 4pt, income-w, strong(rung.income))
    if rung.is_hud_limit {
      place(top + left, dx: rung-right - 24pt, dy: pt(rung.y) - 5pt,
        block(fill: navy, inset: (x: 3pt, y: 2pt), text(size: 6.5pt, fill: white, weight: "bold")[HUD]))
    }
  }
  for m in two.markers {
    place(top + left, line(
      start: (rung-right + 2pt, pt(m.y)), end: (label-x - 2pt, pt(m.label_y)),
      stroke: 0.6pt + navy,
    ))
    place(top + left, dx: label-x, dy: pt(m.label_y) - 6.75pt, block(
      width: 100% - label-x, height: 13.5pt, inset: (x: 3pt),
      fill: if m.highlight { cyan },
      align(left + horizon, text(size: 8pt, rich(m.label))),
    ))
    layout(size => {
      let wide = measure(text(size: 8pt, rich(m.label))).width
      assert(wide <= size.width - label-x - 6pt, message: "page 2 label does not fit")
    })
  }
})
#v(1fr)
#text(size: 8pt, rich(two.explainer))
#footer(two.notes)

// A flyer is exactly two pages. Anything else stops the build.
#context assert(counter(page).final().first() == 2, message: data.town + " is not two pages")
