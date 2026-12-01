"use strict";

const landing = document.querySelector("#landing");
const session = document.querySelector("#session");
const sessionRoot = document.querySelector("#session-root");
const createForm = document.querySelector("#create-form");
const joinForm = document.querySelector("#join-form");
const createRealNameField = createForm.querySelector("[data-love-real-name]");
const demoOpen = document.querySelector("#demo-open");
const demoDialog = document.querySelector("#demo-dialog");
const demoForm = document.querySelector("#demo-form");
const toast = document.querySelector("#toast");
const dialog = document.querySelector("#dialog");
const dialogForm = document.querySelector("#dialog-form");
const tokenKey = "noljago-session";
const roomViewKey = "noljago-room-view";
const modes = { manitto: "일일 마니또", love: "러브 헬퍼" };
const phases = { lobby: "입장 중", active: "활동 중", closed: "활동 마감", revealed: "결과 공개" };
const stages = {
  manitto: ["미션", "칭찬 쪽지", "익명 질문·답장", "내 마니또 추리", "정체 공개"],
  love: ["쪽지", "익명 대화", "최종 선택"],
};
const maxMissionChoices = 20;

let token = savedToken();
let room = null;
let displayedState = "";
let pendingAction = false;
let currentRefresh = null;
let toastTimer;
let dialogAction;
let missionOpened = false;
let activeThreadId = "";
let recommendedMissions = [];
let recommendedQuestions = [];
let missionChoices = null;
let connectionIssue = false;
let composing = false;
let playerStage = 0;
let manittoGuess = "";
let managingRoom = false;
let matchCelebrated = false;
const drafts = new Map();

function savedToken() {
  try {
    return sessionStorage.getItem(tokenKey) || "";
  } catch {
    return "";
  }
}

function setToken(value) {
  token = value;
  try {
    if (value) sessionStorage.setItem(tokenKey, value);
    else sessionStorage.removeItem(tokenKey);
  } catch {
    // 저장이 제한된 브라우저에서는 현재 탭을 열어 둔 동안만 참여할 수 있어요.
  }
}

function restoreRoomView(state) {
  let saved;
  try {
    saved = JSON.parse(sessionStorage.getItem(roomViewKey));
  } catch {
    // 저장이 제한되었으면 기본 화면을 사용해요.
  }
  if (saved?.code === state.code && saved?.player === state.me?.id) {
    if (Number.isInteger(saved.stage) && saved.stage >= 0 && saved.stage < stages[state.mode].length) {
      playerStage = saved.stage;
    }
    managingRoom = saved.managing === true;
    matchCelebrated = saved.celebrated === true;
    missionOpened = saved.missionOpened === true;
    activeThreadId = typeof saved.thread === "string" ? saved.thread : "";
    manittoGuess = typeof saved.manittoGuess === "string" ? saved.manittoGuess : "";
  } else {
    saved = null;
  }
  if (state.phase === "revealed" && saved?.phase !== "revealed") {
    playerStage = stages[state.mode].length - 1;
  }
}

function saveRoomView() {
  try {
    sessionStorage.setItem(roomViewKey, JSON.stringify({
      code: room.code,
      player: room.me?.id,
      phase: room.phase,
      stage: playerStage,
      managing: managingRoom,
      celebrated: matchCelebrated,
      missionOpened,
      thread: activeThreadId,
      manittoGuess,
    }));
  } catch {
    // 저장이 제한되면 새로고침할 때만 화면 위치가 초기화돼요.
  }
}

function safe(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function valueOf(key, fallback = "") {
  return drafts.get(key) ?? fallback;
}

function badge(text, style = "") {
  return `<span class="badge ${style}">${safe(text)}</span>`;
}

function panel(title, icon, contents, extraClass = "") {
  return `<section class="panel ${extraClass}">
    <header class="panel-head"><span class="panel-icon" aria-hidden="true">${icon}</span><h2>${title}</h2></header>
    <div class="panel-body">${contents}</div>
  </section>`;
}

function notice(text) {
  return `<p class="notice">${safe(text)}</p>`;
}

function emptyState(text) {
  return `<p class="empty-state">${safe(text)}</p>`;
}

function control(action, label, style = "primary", disabled = false) {
  return `<button class="button button-${style}" type="button" data-command="${action}" ${disabled ? "disabled" : ""}>${label}</button>`;
}

function field(key, label, placeholder, initial = "") {
  return `<label class="field" for="${safe(key)}"><span>${label}</span>
    <textarea id="${safe(key)}" name="text" data-draft="${safe(key)}" rows="3" maxlength="280" placeholder="${safe(placeholder)}" required>\n${safe(valueOf(key, initial))}</textarea>
  </label>`;
}

function submit(label, style = "primary") {
  return `<button class="button button-${style}" type="submit">${label}</button>`;
}

function roster(people, me) {
  if (!people.length) return emptyState("아직 들어온 참가자가 없어요.");
  return `<ul class="people-grid">${people.map((person) => `<li class="person">
    <span class="person-avatar" aria-hidden="true">${safe(Array.from(person.nickname)[0])}</span>
    <span>${safe(person.nickname)}</span>${person.id === me?.id ? badge("나") : ""}
  </li>`).join("")}</ul>`;
}

function countdown() {
  return `<div class="countdown"><span>남은 시간</span><strong data-timer role="timer" aria-live="off">--:--</strong></div>`;
}

function updateCountdown() {
  const timer = sessionRoot.querySelector("[data-timer]");
  if (!timer || !room?.deadline) return;
  const seconds = Math.max(0, Math.ceil((room.deadline - Date.now()) / 1000));
  const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
  const remainder = String(seconds % 60).padStart(2, "0");
  const timeText = `${minutes}:${remainder}`;
  if (timer.textContent !== timeText) timer.textContent = timeText;
}

function demoGuide() {
  if (room.phase === "revealed") {
    return `<section class="demo-guide" aria-label="혼자 체험 안내">
      <div class="demo-guide-copy"><h2>체험이 끝났어요</h2><p>아래에서 결과를 확인할 수 있어요.</p></div>
      <div class="demo-actions">${control("demo_end", "처음으로 돌아가기", "dark")}</div>
    </section>`;
  }
  const activeGuide = room.mode === "manitto"
    ? "비밀 미션을 열고 칭찬 쪽지를 보내면 익명 질문 화면으로 넘어갈 수 있어요."
    : "첫인상 쪽지를 보내고, 가상 참가자가 보낸 익명 쪽지에 답장해 보세요.";
  const active = room.phase === "active";
  return `<section class="demo-guide" aria-label="혼자 체험 안내">
    <div class="demo-guide-copy"><h2>가상 참가자와 체험 중</h2>
      <p>${active ? activeGuide : "활동 시간이 끝났어요. 결과를 바로 확인할 수 있어요."}</p>
    </div>
    <div class="demo-actions">
      ${control("demo_finish", active ? "마감하고 결과 보기" : "결과 보기", "dark")}
      ${control("demo_end", "체험 나가기", "ghost")}
    </div>
  </section>`;
}

function isManagementView() {
  return room.role === "host" && (room.phase === "lobby" || managingRoom);
}

function hostViewSwitch() {
  if (room.role !== "host" || room.phase === "lobby") return "";
  return `<nav class="host-view-switch" aria-label="방장 화면 선택">
    <button class="button button-ghost" type="button" data-command="host-play" aria-pressed="${!managingRoom}">참가 화면</button>
    <button class="button button-ghost" type="button" data-command="host-manage" aria-pressed="${managingRoom}">방 관리</button>
  </nav>`;
}

function workspace(main, aside = "") {
  const person = room.me?.realName
    ? `${room.me.realName} (${room.me.nickname})`
    : room.me?.nickname ?? "방장";
  const hostLabel = room.role === "host" ? `<span>${isManagementView() ? "방 관리" : "방장으로 참여 중"}</span>` : "";
  const trial = room.demo ? badge("혼자 체험", "badge-demo") : "";
  const roomCode = room.demo ? "" : `<span>방 코드 <strong>${safe(room.code)}</strong></span>`;
  const target = room.mode === "manitto" ? room.manitto?.target : null;
  const manittoTarget = target ? (target.realName ? `${target.realName} (${target.nickname})` : target.nickname) : "";
  const identity = manittoTarget ? `${person} → ${manittoTarget}` : person;
  return `<div class="workspace-top">
    <div class="workspace-heading">
      <div class="workspace-kicker">${badge(modes[room.mode], `badge-${room.mode}`)} ${badge(phases[room.phase], `badge-${room.phase}`)} ${trial}</div>
      <h1>${safe(room.title)}</h1>
      <p class="workspace-meta"><span>${safe(identity)}</span>${hostLabel}${roomCode}</p>
    </div>
    ${room.phase === "active" ? countdown() : ""}
  </div>
  ${hostViewSwitch()}
  ${room.demo ? demoGuide() : ""}
  ${aside ? `<div class="workspace-grid"><div class="workspace-main stack">${main}</div><aside class="workspace-aside stack">${aside}</aside></div>` : main}`;
}

function canGoToStage(index) {
  return index >= 0 && index < stages[room.mode].length;
}

function stageWorkspace(contents) {
  const labels = stages[room.mode];
  const markers = labels.map((label, index) => `<li><button class="stage-item${index < playerStage ? " stage-complete" : ""}" type="button"
    data-command="stage-go" data-stage="${index}" aria-label="${index + 1}단계: ${label}"${index === playerStage ? ' aria-current="step"' : ""}>
    <span class="stage-number" aria-hidden="true">${index + 1}</span><span class="stage-label">${label}</span>
  </button></li>`).join("");
  const hasNext = playerStage < labels.length - 1;
  const nextDisabled = !canGoToStage(playerStage + 1);
  const previous = playerStage > 0 ? control("stage-prev", "이전", "ghost") : "";
  const next = hasNext ? control("stage-next", "다음", "primary", nextDisabled) : "";
  const hint = hasNext && nextDisabled ? `<p class="stage-action-hint">쪽지를 보내면 다음 화면으로 갈 수 있어요.</p>` : "";
  const actions = `<div class="stage-actions">${previous}${hint}${next}</div>`;
  return workspace(`<div class="stage-layout">
    <nav class="stage-path" aria-label="게임 진행 단계"><ol class="stage-list${labels.length === 5 ? " stage-list-5" : ""}">${markers}</ol></nav>
    <section class="stage-body stack" aria-labelledby="stage-heading">
      <h2 class="stage-heading" id="stage-heading" tabindex="-1">${labels[playerStage]}</h2>
      ${contents}
    </section>
    ${actions}
    ${participantExit()}
  </div>`);
}

function invitePanel() {
  const url = room.joinUrl || `${location.origin}/?code=${encodeURIComponent(room.code)}`;
  return panel("참가자 초대", "✉", `<div class="invite-card">
    <div><p class="field-hint">참가자가 입력할 입장 코드</p><strong class="invite-code">${safe(room.code)}</strong></div>
    <div class="qr-frame"><img src="/api/qr?code=${encodeURIComponent(room.code)}" alt="참가자 입장 QR 코드" width="128" height="128">
      <p class="qr-fallback" hidden>입장 코드를 공유해 주세요.</p>
    </div>
  </div>
  <div class="form-row invite-link"><label class="field" for="invite-url"><span>입장 링크</span><input readonly id="invite-url" value="${safe(url)}"></label>
    ${control("copy", "링크 복사", "dark")}
  </div>`, "invite-panel");
}

function setupMissions() {
  const base = room.missions ?? [];
  const allMissions = [...new Set([...recommendedMissions, ...base])];
  if (missionChoices === null) missionChoices = new Set(base);
  const choices = allMissions.map((mission, index) => `<label class="mission-check" for="mission-choice-${index}">
    <input type="checkbox" id="mission-choice-${index}" data-mission value="${safe(mission)}" ${missionChoices.has(mission) ? "checked" : ""}>
    <span>${safe(mission)} ${recommendedMissions.includes(mission) && !base.includes(mission) ? badge("추천") : ""}</span>
  </label>`).join("");

  return panel("비밀 미션 고르기", "✦", `<div class="stack mission-picker">
    <p class="field-hint">선택한 미션 중 하나를 참가자마다 무작위로 배정해요.</p>
    ${choices || emptyState("행사에 맞는 미션을 추천받아 보세요.")}
  </div>`);
}

function recommendationPanel() {
  const recommendLabel = room.mode === "manitto" ? "미션과 질문 추천받기" : "대화 질문 추천받기";
  const questions = recommendedQuestions.map((question) => `<li>${safe(question)}</li>`).join("");
  const questionList = questions ? `<div class="stack recommendation-results"><h3>대화를 여는 질문 예시</h3><ul class="recommendation-questions">${questions}</ul></div>` : "";
  return panel("행사에 맞는 콘텐츠 추천", "✦", `<div class="stack">
    <form class="stack recommend-form" data-action="recommend">
      <div class="form-row">
        <label class="field" for="event-type"><span>행사 유형</span><input name="type" data-draft="event-type" id="event-type" value="${safe(valueOf("event-type"))}" placeholder="예: 동아리, 워크숍" maxlength="40"></label>
        <label class="field" for="event-mood"><span>분위기</span><input name="mood" data-draft="event-mood" id="event-mood" value="${safe(valueOf("event-mood"))}" placeholder="예: 차분하게, 활기차게" maxlength="40"></label>
      </div>
      ${submit(recommendLabel, "ghost")}
    </form>
    ${questionList}
  </div>`);
}

function hostView() {
  const people = room.participants ?? [];
  const peoplePanel = panel("참가자", "☻", `<div class="stack">${badge(`${people.length}명 입장`)}${roster(people, room.me)}</div>`);
  const endPanel = panel("방 관리", "◈", `<div class="stack"><p class="field-hint">방을 종료하면 이번 행사의 기록이 모두 삭제돼요.</p>${control("end", "방 종료하기", "ghost")}</div>`);
  if (room.phase === "lobby") {
    const missionPanel = room.mode === "manitto" ? setupMissions() : "";
    const canStart = people.length >= 2 && (room.mode === "love" || missionChoices.size > 0);
    const guide = people.length < 2 ? "방장도 게임에 참여해요. 한 명만 더 입장하면 시작할 수 있어요." : "방장도 함께 플레이해요. 시작하면 입장이 마감돼요.";
    const agreement = room.mode === "love" ? `<p class="field-hint">시작 전에 참가자들이 익명 대화 활동에 동의했는지 확인해 주세요.</p>` : "";
    const startPanel = panel("활동 시작", "▶", `<div class="stack start-controls"><p>${safe(guide)}</p>${agreement}
      <p class="field-hint">활동 시간 ${safe(room.duration)}분</p>${control("start", "게임 시작하기", "primary", !canStart)}</div>`);
    return workspace(invitePanel() + missionPanel + recommendationPanel(), peoplePanel + startPanel + endPanel);
  }

  let description;
  let buttons = "";
  if (room.phase === "active") {
    description = "설정한 시간이 지나면 활동이 자동으로 마감돼요.";
    buttons = control("close", "지금 마감하기", "dark") + control("extend", "5분 연장", "ghost");
  } else if (room.phase === "closed") {
    description = room.mode === "manitto" ? "결과를 공개하면 참가자가 자신의 마니또와 비밀 미션을 확인해요." : "결과를 공개하면 서로를 선택한 두 사람만 상대의 정체를 확인해요.";
    buttons = control("reveal", "결과 공개하기");
  } else {
    description = "참가자가 각자의 화면에서 결과를 확인할 수 있어요.";
  }
  const status = room.mode === "manitto" && Number.isInteger(room.progress?.notes)
    ? `<div class="progress-stat">${badge(`칭찬 쪽지 ${room.progress.notes} / ${people.length}`)}</div>` : "";
  const progressPanel = panel("활동 진행", "◷", `<div class="stack">
    ${status}<p>${safe(description)}</p>${buttons ? `<div class="form-row action-row">${buttons}</div>` : ""}
  </div>`);
  return workspace(progressPanel, peoplePanel + endPanel);
}

function participantExit() {
  const canLeave = room.role === "participant" && !room.demo && (room.phase === "lobby" || room.phase === "revealed");
  return canLeave ? `<div class="participant-exit">${control("leave", "방 나가기", "ghost")}</div>` : "";
}

function participantLobby() {
  const people = room.participants ?? [];
  const consent = room.mode === "love" ? `<p class="field-hint">러브 헬퍼는 자발적으로 참여하는 활동이에요. 원하지 않으면 시작 전에 방에서 나갈 수 있어요.</p>` : "";
  const waiting = panel("입장했어요!", "✦", `<div class="waiting-state stack">
    <p><strong>${safe(room.me.nickname)}</strong> 님, ${safe(modes[room.mode])}에 오신 걸 환영해요.</p>
    ${notice("진행자가 게임을 시작하면 이 화면이 자동으로 바뀌어요.")}
    ${consent}
  </div>`);
  const peoplePanel = panel("참가자", "☻", `<div class="stack">${badge(`${people.length}명 입장`)}${roster(people, room.me)}</div>`);
  return workspace(waiting, peoplePanel + participantExit());
}

function missionCard(game) {
  const showMission = missionOpened || room.phase === "revealed";
  const mission = showMission ? `<div class="mission-ticket"><span>비밀 미션</span><strong>${safe(game.mission)}</strong></div>`
    : `<button class="mission-cover" type="button" data-command="mission"><span aria-hidden="true">✦</span>비밀 미션 카드 뒤집기</button>`;
  const targetName = game.target.realName ? `${game.target.realName} (${game.target.nickname})` : game.target.nickname;
  return panel("나의 담당 상대", "★", `<div class="stack"><div class="mission-target"><span>내가 챙길 상대</span><strong>${safe(targetName)}</strong></div>${mission}</div>`);
}

function notePanel(game, active) {
  const note = game.sentNote ? `<div class="message message-mine"><span>보낸 칭찬 쪽지</span><p>${safe(game.sentNote)}</p></div>`
    : active ? `<form class="stack" data-action="note">${field("praise-note", "칭찬 쪽지", "오늘 기억에 남은 좋은 순간을 적어 보세요.")}${submit("칭찬 쪽지 보내기")}</form>`
    : emptyState("보낸 칭찬 쪽지가 없어요.");
  const targetName = game.target.realName ? `${game.target.realName} (${game.target.nickname})` : game.target.nickname;
  return panel("상대에게 쪽지 보내기", "✎", `<div class="stack"><p class="field-hint"><strong>${safe(targetName)}</strong> 님에게 익명으로 칭찬을 전해요.</p>${note}</div>`);
}

function questionsPanel(game, active) {
  const questions = game.asked.map((entry) => `<li class="answer-item">
    <p><strong>내 질문</strong> ${safe(entry.text)}</p><p><strong>답장</strong> ${entry.answer ? safe(entry.answer) : "아직 답장이 없어요."}</p>
  </li>`).join("");
  const form = active && game.asked.length < 2 ? `<form class="stack" data-action="question">
    ${field("manitto-question", "보낼 질문", "나를 챙겨준 사람에게 어떤 점이 궁금한가요?")}${submit("질문 보내기", "dark")}
  </form>` : "";
  const list = questions ? `<ul class="answer-list">${questions}</ul>` : active ? "" : emptyState("보낸 질문이 없어요.");
  return panel("내 마니또에게 질문하기", "?", `<div class="stack"><div>${badge(`질문 ${game.asked.length} / 2`)}</div>${list}${form}</div>`);
}

function manittoReceivedNote(game) {
  const note = game.receivedNote ? `<div class="message"><span>내 마니또가 보낸 칭찬 쪽지</span><p>${safe(game.receivedNote)}</p></div>`
    : emptyState("도착한 칭찬 쪽지가 없어요.");
  return panel("받은 칭찬 쪽지", "✉", note);
}

function manittoIncomingQuestions(game, active) {
  const questions = game.incomingQuestions.map((entry) => {
    const form = active && !entry.answer ? `<form class="stack" data-action="answer" data-question-id="${safe(entry.id)}">
      ${field(`answer-${entry.id}`, "보낼 답장", "정체가 드러나지 않도록 답장해 보세요.")}${submit("답장 보내기", "dark")}
    </form>` : "";
    return `<li class="answer-item"><p><strong>받은 질문</strong> ${safe(entry.text)}</p>
      ${entry.answer ? `<p><strong>내 답장</strong> ${safe(entry.answer)}</p>` : form}
    </li>`;
  }).join("");
  return panel("담당 상대에게 받은 질문", "✉",
    questions ? `<ul class="answer-list">${questions}</ul>` : emptyState("아직 도착한 질문이 없어요."));
}

function manittoGuessPanel() {
  const candidates = room.manitto?.guessCandidates ?? [];
  const selected = candidates.find((person) => person.id === manittoGuess);
  const choices = candidates.map((person) => `<button class="guess-choice${person.id === manittoGuess ? " is-selected" : ""}"
    type="button" data-command="guess-player" data-player-id="${safe(person.id)}" aria-pressed="${person.id === manittoGuess}">${safe(person.nickname)}</button>`).join("");
  return panel("내 마니또 추리", "?", `<div class="stack">
    <p class="field-hint">미션과 쪽지, 익명 질문과 답장을 떠올리며 나를 챙겨 준 사람을 골라 보세요. 선택은 나에게만 보여요.</p>
    <div class="guess-choices" role="group" aria-label="마니또 추측 선택지">${choices || emptyState("선택할 참가자가 없어요.")}</div>
    ${selected ? `<p class="field-hint">내 추측: <strong>${safe(selected.nickname)}</strong> · 정체 공개 전까지 바꿀 수 있어요.</p>` : ""}
  </div>`);
}

function revealManitto(game) {
  if (!game.reveal) return "";
  const { sender, mission, note } = game.reveal;
  return panel("마니또 정체 공개", "★", `<div class="reveal-content stack">
    <p>오늘 나를 챙겨준 마니또는</p><strong class="reveal-name">${safe(sender.nickname)}</strong>
    <div class="message"><span>마니또의 비밀 미션</span><p>${safe(mission)}</p></div>
    ${note ? `<div class="message"><span>마니또의 칭찬 쪽지</span><p>${safe(note)}</p></div>` : emptyState("공개할 칭찬 쪽지가 없어요.")}
  </div>`, "reveal-card");
}

function manittoView() {
  const game = room.manitto;
  if (!game) return workspace(panel("활동 준비 중", "◷", notice("게임 정보를 불러오고 있어요.")));
  const active = room.phase === "active";
  if (playerStage === 0) return stageWorkspace(missionCard(game));
  if (playerStage === 1) return stageWorkspace(notePanel(game, active) + manittoReceivedNote(game));
  if (playerStage === 2) return stageWorkspace(questionsPanel(game, active) + manittoIncomingQuestions(game, active));
  if (playerStage === 3) return stageWorkspace(manittoGuessPanel());
  const wait = room.demo ? "체험을 마감하면 나를 챙겨 준 마니또를 확인할 수 있어요."
    : "방장이 결과를 공개하면 나를 챙겨 준 마니또를 확인할 수 있어요.";
  return stageWorkspace(revealManitto(game) || panel("마니또 정체 공개", "★", notice(wait)));
}

function impressionPanel(game, active) {
  let contents;
  if (game.sent) {
    contents = notice(active
      ? "첫인상 쪽지를 보냈어요. 다음을 눌러 익명 대화 화면으로 이동해요."
      : "첫인상 쪽지를 보냈어요.");
  } else if (!active) {
    contents = emptyState("첫인상 쪽지 보내기가 마감됐어요.");
  } else {
    const people = (room.participants ?? []).filter((person) => person.id !== room.me.id);
    const options = people.map((person) => {
      const id = `impression-recipient-${person.id}`;
      return `<label class="recipient-choice" for="${safe(id)}">
        <input id="${safe(id)}" type="radio" name="recipientId" data-draft="impression-recipient" value="${safe(person.id)}" ${valueOf("impression-recipient") === person.id ? "checked" : ""} required>
        <span>${safe(person.realName || person.nickname)}</span>
      </label>`;
    }).join("");
    contents = `<form class="stack" data-action="impression">
      <p class="field-hint">마음에 드는 한 사람에게만 보낼 수 있어요. 상대에게는 익명 별칭이 보여요.</p>
      <fieldset class="recipient-options"><legend>받는 사람</legend><div class="recipient-choice-grid">${options || emptyState("선택할 참가자가 없어요.")}</div></fieldset>
      ${field("impression-text", "첫인상 쪽지", "처음 만났을 때 기억에 남은 점을 전해 보세요.")}${submit("첫인상 쪽지 보내기")}
    </form>`;
  }
  return panel("첫인상 쪽지", "♡", contents);
}

function conversationPanel(game, active) {
  if (!game.threads.length) return panel("쪽지함과 익명 대화", "✉", emptyState("아직 주고받은 쪽지가 없어요."));
  const focused = game.threads.find((thread) => thread.id === activeThreadId) ?? game.threads[0];
  activeThreadId = focused.id;
  const tabs = game.threads.map((thread) => `<button type="button" class="thread-tab ${thread.id === focused.id ? "is-selected" : ""}"
    data-thread="${safe(thread.id)}" aria-pressed="${thread.id === focused.id}">${safe(thread.label)}<span>${thread.role === "sender" ? "보낸 쪽지" : "받은 쪽지"}</span></button>`).join("");
  const messages = focused.messages.map((message, index) => `<li class="message ${message.mine ? "message-mine" : ""}">
    <span>${message.mine ? "나" : safe(focused.messageLabel || focused.label)}${index === 0 ? " · 첫인상 쪽지" : ""}</span><p>${safe(message.text)}</p>
  </li>`).join("");
  let reply = "";
  if (active && focused.canReply) {
    reply = `<form class="stack" data-action="reply" data-thread-id="${safe(focused.id)}">
      ${field(`reply-${focused.id}`, "보낼 답장", "상대에게 답장을 보내 보세요.")}${submit("답장 보내기", "dark")}
    </form>`;
  }
  return panel("쪽지함과 익명 대화", "✉", `<div class="thread-layout stack">
    <div class="thread-tabs" aria-label="대화 목록">${tabs}</div>
    <div class="thread-conversation stack"><h3>${safe(focused.label)}</h3>
      <div>${badge(`메시지 ${focused.messages.length}개`)}</div>
      <ul class="message-list">${messages}</ul>${reply}
    </div>
  </div>`);
}

function selectionPanel(game, active) {
  const candidates = game.selectionCandidates ?? [];
  const selected = candidates.find((person) => person.id === game.selected);
  if (!active) return panel("내 최종 선택", "♡", notice(selected ? `${selected.realName} 님을 선택했어요.` : "최종 선택을 하지 않았어요."));
  if (!candidates.length) return panel("최종 선택", "♡", emptyState("선택할 수 있는 상대가 없어요."));
  const choice = valueOf("love-selection", game.selected ?? "");
  const options = candidates.map((person) => `<option value="${safe(person.id)}" ${choice === person.id ? "selected" : ""}>${safe(person.realName)}</option>`).join("");
  return panel("최종 선택", "♡", `<form class="stack" data-action="select">
    <p class="field-hint">실명으로 대상을 선택해 주세요. 쪽지와 대화 화면에는 닉네임만 표시돼요. 서로 선택하면 두 사람에게만 정체를 알려 드려요.</p>
    <label class="field" for="love-selection"><span>더 이야기하고 싶은 상대</span><select id="love-selection" name="playerId" data-draft="love-selection"><option value="">선택하지 않기</option>${options}</select></label>
    <div class="selection-actions">${submit("최종 선택 저장")}${control("clear-selection", "선택하지 않기", "ghost")}</div>
    ${selected ? notice(`현재 선택 ${selected.realName}`) : ""}
  </form>`);
}

function revealLove(game) {
  if (!game.match) {
    const message = game.selected ? "서로 선택한 상대가 없어요." : "최종 선택 없이 활동을 마쳤어요.";
    return panel("최종 결과", "♡", notice(message), "reveal-card");
  }
  const animationClass = matchCelebrated ? "" : " is-celebrating";
  matchCelebrated = true;
  return panel("최종 결과", "♥", `<div class="reveal-content stack match-celebration${animationClass}">
    <div class="match-art" aria-hidden="true">
      <span class="match-heart">♥</span>
      <span class="match-spark match-spark-one">✦</span><span class="match-spark match-spark-two">✧</span>
      <span class="match-spark match-spark-three">✦</span><span class="match-spark match-spark-four">✧</span>
    </div>
    <p>서로 선택했어요!</p><strong class="reveal-name">${safe(game.match.realName)} (${safe(game.match.nickname)})</strong>
    <p>두 사람의 최종 선택이 서로 일치했어요.</p>
  </div>`, "reveal-card match-card");
}

function loveView() {
  const game = room.love;
  if (!game) return workspace(panel("활동 준비 중", "◷", notice("게임 정보를 불러오고 있어요.")));
  const active = room.phase === "active";
  if (playerStage === 0) return stageWorkspace(impressionPanel(game, active));
  if (playerStage === 1) return stageWorkspace(conversationPanel(game, active));
  if (room.phase === "revealed") return stageWorkspace(revealLove(game));
  const wait = room.phase === "closed" && !room.demo ? notice("방장이 결과를 공개할 때까지 기다려 주세요.") : "";
  return stageWorkspace(wait + selectionPanel(game, active));
}

function focusedSessionElement() {
  const element = document.activeElement;
  if (!sessionRoot.contains(element)) return null;
  const canSelectText = typeof element.selectionStart === "number";
  const form = element.matches('[type="submit"]') ? element.form : null;
  return {
    id: element.id,
    command: element.dataset.command,
    thread: element.dataset.thread,
    form: form ? { ...form.dataset } : null,
    start: canSelectText ? element.selectionStart : null,
    end: canSelectText ? element.selectionEnd : null,
  };
}

function restoreSessionFocus(previous) {
  if (!previous) return;
  const element = (previous.id && document.getElementById(previous.id))
    || [...sessionRoot.querySelectorAll("[data-command], [data-thread]")].find((candidate) =>
      (previous.command && previous.command === candidate.dataset.command)
      || (previous.thread && previous.thread === candidate.dataset.thread))
    || (previous.form && [...sessionRoot.querySelectorAll("form[data-action]")]
      .find((candidate) => Object.entries(previous.form).every(([key, value]) => candidate.dataset[key] === value))
      ?.querySelector('[type="submit"]'));
  if (element && !element.disabled) {
    element.focus({ preventScroll: true });
    if (previous.start !== null && typeof element.setSelectionRange === "function") {
      element.setSelectionRange(previous.start, previous.end);
    }
  }
}

function renderSession() {
  const previousFocus = focusedSessionElement();
  if (isManagementView()) sessionRoot.innerHTML = hostView();
  else if (room.phase === "lobby") sessionRoot.innerHTML = participantLobby();
  else sessionRoot.innerHTML = room.mode === "manitto" ? manittoView() : loveView();

  landing.hidden = true;
  session.hidden = false;
  document.body.classList.add("in-session");
  updateCountdown();
  restoreSessionFocus(previousFocus);
  saveRoomView();
}

function focusSessionHeading() {
  const heading = sessionRoot.querySelector("h1");
  if (!heading) return;
  heading.tabIndex = -1;
  heading.focus({ preventScroll: true });
  window.scrollTo({ top: 0 });
}

function focusStageHeading() {
  sessionRoot.querySelector("#stage-heading")?.focus();
}

function showToast(message, error = false) {
  window.clearTimeout(toastTimer);
  toast.textContent = message;
  toast.hidden = false;
  toast.classList.toggle("is-error", error);
  toastTimer = window.setTimeout(() => { toast.hidden = true; }, 4500);
}

class RequestError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, body, requestToken = token) {
  const headers = { Accept: "application/json" };
  if (requestToken) headers.Authorization = `Bearer ${requestToken}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new RequestError("서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.", 0);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new RequestError(data.error || "요청을 처리할 수 없어요.", response.status);
  return data;
}

function returnToLanding(message) {
  setToken("");
  currentRefresh = null;
  room = null;
  displayedState = "";
  missionOpened = false;
  activeThreadId = "";
  recommendedMissions = [];
  recommendedQuestions = [];
  missionChoices = null;
  connectionIssue = false;
  composing = false;
  playerStage = 0;
  manittoGuess = "";
  managingRoom = false;
  matchCelebrated = false;
  try {
    sessionStorage.removeItem(roomViewKey);
  } catch {
    // 저장이 제한되면 지울 데이터도 없어요.
  }
  drafts.clear();
  sessionRoot.replaceChildren();
  session.hidden = true;
  landing.hidden = false;
  document.body.classList.remove("in-session");
  window.scrollTo({ top: 0 });
  const heading = landing.querySelector("h1");
  if (heading) {
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
  if (message) showToast(message);
}

async function refresh({ quiet = false } = {}) {
  if (!token || currentRefresh) return false;
  const ticket = {};
  currentRefresh = ticket;
  const requestToken = token;
  try {
    const state = await request("/api/state", undefined, requestToken);
    if (currentRefresh !== ticket || token !== requestToken) return false;
    connectionIssue = false;
    const newState = JSON.stringify(state);
    if (newState !== displayedState && !composing) {
      const firstView = room === null;
      const previousPhase = room?.phase;
      const phaseChanged = !firstView && previousPhase !== state.phase;
      if (firstView) restoreRoomView(state);
      if (phaseChanged && state.phase === "revealed") playerStage = stages[state.mode].length - 1;
      room = state;
      if (!canGoToStage(playerStage)) playerStage = 0;
      displayedState = newState;
      renderSession();
      if (firstView) focusSessionHeading();
      if (phaseChanged && room.phase === "revealed" && !isManagementView()) focusStageHeading();
      if (phaseChanged && room.role === "participant") {
        const updates = { active: "게임이 시작됐어요.", closed: "활동이 마감됐어요.", revealed: "결과가 공개됐어요." };
        showToast(updates[room.phase]);
      }
    }
    return true;
  } catch (error) {
    if (currentRefresh !== ticket || token !== requestToken) return false;
    if (error.status === 401 || error.status === 404) {
      returnToLanding("방이 종료됐거나 세션이 만료됐어요.");
    } else if (!quiet || !connectionIssue) {
      showToast(error.message || "활동 정보를 불러오지 못했어요.", true);
      connectionIssue = true;
    }
    return false;
  } finally {
    if (currentRefresh === ticket) currentRefresh = null;
  }
}

async function enterRoom(path, body, form = null) {
  if (pendingAction) return;
  pendingAction = true;
  const button = form?.querySelector('[type="submit"]');
  if (button) button.disabled = true;
  try {
    const result = await request(path, body, "");
    currentRefresh = null;
    setToken(result.token);
    await refresh();
    if (room) form?.reset();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    pendingAction = false;
    if (button) button.disabled = false;
  }
}

const actionMessages = {
  start: "게임을 시작했어요.",
  close: "활동을 마감했어요.",
  extend: "활동 시간을 5분 연장했어요.",
  reveal: "결과를 공개했어요.",
  note: "칭찬 쪽지를 보냈어요.",
  question: "질문을 보냈어요.",
  answer: "답장을 보냈어요.",
  impression: "첫인상 쪽지를 보냈어요.",
  reply: "답장을 보냈어요.",
  select: "최종 선택을 저장했어요.",
  demo_finish: "체험 결과를 공개했어요.",
};

async function performAction(action, body = {}, button = null, draftKeys = []) {
  if (pendingAction || !token) return;
  pendingAction = true;
  currentRefresh = null;
  const alreadyDisabled = button?.disabled;
  if (button) button.disabled = true;
  try {
    const result = await request("/api/action", { action, ...body });
    if (action === "demo_end") {
      returnToLanding("혼자 체험을 마쳤어요.");
      demoOpen.focus({ preventScroll: true });
      return;
    }
    if (action === "end" || action === "leave") {
      returnToLanding(action === "end" ? "방을 종료했어요." : "방에서 나왔어요.");
      return;
    }
    if (action === "recommend") {
      const previouslyChosen = recommendedMissions.filter((mission) => missionChoices?.has(mission));
      recommendedMissions = [...new Set([...(result.missions ?? []), ...previouslyChosen])];
      recommendedQuestions = result.questions ?? [];
      renderSession();
      showToast(room.mode === "manitto" ? "미션 목록과 아래 질문 예시를 확인해 주세요." : "아래에 대화 질문 예시를 추가했어요.");
      return;
    }
    for (const key of draftKeys) drafts.delete(key);
    const updated = await refresh();
    if (updated) {
      showToast(actionMessages[action]);
      if (action === "reveal" && room.phase === "revealed") {
        managingRoom = false;
        renderSession();
        focusStageHeading();
      } else if (action === "note" || action === "impression") {
        sessionRoot.querySelector('[data-command="stage-next"]')?.focus();
      }
    }
  } catch (error) {
    if (error.status === 401) {
      returnToLanding("방이 종료됐거나 세션이 만료됐어요.");
    } else {
      await refresh({ quiet: true });
      showToast(error.message, true);
    }
  } finally {
    pendingAction = false;
    if (button?.isConnected) button.disabled = alreadyDisabled;
  }
}

function askConfirmation(title, text, label, onConfirm) {
  if (typeof dialog.showModal !== "function") {
    if (window.confirm(text)) onConfirm();
    return;
  }
  dialog.querySelector(".dialog-title").textContent = title;
  dialog.querySelector(".dialog-text").textContent = text;
  const confirmButton = dialogForm.querySelector('[data-dialog-confirm], [type="submit"]:not([value="cancel"])');
  confirmButton.textContent = label;
  dialogAction = onConfirm;
  dialog.showModal();
  dialog.querySelector('[data-dialog-cancel], [value="cancel"]')?.focus();
}

async function copyJoinLink() {
  const field = document.querySelector("#invite-url");
  if (!field) return;
  try {
    if (!navigator.clipboard) throw new Error();
    await navigator.clipboard.writeText(field.value);
    showToast("입장 링크를 복사했어요.");
  } catch {
    field.focus();
    field.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {
      // 복사를 막는 브라우저에서는 선택한 주소를 직접 복사할 수 있어요.
    }
    showToast(copied ? "입장 링크를 복사했어요." : "주소를 선택했어요. 복사해서 공유해 주세요.");
  }
}

function runCommand(command, button) {
  if (pendingAction) return;
  if (command === "clear-selection") {
    performAction("select", { playerId: null }, button, ["love-selection"]);
    return;
  }
  if (command === "guess-player") {
    manittoGuess = button.dataset.playerId ?? "";
    saveRoomView();
    renderSession();
    return;
  }
  if (command === "stage-prev" || command === "stage-next" || command === "stage-go") {
    const next = command === "stage-go" ? Number(button.dataset.stage) : playerStage + (command === "stage-next" ? 1 : -1);
    if (!canGoToStage(next)) return;
    playerStage = next;
    renderSession();
    focusStageHeading();
  } else if (command === "host-play" || command === "host-manage") {
    const next = command === "host-manage";
    if (room.role !== "host" || room.phase === "lobby" || managingRoom === next) return;
    managingRoom = next;
    renderSession();
    if (!managingRoom) focusStageHeading();
  } else if (command === "copy") {
    copyJoinLink();
  } else if (command === "mission") {
    missionOpened = true;
    renderSession();
    const ticket = sessionRoot.querySelector(".mission-ticket");
    ticket.tabIndex = -1;
    ticket.focus({ preventScroll: true });
  } else if (command === "start") {
    const selections = room.mode === "manitto" ? { missions: [...missionChoices] } : {};
    performAction(command, selections, button);
  } else if (command === "extend") {
    performAction(command, { minutes: 5 }, button);
  } else if (command === "close") {
    askConfirmation("활동을 마감할까요?", "마감하면 참가자가 쪽지, 답장, 선택을 새로 보낼 수 없어요.", "활동 마감", () => performAction(command, {}, button));
  } else if (command === "reveal") {
    askConfirmation("결과를 공개할까요?", "공개하면 참가자 각자의 화면에 결과가 나타나요.", "결과 공개", () => performAction(command, {}, button));
  } else if (command === "end") {
    askConfirmation("방을 종료할까요?", "종료하면 참가자, 쪽지와 결과가 모두 삭제돼요.", "방 종료", () => performAction(command, {}, button));
  } else if (command === "demo_finish" && room.demo) {
    if (room.phase === "closed") performAction(command, {}, button);
    else askConfirmation("체험을 마감할까요?", "마감하면 결과가 공개되고 새 쪽지나 선택을 보낼 수 없어요.", "마감하고 결과 보기", () => performAction(command, {}, button));
  } else if (command === "demo_end" && room.demo) {
    if (room.phase === "revealed") performAction(command, {}, button);
    else askConfirmation("체험에서 나갈까요?", "지금까지의 체험 기록이 지워져요.", "체험 나가기", () => performAction(command, {}, button));
  } else if (command === "leave" && room.phase === "lobby") {
    askConfirmation("방에서 나갈까요?", "참가자 목록에서 빠져요. 활동이 시작되기 전까지 다시 입장할 수 있어요.", "방 나가기", () => performAction(command, {}, button));
  } else if (command === "leave") {
    returnToLanding("참가 화면을 닫았어요.");
  }
}

function showLandingSection(target, focus = true) {
  if (room) {
    focusSessionHeading();
    if (target !== "home") showToast("현재 참여 중인 방을 먼저 마쳐 주세요.");
    return;
  }
  if (target === "home") {
    window.scrollTo({ top: 0 });
    return;
  }
  const form = target === "create" ? createForm : joinForm;
  const field = form.querySelector(target === "create" ? '[name="title"]' : '[name="code"]');
  form.scrollIntoView({ block: "center" });
  if (focus) field?.focus({ preventScroll: true });
}

function normalizeCode(value) {
  return String(value ?? "").trim().toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 6);
}

function setRealNameField(field, required) {
  field.hidden = false;
  field.querySelector("input").required = required;
}

function updateCreateRealNameField() {
  setRealNameField(createRealNameField, true);
}

createForm.querySelectorAll('[name="mode"]').forEach((input) => input.addEventListener("change", updateCreateRealNameField));
createForm.addEventListener("input", (event) => {
  if (event.target.name === "mode") updateCreateRealNameField();
});
updateCreateRealNameField();

createForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(createForm);
  enterRoom("/api/rooms", {
    title: data.get("title"),
    nickname: data.get("nickname"),
    mode: data.get("mode"),
    duration: Number(data.get("duration")),
    realName: data.get("realName"),
  }, createForm);
});

joinForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(joinForm);
  const code = normalizeCode(data.get("code"));
  enterRoom("/api/join", {
    code,
    nickname: data.get("nickname"),
    realName: String(data.get("realName") ?? "").trim(),
  }, joinForm);
});

demoOpen.addEventListener("click", () => {
  if (!pendingAction && !room) demoDialog.showModal();
});

document.querySelector("#demo-cancel").addEventListener("click", () => demoDialog.close());

demoForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const mode = event.submitter?.value;
  if (mode !== "manitto" && mode !== "love") return;
  demoDialog.close();
  enterRoom("/api/demo", { mode });
});

sessionRoot.addEventListener("submit", (event) => {
  const form = event.target.closest("form[data-action]");
  if (!form) return;
  event.preventDefault();
  const { action, questionId, threadId } = form.dataset;
  const values = Object.fromEntries(new FormData(form));
  if (typeof values.text === "string") values.text = values.text.trim();
  if (values.text === "") {
    showToast("보낼 내용을 적어 주세요.", true);
    return;
  }
  if (questionId) values.questionId = questionId;
  if (threadId) values.threadId = threadId;
  if (action === "select" && !values.playerId) values.playerId = null;
  const keys = action === "recommend" ? [] : [...form.querySelectorAll("[data-draft]")].map((element) => element.dataset.draft);
  performAction(action, values, event.submitter, keys);
});

sessionRoot.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-command], button[data-thread]");
  if (!button) return;
  if (button.dataset.command) runCommand(button.dataset.command, button);
  else if (activeThreadId !== button.dataset.thread) {
    activeThreadId = button.dataset.thread;
    renderSession();
  }
});

sessionRoot.addEventListener("input", (event) => {
  const input = event.target;
  if (input.dataset.draft) drafts.set(input.dataset.draft, input.value);
  if (input.dataset.draft === "manitto-guess") {
    manittoGuess = input.value;
    saveRoomView();
  }
});

sessionRoot.addEventListener("change", (event) => {
  const input = event.target;
  if (input.dataset.draft) drafts.set(input.dataset.draft, input.value);
  if (!input.hasAttribute("data-mission")) return;
  if (input.checked && missionChoices.size >= maxMissionChoices) {
    input.checked = false;
    showToast(`미션은 최대 ${maxMissionChoices}개까지 골라 주세요.`, true);
    return;
  }
  if (input.checked) missionChoices.add(input.value);
  else missionChoices.delete(input.value);
  sessionRoot.querySelector('[data-command="start"]').disabled = (room.participants?.length ?? 0) < 2 || !missionChoices.size;
});

sessionRoot.addEventListener("compositionstart", () => { composing = true; });
sessionRoot.addEventListener("compositionend", () => { composing = false; });
sessionRoot.addEventListener("focusout", () => { composing = false; });

sessionRoot.addEventListener("error", (event) => {
  const image = event.target;
  if (!image.matches?.(".qr-frame img")) return;
  image.hidden = true;
  image.nextElementSibling.hidden = false;
}, true);

document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-nav]");
  if (!link) return;
  if (link.dataset.nav === "home") return;
  event.preventDefault();
  showLandingSection(link.dataset.nav);
});

dialog.addEventListener("click", (event) => {
  if (event.target.closest('[data-dialog-cancel], [value="cancel"]')) dialog.close();
});

dialogForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const confirmation = dialogAction;
  const canceled = event.submitter?.value === "cancel";
  dialog.close();
  dialogAction = null;
  if (!canceled) confirmation?.();
});

dialog.addEventListener("close", () => { dialogAction = null; });
window.addEventListener("online", () => { if (!pendingAction) refresh(); });
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !pendingAction) refresh({ quiet: true });
});

const joinCode = normalizeCode(new URLSearchParams(location.search).get("code") ?? "");
if (joinCode) {
  joinForm.elements.code.value = joinCode;
}
if (token) {
  refresh().then(() => {
    if (joinCode && !room) showLandingSection("join", false);
  });
} else if (joinCode) {
  requestAnimationFrame(() => showLandingSection("join", false));
}
window.setInterval(() => { if (!pendingAction) refresh({ quiet: true }); }, 1800);
window.setInterval(updateCountdown, 250);
