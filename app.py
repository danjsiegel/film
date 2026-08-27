import base64
import json
import os
import urllib.parse
import streamlit as st


@st.cache_data
def load_sound_data_uris():
    names = ("alert", "end_of_section", "all_done", "do_it", "empty")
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

st.markdown(
    """
    <style>
    body.safelight-theme [data-testid="stAppViewContainer"] { background: #120000 !important; }
    body.safelight-theme [data-testid="stHeader"] { background: #1f0000 !important; }
    body.safelight-theme .stMetric { background: #220000 !important; border: 1px solid #5c0000 !important; }
    body.safelight-theme .stMetric label { color: #ff8a80 !important; }
    body.safelight-theme .stMetric [data-testid="stMetricValue"] { color: #ff5252 !important; }
    body.safelight-theme .stMetric [data-testid="stMetricDelta"] { color: #ff8a80 !important; }
    body.safelight-theme h1, body.safelight-theme h2, body.safelight-theme h3, body.safelight-theme p, body.safelight-theme span, body.safelight-theme label { color: #ff5252 !important; }
    body.safelight-theme div[data-testid="stWidgetLabel"] p { color: #ff5252 !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <script>
    const parentWindow = window.parent;
    if (!parentWindow.safelightBridgeAttached) {
        parentWindow.addEventListener('message', function(e) {
            if (e.data && e.data.type === 'TOGGLE_SAFELIGHT') {
                if (e.data.isDark) {
                    parentWindow.document.body.classList.add('safelight-theme');
                } else {
                    parentWindow.document.body.classList.remove('safelight-theme');
                }
                
                parentWindow.document.querySelectorAll('iframe').forEach(f => {
                    f.contentWindow.postMessage({ type: 'SYNC_SAFELIGHT', isDark: e.data.isDark }, '*');
                });
            }
        });
        parentWindow.safelightBridgeAttached = true;
    }
    </script>
    """,
    unsafe_allow_html=True,
)

st.set_page_config(
    page_title="Film Dev Timer",
    layout="wide",
    page_icon="🎞️",
    initial_sidebar_state="collapsed",
)

st.session_state.setdefault("setup_locked", False)
st.session_state.setdefault("pre_soak", True)
st.session_state.setdefault("stabilizer", True)
st.session_state.setdefault(
    "chem_kit",
    list(CHEMISTRY_PROFILES.keys())[0] if CHEMISTRY_PROFILES else None,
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
    raw_steps=None,
    sounds=None,
    blix_agitation_schedule=None,
):
    steps_json = json.dumps(steps)
    agitation_json = json.dumps(agitation_schedule)
    raw_steps_json = json.dumps(raw_steps or [])
    sounds_json = json.dumps(sounds or {})
    blix_agitation_json = json.dumps(blix_agitation_schedule or {"continuous_seconds": 10, "interval_seconds": 30})

    return f"""<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ height: 100%; overflow: hidden; background: #0b0f19; color: #f8fafc; font-family: -apple-system, system-ui, sans-serif; }}
  body {{ display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100%; padding: 12px; position: relative; }}
  body.safelight {{ background: #120000 !important; color: #ff5252 !important; }}
  body.safelight .btn-primary {{ background: #b71c1c !important; }}
  body.safelight .step-node.active {{ background: #b71c1c !important; }}
  body.safelight .step-arrow {{ color: #5d1a1a !important; }}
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
  .step-node {{ padding: 5px 8px; border-radius: 6px; background: #1e293b; font-size: 11px; font-weight: 600; color: #64748b; text-align: center; white-space: nowrap; cursor: pointer; user-select: none; }}
  .step-node.active {{ background: #0284c7; color: #fff; }}
  .step-node.completed {{ background: #16a34a; color: #fff; }}
  .step-node.disabled {{ background: #161b22; color: #57606a; opacity: 0.4; text-decoration: line-through; cursor: not-allowed; }}
  .step-arrow {{ color: #57606a; font-size: 14px; margin: 0 4px; }}
</style>
</head>
<body>
  <div class="step-header" id="stepHeader">Ready</div>
  <div class="step-subtitle" id="stepSub">Set chemistry & start when ready</div>
  <div class="timer-display timer-normal" id="timer">0:00</div>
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
  const blixAgitation = {blix_agitation_json};
  const rawSteps = {raw_steps_json};
  const pourLeadIn = {pour_lead_in};
  const SOUNDS = {sounds_json};

  let currentStep = 0;
  let remaining = steps.length ? steps[0].duration_seconds : 0;
  let running = false;
  let intervalId = null;
  let agitateFired = false;
  let agitateHoldUntil = null;
  let pourLeadFired = false;
  const _audioCache = {{}};

  window.addEventListener('message', (e) => {{
    if (e.data && e.data.type === 'SYNC_SAFELIGHT') {{
      if (e.data.isDark) document.body.classList.add('safelight');
      else document.body.classList.remove('safelight');
    }}
  }});

  function saveState() {{
    try {{
      localStorage.setItem("timerState", JSON.stringify({{
        currentStep,
        remaining,
        running,
        agitateFired,
        agitateHoldUntil,
        pourLeadFired,
      }}));
    }} catch {{}}
  }}

  function loadState() {{
    try {{
      const raw = localStorage.getItem("timerState");
      if (!raw) return false;
      const state = JSON.parse(raw);
      currentStep = state.currentStep || 0;
      remaining = state.remaining || 0;
      running = state.running || false;
      agitateFired = state.agitateFired || false;
      agitateHoldUntil = state.agitateHoldUntil || null;
      pourLeadFired = state.pourLeadFired || false;
      return true;
    }} catch {{}}
    return false;
  }}

  function getAudio(name) {{
    if (!SOUNDS[name]) return null;
    return _audioCache[name] || (_audioCache[name] = new Audio(SOUNDS[name]));
  }}

  function playSound(name) {{
    const a = getAudio(name);
    if (!a) return;
    a.currentTime = 0;
    a.play().catch(() => {{}});
  }}

  function unlockAudio() {{
    Object.keys(SOUNDS).forEach(name => {{
      const a = getAudio(name);
      if (!a) return;
      a.volume = 0;
      a.play().then(() => {{ a.pause(); a.volume = 1; }}).catch(() => {{}});
    }});
  }}

  function stepCompleteChime() {{ playSound("all_done"); }}
  function agitateHintBeep() {{ playSound("alert"); }}
  function agitateNowBeep() {{ playSound("do_it"); }}
  function pourLeadBeep() {{ playSound("empty"); }}

  function renderRoadmap() {{
    const container = document.getElementById("roadmap");
    const enabledNames = new Set(steps.map(s => s.name));
    container.innerHTML = rawSteps.map((s, i) => {{
      const isEnabled = enabledNames.has(s.name);
      let cls = "step-node";
      if (!isEnabled) cls += " disabled";
      else if (rawSteps[i].name === steps[currentStep]?.name) cls += " active";
      else if (i < currentStep) cls += " completed";
      const arrow = i < rawSteps.length - 1 ? `<span class="step-arrow">→</span>` : "";
      const click = isEnabled ? `onclick="jumpToStep(${{i}})"` : "";
      return `<div class="${{cls}}" ${{click}}>${{s.name}}</div>${{arrow}}`;
    }}).join("");
  }}

  function jumpToStep(rawIndex) {{
    const stepName = rawSteps[rawIndex].name;
    const enabledIndex = steps.findIndex(s => s.name === stepName);
    if (enabledIndex === -1) return;
    
    if (intervalId) clearInterval(intervalId);
    running = false;
    currentStep = enabledIndex;
    remaining = steps[enabledIndex].duration_seconds;
    updateDisplay();
    renderRoadmap();
    
    document.getElementById("pauseBtn").style.display = "none";
    document.getElementById("resumeBtn").style.display = "none";
    document.getElementById("nextBtn").style.display = "none";
    document.getElementById("startBtn").style.display = "inline-block";
    
    document.getElementById("stepHeader").textContent = steps[enabledIndex].name;
    document.getElementById("stepSub").textContent = `Step ${{enabledIndex + 1}} of ${{steps.length}} (${{steps[enabledIndex].temp}})`;
    document.getElementById("cue").textContent = "";
    document.getElementById("prompt").textContent = "";
    saveState();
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
    unlockAudio();
    running = true;
    if (remaining <= 0) remaining = steps[currentStep].duration_seconds;
    document.getElementById("stepHeader").textContent = steps[currentStep].name;
    document.getElementById("stepSub").textContent = `Step ${{currentStep + 1}} of ${{steps.length}} (${{steps[currentStep].temp}})`;
    document.getElementById("cue").textContent = "";
    document.getElementById("prompt").textContent = "";
    agitateFired = false;
    agitateHoldUntil = null;
    pourLeadFired = false;
    document.getElementById("startBtn").style.display = "none";
    document.getElementById("resumeBtn").style.display = "none";
    document.getElementById("nextBtn").style.display = "none";
    document.getElementById("pauseBtn").style.display = "inline-block";
    renderRoadmap();
    saveState();
    if (intervalId) clearInterval(intervalId);
    intervalId = setInterval(tick, 250);
  }}

  function pauseTimer() {{
    running = false;
    saveState();
    if (intervalId) clearInterval(intervalId);
    document.getElementById("pauseBtn").style.display = "none";
    document.getElementById("resumeBtn").style.display = "inline-block";
    document.getElementById("nextBtn").style.display = "inline-block";
  }}

  function nextStep() {{
    if (intervalId) clearInterval(intervalId);
    currentStep++;
    saveState();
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
    saveState();
    updateDisplay();
  }}

  function tick() {{
    if (!running) return;
    remaining -= 0.25;
    if (remaining <= 0) {{
      remaining = 0;
      currentStep++;

      if (currentStep >= steps.length) {{
        running = false;
        clearInterval(intervalId);
        playSound("all_done");
        document.getElementById("stepHeader").textContent = "Processing Complete";
        document.getElementById("stepSub").textContent = "Hang film to dry (< 140°F)";
        document.getElementById("timer").textContent = "DONE";
        document.getElementById("prompt").textContent = "";
        document.getElementById("cue").textContent = "";
        document.getElementById("nextBtn").style.display = "none";
        document.getElementById("pauseBtn").style.display = "none";
        document.getElementById("startBtn").style.display = "none";
        updateDisplay();
        return;
      }}

      playSound("end_of_section");
      remaining = steps[currentStep].duration_seconds;
      agitateFired = false;
      agitateHoldUntil = null;
      pourLeadFired = false;

      if (steps[currentStep].name === "Stabilizer") {{
        running = false;
        clearInterval(intervalId);
        document.getElementById("pauseBtn").style.display = "none";
        document.getElementById("resumeBtn").style.display = "none";
        document.getElementById("nextBtn").style.display = "none";
        document.getElementById("startBtn").style.display = "inline-block";
        document.getElementById("stepHeader").textContent = steps[currentStep].name;
        document.getElementById("stepSub").textContent = `Step ${{currentStep + 1}} of ${{steps.length}} (${{steps[currentStep].temp}})`;
        document.getElementById("cue").textContent = "";
        document.getElementById("prompt").textContent = "";
      }} else {{
        document.getElementById("pauseBtn").style.display = "inline-block";
        document.getElementById("resumeBtn").style.display = "none";
        document.getElementById("nextBtn").style.display = "none";
        document.getElementById("startBtn").style.display = "none";
        document.getElementById("stepHeader").textContent = steps[currentStep].name;
        document.getElementById("stepSub").textContent = `Step ${{currentStep + 1}} of ${{steps.length}} (${{steps[currentStep].temp}})`;
        document.getElementById("cue").textContent = "";
        document.getElementById("prompt").textContent = "";
      }}

      renderRoadmap();
      updateDisplay();
    }}

    const total = steps[currentStep].duration_seconds;
    const elapsed = total - remaining;
    const hasAgitation = steps[currentStep].has_agitation;
    const cue = document.getElementById("cue");

    const isBlix = steps[currentStep].name === "Bleach & Fix (Blix)";
    const activeAgitation = (hasAgitation && agitation.interval_seconds)
        ? (isBlix ? blixAgitation : agitation)
        : null;
    const parts = [];

    // 1. POUR OUT
    if (pourLeadIn > 0 && remaining <= pourLeadIn && remaining > 0) {{
      parts.push(`⚠️ POUR OUT ${{steps[currentStep].name.toUpperCase()}} NOW`);
      if (!pourLeadFired && Math.ceil(remaining) === pourLeadIn) {{
        pourLeadBeep(); pourLeadFired = true;
      }}
    }}

    // 2. POURING IN
    if (elapsed < pourLeadIn) {{
      parts.push(`⚠️ POURING IN ${{steps[currentStep].name.toUpperCase()}}...`);
    }}

    // 3. Agitation (always evaluated; text appended if present)
    if (activeAgitation) {{
      const cont = activeAgitation.continuous_seconds || 0;
      let agitationText = "";
      if (agitateHoldUntil !== null && remaining > agitateHoldUntil) {{
        agitationText = "AGITATE NOW (4 inversions)";
      }} else if (elapsed >= pourLeadIn && elapsed < pourLeadIn + cont) {{
        agitationText = `Continuous agitation (${{Math.ceil(pourLeadIn + cont - elapsed)}}s)`;
        agitateFired = false;
        agitateHoldUntil = null;
      }} else {{
        const cycle = (elapsed - pourLeadIn - cont) % activeAgitation.interval_seconds;
        const untilNext = activeAgitation.interval_seconds - cycle;
        if (untilNext <= 0.375) {{
          agitationText = "AGITATE NOW (4 inversions)";
          if (!agitateFired) {{
            agitateNowBeep(); agitateFired = true;
            agitateHoldUntil = remaining - 4;
          }}
        }} else if (untilNext <= 10) {{
          agitationText = `Agitate in ${{Math.ceil(untilNext)}}s...`;
          const sec = Math.round(untilNext);
          if (sec >= 1 && sec <= 3 && Math.abs(untilNext - sec) < 0.2) agitateHintBeep();
          agitateFired = false;
          agitateHoldUntil = null;
        }} else {{
          agitateFired = false;
          agitateHoldUntil = null;
        }}
      }}
      if (agitationText) parts.push(agitationText);
    }}

    cue.textContent = parts.length ? parts.join(" | ") : "";

    saveState();
    updateDisplay();
  }}

  loadState();
  updateDisplay();
  renderRoadmap();
  if (running) {{
    document.getElementById("startBtn").style.display = "none";
    document.getElementById("resumeBtn").style.display = "none";
    document.getElementById("nextBtn").style.display = "none";
    document.getElementById("pauseBtn").style.display = "inline-block";
    if (intervalId) clearInterval(intervalId);
    intervalId = setInterval(tick, 250);
  }}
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
            disabled=st.session_state.setup_locked,
        )

    with r1c2:
        st.selectbox(
            "Kit volume / size",
            options=list(VOLUME_OPTIONS.keys()),
            index=1,
            key="kit_volume",
            disabled=st.session_state.setup_locked,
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
            disabled=st.session_state.setup_locked,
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
            disabled=st.session_state.setup_locked,
        )

    with r2c2:
        push_pull = st.selectbox(
            "Push / pull",
            options=list(PUSH_PULL_KEYS.keys()),
            index=0,
            key="push_pull",
            disabled=st.session_state.setup_locked,
        )

    with r2c3:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.toggle("Pre-soak", key="pre_soak", disabled=st.session_state.setup_locked)
            st.toggle("Stabilizer", key="stabilizer", disabled=st.session_state.setup_locked)
            
            st.markdown(
                """
                <style>
                  body { margin: 0; font-family: "Source Sans Pro", sans-serif; color: #fafafa; display: flex; align-items: center; height: 100%; background: transparent; }
                  .switch { position: relative; display: inline-block; width: 34px; height: 20px; margin-right: 10px; }
                  .switch input { opacity: 0; width: 0; height: 0; }
                  .slider { position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0; background-color: rgba(255, 255, 255, 0.2); border-radius: 20px; transition: .2s; }
                  .slider:before { position: absolute; content: ""; height: 14px; width: 14px; left: 3px; bottom: 3px; background-color: white; border-radius: 50%; transition: .2s; }
                  input:checked + .slider { background-color: #ff5252; }
                  input:checked + .slider:before { transform: translateX(14px); }
                  label { cursor: pointer; font-size: 14px; user-select: none; display: flex; align-items: center; }
                </style>
                <label>
                  <div class="switch">
                    <input type="checkbox" id="sfToggle" onclick="toggle()">
                    <span class="slider"></span>
                  </div>
                  Safelight
                </label>
                <script>
                  function toggle() {
                    const isDark = document.getElementById('sfToggle').checked;
                    window.parent.postMessage({ type: 'TOGGLE_SAFELIGHT', isDark }, '*');
                  }
                </script>
                """,
                unsafe_allow_html=True,
            )

    lock_c1, lock_c2, lock_c3 = st.columns([4, 2, 2])
    with lock_c3:
        if st.session_state.setup_locked:
            if st.button("🔓 Unlock Setup", key="unlock_setup", width="stretch"):
                st.session_state.setup_locked = False
                st.rerun()
        else:
            if st.button("🔒 Confirm & Lock Setup", key="lock_setup", type="primary", width="stretch"):
                st.session_state.setup_locked = True
                st.rerun()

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
blix_agitation_sched = selected_profile.get(
    "blix_agitation_schedule",
    {"continuous_seconds": 10, "interval_seconds": 30}
)

html_code = build_timer_html(
    enabled_steps,
    agitation_sched,
    pour_lead_in=10,
    raw_steps=raw_steps,
    sounds=load_sound_data_uris(),
    blix_agitation_schedule=blix_agitation_sched,
)
st.iframe(
    f"data:text/html;charset=utf-8,{urllib.parse.quote(html_code)}",
    height=420,
    width="stretch",
)
