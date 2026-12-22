// Reads the data that the invisible characters of this page hold (method "zero_width").
// shortcut: reads undamaged text only and does no Reed-Solomon repair, use the Python decoder for that.
const readHidden = (text, key64) => {
  const MARK = 0x2063
  const value = c => c >= 0xfe00 && c < 0xfe10 ? c - 0xfe00 : c >= 0xe0100 && c < 0xe01f0 ? c - 0xe0100 + 16 : -1
  const crc = (bytes, start) => {
    let c = ~start
    for (const b of bytes) { c ^= b; for (let i = 0; i < 8; i++) c = c >>> 1 ^ (c & 1 ? 0xedb88320 : 0) }
    return ~c >>> 0
  }
  // Each unit: a separator, 4 bytes of index and check value, 40 bytes of data.
  const units = []
  let at = 0
  for (const char of text) {
    const c = char.codePointAt(0), v = value(c)
    if (c === MARK) units.push({bytes: [], at: [], start: at})
    else if (v >= 0 && units.length) { units.at(-1).bytes.push(v); units.at(-1).at.push(at) }
    at += char.length
  }
  const found = new Map()
  let size = 0
  for (const u of units) {
    if (u.bytes.length !== 44) continue
    const body = u.bytes.slice(4), tag = u.bytes.slice(0, 4).reduce((t, b) => t * 256 + b)
    const plain = (tag ^ (crc(body, 0x5eed) << 16 ^ crc(body, 0xc0de)) & 0x3fffffff) >>> 0
    const index = plain >>> 14
    if ((plain & 0x3fff) !== (crc(body, index) & 0x3fff)) continue
    if (index > 0xfffc) size = body.slice(-4).reduce((t, b) => t * 256 + b)
    else if (!found.has(index)) found.set(index, {body, at: u.at.slice(4)})
  }
  const key = Uint8Array.from(atob(key64), c => c.charCodeAt(0)), frame = [], places = []
  for (let i = 0; i < size; i++) {
    const unit = found.get(Math.floor(i / 40))
    if (!unit) return null
    frame.push(unit.body[i % 40] ^ key[i])
    places.push(unit.at[i % 40])
  }
  if (size < 12) return null
  // The frame: 4 bytes of length, 8 bytes of checksum, then the data.
  const data = Uint8Array.from(frame.slice(12))
  return {text: new TextDecoder().decode(data), sum: frame.slice(4, 12), data, places: places.slice(12), key: key.slice(12), units: units.length}
}
