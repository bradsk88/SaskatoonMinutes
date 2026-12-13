# Design principles

Read before changing how the site looks. Each rule has the case that set
it; the ADRs hold the full reasoning.

1. **One icon set.** Every icon is Lucide (ISC), drawn as a CSS mask in
   its badge's own colour (`style.css`, the "Topic icons" block). No
   emoji, no second set. To swap one, edit `.scratch/icons/make_css.py`
   or copy the SVG from `unpkg.com/lucide-static`.

2. **Icons to scan, words to explain.** An icon goes without its name
   only where room is short and the name is one hover or tap away (the
   filter bar). Agenda item badges show icon and name. Anything switched
   on always shows its name. (ADR 0030)

3. **Neutral subjects.** A topic icon shows what council is deciding
   about, not the people affected or their hardship. Homelessness is a
   key; a tent and a standing person were rejected.

4. **Controls stay put.** Using a control never moves the others. A
   switched-on filter icon keeps its place, outlined; a named copy
   appears in the row beneath.

5. **Things that work together look alike.** Clear is a pill badge like
   the selected chips it clears, in grey.

6. **Even rows.** When items wrap, rows hold the same count: the
   fourteen topic icons sit seven to a row on a phone.

7. **Explanations go where the question comes up.** The "loaded so far"
   note sits after the last card, where a reader wonders if that is
   everything, not in the filter bar.

8. **Phone first.** Every line above the first meeting must earn its
   place. Show a control outright if it fits in about two rows, rather
   than hiding it behind a button. (ADRs 0007, 0020, 0030)

9. **Colour means something.** Pick colours with a real-world meaning
   (police navy for Public Safety) and keep neighbouring topics apart.
   Set both the light and the dark value.

10. **Look before calling it done.** Screenshot desktop, phone
    (`size=390x844`) and dark mode (`scheme=dark`) with the
    `run-saskatoonminutes` skill.
