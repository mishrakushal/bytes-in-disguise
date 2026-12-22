"""The story grammar: word lists and five kinds of sentence, each with two phrasings.

Both phrasings of a kind use the same slots, so one sentence is always the same list of digits:
the phrasing first, then one word per slot.
"""

import random
import re


def _list(words: str) -> list[str]:
    return list(dict.fromkeys(words.split()))


NAMES = _list("""
Ada Adele Agnes Aidan Alan Albert Alice Alma Amara Amos Amy Anders Andre Angela Anika Anna Anton
April Arthur Asha Astrid Aubrey Audrey Austin Ava Basil Beatrice Becca Bela Benedict Benjamin
Bernard Bertha Beth Bianca Boris Brenda Brian Bridget Bruno Caleb Camille Carl Carmen Caspar
Cecilia Cedric Celia Chandra Charles Chloe Clara Claude Clement Colin Connor Conrad Cora Cyrus
Daisy Damian Daniel Daphne Darius David Dawit Deborah Delia Dennis Diana Diego Dimitri Dinah
Dominic Dora Dorothy Duncan Edgar Edith Edmund Edward Eileen Elena Eli Elias Elisa Ellen Eloise
Elsa Emil Emma Enzo Erik Esme Esther Eugene Eva Evan Ezra Fabian Faith Farah Felix Fergus Fiona
Flora Florence Frances Frank Freya Gabriel Gemma George Gerard Gideon Gilbert Gina Gloria Gordon
Grace Graham Greta Gustav Gwen Hana Hannah Harold Harriet Hassan Hazel Hector Heidi Helen Henry
Hilda Holly Horace Howard Hugo Ian Ida Ignatius Imogen Ines Ingrid Irene Iris Isaac Isabel Ivan
Ivy Jack Jacob Jade James Jana Jasper Jean Jerome Jesse Joan Joanna Joel Jonah Jonas Jordan
Joseph Josie Jude Judith Julian June Kai Karim Karl Kate Keith Kenji Kevin Kira Klara Kurt Lana
Lars Laura Lawrence Leah Leila Leo Leon Lewis Lila Lily Linus Lionel Liv Lois Lola Lorenzo Louisa
Lucas Lucy Luis Luka Lydia Mabel Magnus Maia Malik Marcus Margaret Maria Marion Martha Martin
Mateo Matilda Maud Maxine Meera Megan Mei Mercy Micah Miles Milo Mina Miriam Molly Monica Morgan
Moses Nadia Naomi Natalie Nathan Neil Nell Nia Nicholas Nico Nina Noah Noel Nora Norman Odette
Olive Oliver Olga Omar Opal Oscar Otto Owen Pablo Paige Pascal Patrick Paul Pearl Pedro Penelope
Percy Peter Petra Philip Phoebe Pia Priya Quentin Quinn Rachel Rafael Ralph Ramona Ravi Raymond
Rebecca Reuben Rex Rhea Richard Rita Robert Robin Roland Rosa Rose Rowan Ruby Rufus Rupert Ruth
Sabine Sadie Salma Samuel Sandra Sara Saul Sebastian Selma Serena Seth Shira Silas Silvia Simon
Sofia Solomon Sonia Stella Stefan Susan Sylvia Tamar Tara Tess Theo Theresa Thomas Tilda Tobias
Tomas Tristan Ulrich Uma Ursula Valentin Vera Verity Victor Viola Violet Vivian Wade Walter Wanda
Wendell Wilfred Willa William Winston Xavier Yara Yasmin Yusuf Yvette Zachary Zara Zelda Zoe
""")

ADJECTIVES = _list("""
able agile airy alert amber ample ancient angular antique arched arid ashen austere autumn azure
baggy bald balmy bare battered beaded beige bent best big bitter black bland blank bleak blind
blond blue blunt blurry bold bony bossy brave brazen brief bright brisk brittle broad broken
bronze brown bruised bubbly bulky bumpy burly burnt busy buttery calm candid careful carved
casual cheap cheerful chequered chestnut chilly chipped chubby circular civic classic clean clear
clever clumsy coarse cobalt cold colossal common compact complete copper coral cosy costly cotton
cracked crafty cramped crimson crisp crooked crowded crude cruel crumbling crusty crystal cubic
curious curly curved cute cyan damaged damp dapper daring dark dazzling dear decent deep delicate
dense dented dim dingy dirty distant dizzy domestic dotted double drab dreamy dreary dripping
drowsy dry dull dusky dusty eager early earthen easy ebony edible elastic elderly elegant
embossed emerald empty enamel endless engraved enormous entire equal even exact exotic faded
faint fair faithful false familiar famous fancy far fast fat favourite fearless feathery feeble
festive fierce fiery filthy final fine firm first fitted flaky flat flawless fleecy flimsy
floral fluffy foggy folded fond foolish foreign forgotten formal fragile fragrant frail frank
free fresh friendly frilly frosty frozen frugal fruity full funny furry fuzzy gaudy gaunt gentle
genuine ghostly giant gifted gilded giddy glad glassy gleaming gloomy glossy glowing golden good
gorgeous graceful grainy grand granite grassy grateful grave greasy great green grey grim grimy
gritty groovy grubby gruff grumpy hairy handmade handsome handy happy hardy harmless harsh
hasty hazel hazy healthy hearty heavy hefty helpful heroic hidden high hollow holy homely honest
honoured hopeful horrid hot huge humble hungry hurried icy ideal idle ill immense important
impressive inky inner iron ivory jade jagged jaunty jazzy jealous jolly jovial joyful juicy
jumbled jumbo junior keen kind knitted knobbly knotted known lacquered lacy lame lanky large
last late lavender lavish lawful lazy leafy lean learned leather left legal lemon lengthy level
light likely lilac limp linen little lively livid lofty lonely long loose lopsided lost loud
lovely low loyal lucid lucky lumpy lunar lush magenta magic majestic major marble maroon massive
matching mauve mellow melodic mended merry messy metal mighty mild milky mindful minor minty
misty mixed modern modest moist moody mossy motley mottled muddy muffled murky musty mute narrow
nasty native natural nautical neat needy neglected nervous new nice nimble noble noisy nominal
normal notable novel numb oaken oblong obscure odd old olive ominous open orange orderly ordinary
ornate outer oval painted pale pallid paltry paper parched pastel patched patient peaceful pearly
peculiar perfect perky petite petty phony pink placid plaid plain plastic pleasant pleated pliant
plucky plump plush pointed polished polite poor popular porcelain portable posh potent powdery
precious prickly prim prime pristine private prized proper proud prudent puffy puny pure purple
quaint quick quiet quilted quirky radiant ragged rainy rapid rare rash raw ready real
recent red refined regal regular remote restless rich rickety right rigid ripe rippled risky
robust rocky rosy rotten rough round rowdy royal rubber ruby ruddy rude rugged ruined rumpled
runny rural rustic rusty sacred saffron salty sandy sane sapphire satin savage scaly scant
scarce scarlet scented scratched scruffy seasoned secret sedate serene severe shabby shady shaggy
shallow shapely sharp sheer shiny shoddy short showy shrewd shrill shy silent silken silky silly
silver simple sincere single sizable skinny sleek sleepy slender slick slight slim slimy slippery
sloppy slow small smart smoky smooth snowy snug soaked soapy sober soft soggy solemn solid sombre
sooty sound sour sparkling sparse special speckled spicy spiky spiral splendid spongy
spotless spotted spry square squat stable stale stark stately steady steel steep sticky stiff
still stocky stony stormy stout straight strange stray striped strong sturdy stylish subtle
sudden sugary sullen sunny superb supple sure swift tall tame tan tangled tapered tarnished tart
tasty tattered taut tawny teal tender tense tepid thick thin thorny thorough thrifty tidy tight
timber tiny tired toasty tough towering tranquil tricky trim triple trivial true trusty tubby
tufted tweed twin twisted ugly unbroken uneven unique unlucky unruly unused unusual upper upright
urban useful useless usual utter vacant vague vain valiant valid valuable vast velvet verdant
vibrant vintage violet virtual vital vivid wacky waggish warm warped wary wasteful watery wavy
waxen weak wealthy weary weathered webbed weekly weighty weird welcome wet whimsical whiskered
white whole wicked wicker wide wiggly wild willing wilted windy winged wintry wiry wise wispy
wistful witty wobbly wonderful wooden woolen woolly worn worried worthy woven wrinkled wry yellow
young youthful zany zealous zesty zigzag
""")

NOUNS = _list("""
abacus accordion acorn album almanac amulet anchor anvil apple apron armchair arrow atlas awl axe
badge bag bagpipe ball balloon banjo banner barometer barrel basin basket bat bathtub baton bead
beaker beam bed bedsheet bell belt bench beret bicycle bin binder birdcage
biscuit blade blanket blender blindfold block blouse board boat bobbin bolt bonnet book bookcase
bookmark boot bottle boulder bouquet bow bowl box bracelet bracket braid branch brick bridle
briefcase broom brooch brush bucket buckle bugle bulb bundle bureau bust butter button cabbage
cabinet cable cage cake calculator calendar camera camp can candle candlestick cane canister
cannon canoe canvas cap cape card cardigan carpet carriage carrot cart carton carving case casket
cassette catalogue cauldron cello chain chair chalice chalk chandelier chariot chart chessboard
chest chime chisel chocolate chopstick churn cigar cinder clamp clarinet clasp claw clipboard
cloak clock clog cloth clover club coal coaster coat cobweb coconut coffin coil coin collar
colander column comb comet compass concertina cone contract cookbook cookie cooker cord cork
cornet corset costume cot cottage couch counter coupon cover cracker cradle crane crate crayon
crest crib croquet crossbow crowbar crown crucible crumb crutch crystal cube cuff cup cupboard
curtain cushion cutlass cutter cylinder cymbal dagger dart dashboard decanter deck deed demijohn
denim desk diagram dial diamond diary dice dictionary dipper dish diploma doll dome domino
doorbell doorknob doormat dough doughnut drain drape drawer drawing dress dresser drill drum
duster dustpan duvet easel egg emblem envelope eraser etching eyeglass fan fang feather fence
fern fiddle figurine file film fishhook flag flagon flannel flap flare flask fleece flint flower
flute foil folder footstool fork fossil fountain frame freezer fresco fridge frock fudge
funnel furnace fuse gadget gaiter gallon game garland garment garter gasket gate gauge gauntlet
gavel gazette gear gem generator geranium gherkin gift gimlet girder girdle glass globe glove
glue goblet goggles gong gourd gown grail grater gravel griddle grill grindstone grinder grommet
guidebook guitar gumboot gyroscope hacksaw hairbrush halter hammer hammock hamper handbag
handbook handkerchief handle hanger harmonica harness harp harpoon hat hatchet haversack
headband headlamp heater hedge helmet helm hinge hoe hoist holder holster honeycomb hood hook
hoop horn horseshoe hose hourglass house hubcap hut icicle icon igloo inkwell instrument iron
ivory jacket jar javelin jelly jersey jewel jigsaw jug jumper kazoo keel keepsake keg kennel
kerchief kettle key keyboard kilt kimono kite knapsack knife knob knocker knot label lace ladder
ladle lamp lamppost lance lantern lapel lariat latch lathe lattice lead leaf leash ledger lemon
lens letter lever library licence lid lifebuoy lifeboat limerick linen lipstick litter loaf
locket lock locomotive log loom loop loudspeaker lozenge luggage lute lyre machine magazine
magnet magnifier mailbag mallet mandolin mangle manual manuscript map marble marionette marker
mask mast mat match matchbox mattress mattock maul mayflower medal medallion megaphone melon
memento menu meter metronome microscope milestone mill millstone mirror mitten mixer mobile
moccasin model modem mop mortar mosaic motor mould mug muffin muffler mural muslin mustard
muzzle nail napkin necklace necktie needle nest net newspaper nib nickel nightcap nozzle nugget
nutcracker nutmeg oar oboe ocarina octopus odometer offering ointment olive omelette onion opal
ornament orrery ottoman outfit oven overcoat package packet paddle padlock page pail paintbrush
painting pair palette pamphlet pan pancake panel pannier pantry paper parachute parasol
parcel parchment parka passport paste pastry patch pattern pavilion peach pearl pebble pedal
pedestal peg pelmet pen pencil pendant pendulum penknife pennant penny pepper percolator
perfume periscope petal petticoat pew piano pick pickaxe pickle picture pie pier pigment pike
pillar pillow pin pinwheel pipe pipette piston pitcher pitchfork placard plaid plaster
plate platter plectrum plough plug plum plumb plunger plywood pocket pod poem pointer
poker pole polish pompom poncho pony poppy porridge portrait postcard poster pot potato pottery
pouch poultice powder primer print prism probe prop propeller prune pudding pulley pulpit pump
pumpkin punch puppet purse putter puzzle pyramid quadrant quail quart quartz quill quilt quince
quiver rack racket radiator radio radish raft rag rail raincoat rake ramp ramrod rattle razor
reamer receipt receiver recipe record reed reel reflector register rein relic remnant resin
rhubarb ribbon riddle rifle rim ring rivet road robe rocket rod roller rolodex roof rope rosary
rose rosette rotor rouge rowboat rubber rudder rug ruler rung sabre sack saddle safe sail salad
salve samovar sample sandal sandbag sandwich sash satchel saucepan saucer sausage saw saxophone
scabbard scaffold scale scalpel scarecrow scarf sceptre schooner scoop scooter score
scraper screen screw scroll scrubber sculpture scythe seal seam searchlight seashell seat
seedling sextant shackle shade shaker shawl sheath shed sheet shelf shell shield shingle
ship shirt shoe shoelace shortbread shovel shrub shutter shuttle sickle sideboard sieve signal
signet signpost silk sill silo siphon siren sitar skate skein sketch skewer ski skillet skiff
skirt skittle skull slab slate sled sledge sleeve sleigh slide sling slipper sluice smock snail
snare snorkel snuffbox soap socket sock sofa sombrero sonnet sorbet soup spade spanner spar
spatula spear spice spigot spike spindle spinet spire splinter spoke sponge spool
spoon spout sprig spring sprinkler sprocket spur spyglass squeegee stable stack staff stage
stain stair stake stall stamp stand staple starfish statue stave steamer steeple stencil step
stepladder stethoscope stew stick sticker stile stiletto stirrup stitch stocking stole stone
stool stopper stopwatch stove strainer strap straw streamer stretcher string strongbox strut
stud stump stylus sugar suit suitcase sulphur sundial sunflower sunhat surfboard suspender swab
swatch sweater swing switch swivel sword syringe syrup tabard table tablet tack tackle tag
tailor talisman tambourine tandem tankard tanker tap tape tapestry target tarpaulin tart tassel
tattoo teacup teapot teaspoon telegram telephone telescope temple tent tether textbook thatch
theatre thermometer thermos thicket thimble thistle thorn thread throne thumbtack tiara ticket
tile till tiller timber timetable tin tinderbox tinsel tippet tiptoe tire toadstool toast
toboggan toffee toga toggle token tomato tome tonic tool toothbrush toothpick top topaz
topsail torch tortilla totem towel tower toy tractor trailer train trampoline trap trapdoor
trapeze tray treadle treasure treaty tree trellis trench trestle triangle tribute trick tricycle
trident trifle trigger trinket tripod trivet trolley trombone trophy trough trowel
truck truffle trumpet truncheon trunk truss tub tuba tube tuft tulip tumbler tuna tunic tunnel
turbine tureen turnip turnstile turpentine turret turtle tusk tutu tweed twig twine
typewriter tyre ukulele umbrella uniform urn utensil vacuum valise valve vane vanilla vase vat
vault veil vellum velvet veneer vent verse vessel vest vial vice viola violin virginal visor
vitrine volume voucher wafer waffle wagon waistcoat walnut wallet wallpaper wand wardrobe
warrant washboard washer watch watchtower waterwheel wax weathervane web wedge weight well
wheat wheel wheelbarrow whetstone whip whisk whisker whistle wick wicket widget wig wigwam
willow winch windlass windmill window wing wire wishbone wok woodcut wool workbench wreath
wrench wristband writ xylophone yacht yardstick yarn yoke yolk yurt zeppelin zinc zipper zither
zodiac
""")

PLACES = _list("""
abbey airfield alcove alley amphitheatre anchorage annexe aqueduct arboretum arcade archive arena
armoury attic avenue aviary bakery balcony ballroom bandstand bank barn barracks basement bay
bazaar beach beacon belfry bend boardwalk boathouse bog bookshop boulevard brewery brickworks
bridge brook bunker burrow cabin cafe camp canal canyon cape castle causeway cavern cellar
cemetery chalet chamber chapel chateau church cinema circus citadel city cliff clinic cloister
clubhouse coast cockpit college colonnade common conservatory convent copse corner corral
corridor cottage county courtyard cove creek crescent crossing crossroads crypt culvert dairy dale
dam deck dell delta depot desert dingle distillery ditch dock dome dormitory dovecote dune
dungeon embankment emporium estate estuary excavation factory fairground falls farm farmhouse
fen ferry field fjord floodplain foothill footpath ford foreshore forest forge fort fountain
foyer gable gallery garage garden garret gatehouse gazebo glacier glade glasshouse glen gorge
granary grange grassland greenhouse grotto grove guardhouse guildhall gulch gulf gully gymnasium
hall hamlet hangar harbour hatchery haven hayloft headland heath hedgerow hermitage highland
hill hillside hollow homestead hospice hostel hotel house hut inlet inn island isle jetty jungle
junction keep kennel kiln kiosk kitchen knoll laboratory lagoon lake landing lane larder lawn
ledge library lido lighthouse lobby lock lodge loft lookout lot lounge mall manor mansion marina
market marsh meadow mere mews mill mine minster mint mire moat monastery moor mosque motel mound
mountain museum nook nunnery nursery oasis observatory office oratory orchard outpost overpass
paddock pagoda palace pantry paradise parish park parlour parsonage pass passage pasture path
patio pavement pavilion peak peninsula pergola pier pinewood pit plain plantation plateau plaza
podium pond pontoon pool porch port portico post prairie precinct priory prison promenade quad
quarry quarter quay racecourse rampart ranch rapids ravine reef refectory refuge reservoir
resort restaurant retreat ridge rink rise river riverbank road roadhouse rockery rookery
rooftop rotunda ruin sanctuary sandbank savanna sawmill schoolhouse seafront shack shallows shed
shipyard shoal shop shore shrine siding signalbox silo slipway slope smithy snowfield spa spinney
spire spit spring square stable stadium staircase stall station steeple steppe stockade stream
street strait study suburb summit swamp synagogue tannery tavern teahouse temple terrace
theatre thicket tower town towpath track trail tram treehouse trench tundra tunnel turret
underpass uplands vale valley veranda vestibule viaduct vicarage villa village vineyard volcano
wall ward warehouse warren waterfall waterfront watermill waterway weir well wetland wharf
windmill wing wood woodland workshop yard zoo
""")

VERBS = _list("""
abandoned accepted acquired admired adopted adored altered analysed announced appraised approved
arranged assembled assessed attacked auctioned avoided awarded balanced bartered bathed bent
borrowed boxed branded brought brushed buffed built bundled buried bought burned burnished
buttoned carried carved catalogued caught cherished chased checked chipped chose claimed cleaned
cleared clutched coated collected coloured combed compared completed concealed condemned
confiscated considered copied cornered counted covered coveted cracked crated cradled crafted
crushed cursed cut damaged decorated dedicated defaced defended delivered demanded described
designed desired destroyed detected discarded discovered disliked displayed disturbed divided
doubted dragged draped drew dried dropped dusted dyed earned emptied enclosed engraved enjoyed
entrusted envied erased examined exchanged exhibited explored faced fastened fetched filed filled
filmed found finished fitted fixed flattened flaunted flipped folded followed forgot forged
framed freed froze fumbled gathered gave gilded glimpsed glued grabbed grasped greased greeted
gripped guarded guessed handled hauled heaved held helped hid hoarded hoisted honoured hooked
hunted hurled identified ignored imagined imitated improved inherited inked inspected installed
insured invented investigated judged juggled jostled kept kicked kissed knocked knotted labelled
lacquered latched laundered lifted liked listed loaded loathed located locked loosened lost loved
lowered lugged made mailed managed mapped marked matched measured melted mended mentioned milked
minded mislaid missed mistook mixed modelled modified moved mounted named nailed neglected
noticed numbered nudged observed obtained offered oiled opened ordered overlooked owned packed
padded painted patched patented pawned peeled perfected photographed picked pierced pinched
placed planned planted pleated pledged plucked pocketed polished pondered posted poked poured
praised preferred prepared presented preserved pressed prized probed produced promised propped
protected proved pruned pulled punctured purchased pursued pushed puzzled questioned raffled
raised ransomed reached read rebuilt received reclaimed recognised recorded recovered redeemed
refused registered rejected released relished remade remembered removed rented repaired replaced
reported requested rescued reserved resented restored retained retrieved returned revealed
reviewed revived rinsed rocked rolled rotated rubbed ruined sampled sanded saved savoured sawed
scanned scoured scraped scratched scrubbed sealed searched secured seized selected sent served
sewed shaded shaped shared sharpened shelved shifted shipped shook shoved showed shredded
sighted signed sketched skimmed slashed sliced smashed smelled smoothed smuggled snapped
snatched sniffed soaked sold sorted sought spared spied spliced split spoiled spotted spread
sprayed squashed squeezed stabbed stacked stained stamped starched steadied stirred stitched
stocked stole stored strapped stretched struck studied stuffed supplied supported surrendered
surveyed suspected swapped swept swung tagged tamed tapped tarred tasted tested thanked
threaded threw tickled tidied tied tilted tinted tipped tore tossed touched towed traced traded
trampled transported trapped treasured treated trimmed tugged tuned turned twirled twisted
uncovered understood undid unearthed unfolded unloaded unlocked unpacked untied unveiled
unwrapped upended upset used valued varnished viewed visited wanted warmed washed watched
waved waxed weighed welcomed welded whitened widened wiped withdrew wore wound wove
wrapped wrecked wrenched
""")

MOVES = _list("""
arrived ached blazed blinked bobbed bounced bowed broke buckled bulged burst buzzed chattered
chimed chirped clanged clanked clattered clicked clinked collapsed cooled crackled crashed
creaked crumbled curled darkened dangled danced dazzled decayed deflated dimmed dipped dissolved
dozed drifted dripped drooped drummed dwindled echoed expanded exploded faded fell fizzed flapped
flared flashed flickered floated flopped flowed fluttered foamed fogged folded froze frayed
gaped gleamed glided glimmered glinted glistened glittered glowed groaned grew growled gurgled
hissed hovered howled hummed hung itched jangled jerked jiggled jingled jolted jumped knocked
landed lay leaked leaned leapt lingered loomed lurched melted moaned moved murmured muttered
opened overflowed pealed peeled perched pinged plopped plunged pointed popped puffed pulsed
purred quaked quivered rang rattled reappeared recoiled rested returned revolved rippled roared
rocked rolled rose rotted rumbled rusted rustled sagged sang sank screeched seethed settled
shattered shifted shimmered shivered shone shook shrank shuddered sighed simmered sizzled
skidded slid slumped smoked smouldered snapped soared sparkled spilled spun splashed splintered
split sprang sprouted squeaked squealed stank steamed stirred stood stretched swayed sweated
swelled swirled swivelled tapped teetered throbbed thudded thumped ticked tilted tingled tinkled
toppled trembled tumbled turned twanged twinkled twirled twitched unfurled vanished vibrated
wailed warbled warmed warped wavered waited whined whirled whirred whispered whistled wilted
wobbled wriggled wrinkled yawned
""")

ADVERBS = _list("""
abruptly absently actually adeptly afterwards again almost already also always amiably angrily
anxiously apparently artfully awkwardly badly barely bashfully blindly boldly bravely briefly
brightly briskly busily calmly candidly carefully carelessly casually cautiously certainly
cheerfully clearly cleverly closely clumsily coldly completely coolly correctly crossly
curiously cynically daintily daringly darkly dearly deftly deliberately delightedly dimly
directly discreetly dreamily dutifully eagerly easily elegantly endlessly energetically
entirely evenly eventually exactly excitedly fairly faithfully famously fearlessly fiercely
finally firmly fleetingly fondly foolishly formally frankly freely frequently fully furiously
generously gently gladly gleefully gloomily gracefully gradually gratefully gravely greedily
grimly grudgingly gruffly happily hardly hastily heartily heavily helpfully heroically
hesitantly honestly hopefully hotly humbly hungrily hurriedly idly immediately impatiently
impishly innocently instantly intently jauntily jealously jokingly jovially joyfully justly
keenly kindly knowingly largely lately lawfully lazily lightly loftily longingly loosely loudly
lovingly loyally luckily madly maybe meekly merely merrily mightily mildly mindfully modestly
mostly mutely mysteriously naively narrowly naturally nearly neatly needlessly nervously never
nicely nimbly nobly noisily normally oddly officially often ominously once openly originally
partly patiently peacefully perfectly perhaps playfully pleasantly plainly politely poorly
positively presumably primly privately probably promptly properly proudly publicly punctually
purely quaintly quickly quietly quizzically rapidly rarely rashly readily really
reassuringly recently recklessly regularly reluctantly repeatedly reportedly rightly rigidly
roughly rudely ruefully sadly safely scarcely secretly securely sedately seemingly seldom
selfishly sensibly seriously shakily sharply sheepishly shortly shrewdly shyly silently simply
sincerely skilfully slowly slyly smartly smoothly smugly snugly softly solemnly solidly somehow
soon sorely sorrowfully soundly sparingly speedily steadily stealthily sternly stiffly stoutly
strangely strictly strongly stubbornly successfully suddenly sulkily supposedly surely
surprisingly suspiciously sweetly swiftly tacitly tamely tenderly tensely terribly thankfully
thoroughly thoughtfully tidily tightly timidly tirelessly totally touchingly triumphantly truly
trustingly truthfully unexpectedly unhappily urgently usefully usually utterly vainly valiantly
vaguely vastly verbally victoriously vigorously visibly vividly warily warmly weakly wearily
wholly wickedly wildly willingly wisely wistfully wittily wonderfully wordlessly wrongly wryly
yearly yearningly zealously zestfully
""")

TIMES = _list("""
yesterday today tonight overnight afterwards later earlier suddenly eventually meanwhile finally
once soon again first next instead anyway indeed somehow sometime recently lately thereafter
beforehand presently shortly immediately unexpectedly apparently naturally reportedly supposedly
""")

_LISTS = {
    "name": NAMES, "other": NAMES, "adj": ADJECTIVES, "adj2": ADJECTIVES, "noun": NOUNS,
    "noun2": NOUNS, "place": PLACES, "verb": VERBS, "move": MOVES, "adv": ADVERBS, "time": TIMES,
}  # fmt: skip
# Five kinds of sentence. The first word of a slot name picks its list.
_GRAMMAR = [
    (
        "{time}, {name} {verb} the {adj} {noun} near the {place}",
        "near the {place}, {name} {verb} the {adj} {noun} {time}",
    ),
    (
        "the {adj} {noun} belonged to {name}, who {adv} {verb} it beside the {adj2} {place}",
        "{name} owned the {adj} {noun} and {adv} {verb} it beside the {adj2} {place}",
    ),
    (
        "{name} {adv} described the {adj} {noun} to {other}",
        "to {other}, {name} {adv} described the {adj} {noun}",
    ),
    (
        "the {adj} {noun} {adv} {move} while {name} {verb} the {noun2}",
        "while {name} {verb} the {noun2}, the {adj} {noun} {adv} {move}",
    ),
    (
        "{name} and {other} {adv} carried the {adj} {noun} to the {place}",
        "to the {place}, {name} and {other} {adv} carried the {adj} {noun}",
    ),
]
KINDS = len(_GRAMMAR)
_SLOTS = [re.findall(r"\{(\w+)\}", first) for first, _ in _GRAMMAR]
BASES = [[2, *(len(_LISTS[s]) for s in slots)] for slots in _SLOTS]
_INDEX = {s: {w.lower(): i for i, w in enumerate(words)} for s, words in _LISTS.items()}
_PATTERNS = [
    (kind, phrasing, re.compile(re.sub(r"\{(\w+)\}", r"(?P<\1>[a-z]+)", template)))
    for kind, pair in enumerate(_GRAMMAR)
    for phrasing, template in enumerate(pair)
]


def write(digits: list[int]) -> str:
    """One paragraph from one digit for every base in BASES, in order."""
    left, sentences = iter(digits), []
    for pair, slots in zip(_GRAMMAR, _SLOTS, strict=True):
        template = pair[next(left)]
        text = template.format(**{s: _LISTS[s][next(left)] for s in slots})
        sentences.append(text[0].upper() + text[1:] + ".")
    return " ".join(sentences)


def read(sentence: str) -> tuple[int, list[int]] | None:
    """Kind and digits of a lowercase sentence without its full stop, or None."""
    for kind, phrasing, pattern in _PATTERNS:
        match = pattern.fullmatch(sentence)
        if match:
            digits = [_INDEX[s].get(match[s]) for s in _SLOTS[kind]]
            if None not in digits:
                return kind, [phrasing, *(d for d in digits if d is not None)]
    return None


def paragraph(rng: random.Random) -> str:
    """A paragraph of cover prose."""
    return write([rng.randrange(base) for bases in BASES for base in bases])
