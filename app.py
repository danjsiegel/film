import json
import os
import sqlite3
import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime
from db import (
    create_tables,
    create_batch,
    log_roll,
    get_batch_status,
    get_active_batches,
    get_batch_roll_history,
    get_all_batches,
    ROLL_EQUIVALENTS,
)

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "cinestill_c41.json")
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "batches.db")

with open(DATA_PATH, "r") as f:
    C41 = json.load(f)

REUSE_RULES = C41["reuse_rules"]
REUSE_RATES = {k: v["increase_per_roll"] for k, v in REUSE_RULES.items()}

st.set_page_config(page_title="Film Dev Calculator", layout="wide", page_icon="🎞️")

if "db_initialized" not in st.session_state:
    create_tables()
    st.session_state.db_initialized = True

if "safelight" not in st.session_state:
    st.session_state.safelight = False
if "wake_lock_active" not in st.session_state:
    st.session_state.wake_lock_active = False

ADJUSTMENT_MAP = {
    "Pull -1": "pull_-1",
    "Normal": "normal",
    "Push +1": "push_+1",
    "Push +2": "push_+2",
    "Push +3": "push_+3",
}
ADJUSTMENT_LABELS = list(ADJUSTMENT_MAP.keys())

VOLUME_KEY_MAP = {
    "1 Pint (473 ml)": "pint",
    "1 Quart (946 ml)": "quart",
    "1 Gallon (3.78 L)": "gallon",
}
VOLUME_DISPLAY_MAP = {v: k for k, v in VOLUME_KEY_MAP.items()}

MIX_KEY_MAP = {
    "1 Pint": "1_pint",
    "1 Quart": "1_quart",
    "1 Gallon": "1_gallon",
}

FORMAT_TO_VOLUME_KEY = {
    "110 (20 exp)": "pint",
    "126": "pint",
    "135 (24 exp)": "pint",
    "135 (36 exp)": "quart",
    "120": "pint",
    "220": "quart",
    "4x5 sheets": "quart",
    "8x10 sheets": "quart",
}


def calculate_dev_time(base_time_min: float, batch_vol_key: str, roll_equivs: float) -> dict:
    rate = REUSE_RATES.get(batch_vol_key, REUSE_RATES["quart"])
    multiplier = 1.0 + (roll_equivs * rate)
    total_minutes = base_time_min * multiplier
    total_seconds = round(total_minutes * 60)
    mins, secs = divmod(total_seconds, 60)
    return {
        "multiplier": multiplier,
        "total_seconds": total_seconds,
        "formatted": f"{mins}:{secs:02d}",
        "decimal_minutes": round(total_minutes, 2),
    }


def get_time_for_adjustment(temp_f: int, adjustment_label: str):
    key = ADJUSTMENT_MAP[adjustment_label]
    temp_str = str(temp_f)
    times = C41["times"].get(key, {})
    return times.get(temp_str)


def get_agitation_schedule(temp_f: int):
    temp_str = str(temp_f)
    return C41["agitation_schedule"].get(temp_str, C41["agitation_schedule"]["80"])


def build_timer_html(steps, agitation_schedule, pour_lead_in, safelight=False):
    steps_json = json.dumps(steps)
    agitation_json = json.dumps(agitation_schedule)
    safelight_css = "filter: invert(1) hue-rotate(180deg);" if safelight else ""
    html = """<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { height: 100%; overflow: hidden; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0f0f0f;
    color: #e0e0e0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    height: 100vh;
    padding: 16px;
    """
    html += safelight_css
    html += """
  }
  .step-name {
    font-size: 22px;
    font-weight: 600;
    margin-bottom: 8px;
    text-align: center;
    min-height: 28px;
  }
  .timer-display {
    font-size: 96px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1;
    margin: 8px 0 12px;
    transition: color 0.3s;
  }
  .timer-normal { color: #ffffff; }
  .timer-warning { color: #ff9800; }
  .timer-danger { color: #f44336; animation: pulse 0.8s infinite; }
  @keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.4; }
  }
  .cue {
    font-size: 20px;
    color: #b0bec5;
    margin-bottom: 20px;
    min-height: 28px;
    text-align: center;
  }
  .controls {
    display: flex;
    gap: 16px;
    width: 100%;
    max-width: 600px;
    justify-content: center;
  }
  .btn {
    flex: 1;
    min-height: 64px;
    font-size: 22px;
    font-weight: 600;
    border: none;
    border-radius: 12px;
    background: #1e1e1e;
    color: #e0e0e0;
    cursor: pointer;
    touch-action: manipulation;
    user-select: none;
    transition: background 0.2s;
  }
  .btn:active { background: #333; }
  .btn-primary { background: #1976d2; }
  .btn-primary:active { background: #1565c0; }
  .btn-danger { background: #d32f2f; }
  .progress-wrap {
    width: 100%;
    max-width: 600px;
    height: 12px;
    background: #333;
    border-radius: 6px;
    margin-top: 16px;
    overflow: hidden;
  }
  .progress-bar {
    height: 100%;
    background: #1976d2;
    width: 100%;
    transition: width 0.3s, background 0.3s;
  }
  .prompt {
    font-size: 20px;
    color: #ffcc80;
    text-align: center;
    margin: 12px 0;
    min-height: 28px;
  }
  .step-info {
    margin-top: 16px;
    font-size: 16px;
    color: #90a4ae;
    text-align: center;
  }
</style>
</head>
<body>
  <div class="step-name" id="stepName"></div>
  <div class="timer-display timer-normal" id="timer">0:00</div>
  <div class="cue" id="cue"></div>
  <div class="prompt" id="prompt"></div>
  <div class="controls">
    <button class="btn btn-primary" id="startBtn" onclick="startStep()">Start</button>
    <button class="btn" id="pauseBtn" onclick="pauseTimer()" style="display:none">Pause</button>
    <button class="btn" id="nextBtn" onclick="nextStep()" style="display:none">Next</button>
  </div>
  <div class="progress-wrap" id="progressWrap" style="display:none">
    <div class="progress-bar" id="progressBar"></div>
  </div>
  <div class="step-info" id="stepInfo"></div>

<script>
  const steps = """
    html += steps_json
    html += """;
  const agitation = """
    html += agitation_json
    html += """;
  const pourLeadIn = """
    html += str(pour_lead_in)
    html += """;
  let currentStep = 0;
  let remaining = 0;
  let running = false;
  let paused = false;
  let intervalId = null;
  let nextAgitationAt = 0;
  let audioCtx = null;

  function ensureAudio() {
    if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === "suspended") audioCtx.resume();
  }

  function beep(freq, duration, type) {
    ensureAudio();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = type || "sine";
    osc.frequency.value = freq;
    gain.gain.value = 0.3;
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start();
    gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + (duration || 0.15));
    osc.stop(audioCtx.currentTime + (duration || 0.15));
  }

  function doubleBeep() {
    beep(880, 0.1, "sine");
    setTimeout(() => beep(880, 0.1, "sine"), 150);
  }

  function agitateRing() {
    beep(1000, 0.3, "square");
  }

  function stepEndTone() {
    beep(880, 0.5, "sine");
  }

  function finalEndTone() {
    setTimeout(() => beep(880, 0.15, "sine"), 0);
    setTimeout(() => beep(880, 0.15, "sine"), 200);
    setTimeout(() => beep(880, 0.4, "sine"), 400);
  }

  function formatTime(sec) {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return m + ":" + String(s).padStart(2, "0");
  }

  function updateDisplay() {
    const el = document.getElementById("timer");
    el.textContent = formatTime(Math.max(0, remaining));
    const total = steps[currentStep].duration_seconds || 0;
    const pct = total > 0 ? (Math.max(0, remaining) / total) * 100 : 0;
    const bar = document.getElementById("progressBar");
    const wrap = document.getElementById("progressWrap");
    if (wrap.style.display !== "none") {
      bar.style.width = pct + "%";
      bar.style.background = pct < 15 ? "#f44336" : pct < 30 ? "#ff9800" : "#1976d2";
    }
    el.className = "timer-display " + (remaining > 30 ? "timer-normal" : remaining > 10 ? "timer-warning" : "timer-danger");
  }

  function showPrompt(text) {
    document.getElementById("prompt").textContent = text || "";
  }

  function setControls(state) {
    document.getElementById("startBtn").style.display = state === "running" ? "none" : "inline-block";
    document.getElementById("pauseBtn").style.display = state === "running" ? "inline-block" : "none";
    document.getElementById("nextBtn").style.display = state === "paused" && currentStep < steps.length - 1 ? "inline-block" : "none";
  }

  function startStep() {
    if (currentStep >= steps.length) return;
    ensureAudio();
    running = true;
    paused = false;
    remaining = steps[currentStep].duration_seconds || 0;
    nextAgitationAt = agitation.continuous_seconds || 0;
    document.getElementById("stepName").textContent = steps[currentStep].name;
    document.getElementById("stepInfo").textContent = "Step " + (currentStep + 1) + " of " + steps.length + " — " + steps[currentStep].name;
    document.getElementById("progressWrap").style.display = "block";
    showPrompt("");
    setControls("running");
    updateDisplay();
    if (intervalId) clearInterval(intervalId);
    intervalId = setInterval(tick, 250);
    postMessage({ type: "step_started", step: currentStep });
  }

  function pauseTimer() {
    running = false;
    paused = true;
    if (intervalId) clearInterval(intervalId);
    setControls("paused");
    postMessage({ type: "paused", step: currentStep });
  }

  function nextStep() {
    if (intervalId) clearInterval(intervalId);
    currentStep += 1;
    if (currentStep >= steps.length) {
      document.getElementById("stepName").textContent = "Complete";
      document.getElementById("timer").textContent = "0:00";
      document.getElementById("timer").className = "timer-display timer-normal";
      showPrompt("All steps complete.");
      document.getElementById("stepInfo").textContent = "";
      document.getElementById("progressWrap").style.display = "none";
      setControls("paused");
      finalEndTone();
      postMessage({ type: "complete" });
      return;
    }
    startStep();
    postMessage({ type: "step_advanced", step: currentStep });
  }

  function tick() {
    if (!running) return;
    remaining -= 0.25;
    if (remaining <= 0) {
      remaining = 0;
      updateDisplay();
      onStepEnd();
      return;
    }

    const inContinuous = remaining > (steps[currentStep].duration_seconds - (agitation.continuous_seconds || 0));
    if (!inContinuous && agitation.interval_seconds) {
      const stepDuration = steps[currentStep].duration_seconds;
      const continuousEnd = stepDuration - agitation.continuous_seconds;
      const elapsedInInterval = stepDuration - remaining - agitation.continuous_seconds;
      const nextInterval = agitation.interval_seconds - (elapsedInInterval % agitation.interval_seconds);
      if (nextInterval <= 5.25 && nextInterval > 4.75) {
        document.getElementById("cue").textContent = "Agitate in 0:05";
      }
      if (Math.abs(nextInterval - agitation.interval_seconds) < 0.5 || Math.abs(nextInterval) < 0.5) {
        document.getElementById("cue").textContent = "AGITATE NOW";
        agitateRing();
      } else {
        document.getElementById("cue").textContent = "";
      }
    } else {
      document.getElementById("cue").textContent = "";
    }

    if (remaining <= pourLeadIn && pourLeadIn > 0 && remaining > 0) {
      document.getElementById("cue").textContent = "Pour lead-in: " + formatTime(remaining);
    }

    updateDisplay();
  }

  function onStepEnd() {
    running = false;
    if (intervalId) clearInterval(intervalId);
    stepEndTone();
    setControls("paused");
    if (currentStep < steps.length - 1) {
      const next = steps[currentStep + 1];
      showPrompt(steps[currentStep].name + " done — pour out, add " + next.name + ", press Start when ready.");
      document.getElementById("nextBtn").style.display = "inline-block";
    } else {
      showPrompt("All steps complete.");
      document.getElementById("nextBtn").style.display = "none";
    }
    document.getElementById("cue").textContent = "";
    postMessage({ type: "step_ended", step: currentStep });
  }

  window.startStep = startStep;
  window.pauseTimer = pauseTimer;
  window.nextStep = nextStep;
</script>
</body>
</html>"""
    return html


def render_timer_mode(temp_f, adjustment_label, no_bath, batch, pour_lead_in):
    dev_temp_f = temp_f + (2 if no_bath else 0)
    base_time = get_time_for_adjustment(temp_f, adjustment_label)
    if base_time is None:
        st.warning(f"This adjustment is not available at {temp_f}°F.")
        return

    batch_status = get_batch_status(batch["id"]) if batch else None
    roll_equivs = batch_status["roll_equivalents"] if batch_status else 0.0
    vol_key = FORMAT_TO_VOLUME_KEY.get(batch_status.get("name") if batch_status else "", "quart") if batch else "quart"

    dev_calc = calculate_dev_time(base_time, vol_key, roll_equivs)
    dev_total_seconds = dev_calc["total_seconds"]

    is_push = adjustment_label.startswith("Push +")
    if is_push and roll_equivs > 0:
        st.warning("Cinestill does not recommend weakened developer for push processing. Consider using a fresh batch.")

    agitation = get_agitation_schedule(dev_temp_f)
    steps = [
        {"name": "Pre-Soak (Optional)", "duration_seconds": 60},
        {"name": "Developer", "duration_seconds": dev_total_seconds},
        {"name": "Bleach & Fix (Blix)", "duration_seconds": 8 * 60},
        {"name": "Wash", "duration_seconds": 3 * 60},
        {"name": "Stabilizer / Final Rinse", "duration_seconds": 45},
        {"name": "Dry", "duration_seconds": 0},
    ]
    html = build_timer_html(steps, agitation, pour_lead_in, safelight=st.session_state.safelight)
    components.html(html, height=520, scrolling=False)

    st.caption(f"Developer base: {base_time} min → adjusted: {dev_calc['formatted']} (×{dev_calc['multiplier']}) at {dev_temp_f}°F")


def render_mix_helper():
    st.header("Mix Helper")
    volume = st.selectbox("Target Volume", list(MIX_KEY_MAP.keys()))
    key = MIX_KEY_MAP[volume]
    ratios = C41["mix_ratios"][key]
    st.subheader("Mixing Ratios")
    rows = []
    for chem, amt in ratios.items():
        label = chem.replace("_", " ").title()
        rows.append({"Component": label, "Amount": amt})
    st.table(rows)
    st.markdown(
        """
        **Instructions**
        - Use distilled or deionized water at 70–80°F (21–27°C).
        - Add water first, then Developer A, B, C. Stir gently.
        - Add Blix A, B, C. Stir gently.
        - Add Stabilizer last. Stir gently.
        - Store in a cool, dark place.
        """
    )


def render_batch_tracker():
    st.header("Batch Tracker")
    batches = get_all_batches()
    tab1, tab2 = st.tabs(["Active Batches", "All Batches"])
    with tab1:
        active = [b for b in batches if b["is_active"]]
        if not active:
            st.info("No active batches. Create one below.")
        for b in active:
            cap_key = None
            cap_map = C41["capacities"]
            for k in cap_map:
                if b["volume_ml"] in [960, 473, 237]:
                    cap_key = k
                    break
            cap_val = cap_map.get(cap_key, {}).get("135 (36 exp)", 8) if cap_key else 8
            used = b["roll_equivalents"]
            pct = min(100.0, (used / cap_val) * 100.0) if cap_val else 0.0
            with st.expander(f"{b['name']} — {used:.2f} rolls used ({pct:.0f}%)"):
                st.progress(pct / 100.0)
                if pct >= 100:
                    st.error("Batch capacity exceeded. Consider replacing.")
                elif pct >= 80:
                    st.warning("Batch nearing capacity.")
                history = get_batch_roll_history(b["id"])
                if history:
                    st.write("History:")
                    for r in history:
                        st.write(f"- {r['film_format']} ({r['roll_equivalents']} equiv) @ {r['processed_at']}")
    with tab2:
        for b in batches:
            status = "Active" if b["is_active"] else "Inactive"
            st.write(f"{b['name']} — {b['roll_equivalents']:.2f} rolls — {status}")

    st.divider()
    st.subheader("Log Roll")
    col1, col2, col3 = st.columns(3)
    with col1:
        batch_name = st.selectbox("Batch", [f"{b['name']} (#{b['id']})" for b in active]) if active else None
    with col2:
        film_format = st.selectbox("Film Format", list(ROLL_EQUIVALENTS.keys()))
    with col3:
        if st.button("Log Roll", type="primary", use_container_width=True) and batch_name:
            batch_id = int(batch_name.split("#")[1].split(")")[0])
            log_roll(batch_id, film_format)
            st.success("Roll logged.")
            st.rerun()

    st.divider()
    st.subheader("New Batch")
    col1, col2, col3 = st.columns(3)
    with col1:
        name = st.text_input("Batch Name")
    with col2:
        volume = st.selectbox("Volume", ["1 Pint (473 ml)", "1 Quart (946 ml)", "1 Gallon (3.78 L)"])
    with col3:
        if st.button("Create Batch", type="primary", use_container_width=True) and name:
            vol_ml = {"1 Pint (473 ml)": 473, "1 Quart (946 ml)": 946, "1 Gallon (3.78 L)": 3780}[volume]
            create_batch(name, vol_ml)
            st.success("Batch created.")
            st.rerun()


def main():
    with st.sidebar:
        st.header("Process Settings")
        temp_f = st.selectbox("Temperature (°F)", C41["temperatures_f"], index=2)
        adjustment_label = st.selectbox("Push / Pull", ADJUSTMENT_LABELS, index=1)
        no_bath = st.toggle("No-Bath (+2°F)", value=False)
        pour_lead_in = st.slider("Pour Lead-In (s)", 0, 30, 15)
        st.divider()
        st.header("Batch Selection")
        batches = get_active_batches()
        batch_options = {f"{b['name']} — {b['volume_ml']}ml": b for b in batches}
        if batch_options:
            selected = st.selectbox("Active Batch", list(batch_options.keys()))
            batch = batch_options[selected]
        else:
            st.info("No active batches.")
            batch = None
        st.divider()
        st.header("Navigation")
        page = st.radio("Go to", ["Timer", "Mix Helper", "Batch Tracker"], label_visibility="collapsed")
        st.divider()
        st.header("Display")
        safelight = st.toggle("Darkroom Safelight", value=st.session_state.safelight)
        st.session_state.safelight = safelight
        if st.button("Toggle Wake Lock"):
            st.session_state.wake_lock_active = not st.session_state.wake_lock_active

    if st.session_state.wake_lock_active:
        components.html(
            """<script>
            if ('wakeLock' in navigator) {{
                navigator.wakeLock.request('screen').catch(() => {{}});
            }}
            </script>""",
            height=0,
        )

    if page == "Timer":
        render_timer_mode(temp_f, adjustment_label, no_bath, batch, pour_lead_in)
    elif page == "Mix Helper":
        render_mix_helper()
    elif page == "Batch Tracker":
        render_batch_tracker()


if __name__ == "__main__":
    main()
