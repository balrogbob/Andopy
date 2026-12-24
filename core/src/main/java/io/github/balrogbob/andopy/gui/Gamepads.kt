package io.github.balrogbob.andopy.gui

import android.content.Context
import android.hardware.input.InputManager
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import org.json.JSONObject

/**
 * Gamepads (USB or Bluetooth) for Python programs, as "pad" events: a button "down" or "up" ("b", its name in
 * andopy_gui.gamepad), "axes" (sticks lx, ly, rx, ry; triggers lt, rt; the d-pad hx, hy), and "gone" once a
 * gamepad is unplugged. "dev" is Android's device id, "id" the window in front.
 */
class Gamepads(private val host: GuiHost) : InputManager.InputDeviceListener {
    private val manager = host.context.getSystemService(Context.INPUT_SERVICE) as InputManager
    private val seen = HashSet<Int>()

    init {
        manager.registerInputDeviceListener(this, null)
    }

    fun close() = manager.unregisterInputDeviceListener(this)

    private fun isGamepad(device: InputDevice?): Boolean = device != null && !device.isVirtual &&
        (device.supportsSource(InputDevice.SOURCE_GAMEPAD) || device.supportsSource(InputDevice.SOURCE_JOYSTICK))

    private fun event(device: InputDevice?, action: String): JSONObject {
        val e = JSONObject().put("t", "pad").put("id", host.visibleWindow?.id ?: 0).put("a", action)
            .put("dev", device?.id ?: 0)
        if (device != null && seen.add(device.id)) e.put("name", device.name)
        return e
    }

    /** A key event; true if it was a gamepad's button (and so is Python's). */
    fun onKey(ev: KeyEvent): Boolean {
        val name = BUTTONS[ev.keyCode] ?: return false
        // the d-pad's keys and Back are on keyboards and remotes too: only a gamepad's are its buttons
        if (!KeyEvent.isGamepadButton(ev.keyCode) && !isGamepad(ev.device)) return false
        when (ev.action) {
            KeyEvent.ACTION_DOWN -> if (ev.repeatCount == 0) host.emit(event(ev.device, "down").put("b", name))
            KeyEvent.ACTION_UP -> host.emit(event(ev.device, "up").put("b", name))
        }
        return true
    }

    /** A motion event; true if it was a gamepad's sticks, triggers or d-pad. */
    fun onMotion(ev: MotionEvent): Boolean {
        if (!ev.isFromSource(InputDevice.SOURCE_JOYSTICK) || ev.actionMasked != MotionEvent.ACTION_MOVE) return false
        val device = ev.device
        fun has(axis: Int) = device?.getMotionRange(axis, ev.source) != null
        fun axis(a: Int) = ev.getAxisValue(a).toDouble()
        // most gamepads have the right stick on Z and RZ, some on RX and RY
        val z = has(MotionEvent.AXIS_Z) && has(MotionEvent.AXIS_RZ)
        host.emit(
            event(device, "axes").put("lx", axis(MotionEvent.AXIS_X)).put("ly", axis(MotionEvent.AXIS_Y))
                .put("rx", axis(if (z) MotionEvent.AXIS_Z else MotionEvent.AXIS_RX))
                .put("ry", axis(if (z) MotionEvent.AXIS_RZ else MotionEvent.AXIS_RY))
                .put("lt", maxOf(axis(MotionEvent.AXIS_LTRIGGER), axis(MotionEvent.AXIS_BRAKE)))
                .put("rt", maxOf(axis(MotionEvent.AXIS_RTRIGGER), axis(MotionEvent.AXIS_GAS)))
                .put("hx", axis(MotionEvent.AXIS_HAT_X)).put("hy", axis(MotionEvent.AXIS_HAT_Y)),
        )
        return true
    }

    override fun onInputDeviceAdded(deviceId: Int) = Unit

    override fun onInputDeviceChanged(deviceId: Int) = Unit

    override fun onInputDeviceRemoved(deviceId: Int) {
        if (seen.remove(deviceId)) {
            host.emit(JSONObject().put("t", "pad").put("id", 0).put("a", "gone").put("dev", deviceId))
        }
    }

    private companion object {
        val BUTTONS = mapOf(
            KeyEvent.KEYCODE_BUTTON_A to "a", KeyEvent.KEYCODE_BUTTON_B to "b",
            KeyEvent.KEYCODE_BUTTON_X to "x", KeyEvent.KEYCODE_BUTTON_Y to "y",
            KeyEvent.KEYCODE_BUTTON_L1 to "lb", KeyEvent.KEYCODE_BUTTON_R1 to "rb",
            KeyEvent.KEYCODE_BUTTON_L2 to "lt", KeyEvent.KEYCODE_BUTTON_R2 to "rt",
            KeyEvent.KEYCODE_BUTTON_THUMBL to "ls", KeyEvent.KEYCODE_BUTTON_THUMBR to "rs",
            KeyEvent.KEYCODE_BUTTON_START to "start", KeyEvent.KEYCODE_BUTTON_SELECT to "select",
            KeyEvent.KEYCODE_BACK to "select",           // what some gamepads send for Select
            KeyEvent.KEYCODE_DPAD_UP to "up", KeyEvent.KEYCODE_DPAD_DOWN to "down",
            KeyEvent.KEYCODE_DPAD_LEFT to "left", KeyEvent.KEYCODE_DPAD_RIGHT to "right",
            KeyEvent.KEYCODE_DPAD_CENTER to "a",
        )
    }
}
