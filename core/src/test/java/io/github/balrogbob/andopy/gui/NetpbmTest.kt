package io.github.balrogbob.andopy.gui

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class NetpbmTest {
    private fun bytes(header: String, vararg body: Int) =
        header.toByteArray(Charsets.US_ASCII) + ByteArray(body.size) { body[it].toByte() }

    @Test
    fun binaryPpm() {
        val img = Netpbm.decode(bytes("P6\n# comment\n2 1\n255\n", 255, 0, 0, 0, 0, 255))!!
        assertEquals(2, img.width)
        assertEquals(1, img.height)
        assertArrayEquals(intArrayOf(0xFFFF0000.toInt(), 0xFF0000FF.toInt()), img.pixels)
    }

    @Test
    fun asciiPgmScalesMaxval() {
        val img = Netpbm.decode("P2 2 1 15 0 15".toByteArray())!!
        assertArrayEquals(intArrayOf(0xFF000000.toInt(), 0xFFFFFFFF.toInt()), img.pixels)
    }

    @Test
    fun pamWithAlpha() {
        val img = Netpbm.decode(
            bytes("P7\nWIDTH 1\nHEIGHT 2\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n", 1, 2, 3, 128, 9, 9, 9, 0)
        )!!
        assertArrayEquals(intArrayOf(0x80010203.toInt(), 0x00090909), img.pixels)
    }

    @Test
    fun sixteenBit() {
        val img = Netpbm.decode(bytes("P5 1 1 65535\n", 0xFF, 0xFF))!!
        assertArrayEquals(intArrayOf(0xFFFFFFFF.toInt()), img.pixels)
    }

    @Test
    fun rejectsTruncatedAndOther() {
        assertNull(Netpbm.decode(bytes("P6 2 2 255\n", 1, 2, 3)))
        assertNull(Netpbm.decode("GIF89a".toByteArray()))
    }
}
