from datetime import datetime
import json
import os
import sqlite3
import urllib.parse
import streamlit as st

from db import (
    ROLL_EQUIVALENTS,
    create_batch,
    create_tables,
    get_active_batches,
    get_all_batches,
    get_batch_roll_history,
    get_batch_status,
    log_roll,
)

@st.cache_data(ttl="1h", max_entries=10)
def load_c41_data() -> dict:
    data_path = os.path.join(os.path.dirname(__file__), "data", "cinestill_c41.json")
    with open(data_path, "r") as f:
        return json.load(f)

C41 = load_c41_data()

st.set_page_config(
    page_title="Film Dev Deck",
    layout="wide",
    page_icon=":material/movie:",
    initial_sidebar_state="collapsed",
)

st.session_state.setdefault("db_initialized", False)
st.session_state.setdefault("safelight", False)
st.session_state.setdefault("enabled_steps", set())
st.session_state.setdefault("pre_soak_enabled", True)

if not st.session_state.db_initialized:
    create_tables()
    st.session_state.db_initialized = True

if not st.session_state.enabled_steps:
    st.session_state.enabled_steps = {
        s["name"]
        for s in C41["process_steps"]
        if s["name"] != "Pre-Soak (Optional)"
    }

if st.session_state.safelight:
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] { background: #1a0505 !important; }
        [data-testid="stHeader"] { background: #2d0a0a !important; }
        [data-testid="stToolbar"] { color: #ff8a80 !important; }
        .stMetric { background: #2d0a0a !important; border: 1px solid #5d1a1a !important; }
        .stMetric label { color: #ff8a80 !important; }
        .stMetric [data-testid="stMetricValue"] { color: #ff5252 !important; }
        .stMetric [data-testid="stMetricDelta"] { color: #ff8a80 !important; }
        .stSelectbox label, .stSlider label { color: #ff8a80 !important; }
        .stButton button { background: #5d1a1a !important; color: #ff5252 !important; }
        .stButton button[data-testid="baseButton-primary"] { background: #b71c1c !important; color: #fff !important; }
        h1, h2, h3, p, .stMarkdown { color: #ff5252 !important; }
        [data-testid="stDivider"] { border-color: #5d1a1a !important; }
        [data-testid="stSidebar"] { background: #1a0505 !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div style="background:#b71c1c;color:#fff;padding:6px 12px;border-radius:6px;'
        'font-size:14px;font-weight:600;text-align:center;margin-bottom:12px;">'
        '👁️ Safelight mode active — red light only'
        '</div>',
        unsafe_allow_html=True,
    )


def get_volume_key(volume_ml: int) -> str:
    if volume_ml <= 500:
        return "pint"
    elif volume_ml <= 1500:
        return "quart"
    return "gallon"


def calculate_dev_time(
    base_time_min: float, volume_ml: int, roll_equivs: float
) -> dict:
    vol_key = get_volume_key(volume_ml)
    rate = C41["reuse_rules"][vol_key]["increase_per_roll"]
    multiplier = 1.0 + (roll_equivs * rate)
    total_minutes = base_time_min * multiplier
    total_seconds = round(total_minutes * 60)
    mins, secs = divmod(total_seconds, 60)
    return {
        "vol_key": vol_key,
        "rate_pct": rate * 100,
        "multiplier": multiplier,
        "total_seconds": total_seconds,
        "formatted": f"{mins}:{secs:02d}",
        "decimal_minutes": round(total_minutes, 2),
        "extra_seconds": total_seconds - round(base_time_min * 60),
    }


def build_timer_html(
    steps,
    agitation_schedule,
    pour_lead_in,
    safelight=False,
    raw_steps=None,
):
    steps_json = json.dumps(steps)
    agitation_json = json.dumps(agitation_schedule)
    raw_steps_json = json.dumps(raw_steps or [])
    safelight_css = (
        "body { background: #120000 !important; color: #ff5252 !important; } "
        ".btn-primary { background: #b71c1c !important; } "
        ".step-node.active { background: #b71c1c !important; } "
        ".step-arrow { color: #5d1a1a !important; }"
        if safelight
        else ""
    )

    return f"""<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ height: 100%; overflow: hidden; background: #0f1117; color: #f0f2f6; font-family: -apple-system, system-ui, sans-serif; }}
  body {{ display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100%; padding: 12px; }}
  {safelight_css}
  .step-header {{ font-size: 24px; font-weight: 700; text-align: center; margin-bottom: 4px; }}
  .step-subtitle {{ font-size: 15px; color: #8a99a8; margin-bottom: 8px; }}
  .timer-display {{ font-size: 104px; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1; margin: 6px 0; cursor: pointer; user-select: none; }}
  .timer-normal {{ color: #00e676; }}
  .timer-warning {{ color: #ffab00; }}
  .timer-danger {{ color: #ff5252; animation: pulse 0.7s infinite; }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
  .cue {{ font-size: 22px; font-weight: 600; color: #40c4ff; min-height: 32px; text-align: center; margin-bottom: 12px; }}
  .prompt {{ font-size: 18px; color: #ffd740; min-height: 26px; text-align: center; margin-bottom: 12px; }}
  .controls {{ display: flex; gap: 14px; width: 100%; max-width: 540px; }}
  .btn {{ flex: 1; min-height: 68px; font-size: 24px; font-weight: 700; border: none; border-radius: 14px; background: #262c36; color: #fff; cursor: pointer; }}
  .btn:active {{ transform: scale(0.98); }}
  .btn-primary {{ background: #0284c7; }}
  .btn-success {{ background: #16a34a; }}
  .btn-danger {{ background: #dc2626; }}
  .progress-wrap {{ width: 100%; max-width: 540px; height: 14px; background: #1e232d; border-radius: 7px; margin: 16px 0 10px; overflow: hidden; }}
  .progress-bar {{ height: 100%; background: #0284c7; width: 0%; transition: width 0.25s linear; }}
  .roadmap {{ display: flex; gap: 0; justify-content: center; align-items: center; width: 100%; max-width: 800px; margin-top: 12px; flex-wrap: wrap; }}
  .step-node {{ padding: 6px 10px; border-radius: 6px; background: #1e232d; font-size: 12px; font-weight: 600; color: #8a99a8; text-align: center; white-space: nowrap; }}
  .step-node.active {{ background: #0284c7; color: #fff; }}
  .step-node.completed {{ background: #16a34a; color: #fff; }}
  .step-node.disabled {{ background: #161b22; color: #57606a; opacity: 0.5; text-decoration: line-through; }}
  .step-arrow {{ color: #57606a; font-size: 16px; margin: 0 6px; }}
</style>
</head>
<body>
  <div class="step-header" id="stepHeader">Ready</div>
  <div class="step-subtitle" id="stepSub">Select settings & start when ready</div>
  <div class="timer-display timer-normal" id="timer" onclick="seekTimer(event)">0:00</div>
  <div class="cue" id="cue"></div>
  <div class="prompt" id="prompt"></div>

  <div class="controls">
    <button class="btn btn-primary" id="startBtn" onclick="startStep()">Start Step</button>
    <button class="btn btn-danger" id="pauseBtn" onclick="pauseTimer()" style="display:none">Pause</button>
    <button class="btn btn-primary" id="resumeBtn" onclick="startStep()" style="display:none">Resume</button>
    <button class="btn btn-success" id="nextBtn" onclick="nextStep()" style="display:none">Next Bath →</button>
  </div>

  <div class="progress-wrap" id="progressWrap"><div class="progress-bar" id="progressBar"></div></div>
  <div class="roadmap" id="roadmap"></div>

<script>
  if ('wakeLock' in navigator) {{ navigator.wakeLock.request('screen').catch(() => {{}}); }}
  const steps = {steps_json};
  const agitation = {agitation_json};
  const rawSteps = {raw_steps_json};
  const pourLeadIn = {pour_lead_in};

  let currentStep = 0;
  let remaining = steps.length ? steps[0].duration_seconds : 0;
  let running = false;
  let intervalId = null;
  let audioCtx = null;

  function ensureAudio() {{
    if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === "suspended") audioCtx.resume();
  }}

  function beep(freq, dur, type="sine") {{
    ensureAudio();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = type;
    osc.frequency.value = freq;
    gain.gain.value = 0.3;
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start();
    gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + dur);
    osc.stop(audioCtx.currentTime + dur);
  }}

  function renderRoadmap() {{
    const container = document.getElementById("roadmap");
    const enabledNames = new Set(steps.map(s => s.name));
    container.innerHTML = rawSteps.map((s, i) => {{
      const isEnabled = enabledNames.has(s.name);
      let cls = "step-node";
      if (!isEnabled) cls += " disabled";
      else if (i === currentStep && running) cls += " active";
      else if (i < currentStep) cls += " completed";
      const arrow = i < rawSteps.length - 1 ? `<span class="step-arrow">→</span>` : "";
      return `<div class="${{cls}}">${{s.name}}</div>${{arrow}}`;
    }}).join("");
  }}

  function fmt(s) {{
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${{m}}:${{sec < 10 ? '0' : ''}}${{sec}}`;
  }}

  function updateDisplay() {{
    const el = document.getElementById("timer");
    el.textContent = fmt(Math.max(0, remaining));
    const total = steps[currentStep]?.duration_seconds || 1;
    const pct = ((total - remaining) / total) * 100;
    document.getElementById("progressBar").style.width = pct + "%";
    el.className = "timer-display " + (remaining > 30 ? "timer-normal" : remaining > 10 ? "timer-warning" : "timer-danger");
  }}

  function startStep() {{
    if (currentStep >= steps.length) return;
    ensureAudio();
    running = true;
    if (remaining <= 0) remaining = steps[currentStep].duration_seconds;
    document.getElementById("stepHeader").textContent = steps[currentStep].name;
    document.getElementById("stepSub").textContent = `Step ${{currentStep + 1}} of ${{steps.length}} (${{steps[currentStep].temp}})`;
    document.getElementById("prompt").textContent = "";
    document.getElementById("startBtn").style.display = "none";
    document.getElementById("resumeBtn").style.display = "none";
    document.getElementById("nextBtn").style.display = "none";
    document.getElementById("pauseBtn").style.display = "inline-block";
    renderRoadmap();
    if (intervalId) clearInterval(intervalId);
    intervalId = setInterval(tick, 250);
  }}

  function pauseTimer() {{
    running = false;
    if (intervalId) clearInterval(intervalId);
    document.getElementById("pauseBtn").style.display = "none";
    document.getElementById("resumeBtn").style.display = "inline-block";
    document.getElementById("nextBtn").style.display = "inline-block";
  }}

  function nextStep() {{
    if (intervalId) clearInterval(intervalId);
    currentStep++;
    if (currentStep >= steps.length) {{
      document.getElementById("stepHeader").textContent = "Batch Processing Complete 🎉";
      document.getElementById("stepSub").textContent = "Hang film to dry (< 140°F)";
      document.getElementById("timer").textContent = "DONE";
      document.getElementById("prompt").textContent = "";
      document.getElementById("cue").textContent = "";
      document.getElementById("nextBtn").style.display = "none";
      beep(880, 0.4);
      return;
    }}
    remaining = steps[currentStep].duration_seconds;
    updateDisplay();
    startStep();
  }}

  function seekTimer(event) {{
    if (currentStep >= steps.length) return;
    const el = document.getElementById("timer");
    const rect = el.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const total = steps[currentStep].duration_seconds || 0;
    remaining = total * (1 - pct);
    updateDisplay();
  }}

  function tick() {{
    if (!running) return;
    remaining -= 0.25;
    if (remaining <= 0) {{
      remaining = 0;
      running = false;
      clearInterval(intervalId);
      beep(880, 1.2);
      document.getElementById("pauseBtn").style.display = "none";
      document.getElementById("nextBtn").style.display = "inline-block";
      document.getElementById("prompt").textContent = steps[currentStep].name + " finished! Pour out & advance.";
      document.getElementById("cue").textContent = "";
      updateDisplay();
      return;
    }}

    const total = steps[currentStep].duration_seconds;
    const elapsed = total - remaining;
    const hasAgitation = steps[currentStep].has_agitation;
    const cue = document.getElementById("cue");

    if (hasAgitation && agitation.interval_seconds) {{
      const cont = agitation.continuous_seconds || 0;
      if (elapsed < cont) {{
        cue.textContent = `Continuous Agitation (${{Math.ceil(cont - elapsed)}}s)`;
      }} else {{
        const cycle = (elapsed - cont) % agitation.interval_seconds;
        const untilNext = agitation.interval_seconds - cycle;
        if (untilNext <= 10 && untilNext > 0.5) {{
          cue.textContent = `Agitate in ${{Math.ceil(untilNext)}}s...`;
          if (untilNext <= 3.25 && untilNext > 2.75) beep(880, 0.3);
        }} else if (untilNext <= 0.5 || cycle < 8) {{
          cue.textContent = "⚡ AGITATE NOW (4 Inversions)";
          if (cycle < 0.5) beep(1050, 0.6, "square");
        }} else {{
          cue.textContent = "";
        }}
      }}
    }}

    if (pourLeadIn > 0 && remaining <= pourLeadIn && remaining > 0) {{
      cue.textContent = `⚠️ Prepare to dump in ${{Math.ceil(remaining)}}s`;
    }}

    updateDisplay();
  }}

  updateDisplay();
  renderRoadmap();
</script>
</body>
</html>"""


# --- Top App Navigation & Controls ---
st.title("CineStill C-41 development deck", text_alignment="center")

with st.container(horizontal=True, horizontal_alignment="distribute"):
    active_batches = get_active_batches()
    batch_map = {f"{b['name']} ({b['volume_ml']}ml)": b for b in active_batches}

    batch_name_selected = st.selectbox(
        "Active batch",
        options=list(batch_map.keys()) if batch_map else ["No active batch"],
        key="active_batch_select",
    )
    current_batch = (
        batch_map.get(batch_name_selected) if batch_map else None
    )

    temp_f = st.select_slider(
        "Bath temp (°F)",
        options=C41["temperatures_f"],
        value=102,
        key="bath_temp_slider",
        format_func=lambda x: f"{x}°F ({dict(zip(C41['temperatures_f'], C41['temperatures_c'])).get(x)}°C)",
    )

    adj_choice = st.selectbox(
        "Push / pull",
        ["Normal", "Push +1", "Push +2", "Push +3", "Pull -1"],
        index=0,
        key="push_pull_select",
    )

    st.toggle("Safelight view", key="safelight")

pre_soak_enabled = st.toggle("Pre-soak", value=True, key="pre_soak_toggle")
if pre_soak_enabled:
    st.session_state.enabled_steps.add("Pre-Soak (Optional)")
else:
    st.session_state.enabled_steps.discard("Pre-Soak (Optional)")

# --- Calculation & Quick Summary Card ---
adj_key = (
    adj_choice.lower().replace(" ", "_")
    if adj_choice != "Normal"
    else "normal"
)
base_time = C41["times"][adj_key].get(str(temp_f))

if base_time is None:
    st.error(
        f"❌ **{adj_choice}** is not supported or recommended at **{temp_f}°F** in the CineStill charts."
    )
    st.stop()

roll_equivs = (
    current_batch["roll_equivalents"] if current_batch else 0.0
)
vol_ml = current_batch["volume_ml"] if current_batch else 946
calc = calculate_dev_time(base_time, vol_ml, roll_equivs)

st.divider()

# Direct Verdict Card
c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "Target developer time",
    calc["formatted"],
    delta=(
        f"+{calc['extra_seconds']}s reuse adjustment"
        if calc["extra_seconds"] > 0
        else "Fresh chemistry"
    ),
)
c2.metric("Bath temperature", f"{temp_f}°F")
c3.metric(
    "Logged exhaustion",
    f"{roll_equivs:.1f} rolls",
    delta=f"{current_batch['name']}" if current_batch else "No batch",
)
c4.metric("Reuse rate", f"+{calc['rate_pct']}% / roll", help="Based on batch volume")

# Push Warning on Reused Dev
if adj_choice.startswith("Push") and roll_equivs > 0:
    st.warning(
        ":material/warning: **Push warning:** CineStill does not recommend reusing weakened developer for push processing."
    )

# --- Darkroom Timer ---
raw_steps = [
    {
        "name": "Pre-Soak (Optional)",
        "duration_seconds": 60,
        "temp": f"{temp_f}°F",
        "has_agitation": False,
    },
    {
        "name": "Developer",
        "duration_seconds": calc["total_seconds"],
        "temp": f"{temp_f}°F",
        "has_agitation": True,
    },
    {
        "name": "Bleach & Fix (Blix)",
        "duration_seconds": 8 * 60,
        "temp": "75°F–105°F",
        "has_agitation": True,
    },
    {
        "name": "Wash",
        "duration_seconds": 3 * 60,
        "temp": "75°F–105°F",
        "has_agitation": False,
    },
    {
        "name": "Stabilizer",
        "duration_seconds": 45,
        "temp": "Room Temp",
        "has_agitation": False,
    },
]
enabled_steps = [
    s for s in raw_steps if s["name"] in st.session_state.enabled_steps
]
agitation_sched = C41["agitation_schedule"].get(
    str(temp_f), C41["agitation_schedule"]["80"]
)

html_code = build_timer_html(
    enabled_steps,
    agitation_sched,
    pour_lead_in=10,
    safelight=st.session_state.safelight,
    raw_steps=raw_steps,
)
st.iframe(f"data:text/html;charset=utf-8,{urllib.parse.quote(html_code)}", height=470, width="stretch")

# --- Quick Action Bench Bar ---
with st.container(horizontal=True):
    log_format = st.selectbox(
        "Log processed film",
        list(ROLL_EQUIVALENTS.keys()),
        index=3,
        label_visibility="collapsed",
    )
    if st.button("Log roll to active batch", type="primary", icon=":material/check:", width="stretch") and current_batch:
        log_roll(current_batch["id"], log_format)
        st.toast(
            f"Logged {log_format} (+{ROLL_EQUIVALENTS[log_format]} roll equivalent) to {current_batch['name']}!"
        )
        st.rerun()

    with st.popover("Batch & mix admin", icon=":material/settings:"):
        with st.form("create_batch", border=False):
            st.subheader("Create new batch")
            nb_name = st.text_input("Name", value="Quart batch")
            nb_vol = st.selectbox(
                "Volume",
                ["1 Quart (946 ml)", "1 Pint (473 ml)", "1 Gallon (3.78 L)"],
            )
            submitted = st.form_submit_button("Create batch", icon=":material/add:")
            if submitted:
                ml = {
                    "1 Pint (473 ml)": 473,
                    "1 Quart (946 ml)": 946,
                    "1 Gallon (3.78 L)": 3780,
                }[nb_vol]
                create_batch(nb_name, ml)
                st.success("Batch created!")
                st.rerun()

        st.divider()
        st.subheader("Mix ratios (water temp: 120°F)")
        st.caption("Quart: 20oz water + 8oz Dev A + 2oz Dev B + 2oz Dev C")
        st.caption("Pint: 10oz water + 4oz Dev A + 1oz Dev B + 1oz Dev C")
