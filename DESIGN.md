# CareRoute design

Every railway station in India has a yellow name board with black lettering in several scripts. CareRoute borrows that system.

- **Top:** a black rail with the red emergency number, then all 23 languages in their own scripts, always in view. The chosen one is yellow.
- **Home:** the whole first band is the name board. The question is in the page language, and two lines below it change through the other scripts. The question box is a ticket that sits over the edge of the board. Under it, a black departure board of questions in eight languages, then a rail blue wall of state name boards, each in the state's own script.
- **The page follows the person:** it opens in the browser's language, and turns to the language someone types in. Ordinary pattern matching, no model.
- **Results:** the board changes to the need that was found. Four stops with pictograms stay at the top. One blue line runs through the route. Concrete benefits sit on yellow, phone numbers on black, and papers to carry are a list people can tick.

Colours: station yellow `#FFCC00`, black `#000000`, white `#FFFFFF`, rail blue `#0A3F8F`, signal red `#C8102E` (emergency and errors only), signal green `#00703C` (done and saved only), sheet grey `#F4F5F6`.
Type: the Anek family by Ek Type for ten scripts, with Noto Nastaliq Urdu, Noto Sans Ol Chiki and Noto Sans Meetei Mayek. Self-hosted.

Not used: gradients as decoration, glass blur, sparkles, emoji, stock pictures, rows of identical shadowed cards, small spaced capitals above headings, arrows on links, dots between details, scroll-in effects.

Floor: works at 360px, full keyboard use, visible focus, 4.5:1 text contrast, right-to-left pages for Urdu and Kashmiri, reduced motion respected, prints on plain A4.
