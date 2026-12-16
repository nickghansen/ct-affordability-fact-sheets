// Proves the pinned Typst can embed a font, draw a shape and take an input.
#set document(title: "Smoke test")
#set text(font: "DM Sans")
= #sys.inputs.town
#rect(width: 50%, height: 1cm, fill: rgb("#29e0f5"))
