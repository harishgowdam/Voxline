"use strict";
const $ = id => document.getElementById(id);
const text = $("text"), language = $("language"), voice = $("voice"), audio = $("audio");
const device = window.speechSynthesis;
const standalone = location.protocol === "file:" || document.documentElement.hasAttribute("data-preview");
const samples = {
  "en-IN": "At six in the morning, the first train rolls into Chennai Central. A tea seller calls out, the platform fills with footsteps, and the city begins to wake up.",
  "hi-IN": "सुबह के छह बजे हैं। चेन्नई सेंट्रल स्टेशन पर पहली ट्रेन आ रही है। चाय की खुशबू और यात्रियों की आवाज़ों के साथ शहर जागने लगा है।",
  "ta-IN": "காலை ஆறு மணி. சென்னை சென்ட்ரல் நிலையத்திற்கு முதல் ரயில் வருகிறது. தேநீரின் மணமும் பயணிகளின் குரல்களும் நகரத்தை எழுப்புகின்றன.",
  "es-ES": "El primer tren llega a la estación al amanecer. Huele a café recién hecho y la ciudad empieza a despertar.",
  "fr-FR": "À six heures du matin, le premier train entre en gare. Sur le quai, les voyageurs se saluent et la ville se réveille.",
  "de-DE": "Um sechs Uhr morgens fährt der erste Zug in den Bahnhof ein. Die Stadt erwacht langsam zum Leben.",
  "ja-JP": "朝の六時、最初の電車が駅に到着します。ホームに足音が響き、街がゆっくりと目を覚まします。",
  "arb": "في السادسة صباحًا يصل أول قطار إلى المحطة. تتعالى أصوات المسافرين وتبدأ المدينة في الاستيقاظ.",
  "pt-BR": "Às seis da manhã, o primeiro trem chega à estação. O cheiro de café fresco se espalha pela plataforma.",
  "it-IT": "Alle sei del mattino arriva il primo treno. La città si sveglia lentamente al profumo del caffè.",
  "cmn-CN": "清晨六点，第一班列车缓缓驶入车站。月台上传来脚步声，城市开始苏醒。",
  "ko-KR": "아침 여섯 시에 첫 기차가 역에 들어옵니다. 승강장에 발소리가 울리고 도시가 깨어납니다."
};
const labels = {
  "en-IN":"English (India)", "hi-IN":"Hindi (India)", "ta-IN":"Tamil (India)",
  "en-GB-WLS":"English (Wales)", "arb":"Arabic", "cmn-CN":"Mandarin (China)",
  "yue-CN":"Cantonese (China)", "nb-NO":"Norwegian (Norway)"
};
const display = typeof Intl.DisplayNames === "function" ?
  new Intl.DisplayNames(["en"], {type:"language", languageDisplay:"standard"}) : null;
function label(code) {
  if (labels[code]) return labels[code];
  try { return display?.of(code) || code; } catch { return code; }
}
function base(code) {
  const short = code.split("-")[0].toLowerCase();
  return ({arb:"ar",cmn:"zh"})[short] || short;
}
const sampleFor = lang => Object.keys(samples).find(key => base(key) === base(lang));
let cloud = null, mode = "device", rows = [], engine = "standard", pending = false;
let undo = null, utterance = null, audioURL = null, pristine = true, checking = false;
let awsMessage = standalone ? "Use the Python project to connect to AWS. This preview uses browser voices." :
  "Checking your AWS connection…";
let lastDeviceLang = "", lastCloudLang = "";
const size = value => Array.from(value).length;

// Draw a decorative sound wave. It never represents measured audio.
function drawRibbon() {
  for (let i = 0; i < 33; i++) {
    const points = [], t = i / 32;
    for (let x = 0; x <= 500; x += 2) {
      const u = x / 500;
      const envelope = Math.sin(Math.PI * u) ** 1.15;
      const wave = 44 * Math.sin(2 * Math.PI * (u * 2.45 - t * .49 + .17))
        + 14 * Math.sin(2 * Math.PI * (u * 4.1 + t * .16));
      const y = 66 + envelope * (wave + (t - .5) * 18);
      points.push(x + "," + y.toFixed(1));
    }
    const path = document.createElementNS("http://www.w3.org/2000/svg","path");
    path.setAttribute("d","M" + points.join(" L"));
    path.setAttribute("opacity", .72 + .25 * i / 32);
    $("strands").append(path);
  }
}

function valueBar(input) {
  input.style.setProperty("--pct", ((input.value - input.min) / (input.max - input.min) * 100 || 0) + "%");
}
function notice(message = "") {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}
function update() {
  const n = size(text.value);
  const valid = !!text.value.trim() && n <= 3000;
  $("count").textContent = n.toLocaleString("en-US") + " / 3,000";
  $("count").classList.toggle("over", n > 3000);
  $("clear").disabled = !n || pending;
  $("undoBtn").hidden = !undo;
  $("generate").disabled = pending || (!utterance && (!valid || !voice.value || (mode === "device" && !device)));
  $("generateLabel").textContent = pending ? "Generating speech…" :
    mode === "cloud" ? "Generate speech" : utterance ? "Stop speech" : "Play speech";
  $("generateIcon").setAttribute("href", mode === "cloud" ? "#wave" : utterance ? "#stop" : "#play");
  $("translateBtn").disabled = !valid || pending;
  $("rateLabel").textContent = (Number($("rate").value)/100).toFixed(2) + "×";
  valueBar($("rate"));
}
function snapshot() {
  return {text:text.value, lang:language.value, voice:voice.value, engine, pristine, mode};
}
function replaceText(value, lang, isSample = false) {
  stopDevice();
  undo = snapshot();
  text.value = value;
  pristine = isSample;
  if (lang) {
    language.value = lang;
    listVoices();
  }
  text.scrollTop = 0;
  notice();
  update();
}
$("undoBtn").onclick = () => {
  const saved = undo;
  if (!saved) return;
  stopDevice();
  text.value = saved.text;
  pristine = saved.pristine;
  if (saved.mode === mode && rows.some(row => row.language === saved.lang)) {
    language.value = saved.lang;
    engine = saved.engine;
    listVoices(saved.voice);
  }
  undo = null;
  notice();
  update();
};
$("clear").onclick = () => { replaceText(""); text.focus(); };
$("import").onclick = () => $("file").click();
$("file").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  if (!/\.txt$/i.test(file.name) || file.size > 12003) {
    return notice("Choose a UTF-8 .txt file with up to 3,000 characters.");
  }
  try {
    const value = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer()).replace(/\r\n?/g,"\n");
    if (!value.trim() || value.includes("\0") || size(value) > 3000) throw Error();
    replaceText(value);
  } catch {
    notice("Could not import the file. Use UTF-8 plain text with 1–3,000 characters.");
  }
};
text.oninput = () => {
  pristine = false;
  undo = null;
  stopDevice();
  notice();
  update();
};
$("rate").oninput = () => { stopDevice(); update(); };

function deviceRows() {
  const available = device?.getVoices() || [];
  // Some browsers expose no list but still accept the system default.
  if (!available.length) return Object.keys(samples).map(language => ({
    language: language === "arb" ? "ar" : language === "cmn-CN" ? "zh-CN" : language,
    id:"default", name:"System default", engines:[]
  }));
  return available.filter(v => v.lang).map((v,i) => ({
    language:v.lang.replaceAll("_","-"), name:v.name, id:v.voiceURI || String(i+1),
    native:v, engines:[]
  }));
}
function langs() {
  return [...new Set(rows.map(r => r.language))].sort((a,b) => label(a).localeCompare(label(b)));
}
function matchLang(request, available = langs()) {
  return available.find(code => code === request) || available.find(code => base(code) === base(request));
}
function setMode(next) {
  const previous = language.value;
  if (mode === "device") lastDeviceLang = previous;
  else lastCloudLang = previous;
  stopDevice();
  audio.pause();
  notice();
  mode = next;
  const aws = mode === "cloud";
  rows = aws ? cloud.voices : deviceRows();
  const available = langs();
  const pref = aws ? lastCloudLang : lastDeviceLang;
  language.replaceChildren(...available.map(code => new Option(label(code),code)));
  language.value = (aws && !pref && pristine && previous.startsWith("en") && available.includes("en-IN") ? "en-IN" : "") ||
    matchLang(previous, available) || matchLang(pref,available) ||
    matchLang("en-IN", available) || available[0] || "";
  $("cloudMode").setAttribute("aria-pressed", String(aws));
  $("deviceMode").setAttribute("aria-pressed", String(!aws));
  $("engineField").hidden = !aws;
  $("deviceNote").hidden = aws;
  $("translateBtn").hidden = !aws;
  $("provider").classList.toggle("connected",aws);
  $("provider").textContent = aws ? "Amazon Polly  ·  " + cloud.region : "Browser speech";
  $("privacy").textContent = aws ? "Text is sent to AWS. Usage charges may apply." :
    "Voice availability depends on your browser and device.";
  if (!aws) {
    $("deviceMessage").textContent = !device ? "Speech synthesis is unavailable. Try Chrome or Edge, or connect Amazon Polly." :
      !rows.some(r => r.native) ? "No voices listed. Playback uses the system default if available. Try Edge or Chrome for more voices." :
      "Browser voices are for playback. Use Amazon Polly for MP3 downloads.";
  }
  if (previous && base(previous) !== base(language.value) && text.value.trim()) {
    notice("The previous language is unavailable here. Check that the voice matches your text.");
  }
  listVoices();
}
function listVoices(preferred) {
  const options = rows.filter(r => r.language === language.value);
  voice.replaceChildren(...options.map(r => new Option(r.name + (r.gender ? " · " + r.gender : ""), r.id)));
  if (preferred && options.some(r => r.id === preferred)) voice.value = preferred;
  else if (mode === "cloud") voice.value = (options.find(r => r.engines.includes("standard")) || options[0]).id;
  else if (options.some(r => r.native?.default)) voice.value = options.find(r => r.native?.default).id;
  text.lang = language.value;
  setEngine(engine);
  update();
}
function chosen() {
  return rows.find(row => row.id === voice.value && row.language === language.value);
}
function setEngine(name) {
  const allowed = chosen()?.engines || [];
  engine = allowed.includes(name) ? name : allowed[0] || "standard";
  for (const id of ["standard","neural"]) {
    $(id).disabled = !allowed.includes(id);
    $(id).setAttribute("aria-pressed", String(engine === id));
  }
}
$("standard").onclick = () => setEngine("standard");
$("neural").onclick = () => setEngine("neural");
language.onchange = () => {
  stopDevice();
  notice();
  const sample = sampleFor(language.value);
  if (pristine && sample) text.value = samples[sample];
  else if (text.value.trim()) notice("The voice changed. The script stays as written. Check that its language matches the voice.");
  listVoices();
};
voice.onchange = () => { stopDevice(); setEngine(engine); update(); };
device?.addEventListener?.("voiceschanged", () => {
  if (mode !== "device" || utterance || pending) return;
  const old = voice.value;
  setMode("device");
  listVoices(old);
});
$("sampleBtn").onclick = () => {
  $("sampleList").replaceChildren();
  for (const [code,script] of Object.entries(samples)) {
    const lang = matchLang(code);
    if (!lang) continue;
    const button = document.createElement("button"), snippet = document.createElement("span");
    button.textContent = label(lang);
    snippet.dir = "auto";
    snippet.textContent = script;
    button.append(snippet);
    button.onclick = () => { $("samples").close(); replaceText(script,lang,true); };
    $("sampleList").append(button);
  }
  if (!$("sampleList").children.length) return notice("No sample matches your available voices. Type a short script instead.");
  $("samples").showModal();
};

// Only the Python server talks to AWS. No AWS tokens are accepted in this UI.
async function api(path, data) {
  let response;
  try {
    response = await fetch("/api/" + path, data ?
      {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)} : {});
  } catch {
    throw Error("Cannot reach Voxline. Start the Python server and open its local address.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw Error(detail || "The local server could not complete this request.");
  }
  return response;
}
async function connect(explicit) {
  if (checking || standalone || pending) return;
  checking = true;
  $("retry").disabled = $("cloudMode").disabled = true;
  $("connection").textContent = "Checking your AWS connection…";
  try {
    cloud = await (await api("voices")).json();
    awsMessage = "Amazon Polly is connected in " + cloud.region + ".";
    if (explicit || (pristine && !utterance && !document.querySelector("dialog[open]"))) setMode("cloud");
    if (explicit) $("guide").close();
  } catch (error) {
    awsMessage = error.message;
    if (explicit && !$("guide").open) $("guide").showModal();
  } finally {
    $("connection").textContent = awsMessage;
    checking = false;
    $("retry").disabled = $("cloudMode").disabled = false;
  }
}
$("help").onclick = () => $("guide").showModal();
$("cloudMode").onclick = () => {
  if (mode === "cloud") return;
  if (cloud) setMode("cloud");
  else $("guide").showModal();
};
$("deviceMode").onclick = () => { if (mode !== "device") setMode("device"); };
$("retry").onclick = () => connect(true);
$("retry").hidden = standalone;
$("connection").textContent = awsMessage;
document.querySelectorAll(".close").forEach(b => b.onclick = () => b.closest("dialog").close());

let translationVersion = 0;
$("translation").addEventListener("close", () => { translationVersion++; });
function resetTranslation() {
  $("translated").hidden = $("translationError").hidden = true;
  $("translateAction").textContent = "Translate with AWS";
}
$("translateBtn").onclick = () => {
  resetTranslation();
  const sources = Object.entries(cloud.sources);
  $("source").replaceChildren(...sources.map(([code,name]) => new Option(name,code)));
  const targets = langs().filter(code => rows.some(row => row.language === code && row.target));
  $("target").replaceChildren(...targets.map(code => new Option(label(code),code)));
  const source = pristine ? chosen().target : /[\u0b80-\u0bff]/.test(text.value) ? "ta" :
    /[\u0900-\u097f]/.test(text.value) ? "hi" : "en";
  $("source").value = source || "en";
  const different = targets.filter(code => base(code) !== base($("source").value));
  $("target").value = matchLang(language.value,different) || matchLang("hi-IN",different) ||
    matchLang("en-IN",different) || different[0] || "";
  $("translation").showModal();
};
$("target").onchange = $("source").onchange = resetTranslation;
$("translateAction").onclick = async () => {
  const button = $("translateAction");
  if (!$("translated").hidden) {
    replaceText($("translated").textContent,$("target").value);
    $("translation").close();
    return;
  }
  const version = ++translationVersion;
  const args = {text:text.value,source:$("source").value,language:$("target").value};
  $("translationError").hidden = true;
  button.disabled = $("target").disabled = $("source").disabled = true;
  button.textContent = "Translating…";
  try {
    const result = await (await api("translate",args)).json();
    if (version !== translationVersion || !$("translation").open || args.text !== text.value) return;
    $("translated").textContent = result.text;
    $("translated").hidden = false;
    button.textContent = "Use translation";
    if (size(result.text)>3000) {
      $("translationError").textContent = "Shorten this translation to 3,000 characters after inserting it.";
      $("translationError").hidden = false;
    }
  } catch (error) {
    if (version !== translationVersion) return;
    $("translationError").textContent = error.message;
    $("translationError").hidden = false;
    button.textContent = "Translate with AWS";
  } finally {
    button.disabled = $("target").disabled = $("source").disabled = false;
  }
};

// Browser speech cannot be exported as a Polly MP3. Let users stop it immediately.
function stopDevice() {
  if (!utterance) return;
  utterance = null;
  device.cancel();
  update();
}
function playDevice() {
  if (utterance) return stopDevice();
  audio.pause();
  notice();
  const u = new SpeechSynthesisUtterance(text.value.trim());
  u.lang = language.value;
  if (chosen().native) u.voice = chosen().native;
  u.rate = Number($("rate").value)/100;
  u.onend = u.onerror = event => {
    if (utterance !== u) return;
    utterance = null;
    if (event.error) notice("Your browser couldn't play that voice. Try another voice, install a language pack or connect Amazon Polly.");
    update();
  };
  utterance = u;
  try { device.speak(u); }
  catch { utterance = null; notice("Speech is unavailable in this browser. Try another browser or Amazon Polly."); }
  update();
}
function busy(value) {
  pending = value;
  text.readOnly = value;
  $("retry").disabled = value;
  for (const id of ["deviceMode","cloudMode","import","undoBtn","sampleBtn","language","voice","rate","standard","neural"]) {
    $(id).disabled = value;
  }
  if (!value) setEngine(engine);
  update();
}
async function playAudio() {
  stopDevice();
  if (audio.ended) audio.currentTime = 0;
  try { await audio.play(); }
  catch { notice("MP3 ready. Press play or download the file to listen."); }
}
async function generate() {
  if (pending) return;
  if (mode === "device") return playDevice();
  notice();
  audio.pause();
  const args = {text:text.value,voice:voice.value,language:language.value,engine,rate:Number($("rate").value)};
  busy(true);
  try {
    const blob = await (await api("speech", args)).blob();
    if (!blob.size || !blob.type.includes("audio/mpeg")) throw Error("No MP3 received. Check the server and try again.");
    if (audioURL) URL.revokeObjectURL(audioURL);
    audioURL = URL.createObjectURL(blob);
    audio.src = $("download").href = audioURL;
    $("download").download = "Voxline-" + args.language + "-" + args.voice + ".mp3";
    $("trackName").textContent = args.text.trim().split("\n")[0];
    $("trackMeta").textContent = [chosen().name, label(args.language), args.engine, $("rateLabel").textContent].join(" · ");
    $("player").hidden = false;
    $("player").scrollIntoView({block:"nearest",behavior:"smooth"});
    await playAudio();
  } catch (error) { notice(error.message); }
  finally { busy(false); }
}
$("generate").onclick = generate;
$("playBtn").onclick = () => audio.paused ? playAudio() : audio.pause();
function formatTime(seconds) {
  if (!Number.isFinite(seconds)) return "0:00";
  return Math.floor(seconds/60) + ":" + String(Math.floor(seconds%60)).padStart(2,"0");
}
function progress() {
  $("elapsed").textContent = formatTime(audio.currentTime);
  $("duration").textContent = formatTime(audio.duration);
  $("seek").value = (audio.currentTime/audio.duration * 100) || 0;
  valueBar($("seek"));
  $("playerIcon").setAttribute("href", audio.paused ? "#play" : "#pause");
  $("playBtn").setAttribute("aria-label", audio.paused ? "Play MP3" : "Pause MP3");
}
for (const type of ["play","pause","ended","timeupdate","loadedmetadata","durationchange"]) {
  audio.addEventListener(type,progress);
}
$("seek").oninput = () => {
  if (Number.isFinite(audio.duration)) audio.currentTime = Number($("seek").value) * audio.duration / 100;
  valueBar($("seek"));
};
window.addEventListener("pagehide", e => {
  stopDevice();
  if (audioURL && !e.persisted) URL.revokeObjectURL(audioURL);
});

drawRibbon();
text.value = samples["en-IN"];
setMode("device");
if (!standalone) connect(false);
