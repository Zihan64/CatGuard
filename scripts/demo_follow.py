"""Live demo: the camera follows a cat (or a cat photo) on a pan-tilt, nothing else.

No MQTT, no Sense HAT, no IR light, no buzzer: just camera -> detector -> tracker -> servos,
and a web page with the annotated stream, the tracking state and manual arrows.

    python scripts/demo_follow.py                                  # config/demo_car_c.yaml
    python scripts/demo_follow.py --config config/demo_car_c.yaml --port 8080
    python scripts/demo_follow.py --mock                           # no hardware (laptop test)

Then open http://<pi address>:8080. Made for the Freenove 4WD car (pan/tilt on the shield's
PCA9685, channels 8/9), but works with any `tracking`/`pan_tilt` config. The wheels are never
driven: their PCA9685 channels are set to 0 at start-up and not touched again.
"""
import argparse
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, Response, jsonify, request  # noqa: E402

from catguard import runtime  # noqa: E402
from catguard.perception.activity import ActivityMeter  # noqa: E402
from catguard.vision import VisionLoop  # noqa: E402

log = logging.getLogger("catguard.demo")

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>CatGuard follow demo</title>
<style>
 :root { --bg:#0f2446; --card:#1b3b6b; --ink:#eef3fa; --muted:#a9bddb; --mint:#7fd8c6; --amber:#f5b85c; --line:#2a4f86; }
 * { box-sizing:border-box } body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.4 Inter,system-ui,sans-serif }
 main { max-width:1200px; margin:0 auto; padding:16px; display:grid; gap:16px; grid-template-columns:minmax(0,3fr) minmax(260px,1fr) }
 @media (max-width:800px){ main { grid-template-columns:1fr } }
 h1 { font-size:22px; margin:0 0 4px } .muted { color:var(--muted) }
 .card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px }
 img { width:100%; border-radius:10px; background:#0a1a33; display:block }
 .big { font-size:28px; font-weight:700; font-variant-numeric:tabular-nums }
 dl { display:grid; grid-template-columns:auto 1fr; gap:6px 12px; margin:12px 0 } dt { color:var(--muted) } dd { margin:0; font-variant-numeric:tabular-nums }
 .pad { display:grid; grid-template-columns:repeat(3,56px); gap:6px; justify-content:center; margin:12px 0 }
 button { background:#24497f; color:var(--ink); border:1px solid var(--line); border-radius:10px; padding:10px; font:inherit; cursor:pointer }
 button:hover { background:#2d5797 } button.on { background:var(--mint); color:#0f2446; border-color:var(--mint) }
 .row { display:flex; gap:8px; flex-wrap:wrap } .ok { color:var(--mint) } .warn { color:var(--amber) }
</style></head><body><main>
<section class="card"><h1>CatGuard · camera follows the cat</h1>
 <p class="muted" style="margin:0 0 12px">Grey box = dead zone: the camera only moves when the cat is outside it.</p>
 <img src="/stream.mjpg" alt="Live camera stream with detection boxes"></section>
<section class="card">
 <div class="muted">Target</div><div class="big" id="seen">—</div>
 <dl><dt>Pan</dt><dd id="pan">—</dd><dt>Tilt</dt><dd id="tilt">—</dd><dt>Moves</dt><dd id="moves">—</dd>
     <dt>Last step</dt><dd id="step">—</dd><dt>Detector</dt><dd id="det">—</dd></dl>
 <div class="muted">Mode</div>
 <div class="row" style="margin:6px 0 12px"><button id="m-track">Track</button><button id="m-dry">Dry run</button></div>
 <div class="muted">Follow</div>
 <div class="row" style="margin:6px 0 12px"><button id="t-cat">Cat</button><button id="t-person">Person</button></div>
 <div class="muted">Point camera</div>
 <div class="pad"><span></span><button data-t="-5" title="Up">▲</button><span></span>
  <button data-p="-5" title="Left">◀</button><button data-home="1" title="Centre">●</button><button data-p="5" title="Right">▶</button>
  <span></span><button data-t="5" title="Down">▼</button><span></span></div>
</section></main>
<script>
const $ = id => document.getElementById(id);
const post = (u, b) => fetch(u, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(b)});
async function poll(){ try { const s = await (await fetch('/api/state')).json(); const a = s.aim || {};
  const seen = s.target_present; $('seen').innerHTML = seen ? `<span class="ok">${s.target} seen</span>` : `<span class="muted">no ${s.target}</span>`;
  $('pan').textContent = a.pan != null ? a.pan + '°' : '—'; $('tilt').textContent = a.tilt != null ? a.tilt + '°' : '—';
  $('moves').textContent = a.moves ?? '—';
  $('step').textContent = a.last_step ? `pan ${a.last_step.d_pan>=0?'+':''}${a.last_step.d_pan}°, tilt ${a.last_step.d_tilt>=0?'+':''}${a.last_step.d_tilt}°` : '—';
  $('det').textContent = s.fps != null ? `${s.fps} fps · ${s.detect_ms ?? '—'} ms` : '—';
  $('m-track').classList.toggle('on', a.mode === 'track'); $('m-dry').classList.toggle('on', a.mode === 'dry-run');
  $('t-cat').classList.toggle('on', s.target === 'cat'); $('t-person').classList.toggle('on', s.target === 'person');
 } catch(e){} }
$('m-track').onclick = () => post('/api/mode', {move:true}).then(poll);
$('m-dry').onclick = () => post('/api/mode', {move:false}).then(poll);
$('t-cat').onclick = () => post('/api/mode', {target:'cat'}).then(poll);
$('t-person').onclick = () => post('/api/mode', {target:'person'}).then(poll);
document.querySelectorAll('.pad button').forEach(b => b.onclick = () =>
  post('/api/aim', b.dataset.home ? {action:'home'} : {action:'nudge', pan:+(b.dataset.p||0), tilt:+(b.dataset.t||0)}).then(poll));
setInterval(poll, 500); poll();
</script></body></html>"""


def stop_wheels(cfg) -> None:
    """Freenove shield: PCA9685 channels 0-7 drive the wheels. Make sure they are off."""
    if runtime.get(cfg, "tracking.driver") != "pca9685":
        return
    from catguard.actuators.pan_tilt import _Pca9685
    chip = _Pca9685.get(addr=int(str(runtime.get(cfg, "pan_tilt.i2c_addr", "0x40")), 0))
    for ch in range(8):
        chip.set(ch, 0)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="config/demo_car_c.yaml")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--video")
    p.add_argument("--port", type=int, default=8080)
    args = p.parse_args()
    cfg = runtime.load_config(args)
    if not args.mock:
        stop_wheels(cfg)

    tracker = runtime.build_tracker(cfg, args)
    if tracker is None:
        log.error("No servos: check tracking.enabled, the pan_tilt section and the wiring (see above).")
    vision = VisionLoop(camera=runtime.build_camera(cfg, args), detector=runtime.build_detector(cfg, args),
                        activity=ActivityMeter(window_s=runtime.get(cfg, "activity.window_s", 8),
                                               rest_threshold=runtime.get(cfg, "activity.rest_threshold", 3.0)),
                        detect_every=runtime.get(cfg, "camera.detect_every_n_frames", 2),
                        tracker=tracker, track_label=runtime.get(cfg, "tracking.target", "cat"),
                        settle_s=runtime.get(cfg, "tracking.pause_after_move_s", 0.4))
    vision.start()

    app = Flask(__name__)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    @app.get("/")
    def index():
        return PAGE

    @app.get("/stream.mjpg")
    def stream():
        def gen():
            while True:
                jpeg = vision.latest_jpeg()
                if jpeg:
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
        return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.get("/api/state")
    def state():
        s = dict(getattr(vision, "summary", {}) or {})
        target = vision.track_label
        s["target"] = target
        s["target_present"] = s.get("cat_present") if target == "cat" else bool(s.get("people"))
        return jsonify(s)

    @app.post("/api/aim")
    def aim():
        b = request.get_json(silent=True) or {}
        clip = lambda v: max(-15.0, min(15.0, float(v or 0)))  # noqa: E731
        ok = vision.request_aim("home" if b.get("action") == "home" else "nudge", clip(b.get("pan")), clip(b.get("tilt")))
        return jsonify({"ok": ok})

    @app.post("/api/mode")
    def mode():
        b = request.get_json(silent=True) or {}
        if tracker is not None and "move" in b:
            tracker.move = bool(b["move"])
            log.info("tracking %s", "ON (servos move)" if tracker.move else "dry run")
        if b.get("target") in ("cat", "person"):
            vision.track_label = b["target"]
            log.info("following: %s", vision.track_label)
        return jsonify({"ok": True})

    log.info("Demo page: http://<this Pi's address>:%d", args.port)
    try:
        app.run(host="0.0.0.0", port=args.port, threaded=True)
    finally:
        if tracker is not None:
            tracker.aimer.close()


if __name__ == "__main__":
    main()
