import base64
import json
import os
import urllib.parse
import streamlit as st


@st.cache_data
def load_sound_data_uris():
    names = ("alert", "end_of_section", "all_done", "do_it")
    base = os.path.dirname(__file__)
    out = {}
    for n in names:
        user = os.path.join(base, "sounds", f"{n}.mp3")
        default = os.path.join(base, "sounds", "defaults", f"{n}.mp3")
        path = user if os.path.exists(user) else default
        with open(path, "rb") as f:
            out[n] = "data:audio/mpeg;base64," + base64.b64encode(f.read()).decode()
    return out


@st.cache_data(ttl="1h", max_entries=10)
def load_chemistry_profiles() -> dict:
    data_dir = os.path.join(os.path.dirname(__file__), "data")
    profiles = {}
    for filename in os.listdir(data_dir):
        if filename.endswith(".json"):
            path = os.path.join(data_dir, filename)
            with open(path, "r") as f:
                profiles[filename.replace(".json", "")] = json.load(f)
    return profiles


CHEMISTRY_PROFILES = load_chemistry_profiles()

st.set_page_config(
    page_title="Film Dev Timer",
    layout="wide",
    page_icon="🎞️",
    initial_sidebar_state="collapsed",
)

st.session_state.setdefault("safelight", False)
st.session_state.setdefault("pre_soak", True)
st.session_state.setdefault("stabilizer", True)
st.session_state.setdefault(
    "chem_kit",
    list(CHEMISTRY_PROFILES.keys())[0] if CHEMISTRY_PROFILES else None,
)

if st.session_state.safelight:
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] { background: #120000 !important; }
        [data-testid="stHeader"] { background: #1f0000 !important; }
        .stMetric { background: #220000 !important; border: 1px solid #5c0000 !important; }
        .stMetric label { color: #ff8a80 !important; }
        .stMetric [data-testid="stMetricValue"] { color: #ff5252 !important; }
        .stMetric [data-testid="stMetricDelta"] { color: #ff8a80 !important; }
        h1, h2, h3, p, span, label { color: #ff5252 !important; }
        button { background: #3d0000 !important; color: #ff8a80 !important; border-color: #5c0000 !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )

VOLUME_OPTIONS = {
    "Pint [473ml]": "pint",
    "Quart [946ml]": "quart",
    "Gallon [3.78L]": "gallon",
}

PUSH_PULL_KEYS = {
    "Normal": "normal",
    "Push +1": "push_+1",
    "Push +2": "push_+2",
    "Push +3": "push_+3",
    "Pull -1": "pull_-1",
}


def fmt_seconds(total_seconds: int) -> str:
    mins, secs = divmod(total_seconds, 60)
    return f"{mins}:{secs:02d}"


def calculate_dev_time(profile: dict, base_time_min: float, vol_key: str, rolls: float) -> dict:
    rate = profile.get("reuse_rules", {}).get(vol_key, {}).get("increase_per_roll", 0.0)
    multiplier = 1.0 + (rolls * rate)
    total_minutes = base_time_min * multiplier
    total_seconds = round(total_minutes * 60)
    return {
        "vol_key": vol_key,
        "rate_pct": round(rate * 100, 2),
        "multiplier": round(multiplier, 3),
        "total_seconds": total_seconds,
        "formatted": fmt_seconds(total_seconds),
        "added_seconds": total_seconds - round(base_time_min * 60),
    }


def build_timer_html(
    steps,
    agitation_schedule,
    pour_lead_in,
    safelight=False,
    raw_steps=None,
    sounds=None,
):
    steps_json = json.dumps(steps)
    agitation_json = json.dumps(agitation_schedule)
    raw_steps_json = json.dumps(raw_steps or [])
    sounds_json = json.dumps(sounds or {})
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
  html, body {{ height: 100%; overflow: hidden; background: #0b0f19; color: #f8fafc; font-family: -apple-system, system-ui, sans-serif; }}
  body {{ display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100%; padding: 12px; }}
  {safelight_css}
  .step-header {{ font-size: 30px; font-weight: 700; text-align: center; margin-bottom: 2px; }}
  .step-subtitle {{ font-size: 14px; color: #94a3b8; margin-bottom: 6px; }}
  .timer-display {{ font-size: 110px; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1; margin: 4px 0; cursor: pointer; user-select: none; }}
  .timer-normal {{ color: #10b981; }}
  .timer-warning {{ color: #f59e0b; }}
  .timer-danger {{ color: #ef4444; animation: pulse 0.7s infinite; }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
  .cue {{ font-size: 24px; font-weight: 600; color: #38bdf8; min-height: 28px; text-align: center; margin-bottom: 10px; }}
  .prompt {{ font-size: 16px; color: #fbbf24; min-height: 24px; text-align: center; margin-bottom: 10px; }}
  .controls {{ display: flex; gap: 12px; width: 100%; max-width: 500px; }}
  .btn {{ flex: 1; min-height: 72px; font-size: 24px; font-weight: 700; border: none; border-radius: 12px; background: #1e293b; color: #fff; cursor: pointer; }}
  .btn:active {{ transform: scale(0.98); }}
  .btn-primary {{ background: #0284c7; }}
  .btn-success {{ background: #16a34a; }}
  .btn-danger {{ background: #dc2626; }}
  .progress-wrap {{ width: 100%; max-width: 500px; height: 16px; background: #1e293b; border-radius: 6px; margin: 14px 0 8px; overflow: hidden; cursor: pointer; }}
  .progress-bar {{ height: 100%; background: #0284c7; width: 0%; transition: width 0.25s linear; }}
  .roadmap {{ display: flex; gap: 4px; justify-content: center; align-items: center; width: 100%; max-width: 750px; margin-top: 10px; flex-wrap: wrap; }}
  .step-node {{ padding: 5px 8px; border-radius: 6px; background: #1e293b; font-size: 11px; font-weight: 600; color: #64748b; text-align: center; white-space: nowrap; }}
  .step-node.active {{ background: #0284c7; color: #fff; }}
  .step-node.completed {{ background: #16a34a; color: #fff; }}
  .step-node.disabled {{ background: #161b22; color: #57606a; opacity: 0.4; text-decoration: line-through; }}
  .step-arrow {{ color: #57606a; font-size: 14px; margin: 0 4px; }}
</style>
</head>
<body>
  <div class="step-header" id="stepHeader">Ready</div>
  <div class="step-subtitle" id="stepSub">Set chemistry & start when ready</div>
  <div class="timer-display timer-normal" id="timer" onclick="seekTimer(event)">0:00</div>
  <div class="cue" id="cue"></div>
  <div class="prompt" id="prompt"></div>

  <div class="controls">
    <button class="btn btn-primary" id="startBtn" onclick="startStep()">Start Step</button>
    <button class="btn btn-danger" id="pauseBtn" onclick="pauseTimer()" style="display:none">Pause</button>
    <button class="btn btn-primary" id="resumeBtn" onclick="startStep()" style="display:none">Resume</button>
    <button class="btn btn-success" id="nextBtn" onclick="nextStep()" style="display:none">Next Bath</button>
  </div>

  <div class="progress-wrap" id="progressWrap" onclick="seekTimer(event)"><div class="progress-bar" id="progressBar"></div></div>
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

  function playToneAt(freq, delay, dur, type="sine", gainVal=0.12) {{
    ensureAudio();
    const t0 = audioCtx.currentTime + delay;
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = type;
    osc.frequency.value = freq;
    gain.gain.value = gainVal;
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start(t0);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.stop(t0 + dur);
  }}

  function stepCompleteChime() {{
    playToneAt(659, 0, 0.18, "sine", 0.12);
    playToneAt(784, 0.16, 0.18, "sine", 0.12);
  }}

  function agitateHintBeep() {{
    playToneAt(880, 0, 0.15, "sine", 0.10);
  }}

  function agitateNowBeep() {{
    playToneAt(1050, 0, 0.2, "square", 0.15);
  }}

  function pourLeadBeep() {{
    playToneAt(440, 0, 0.2, "sine", 0.10);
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
    el.textContent = remaining <= 0 ? "0:00" : fmt(Math.max(0, remaining));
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
    document.getElementById("cue").textContent = "";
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
      document.getElementById("stepHeader").textContent = "Processing Complete";
      document.getElementById("stepSub").textContent = "Hang film to dry (< 140°F)";
      document.getElementById("timer").textContent = "DONE";
      document.getElementById("prompt").textContent = "";
      document.getElementById("cue").textContent = "";
      document.getElementById("nextBtn").style.display = "none";
      document.getElementById("pauseBtn").style.display = "none";
      document.getElementById("startBtn").style.display = "none";
      stepCompleteChime();
      return;
    }}
    remaining = steps[currentStep].duration_seconds;
    updateDisplay();
    startStep();
  }}

  function seekTimer(event) {{
    if (currentStep >= steps.length) return;
    const rect = event.currentTarget.getBoundingClientRect();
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
      agitateNowBeep();
      document.getElementById("pauseBtn").style.display = "none";
      document.getElementById("nextBtn").style.display = "inline-block";
      document.getElementById("prompt").textContent = steps[currentStep].name + " complete. Pour out & advance.";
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
        cue.textContent = `Continuous agitation (${{Math.ceil(cont - elapsed)}}s)`;
      }} else {{
        const cycle = (elapsed - cont) % agitation.interval_seconds;
        const untilNext = agitation.interval_seconds - cycle;
        if (untilNext <= 10 && untilNext > 0.5) {{
          cue.textContent = `Agitate in ${{Math.ceil(untilNext)}}s...`;
          if (untilNext <= 3.25 && untilNext > 2.75) agitateHintBeep();
        }} else if (untilNext <= 0.5 || cycle < 8) {{
          cue.textContent = "AGITATE NOW (4 inversions)";
          if (cycle < 0.5) agitateNowBeep();
        }} else {{
          cue.textContent = "";
        }}
      }}
    }}

    if (pourLeadIn > 0 && remaining <= pourLeadIn && remaining > 0) {{
      cue.textContent = `Prepare to dump in ${{Math.ceil(remaining)}}s`;
      if (Math.ceil(remaining) === pourLeadIn) pourLeadBeep();
    }}

    updateDisplay();
  }}

  updateDisplay();
  renderRoadmap();
</script>
</body>
</html>"""


# --- 1. Top Setup Cockpit ---
with st.container(border=True):
    r1c1, r1c2, r1c3 = st.columns([3, 2, 2])
    with r1c1:
        chem_options = list(CHEMISTRY_PROFILES.keys())
        chem_labels = {
            k: f"{CHEMISTRY_PROFILES[k].get('vendor', '')} {CHEMISTRY_PROFILES[k].get('process', '')}".strip()
            for k in chem_options
        }
        current_chem = st.session_state.chem_kit
        if current_chem not in chem_options:
            current_chem = chem_options[0] if chem_options else None
            st.session_state.chem_kit = current_chem
        st.selectbox(
            "Chemistry kit",
            options=chem_options,
            index=chem_options.index(current_chem) if current_chem in chem_options else 0,
            format_func=lambda k: chem_labels.get(k, k),
            key="chem_kit",
        )

    with r1c2:
        st.selectbox(
            "Kit volume / size",
            options=list(VOLUME_OPTIONS.keys()),
            index=1,
            key="kit_volume",
        )

    with r1c3:
        st.number_input(
            "Rolls already processed",
            min_value=0,
            max_value=20,
            step=1,
            value=0,
            key="rolls_so_far",
            help="Whole rolls processed in this chemistry; increases dev time by the reuse rate.",
        )

    r2c1, r2c2, r2c3 = st.columns([2, 2, 3])
    with r2c1:
        selected_profile = CHEMISTRY_PROFILES.get(st.session_state.chem_kit, {})
        temps_f = selected_profile.get("temperatures_f", [72, 75, 80, 85, 90, 95, 102])
        temps_c = selected_profile.get("temperatures_c", [])
        temp_to_c = dict(zip(temps_f, temps_c)) if temps_c else {}
        default_temp = 102 if 102 in temps_f else (temps_f[-1] if temps_f else 75)
        temp_f = st.select_slider(
            "Bath temperature (°F)",
            options=temps_f,
            value=default_temp,
            key="bath_temp",
            format_func=lambda t: f"{t}°F" if not temp_to_c.get(t) else f"{t}°F ({temp_to_c.get(t)}°C)",
        )

    with r2c2:
        push_pull = st.selectbox(
            "Push / pull",
            options=list(PUSH_PULL_KEYS.keys()),
            index=0,
            key="push_pull",
        )

    with r2c3:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.toggle("Pre-soak", key="pre_soak")
            st.toggle("Stabilizer", key="stabilizer")
            st.toggle("Safelight", key="safelight")

# --- Calculations ---
selected_profile = CHEMISTRY_PROFILES.get(st.session_state.chem_kit, {})
vol_key = VOLUME_OPTIONS[st.session_state.kit_volume]
rolls = st.session_state.rolls_so_far
push_key = PUSH_PULL_KEYS[st.session_state.push_pull]
base_time = selected_profile.get("times", {}).get(push_key, {}).get(str(st.session_state.bath_temp))

if base_time is None:
    st.error(f"**{st.session_state.push_pull}** is not supported at **{st.session_state.bath_temp}°F** for this chemistry profile.")
    st.stop()

calc = calculate_dev_time(selected_profile, base_time, vol_key, rolls)

# --- 2. Single Verdict ---
with st.container(border=True):
    v1, v2, v3 = st.columns(3)
    with v1:
        st.metric("Final dev time", calc["formatted"])
    with v2:
        st.metric(
            "Added seconds",
            f"+{calc['added_seconds']}s" if calc["added_seconds"] > 0 else "Fresh chemistry",
        )
    with v3:
        c_str = temp_to_c.get(st.session_state.bath_temp)
        st.metric(
            "Bath temperature",
            f"{st.session_state.bath_temp}°F ({c_str}°C)" if c_str is not None else f"{st.session_state.bath_temp}°F",
        )

if st.session_state.push_pull != "Normal" and rolls > 0:
    st.warning("⚠️ **Push warning:** Weakened developer is not recommended for push processing.")

# --- 3. Darkroom Timer HUD ---
raw_steps = [
    {"name": "Pre-Soak (Optional)", "duration_seconds": 60, "temp": f"{st.session_state.bath_temp}°F", "has_agitation": False},
    {"name": "Developer", "duration_seconds": calc["total_seconds"], "temp": f"{st.session_state.bath_temp}°F", "has_agitation": True},
    {"name": "Bleach & Fix (Blix)", "duration_seconds": 8 * 60, "temp": "75°F–105°F", "has_agitation": True},
    {"name": "Wash", "duration_seconds": 3 * 60, "temp": "75°F–105°F", "has_agitation": False},
    {"name": "Stabilizer", "duration_seconds": 45, "temp": "Room temp", "has_agitation": False},
]
enabled_names = {"Developer", "Bleach & Fix (Blix)", "Wash"}
if st.session_state.pre_soak:
    enabled_names.add("Pre-Soak (Optional)")
if st.session_state.stabilizer:
    enabled_names.add("Stabilizer")
enabled_steps = [s for s in raw_steps if s["name"] in enabled_names]

agitation_sched = selected_profile.get("agitation_schedule", {}).get(
    str(st.session_state.bath_temp), {"continuous_seconds": 60, "interval_seconds": 120}
)

html_code = build_timer_html(
    enabled_steps,
    agitation_sched,
    pour_lead_in=10,
    safelight=st.session_state.safelight,
    raw_steps=raw_steps,
)
st.iframe(
    f"data:text/html;charset=utf-8,{urllib.parse.quote(html_code)}",
    height=420,
    width="stretch",
)
