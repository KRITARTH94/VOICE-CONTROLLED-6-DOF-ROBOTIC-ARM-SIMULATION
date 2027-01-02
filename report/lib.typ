// Helpers that read the measured numbers from results/.
#let res(name) = csv("../results/" + name, row-type: dictionary)
#let find(rows, key, value) = { let r = rows.filter(r => r.at(key) == value); if r.len() == 0 { none } else { r.first() } }
// the measured text of one check
#let measured(file, name) = { let r = find(res("checks/" + file + ".csv"), "check", name); if r == none { [*not measured*] } else { r.measured } }
#let lines = (x, y) => (top: if y == 0 { 0.9pt } else if y == 1 { 0.6pt } else { 0pt }, bottom: 0pt)
#let show-table(heads, rows, columns: auto, align: left) = {
  set text(size: 9pt); set par(justify: false)
  table(columns: if columns == auto { heads.len() } else { columns }, align: align, stroke: lines, table.header(..heads), ..rows.flatten(), table.hline(stroke: 0.9pt))
}
#let checks-table(file) = show-table(("Check", "Result", "Measured"), res("checks/" + file + ".csv").map(r => (r.check, r.result, r.measured)), columns: (4.2cm, 1.3cm, 1fr))
#let pic(name, caption, width: 82%) = figure(image("../results/" + name, width: width), caption: caption)
#let where-it-is(body) = block(inset: (left: 8pt, y: 3pt), stroke: (left: 2pt + rgb("#257de0")), [*In this project.* #body])
#let result(body) = block(inset: (left: 8pt, y: 3pt), stroke: (left: 2pt + rgb("#f47230")), [*Measured.* #body])

