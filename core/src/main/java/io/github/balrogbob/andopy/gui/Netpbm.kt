package io.github.balrogbob.andopy.gui

/**
 * Decodes Netpbm images, which Android's BitmapFactory can't read but Tk's PhotoImage can:
 * PGM and PPM, in binary (P5, P6) and text (P2, P3) form, and PAM (P7) with an alpha channel
 * (DEPTH 2 or 4, e.g. TUPLTYPE RGB_ALPHA), which makes numpy RGBA frames easy to show.
 * Pure Kotlin (no Android classes), so it can be unit-tested.
 */
object Netpbm {

    /** Decoded pixels as ARGB, row by row. */
    class Image(val width: Int, val height: Int, val pixels: IntArray)

    /** Returns null if [data] is not a (complete) Netpbm image. */
    fun decode(data: ByteArray): Image? {
        if (data.size < 3 || data[0] != 'P'.code.toByte()) return null
        val r = Reader(data)
        r.pos = 2
        return try {
            when (val kind = data[1].toInt().toChar()) {
                '2', '3', '5', '6' -> {
                    val w = r.int() ?: return null
                    val h = r.int() ?: return null
                    val max = r.int() ?: return null
                    val text = kind == '2' || kind == '3'
                    if (!text) r.pos++ // the single whitespace that ends the header
                    pixels(r, w, h, if (kind == '3' || kind == '6') 3 else 1, max, text)
                }
                '7' -> {
                    var w = 0
                    var h = 0
                    var depth = 0
                    var max = 255
                    while (true) {
                        when (r.word() ?: return null) {
                            "WIDTH" -> w = r.int() ?: return null
                            "HEIGHT" -> h = r.int() ?: return null
                            "DEPTH" -> depth = r.int() ?: return null
                            "MAXVAL" -> max = r.int() ?: return null
                            "ENDHDR" -> break
                            else -> r.restOfLine() // TUPLTYPE and comments: depth says enough
                        }
                    }
                    r.restOfLine()
                    r.pos++ // the newline after ENDHDR
                    pixels(r, w, h, depth, max, text = false)
                }
                else -> null
            }
        } catch (e: IndexOutOfBoundsException) {
            null // truncated data
        }
    }

    /** Width and height from the header only, or null. */
    fun size(data: ByteArray): Pair<Int, Int>? = decode(data)?.let { it.width to it.height }

    private fun pixels(r: Reader, w: Int, h: Int, depth: Int, max: Int, text: Boolean): Image? {
        if (w <= 0 || h <= 0 || depth !in 1..4 || max !in 1..65535) return null
        if (w.toLong() * h > 64L * 1024 * 1024) return null
        val out = IntArray(w * h)
        fun s(): Int {
            val v = when {
                text -> r.int() ?: throw IndexOutOfBoundsException()
                max < 256 -> r.data[r.pos++].toInt() and 0xFF
                else -> ((r.data[r.pos++].toInt() and 0xFF) shl 8) or (r.data[r.pos++].toInt() and 0xFF)
            }
            return if (max == 255) v else (v * 255 / max).coerceIn(0, 255)
        }
        for (i in out.indices) {
            out[i] = when (depth) {
                1 -> s().let { g -> (0xFF shl 24) or (g shl 16) or (g shl 8) or g }
                2 -> {
                    val g = s()
                    (s() shl 24) or (g shl 16) or (g shl 8) or g
                }
                3 -> (0xFF shl 24) or (s() shl 16) or (s() shl 8) or s()
                else -> {
                    val red = s()
                    val green = s()
                    val blue = s()
                    (s() shl 24) or (red shl 16) or (green shl 8) or blue
                }
            }
        }
        return Image(w, h, out)
    }

    private class Reader(val data: ByteArray) {
        var pos = 0

        private fun skipSpaceAndComments() {
            while (pos < data.size) {
                val c = data[pos].toInt().toChar()
                when {
                    c == '#' -> restOfLine()
                    c.isWhitespace() -> pos++
                    else -> return
                }
            }
        }

        fun word(): String? {
            skipSpaceAndComments()
            val start = pos
            while (pos < data.size && !data[pos].toInt().toChar().isWhitespace()) pos++
            return if (pos > start) String(data, start, pos - start, Charsets.US_ASCII) else null
        }

        fun int(): Int? = word()?.toIntOrNull()

        fun restOfLine() {
            while (pos < data.size && data[pos] != '\n'.code.toByte()) pos++
        }
    }
}
