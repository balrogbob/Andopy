package io.github.balrogbob.andopy.export

import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * A compiled (binary) Android XML file, such as an APK's AndroidManifest.xml, with just the edits an
 * exported app needs: changing strings everywhere they're used, and changing the value of attributes
 * that already exist. Everything else is written back byte for byte.
 *
 * The format: a file header, then chunks. The string pool holds every string; the resource map gives
 * the attribute resource ID of the first strings (attribute names); element chunks refer to strings
 * by index.
 */
class BinaryXml(bytes: ByteArray) {
    /** The strings of the pool, in order. Changing one changes it everywhere it's used. */
    val strings: MutableList<String>
    private val utf8: Boolean
    private val styleOffsets: IntArray
    private val styleData: ByteArray
    private val poolFlags: Int

    /** The chunks after the string pool, as they were (attribute edits change them in place). */
    private val chunks = ArrayList<ByteArray>()

    private var resourceMap = IntArray(0)

    init {
        val b = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        require(b.getShort(0).toInt() == RES_XML_TYPE) { "Not a binary XML file" }
        val headerSize = b.getShort(2).toInt() and 0xffff
        val total = b.getInt(4)
        require(total <= bytes.size) { "Truncated binary XML" }
        var pos = headerSize
        var pool: Pool? = null
        while (pos + 8 <= total) {
            val type = b.getShort(pos).toInt() and 0xffff
            val size = b.getInt(pos + 4)
            require(size >= 8 && pos + size <= total) { "Bad chunk at $pos" }
            when {
                type == RES_STRING_POOL_TYPE && pool == null -> pool = readPool(b, pos)
                else -> {
                    val chunk = bytes.copyOfRange(pos, pos + size)
                    if (type == RES_XML_RESOURCE_MAP_TYPE) {
                        val hs = b.getShort(pos + 2).toInt() and 0xffff
                        resourceMap = IntArray((size - hs) / 4) { b.getInt(pos + hs + it * 4) }
                    }
                    chunks.add(chunk)
                }
            }
            pos += size
        }
        requireNotNull(pool) { "No string pool" }
        strings = pool.strings
        utf8 = pool.utf8
        styleOffsets = pool.styleOffsets
        styleData = pool.styleData
        poolFlags = pool.flags
    }

    private class Pool(
        val strings: MutableList<String>,
        val utf8: Boolean,
        val flags: Int,
        val styleOffsets: IntArray,
        val styleData: ByteArray,
    )

    private fun readPool(b: ByteBuffer, start: Int): Pool {
        val headerSize = b.getShort(start + 2).toInt() and 0xffff
        val size = b.getInt(start + 4)
        val count = b.getInt(start + 8)
        val styleCount = b.getInt(start + 12)
        val flags = b.getInt(start + 16)
        val stringsStart = b.getInt(start + 20)
        val stylesStart = b.getInt(start + 24)
        val isUtf8 = flags and UTF8_FLAG != 0
        val offsets = IntArray(count) { b.getInt(start + headerSize + it * 4) }
        val styleOffsets = IntArray(styleCount) { b.getInt(start + headerSize + count * 4 + it * 4) }
        val list = ArrayList<String>(count)
        for (i in 0 until count) {
            var p = start + stringsStart + offsets[i]
            if (isUtf8) {
                // Length in characters, then in bytes; each one or two bytes.
                p += if (b.get(p).toInt() and 0x80 != 0) 2 else 1
                var len = b.get(p).toInt() and 0xff
                if (len and 0x80 != 0) {
                    len = ((len and 0x7f) shl 8) or (b.get(p + 1).toInt() and 0xff)
                    p += 2
                } else {
                    p += 1
                }
                val raw = ByteArray(len)
                for (j in 0 until len) raw[j] = b.get(p + j)
                list.add(String(raw, Charsets.UTF_8))
            } else {
                var len = b.getShort(p).toInt() and 0xffff
                if (len and 0x8000 != 0) {
                    len = ((len and 0x7fff) shl 16) or (b.getShort(p + 2).toInt() and 0xffff)
                    p += 4
                } else {
                    p += 2
                }
                val chars = CharArray(len) { b.getChar(p + it * 2) }
                list.add(String(chars))
            }
        }
        val styleData = if (styleCount > 0 && stylesStart > 0) {
            ByteArray(size - stylesStart) { b.get(start + stylesStart + it) }
        } else {
            ByteArray(0)
        }
        return Pool(list, isUtf8, flags, styleOffsets, styleData)
    }

    /** Replaces [old] with [new] inside every string of the pool. Returns how many strings changed. */
    fun replaceInStrings(old: String, new: String): Int {
        var n = 0
        for (i in strings.indices) {
            if (strings[i].contains(old)) {
                strings[i] = strings[i].replace(old, new)
                n++
            }
        }
        return n
    }

    /** Appends a string to the pool (after the resource-mapped names) and returns its index. */
    private fun addString(s: String): Int {
        val existing = strings.indexOf(s)
        if (existing >= resourceMap.size) return existing
        strings.add(s)
        return strings.size - 1
    }

    /** An attribute of an element, found by the attribute's resource ID (e.g. [ATTR_LABEL]). */
    inner class Attribute internal constructor(private val chunk: ByteArray, private val offset: Int) {
        private val b get() = ByteBuffer.wrap(chunk).order(ByteOrder.LITTLE_ENDIAN)
        val type: Int get() = chunk[offset + 15].toInt() and 0xff
        val data: Int get() = b.getInt(offset + 16)

        /** The value as text, when it's a string. */
        val stringValue: String? get() = if (type == TYPE_STRING) strings.getOrNull(data) else null

        fun setString(value: String) {
            val index = addString(value)
            b.putInt(offset + 8, index) // raw value
            chunk[offset + 15] = TYPE_STRING.toByte()
            b.putInt(offset + 16, index)
        }

        fun setInt(value: Int, type: Int = TYPE_INT_DEC) {
            b.putInt(offset + 8, -1)
            chunk[offset + 15] = type.toByte()
            b.putInt(offset + 16, value)
        }

        fun setBoolean(value: Boolean) = setInt(if (value) -1 else 0, TYPE_INT_BOOLEAN)
    }

    /** The attribute with resource ID [attrId] on every element named [element], in document order. */
    fun attributes(element: String, attrId: Int): List<Attribute> {
        val out = ArrayList<Attribute>()
        for (chunk in chunks) {
            val b = ByteBuffer.wrap(chunk).order(ByteOrder.LITTLE_ENDIAN)
            if (b.getShort(0).toInt() and 0xffff != RES_XML_START_ELEMENT_TYPE) continue
            val hs = b.getShort(2).toInt() and 0xffff
            val name = b.getInt(hs + 4)
            if (strings.getOrNull(name) != element) continue
            val attrStart = b.getShort(hs + 8).toInt() and 0xffff
            val attrSize = b.getShort(hs + 10).toInt() and 0xffff
            val count = b.getShort(hs + 12).toInt() and 0xffff
            for (i in 0 until count) {
                val off = hs + attrStart + i * attrSize
                val nameIndex = b.getInt(off + 4)
                if (nameIndex in resourceMap.indices && resourceMap[nameIndex] == attrId) out.add(Attribute(chunk, off))
            }
        }
        return out
    }

    fun attribute(element: String, attrId: Int): Attribute? = attributes(element, attrId).firstOrNull()

    /** A readable outline (element names and attributes), for tests and debugging. */
    fun dump(): String = buildString {
        var depth = 0
        for (chunk in chunks) {
            val b = ByteBuffer.wrap(chunk).order(ByteOrder.LITTLE_ENDIAN)
            val type = b.getShort(0).toInt() and 0xffff
            val hs = b.getShort(2).toInt() and 0xffff
            when (type) {
                RES_XML_START_ELEMENT_TYPE -> {
                    append("  ".repeat(depth)).append('<').append(strings.getOrNull(b.getInt(hs + 4)))
                    val attrStart = b.getShort(hs + 8).toInt() and 0xffff
                    val attrSize = b.getShort(hs + 10).toInt() and 0xffff
                    val count = b.getShort(hs + 12).toInt() and 0xffff
                    for (i in 0 until count) {
                        val off = hs + attrStart + i * attrSize
                        val nameIndex = b.getInt(off + 4)
                        val t = chunk[off + 15].toInt() and 0xff
                        val d = b.getInt(off + 16)
                        val value = if (t == TYPE_STRING) "\"${strings.getOrNull(d)}\"" else "0x%x(t%d)".format(d, t)
                        append(' ').append(strings.getOrNull(nameIndex)).append('=').append(value)
                    }
                    append(">\n")
                    depth++
                }
                RES_XML_END_ELEMENT_TYPE -> depth--
            }
        }
    }

    fun toByteArray(): ByteArray {
        val pool = writePool()
        val body = ByteArrayOutputStream()
        body.write(pool)
        for (c in chunks) body.write(c)
        val out = ByteBuffer.allocate(8 + body.size()).order(ByteOrder.LITTLE_ENDIAN)
        out.putShort(RES_XML_TYPE.toShort()).putShort(8).putInt(8 + body.size())
        out.put(body.toByteArray())
        return out.array()
    }

    private fun writePool(): ByteArray {
        val data = ByteArrayOutputStream()
        val offsets = IntArray(strings.size)
        for ((i, s) in strings.withIndex()) {
            offsets[i] = data.size()
            if (utf8) {
                val bytes = s.toByteArray(Charsets.UTF_8)
                writeUtf8Length(data, s.length)
                writeUtf8Length(data, bytes.size)
                data.write(bytes)
                data.write(0)
            } else {
                val len = s.length
                if (len > 0x7fff) {
                    writeShort(data, 0x8000 or (len ushr 16))
                    writeShort(data, len and 0xffff)
                } else {
                    writeShort(data, len)
                }
                for (ch in s) writeShort(data, ch.code)
                writeShort(data, 0)
            }
        }
        while (data.size() % 4 != 0) data.write(0)
        val headerSize = 28
        val stringsStart = headerSize + strings.size * 4 + styleOffsets.size * 4
        val stylesStart = if (styleOffsets.isNotEmpty()) stringsStart + data.size() else 0
        val size = stringsStart + data.size() + styleData.size
        val out = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN)
        out.putShort(RES_STRING_POOL_TYPE.toShort()).putShort(headerSize.toShort()).putInt(size)
        out.putInt(strings.size).putInt(styleOffsets.size)
        // Strings were appended, so the pool is no longer sorted.
        out.putInt(poolFlags and SORTED_FLAG.inv())
        out.putInt(stringsStart).putInt(stylesStart)
        for (o in offsets) out.putInt(o)
        for (o in styleOffsets) out.putInt(o)
        out.put(data.toByteArray())
        out.put(styleData)
        return out.array()
    }

    private fun writeUtf8Length(out: ByteArrayOutputStream, len: Int) {
        if (len > 0x7f) {
            out.write(0x80 or (len ushr 8))
            out.write(len and 0xff)
        } else {
            out.write(len)
        }
    }

    private fun writeShort(out: ByteArrayOutputStream, v: Int) {
        out.write(v and 0xff)
        out.write((v ushr 8) and 0xff)
    }

    companion object {
        private const val RES_STRING_POOL_TYPE = 0x0001
        private const val RES_XML_TYPE = 0x0003
        private const val RES_XML_START_ELEMENT_TYPE = 0x0102
        private const val RES_XML_END_ELEMENT_TYPE = 0x0103
        private const val RES_XML_RESOURCE_MAP_TYPE = 0x0180
        private const val SORTED_FLAG = 1
        private const val UTF8_FLAG = 0x100

        const val TYPE_STRING = 0x03
        const val TYPE_INT_DEC = 0x10
        const val TYPE_INT_BOOLEAN = 0x12

        const val ATTR_LABEL = 0x01010001
        const val ATTR_NAME = 0x01010003
        const val ATTR_DEBUGGABLE = 0x0101000f
        const val ATTR_SCREEN_ORIENTATION = 0x0101001e
        const val ATTR_VERSION_CODE = 0x0101021b
        const val ATTR_VERSION_NAME = 0x0101021c
        const val ATTR_REQUIRED = 0x0101028e
    }
}
