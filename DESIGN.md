# Design

The dashboard is a page to read and explore. The carriers are the subject, so the page around them stays quiet.

## Palette

One set of CSS variables holds every colour, except the fixed colours in "Drawn views". The page uses no other accent.

| Role | Light | Dark | Text contrast, light | Text contrast, dark |
|---|---|---|---|---|
| Background | `#F5EFE0` | `#272822` | | |
| Text | `#2B2A24` | `#F8F8F2` | 12.54 | 13.94 |
| Pink | `#B8124A` | `#FF4D8D` | 5.68 | 4.74 |
| Orange | `#A84F00` | `#FD971F` | 4.84 | 6.81 |
| Yellow | `#7A6500` | `#E6DB74` | 4.96 | 10.44 |
| Green | `#4A7300` | `#A6E22E` | 4.89 | 9.58 |
| Cyan | `#0B6E85` | `#66D9EF` | 5.11 | 9.01 |
| Purple | `#6B3FC4` | `#AE81FF` | 5.84 | 5.23 |

The first dark pink was `#F92672`. Its contrast was 3.93, below the minimum of 4.5, so it changed once.

## Colour and the media

The six accents are not safe as a set of categories. Green and yellow look the same to some colour-blind readers.
The page does not depend on them for identity:

- Each medium gets its own small chart, so two accents never compete inside one plot.
- Each medium has a fixed marker shape and a written label.
- A damage result is a filled or an empty mark with a word, not only a colour.

| Medium | Accent | Marker |
|---|---|---|
| Sound | cyan | circle |
| Video | purple | triangle |
| Image | pink | square |
| Text | orange | diamond |
| Games | green | cross |
| Physical | yellow | hexagon |
| Structured files | text colour | bar |

## Themes

The page follows the system setting. A switch with the name "Dark theme" overrides it, and the page remembers the choice. The knob slides and its sun turns into a moon.

## Icons

Buttons use Lucide icons, drawn inline from `dashboard/icons/`. An icon always has a text label or an accessible name. The build stops if the page names an icon that is not in the folder.

The seven marker shapes of the media are not Lucide icons, because the charts draw them too. Text symbols and emoji are never used as icons.

## Drawn views

A carrier first looks like the thing that it imitates. Many carriers are text files. For some of them, `dashboard/views.py` draws a calendar, a map, a board or a chart from the file.

- Every value in a drawing comes from the file. Only the smooth curve and the smooth route come from the code of the writer. The page text says when a drawing shows only a part of it.
- "Show the data" marks the parts of the drawing that hold data, and the text names the parts that hold nothing.
- The raw file is below the drawing in a section that is closed at first. It has the same marks.
- A drawing has no `id`, because the page makes copies of it.
- The chess pieces were drawn for this page and are in `dashboard/pieces.svg`. Board squares keep the same colours in both themes, as on a real board.
- The four DNA tiles also keep fixed colours in both themes. Each tile shows its letter, so the colour is not the only signal.

## Motion

The large view grows out of the example that you open. The other movements are short: the theme switch, and the words that light up when the page reads itself. If the system asks for reduced motion, none of them move.

The chess game shows one move each second, and only after you press Play. The pieces do not slide, so this stays the same with reduced motion.

## Type and layout

- One sans-serif family for headings, labels and text, in a fixed size scale with a step of 1.2.
- A monospace face appears only for code, file contents and carrier text.
- Lines of prose are 65 to 75 characters long. Tables can be wider and scroll inside their own box.
- Charts have thin marks, solid hairline grids and a table with the same values.
- The page works at a width of 360 px, and it makes no network request.
