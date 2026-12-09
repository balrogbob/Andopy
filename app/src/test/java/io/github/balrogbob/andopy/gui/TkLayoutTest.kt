package io.github.balrogbob.andopy.gui

import io.github.balrogbob.andopy.gui.TkLayout.GridSpec
import io.github.balrogbob.andopy.gui.TkLayout.PackSpec
import io.github.balrogbob.andopy.gui.TkLayout.PlaceSpec
import io.github.balrogbob.andopy.gui.TkLayout.Side
import io.github.balrogbob.andopy.gui.TkLayout.Size
import io.github.balrogbob.andopy.gui.TkLayout.Track
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class TkLayoutTest {

    private fun rect(r: TkLayout.Rect?) = r?.let { listOf(it.x, it.y, it.w, it.h) }

    @Test
    fun packTopStacksAndCenters() {
        val specs = listOf(PackSpec(), PackSpec())
        val reqs = listOf(Size(50, 20), Size(30, 10))
        val req = TkLayout.packRequest(specs, reqs)
        assertEquals(50, req.w)
        assertEquals(30, req.h)
        val out = TkLayout.packArrange(specs, reqs, 100, 100)
        assertEquals(listOf(25, 0, 50, 20), rect(out[0]))
        assertEquals(listOf(35, 20, 30, 10), rect(out[1]))
    }

    @Test
    fun packLeftWithFillAndExpand() {
        val specs = listOf(
            PackSpec(side = Side.LEFT, fillY = true),
            PackSpec(side = Side.LEFT, expand = true, fillX = true, fillY = true),
        )
        val reqs = listOf(Size(20, 10), Size(30, 10))
        val out = TkLayout.packArrange(specs, reqs, 100, 40)
        assertEquals(listOf(0, 0, 20, 40), rect(out[0]))
        assertEquals(listOf(20, 0, 80, 40), rect(out[1]))
    }

    @Test
    fun packExpandSharesSpace() {
        val specs = listOf(PackSpec(expand = true), PackSpec(expand = true, fillY = true))
        val reqs = listOf(Size(10, 10), Size(10, 10))
        val out = TkLayout.packArrange(specs, reqs, 10, 100)
        // Each gets half of the 80 spare pixels; the first stays centered in its parcel.
        assertEquals(listOf(0, 20, 10, 10), rect(out[0]))
        assertEquals(listOf(0, 50, 10, 50), rect(out[1]))
    }

    @Test
    fun packBottomAndPadding() {
        val specs = listOf(PackSpec(side = Side.BOTTOM, padLeft = 5, padRight = 5, padTop = 2, padBottom = 2, fillX = true))
        val req = TkLayout.packRequest(specs, listOf(Size(10, 10)))
        assertEquals(20, req.w)
        assertEquals(14, req.h)
        val out = TkLayout.packArrange(specs, listOf(Size(10, 10)), 100, 100)
        assertEquals(listOf(5, 88, 90, 10), rect(out[0]))
    }

    @Test
    fun packHidesWhenNoRoom() {
        val specs = listOf(PackSpec(), PackSpec())
        val out = TkLayout.packArrange(specs, listOf(Size(10, 30), Size(10, 30)), 10, 30)
        assertEquals(listOf(0, 0, 10, 30), rect(out[0]))
        assertNull(out[1])
    }

    @Test
    fun gridNaturalSizes() {
        val specs = listOf(GridSpec(0, 0), GridSpec(0, 1), GridSpec(1, 0, columnSpan = 2))
        val reqs = listOf(Size(20, 10), Size(30, 10), Size(100, 20))
        val req = TkLayout.gridRequest(specs, reqs, emptyMap(), emptyMap())
        assertEquals(100, req.w)
        assertEquals(30, req.h)
    }

    @Test
    fun gridWeightsAndSticky() {
        val specs = listOf(GridSpec(0, 0, sticky = "nsew"), GridSpec(0, 1))
        val reqs = listOf(Size(20, 10), Size(30, 10))
        val cols = mapOf(0 to Track(weight = 1))
        val rows = mapOf(0 to Track(weight = 1))
        val out = TkLayout.gridArrange(specs, reqs, rows, cols, 200, 50)
        assertEquals(listOf(0, 0, 170, 50), rect(out[0]))
        assertEquals(listOf(170, 20, 30, 10), rect(out[1]))
    }

    @Test
    fun gridWithoutWeightsStaysTopLeft() {
        val specs = listOf(GridSpec(0, 0), GridSpec(1, 1, sticky = "w"))
        val reqs = listOf(Size(20, 10), Size(40, 10))
        val out = TkLayout.gridArrange(specs, reqs, emptyMap(), emptyMap(), 500, 500)
        assertEquals(listOf(0, 0, 20, 10), rect(out[0]))
        assertEquals(listOf(20, 10, 40, 10), rect(out[1]))
    }

    @Test
    fun gridMinSizeAndPad() {
        val specs = listOf(GridSpec(0, 0, padLeft = 4, padRight = 4))
        val cols = mapOf(0 to Track(minSize = 50), 1 to Track(minSize = 25))
        val req = TkLayout.gridRequest(specs, listOf(Size(10, 10)), emptyMap(), cols)
        assertEquals(75, req.w)
    }

    @Test
    fun placeRelative() {
        val r = TkLayout.placeArrange(PlaceSpec(relX = 0.5f, relY = 0.5f, anchor = "center"), Size(20, 10), 100, 100)
        assertEquals(listOf(40, 45, 20, 10), rect(r))
        val r2 = TkLayout.placeArrange(PlaceSpec(x = 5, relWidth = 1f, width = -10, height = 30), Size(20, 10), 100, 100)
        assertEquals(listOf(5, 0, 90, 30), rect(r2))
    }
}
