"""Flask apps.

``create_app``        Node A dashboard: live state of both nodes, camera stream, IR control,
                      Telegram test alert, and the Quit button (stops this process).
``create_stream_app`` Node B: its camera stream, embedded by Node A's dashboard, plus the aim and
                      tracking-mode endpoints that dashboard calls when Node B is on its pan-tilt.
"""
import logging
import os
import signal
import threading

from flask import Flask, Response, jsonify, render_template, request

log = logging.getLogger("catguard.web")
BOUNDARY = "frame"
NUDGE_MAX_DEG = 15


def _aim(vision):
    """POST {"action": "nudge", "pan": +5, "tilt": 0} or {"action": "home"}."""
    body = request.get_json(force=True, silent=True) or {}
    action = body.get("action", "nudge")
    if action not in ("nudge", "home"):
        return jsonify({"ok": False, "error": "action must be nudge or home"}), 400
    try:
        d_pan = max(-NUDGE_MAX_DEG, min(NUDGE_MAX_DEG, float(body.get("pan", 0))))
        d_tilt = max(-NUDGE_MAX_DEG, min(NUDGE_MAX_DEG, float(body.get("tilt", 0))))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "pan and tilt must be numbers"}), 400
    if not vision.request_aim(action, d_pan, d_tilt):
        return jsonify({"ok": False, "error": "tracking is off on this node"}), 400
    return jsonify({"ok": True})


def _mode(vision, on_event=None):
    """POST {"move": true|false} switches tracking on / dry run; {"target": "cat"|"person"}."""
    tracker = getattr(vision, "tracker", None)
    if tracker is None:
        return jsonify({"ok": False, "error": "tracking is off on this node"}), 400
    body = request.get_json(force=True, silent=True) or {}
    if "move" in body:
        tracker.move = bool(body["move"])
        if on_event:
            on_event("Tracking on" if tracker.move else "Tracking: dry run")
    if body.get("target") in ("cat", "person"):
        vision.track_label = body["target"]
        if on_event:
            on_event(f"Following: {vision.track_label}")
    return jsonify({"ok": True, "move": tracker.move, "target": vision.track_label})


def _cors(result):
    resp, code = result if isinstance(result, tuple) else (result, 200)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp, code


def _mjpeg(vision):
    def generate():
        while True:
            jpeg = vision.latest_jpeg()
            if jpeg is None:
                continue
            yield (b"--" + BOUNDARY.encode() + b"\r\nContent-Type: image/jpeg\r\n"
                   b"Content-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
    return Response(generate(), mimetype=f"multipart/x-mixed-replace; boundary={BOUNDARY}")


def create_app(state, vision, node_id: str, ir=None, telegram=None, cat_name: str = "",
               peer_stream_url: str = "", on_ack=None, recorder=None):
    app = Flask(__name__)

    @app.get("/")
    def index():
        return render_template("index.html", node_id=node_id, cat_name=cat_name or "your cat",
                               peer_stream_url=peer_stream_url)

    @app.get("/api/state")
    def api_state():
        snap = state.snapshot()
        snap["telegram_enabled"] = bool(telegram and telegram.enabled)
        snap["ir_hardware"] = bool(ir and ir.hardware)
        return jsonify(snap)

    @app.get("/stream.mjpg")
    def stream():
        return _mjpeg(vision)

    @app.post("/api/ir")
    def api_ir():
        if ir is None:
            return jsonify({"ok": False, "error": "no IR light on this node"}), 400
        body = request.get_json(silent=True) or {}
        try:
            ir.set_mode(body.get("mode", "auto"), body.get("duty"))
        except ValueError:
            return jsonify({"ok": False, "error": "mode must be auto, on or off"}), 400
        state.add_event(node_id, f"IR set to {ir.mode} ({ir.duty_night:.0%})")
        return jsonify({"ok": True, "mode": ir.mode, "duty": ir.duty})

    @app.post("/api/test_alert")
    def api_test_alert():
        if telegram is None or not telegram.enabled:
            return jsonify({"ok": False, "error": "Telegram not configured"}), 400
        ok = telegram.send(telegram.format_test(cat_name, state.snapshot()))
        state.add_event(node_id, "Test alert sent to Telegram" if ok else "Test alert failed")
        return jsonify({"ok": ok})

    @app.post("/api/aim")
    def api_aim():
        return _aim(vision)

    @app.post("/api/mode")
    def api_mode():
        return _mode(vision, lambda text: state.add_event(node_id, text))

    @app.get("/api/history")
    def api_history():
        if recorder is None:
            return jsonify({"ok": False, "error": "recording is off (storage.enabled)"}), 400
        hours = min(max(request.args.get("hours", 24, type=float), 1), 24 * 14)
        return jsonify(recorder.history(hours))

    @app.post("/api/quit")
    def api_quit():
        """Dashboard's Quit button: answer first, then stop this process the way the "CatGuard Stop" icon does (SIGTERM)."""
        log.info("Quit requested from the dashboard")
        state.add_event(node_id, "Quit from the dashboard")
        threading.Timer(0.5, os.kill, args=(os.getpid(), signal.SIGTERM)).start()
        return jsonify({"ok": True})

    @app.post("/api/ack")
    def api_ack():
        if on_ack:
            on_ack()
        return jsonify({"ok": True})

    return app


def create_stream_app(vision):
    app = Flask(__name__)

    @app.get("/stream.mjpg")
    def stream():
        resp = _mjpeg(vision)
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp

    # Both are called cross-origin from Node A's dashboard with a text/plain body (no preflight).
    @app.post("/api/aim")
    def api_aim():
        return _cors(_aim(vision))

    @app.post("/api/mode")
    def api_mode():
        return _cors(_mode(vision))

    @app.get("/health")
    def health():
        return jsonify({"ok": True, **vision.summary})

    return app
