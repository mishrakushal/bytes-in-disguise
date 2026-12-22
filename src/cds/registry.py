"""The list of methods. Each one is a module in cds.methods with encode and decode."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from cds.frame import DecodeError


@dataclass(frozen=True)
class Method:
    name: str
    title: str
    medium: str
    ext: str  # file extension, or "" when the carrier is a folder
    plain_sight: bool = False

    def encode(self, data: bytes, out: Path) -> None:
        """Write the carrier to out, a file or a folder that does not exist yet."""
        encode: Callable[[bytes, Path], None] = import_module(f"cds.methods.{self.name}").encode
        encode(data, out)

    def decode(self, src: Path) -> bytes:
        """Return the exact original data, or raise DecodeError."""
        decode: Callable[[Path], bytes] = import_module(f"cds.methods.{self.name}").decode
        try:
            return decode(src)
        except DecodeError:
            raise
        except Exception as exc:  # a damaged carrier can break any parser
            raise DecodeError(f"{type(exc).__name__} while reading the carrier") from exc


MEDIA = ("sound", "video", "image", "text", "games", "physical", "structured")

METHODS = {
    m.name: m
    for m in (
        Method("modem", "Multi-tone modem", "sound", ".wav"),
        Method("melody", "Melody", "sound", ".wav"),
        Method("bird_song", "Bird song", "sound", ".wav", True),
        Method("pixel_video", "Pixel-grid video", "video", ".mp4"),
        Method("color_blinks", "Colour blinks", "video", ".mp4"),
        Method("morse_blinks", "Morse blinks", "video", ".mp4"),
        Method("christmas_lights", "Christmas lights", "video", ".mp4", True),
        Method("pixel_grid", "Pixel-grid PNG", "image", ""),
        Method("qr_codes", "QR code set", "image", ""),
        Method("barcodes", "Barcode set", "image", ""),
        Method("landscape", "Landscape picture", "image", "", True),
        Method("bookshelf", "Bookshelf", "image", "", True),
        Method("emoji", "Emoji", "text", ".txt"),
        Method("zero_width", "Zero-width text", "text", ".txt", True),
        Method("word_story", "Word story", "text", ".txt", True),
        Method("dna", "DNA", "text", ".fasta"),
        Method("typography", "Typography", "text", ".html", True),
        Method("recipes", "Recipe book", "text", ".txt", True),
        Method("source_code", "Source code", "text", ".py", True),
        Method("chess_games", "Chess games", "games", ".pgn", True),
        Method("card_decks", "Card decks", "games", ".txt"),
        Method("rubiks_cube", "Rubik's Cube", "games", ".txt"),
        Method("maze", "Maze", "games", ".svg"),
        Method("sudoku", "Sudoku book", "games", ".txt", True),
        Method("knitting", "Knitting chart", "physical", ".txt", True),
        Method("beads", "Bead strings", "physical", ".txt"),
        Method("weaving", "Weaving draft", "physical", ".txt"),
        Method("knots", "Knotted cords", "physical", ".txt"),
        Method("origami", "Origami folds", "physical", ".txt"),
        Method("midi", "MIDI", "structured", ".mid"),
        Method("gpx", "GPX track", "structured", ".gpx", True),
        Method("calendar", "Calendar (ICS)", "structured", ".ics", True),
        Method("mesh", "3D mesh", "structured", ".obj"),
        Method("star_map", "Star map", "structured", ".svg", True),
        Method("file_metadata", "File metadata", "structured", ".tar", True),
        Method("weather_log", "Weather log", "structured", ".csv", True),
    )
}
