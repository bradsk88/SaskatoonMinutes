---
status: accepted
---

# Icon chips show on a phone without a button

The topic chips are icons now, with the name on hover and on any chip that is switched on. At 390×844 the fourteen of them take two rows, about 80px, under a `Filter:` label on its own line. `0006` hid them behind a `Filter by topic` button because, as words, they stacked about 300px tall. The button and its padding cost nearly what the two icon rows do, and it added a tap and hid what the filter offers.

So below 640px the chips show outright. A chip that is switched on moves to a row of its own under the icons, with its name and the Clear button. The meeting page gets the same, where before it hid its chips on a phone with no button to open them.

This supersedes `0006`. Its reasoning stands — the first screen is for meetings — and the icons are what meet it now.

## Consequences

A phone has no hover, so an icon's name shows only once it is tapped, which also switches the filter on. A wrong guess costs a second tap to clear it.

`TODO.md` item 11 (advertise what the collapsed button holds) is moot: there is no button.
