const fresh = {
  time: "call",
  witness: "off",
  noted: false,
  corrected: false,
  ramp: "unknown",
  email: ["Not checked yet"],
  reply: ["Not done yet"],
};

// Lines are [speaker, words, options]. `set` updates the notes as the line is spoken,
// `say` replaces the words for speech, and `from` replays a beat from the end of another.
const beats = {
  call: {
    lines: [
      ["Company", "Hi, how can I help with Saturday's booking?"],
      ["Asha", "Before we start, can I add an AI to note what's promised?"],
      ["Company", "Sure, go ahead."],
      [null, "Asha dials the witness, says it may call her back, and merges the calls."],
    ],
    choices: [["“Introduce yourself”", "introduce"]],
  },
  introduce: {
    from: "call",
    lines: [
      ["Asha", "Introduce yourself.", { wake: true }],
      ["Witness", "Hello. I'm an AI assistant, added to this call to note what's promised. I'm not recording audio. If you'd rather I left, just say so.", { set: { witness: "listening" } }],
      ["Asha", "The ride is for Saturday morning. How will I know it's the right van?"],
      ["Company", "We'll email you by noon tomorrow, showing that a van with a ramp is assigned. To keep the ride, reply yes by four. Your reference is 4729.", {
        say: "We'll email you by noon tomorrow, showing that a van with a ramp is assigned. To keep the ride, reply yes by four. Your reference is four, seven, two, nine.",
        set: { noted: true },
      }],
    ],
    choices: [["“What did you get?”", "recap"], ["The company objects to the AI", "object", true]],
  },
  object: {
    lines: [
      ["Company", "Actually, I'd rather not have an AI on this call."],
      ["Witness", "Of course. I'm leaving now, and my notes are deleted.", { set: { witness: "left", noted: false } }],
      [null, "The witness hangs up. Asha and the company are still talking."],
    ],
    choices: [["Go back and let it stay", "introduce"]],
  },
  recap: {
    lines: [
      ["Asha", "What did you get?", { wake: true }],
      ["Witness", "I heard you'll get an email by noon Friday, showing a van with a ramp is assigned. To keep the ride, reply yes by four that afternoon. Reference four, seven, two, nine."],
      ["Company", "Sorry, it ends in nine two. Four, seven, nine, two."],
      ["Witness", "Changed. The reference is four, seven, nine, two.", { set: { corrected: true } }],
    ],
    choices: [["Skip to Friday, 1 pm", "ring"]],
  },
  ring: {
    lines: [[null, "Friday, 1 pm. The email was due an hour ago. Asha's phone rings.", { set: { time: "check", witness: "ringing" } }]],
    choices: [["Answer the phone", "check"]],
  },
  check: {
    lines: [
      ["Witness", "Hi, it's your AI call witness. You asked me to check on something due today. Is now a good time?", { set: { witness: "listening" } }],
      ["Asha", "Yes, go on."],
      ["Witness", "Does the email say a van with a ramp was assigned?"],
    ],
    choices: [["“It just says ‘ride booked’”", "missing"], ["“Yes, it does”", "kept"]],
  },
  missing: {
    from: "check",
    lines: [
      ["Asha", "The email came, but it just says “ride booked”.", { set: { ramp: "missing", email: ["Email came, ramp not mentioned", "open"] } }],
      ["Witness", "So the vehicle type is still missing. I heard the reply deadline was four this afternoon. Would you like the details for your call?", { set: { reply: ["Three hours left", "open"] } }],
      ["Asha", "Yes please."],
      ["Witness", "On Thursday, I heard you'd get an email by noon Friday, showing a van with a ramp was assigned. The reference is four, seven, nine, two."],
      [null, "Asha knows what to ask for, and there's still time to ask.", { set: { witness: "off" } }],
    ],
    choices: [["Try the other answer", "kept"]],
  },
  kept: {
    from: "check",
    lines: [
      ["Asha", "Yes, it does. And I've replied yes.", { set: { ramp: "kept", email: ["Received, ramp confirmed", "kept"], reply: ["Done", "kept"] } }],
      ["Witness", "Thanks. I've marked the email as received and your reply as sent."],
      [null, "That promise is closed. Asha can get back to the wedding.", { set: { witness: "off" } }],
    ],
    choices: [["Try the other answer", "missing"]],
  },
};

const statusText = {
  off: "Not on the call",
  listening: "Listening, and staying quiet",
  speaking: "Speaking",
  ringing: "Calling Asha",
  left: "Left the call",
};

const emptyText = {
  listening: "No promises yet.",
  left: "Its notes are deleted.",
};

const $ = selector => document.querySelector(selector);
const log = $("#log");
const notes = $("#notes");
const choices = $("#choices");
const sound = $("#sound");
const restart = $("#restart");
const speech = window.speechSynthesis;

let state = { ...fresh };
let run = 0;
let skipping = false;
let finishLine = () => {};
let voices = [];
const saved = {};

function render(speaking = false) {
  const witness = speaking ? "speaking" : state.witness;
  $("#status").dataset.state = witness;
  $("#status-text").textContent = statusText[witness];
  $("#empty").hidden = state.noted;
  $("#empty").textContent = emptyText[state.witness] ?? "It keeps nothing until it has introduced itself.";
  $("#filled").hidden = !state.noted;
  $("#old-ref").hidden = !state.corrected;
  $("#ref").textContent = state.corrected ? "4792" : "4729";
  notes.dataset.ramp = state.ramp;
  for (const key of ["email", "reply"]) {
    const [text, tone = ""] = state[key];
    const result = $(`#${key}-result`);
    result.textContent = text;
    result.dataset.tone = tone;
  }
  document.querySelectorAll("#days li").forEach(item => {
    if (item.dataset.time === state.time) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
}

function addLine(who, text, wake) {
  const line = document.createElement("p");
  if (who) {
    line.className = who === "Witness" ? "line witness" : "line";
    const name = document.createElement("b");
    name.textContent = who;
    const words = document.createElement("span");
    if (wake) {
      const phrase = document.createElement("i");
      phrase.textContent = "(says the wake phrase) ";
      words.append(phrase);
    }
    words.append(text);
    line.append(name, words);
  } else {
    line.className = "moment";
    line.textContent = text;
  }
  log.append(line);
  log.scrollTop = log.scrollHeight;
}

function hold(who, text) {
  const words = text.split(" ").length;
  return new Promise(resolve => {
    let timer;
    const finish = () => {
      clearTimeout(timer);
      resolve();
    };
    finishLine = finish;
    if (who && sound.checked && voices.length) {
      const utterance = new SpeechSynthesisUtterance(text);
      const order = ["Witness", "Asha", "Company"].indexOf(who);
      utterance.voice = voices[order % voices.length];
      utterance.lang = utterance.voice.lang;
      utterance.pitch = [1, 1.15, 0.85][order];
      utterance.onend = finish;
      utterance.onerror = finish;
      speech.speak(utterance);
      // Some browsers never report the end of an utterance.
      timer = setTimeout(finish, 4000 + words * 650);
    } else {
      timer = setTimeout(finish, 500 + words * 190);
    }
  });
}

function stop() {
  run += 1;
  speech?.cancel();
  finishLine();
}

function showButtons(items) {
  const hadFocus = choices.contains(document.activeElement);
  choices.replaceChildren(...items.map(([label, action, quiet]) => {
    const button = document.createElement("button");
    button.className = quiet ? "button quiet" : "button";
    button.textContent = label;
    button.addEventListener("click", action);
    return button;
  }));
  if (hadFocus) choices.firstElementChild.focus({ preventScroll: true });
}

function rewind(key) {
  while (log.childElementCount > saved[key].lines) log.lastElementChild.remove();
  state = { ...saved[key].state };
}

function skip() {
  skipping = true;
  speech?.cancel();
  finishLine();
}

async function play(key) {
  stop();
  const mine = run;
  const beat = beats[key];
  if (beat.from) rewind(beat.from);
  skipping = false;
  restart.hidden = false;
  showButtons([["Skip ahead", skip, true]]);

  for (const [who, text, { set, say, wake } = {}] of beat.lines) {
    addLine(who, text, wake);
    Object.assign(state, set);
    render(who === "Witness");
    if (!skipping) await hold(who, say ?? text);
    if (mine !== run) return;
  }

  render();
  saved[key] = { lines: log.childElementCount, state: { ...state } };
  showButtons(beat.choices.map(([label, next, quiet]) => [label, () => play(next), quiet]));
}

function begin() {
  stop();
  log.replaceChildren();
  state = { ...fresh };
  play("call");
}

function loadVoices() {
  // Local voices only: remote ones would send the script to a speech service.
  voices = speech.getVoices().filter(voice => voice.localService && voice.lang.startsWith("en"));
  $("#sound-control").hidden = voices.length === 0;
}

$("#start").addEventListener("click", begin);
document.querySelectorAll("[data-demo]").forEach(link => link.addEventListener("click", begin));
restart.addEventListener("click", begin);
sound.addEventListener("change", () => {
  if (!sound.checked) speech.cancel();
});
if (speech) {
  loadVoices();
  speech.addEventListener?.("voiceschanged", loadVoices);
  window.addEventListener("pagehide", () => speech.cancel());
}
render();
