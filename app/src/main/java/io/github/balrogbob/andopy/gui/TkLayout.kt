package io.github.balrogbob.andopy.gui

import kotlin.math.max
import kotlin.math.min

/**
 * Tk's three geometry managers (pack, grid and place) as plain functions over integer
 * sizes in pixels, kept free of Android classes so they can be unit tested.
 *
 * The pack algorithm follows Tk's tkPack.c closely, so packed layouts come out the way
 * tkinter users expect. Grid is a simpler version of tkGrid.c: weights, minimum sizes,
 * padding, spans and sticky are supported; uniform groups are not.
 */
object TkLayout {

    class Size(val w: Int, val h: Int)

    class Rect(val x: Int, val y: Int, val w: Int, val h: Int)

    enum class Side { TOP, BOTTOM, LEFT, RIGHT }

    class PackSpec(
        val side: Side = Side.TOP,
        val fillX: Boolean = false,
        val fillY: Boolean = false,
        val expand: Boolean = false,
        val padLeft: Int = 0,
        val padRight: Int = 0,
        val padTop: Int = 0,
        val padBottom: Int = 0,
        val ipadX: Int = 0,
        val ipadY: Int = 0,
        val anchor: String = "center",
    ) {
        val vertical get() = side == Side.TOP || side == Side.BOTTOM
        val padX get() = padLeft + padRight
        val padY get() = padTop + padBottom
    }

    class GridSpec(
        val row: Int = 0,
        val column: Int = 0,
        val rowSpan: Int = 1,
        val columnSpan: Int = 1,
        val sticky: String = "",
        val padLeft: Int = 0,
        val padRight: Int = 0,
        val padTop: Int = 0,
        val padBottom: Int = 0,
        val ipadX: Int = 0,
        val ipadY: Int = 0,
    )

    /** A grid row or column, as set by rowconfigure / columnconfigure. */
    class Track(var weight: Int = 0, var minSize: Int = 0, var pad: Int = 0)

    class PlaceSpec(
        val x: Int = 0,
        val y: Int = 0,
        val relX: Float = 0f,
        val relY: Float = 0f,
        val width: Int? = null,
        val height: Int? = null,
        val relWidth: Float? = null,
        val relHeight: Float? = null,
        val anchor: String = "nw",
    )

    // ---------------------------------------------------------------- pack

    /** The size a container needs for its packed children (Tk: ComputePackGeometry). */
    fun packRequest(specs: List<PackSpec>, reqs: List<Size>): Size {
        var width = 0
        var height = 0
        var maxWidth = 0
        var maxHeight = 0
        for (i in specs.indices) {
            val s = specs[i]
            val w = reqs[i].w + 2 * s.ipadX
            val h = reqs[i].h + 2 * s.ipadY
            if (s.vertical) {
                maxWidth = max(maxWidth, w + s.padX + width)
                height += h + s.padY
            } else {
                maxHeight = max(maxHeight, h + s.padY + height)
                width += w + s.padX
            }
        }
        return Size(max(maxWidth, width), max(maxHeight, height))
    }

    /** Positions packed children in a container of the given size (Tk: ArrangePacking). */
    fun packArrange(specs: List<PackSpec>, reqs: List<Size>, width: Int, height: Int): List<Rect?> {
        val out = ArrayList<Rect?>(specs.size)
        var cavityX = 0
        var cavityY = 0
        var cavityW = width
        var cavityH = height
        for (i in specs.indices) {
            val s = specs[i]
            val reqW = reqs[i].w + 2 * s.ipadX
            val reqH = reqs[i].h + 2 * s.ipadY
            var frameX: Int
            var frameY: Int
            var frameW: Int
            var frameH: Int
            if (s.vertical) {
                frameW = cavityW
                frameH = reqH + s.padY
                if (s.expand) frameH += yExpansion(specs, reqs, i, cavityH)
                cavityH -= frameH
                if (cavityH < 0) {
                    frameH += cavityH
                    cavityH = 0
                }
                frameX = cavityX
                if (s.side == Side.TOP) {
                    frameY = cavityY
                    cavityY += frameH
                } else {
                    frameY = cavityY + cavityH
                }
            } else {
                frameH = cavityH
                frameW = reqW + s.padX
                if (s.expand) frameW += xExpansion(specs, reqs, i, cavityW)
                cavityW -= frameW
                if (cavityW < 0) {
                    frameW += cavityW
                    cavityW = 0
                }
                frameY = cavityY
                if (s.side == Side.LEFT) {
                    frameX = cavityX
                    cavityX += frameW
                } else {
                    frameX = cavityX + cavityW
                }
            }

            var w = reqW
            if (s.fillX || w > frameW - s.padX) w = frameW - s.padX
            var h = reqH
            if (s.fillY || h > frameH - s.padY) h = frameH - s.padY
            if (w <= 0 || h <= 0) {
                out.add(null)
                continue
            }
            val x = frameX + s.padLeft + offset(anchorH(s.anchor), frameW - s.padX - w)
            val y = frameY + s.padTop + offset(anchorV(s.anchor), frameH - s.padY - h)
            out.add(Rect(x, y, w, h))
        }
        return out
    }

    private fun xExpansion(specs: List<PackSpec>, reqs: List<Size>, from: Int, cavityWidth: Int): Int {
        var cavity = cavityWidth
        var minExpand = cavity
        var numExpand = 0
        for (j in from until specs.size) {
            val s = specs[j]
            val childW = reqs[j].w + 2 * s.ipadX + s.padX
            if (s.vertical) {
                if (numExpand > 0) minExpand = min(minExpand, (cavity - childW) / numExpand)
            } else {
                cavity -= childW
                if (s.expand) numExpand++
            }
        }
        if (numExpand > 0) minExpand = min(minExpand, cavity / numExpand)
        return max(minExpand, 0)
    }

    private fun yExpansion(specs: List<PackSpec>, reqs: List<Size>, from: Int, cavityHeight: Int): Int {
        var cavity = cavityHeight
        var minExpand = cavity
        var numExpand = 0
        for (j in from until specs.size) {
            val s = specs[j]
            val childH = reqs[j].h + 2 * s.ipadY + s.padY
            if (!s.vertical) {
                if (numExpand > 0) minExpand = min(minExpand, (cavity - childH) / numExpand)
            } else {
                cavity -= childH
                if (s.expand) numExpand++
            }
        }
        if (numExpand > 0) minExpand = min(minExpand, cavity / numExpand)
        return max(minExpand, 0)
    }

    // ---------------------------------------------------------------- grid

    fun gridRequest(specs: List<GridSpec>, reqs: List<Size>, rows: Map<Int, Track>, cols: Map<Int, Track>): Size {
        val w = gridSizes(specs, reqs, cols, horizontal = true).sum()
        val h = gridSizes(specs, reqs, rows, horizontal = false).sum()
        return Size(w, h)
    }

    fun gridArrange(
        specs: List<GridSpec>,
        reqs: List<Size>,
        rows: Map<Int, Track>,
        cols: Map<Int, Track>,
        width: Int,
        height: Int,
    ): List<Rect?> {
        val colOffsets = distribute(gridSizes(specs, reqs, cols, true), cols, width)
        val rowOffsets = distribute(gridSizes(specs, reqs, rows, false), rows, height)
        val out = ArrayList<Rect?>(specs.size)
        for (i in specs.indices) {
            val s = specs[i]
            val cellX = colOffsets[s.column]
            val cellW = colOffsets[s.column + s.columnSpan] - cellX
            val cellY = rowOffsets[s.row]
            val cellH = rowOffsets[s.row + s.rowSpan] - cellY
            val availW = cellW - s.padLeft - s.padRight
            val availH = cellH - s.padTop - s.padBottom
            val reqW = reqs[i].w + 2 * s.ipadX
            val reqH = reqs[i].h + 2 * s.ipadY
            val sticky = s.sticky.lowercase()
            val stretchX = 'e' in sticky && 'w' in sticky
            val stretchY = 'n' in sticky && 's' in sticky
            val w = if (stretchX) availW else min(reqW, availW)
            val h = if (stretchY) availH else min(reqH, availH)
            if (w <= 0 || h <= 0) {
                out.add(null)
                continue
            }
            val fx = when {
                stretchX || 'w' in sticky -> 0f
                'e' in sticky -> 1f
                else -> 0.5f
            }
            val fy = when {
                stretchY || 'n' in sticky -> 0f
                's' in sticky -> 1f
                else -> 0.5f
            }
            out.add(Rect(cellX + s.padLeft + offset(fx, availW - w), cellY + s.padTop + offset(fy, availH - h), w, h))
        }
        return out
    }

    /** Natural size of every row (or column), including its pad. */
    private fun gridSizes(specs: List<GridSpec>, reqs: List<Size>, tracks: Map<Int, Track>, horizontal: Boolean): IntArray {
        var n = 0
        for (s in specs) n = max(n, if (horizontal) s.column + s.columnSpan else s.row + s.rowSpan)
        for ((index, t) in tracks) if (t.weight > 0 || t.minSize > 0) n = max(n, index + 1)
        val content = IntArray(n)
        fun start(s: GridSpec) = if (horizontal) s.column else s.row
        fun span(s: GridSpec) = if (horizontal) s.columnSpan else s.rowSpan
        fun need(i: Int): Int {
            val s = specs[i]
            return if (horizontal) reqs[i].w + 2 * s.ipadX + s.padLeft + s.padRight
            else reqs[i].h + 2 * s.ipadY + s.padTop + s.padBottom
        }
        for (i in specs.indices) {
            if (span(specs[i]) == 1) content[start(specs[i])] = max(content[start(specs[i])], need(i))
        }
        val sizes = IntArray(n) { max(tracks[it]?.minSize ?: 0, content[it] + (tracks[it]?.pad ?: 0)) }
        // Then make room for children that span several rows/columns, smallest spans first.
        for (i in specs.indices.filter { span(specs[it]) > 1 }.sortedBy { span(specs[it]) }) {
            val first = start(specs[i])
            val range = first until first + span(specs[i])
            val extra = need(i) - range.sumOf { sizes[it] }
            if (extra <= 0) continue
            val weights = range.map { tracks[it]?.weight ?: 0 }
            val total = weights.sum()
            var given = 0
            for ((k, index) in range.withIndex()) {
                val share = if (k == range.count() - 1) extra - given
                else if (total > 0) extra * weights[k] / total
                else extra / range.count()
                sizes[index] += share
                given += share
            }
        }
        return sizes
    }

    /** Turns sizes into offsets (one more than the sizes), sharing extra or missing space by weight. */
    private fun distribute(natural: IntArray, tracks: Map<Int, Track>, available: Int): IntArray {
        val sizes = natural.copyOf()
        val weights = IntArray(sizes.size) { tracks[it]?.weight ?: 0 }
        var extra = available - sizes.sum()
        if (extra > 0 && weights.sum() > 0) {
            val total = weights.sum()
            var given = 0
            val last = weights.indexOfLast { it > 0 }
            for (i in sizes.indices) {
                if (weights[i] == 0) continue
                val share = if (i == last) extra - given else extra * weights[i] / total
                sizes[i] += share
                given += share
            }
        } else if (extra < 0) {
            // Shrink weighted tracks, never below their minimum size.
            var guard = 0
            while (extra < 0 && guard++ < 32) {
                val shrinkable = sizes.indices.filter { weights[it] > 0 && sizes[it] > (tracks[it]?.minSize ?: 0) }
                if (shrinkable.isEmpty()) break
                val total = shrinkable.sumOf { weights[it] }
                var taken = 0
                for (i in shrinkable) {
                    val floor = tracks[i]?.minSize ?: 0
                    val want = max(1, -extra * weights[i] / total)
                    val take = min(want, min(sizes[i] - floor, -extra - taken))
                    sizes[i] -= take
                    taken += take
                    if (taken >= -extra) break
                }
                if (taken == 0) break
                extra += taken
            }
        }
        val offsets = IntArray(sizes.size + 1)
        for (i in sizes.indices) offsets[i + 1] = offsets[i] + sizes[i]
        return offsets
    }

    // ---------------------------------------------------------------- place

    fun placeArrange(spec: PlaceSpec, req: Size, width: Int, height: Int): Rect? {
        val w = if (spec.width != null || spec.relWidth != null)
            (spec.width ?: 0) + ((spec.relWidth ?: 0f) * width).toInt() else req.w
        val h = if (spec.height != null || spec.relHeight != null)
            (spec.height ?: 0) + ((spec.relHeight ?: 0f) * height).toInt() else req.h
        if (w <= 0 || h <= 0) return null
        val x = spec.x + (spec.relX * width).toInt() - offset(anchorH(spec.anchor), w)
        val y = spec.y + (spec.relY * height).toInt() - offset(anchorV(spec.anchor), h)
        return Rect(x, y, w, h)
    }

    // ---------------------------------------------------------------- anchors

    /** 0 for west, 1 for east, 0.5 for centered. */
    fun anchorH(anchor: String): Float = when {
        anchor == "center" || anchor.isEmpty() -> 0.5f
        anchor.endsWith("w") -> 0f
        anchor.endsWith("e") -> 1f
        else -> 0.5f
    }

    /** 0 for north, 1 for south, 0.5 for centered. */
    fun anchorV(anchor: String): Float = when {
        anchor == "center" || anchor.isEmpty() -> 0.5f
        anchor.startsWith("n") -> 0f
        anchor.startsWith("s") -> 1f
        else -> 0.5f
    }

    private fun offset(fraction: Float, space: Int): Int = (fraction * space).toInt()
}
