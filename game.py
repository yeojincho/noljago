from dataclasses import dataclass, field
import random
import secrets
from threading import Lock
import time


DEFAULT_MISSIONS = (
    "상대가 요즘 자주 듣는 노래를 자연스럽게 물어보세요.",
    "좋아하는 간식 이야기를 꺼내고 상대의 추천을 들어 보세요.",
    "공통점을 하나 발견하고 상대에게 ‘어, 나도!’라는 말을 들어 보세요.",
    "게임 중에 상대가 잘한 순간을 기억했다가 구체적으로 칭찬하세요.",
    "상대가 요즘 관심 있는 취미가 있는지 물어보세요.",
    "상대가 행사에서 즐거웠던 순간을 한 가지 들어 보세요.",
)
MISSION_SETS = {
    "team": (
        "팀 활동에서 상대의 아이디어가 도움이 됐던 순간을 찾아 칭찬하세요.",
        "다음 팀 활동에서 해 보고 싶은 일을 상대에게 물어보세요.",
    ),
    "friendship": (
        "가볍게 같이 즐길 만한 게임이나 영화를 서로 추천해 보세요.",
        "근처에서 가볍게 들르기 좋은 장소를 하나 추천받아 보세요.",
    ),
    "calm": (
        "상대가 편하게 이야기할 수 있는 주제로 짧은 질문을 하나 건네세요.",
        "오늘 상대가 고른 물건이나 활동 중 하나를 자연스럽게 칭찬하세요.",
    ),
    "lively": (
        "오늘 가장 재미있었던 장면을 골라 상대와 이야기해 보세요.",
        "두 가지 간식을 예로 들고 상대가 선호하는 쪽을 알아보세요.",
    ),
}
DEFAULT_QUESTIONS = (
    "요즘 자주 듣는 노래가 있나요?",
    "지금 딱 하나 추천하고 싶은 간식은 무엇인가요?",
    "최근에 재미있게 본 영화나 영상이 있나요?",
    "오늘 행사에서 어떤 순간이 가장 기억에 남았나요?",
)
QUESTION_SETS = {
    "team": (
        "다음 모임에서 함께 해 보고 싶은 활동이 있나요?",
        "오늘 팀 활동에서 마음에 들었던 아이디어는 무엇인가요?",
    ),
    "friendship": (
        "처음 만난 사람과 함께 하면 재미있는 활동은 무엇인가요?",
        "친구에게 추천하고 싶은 가벼운 취미가 있나요?",
    ),
    "calm": (
        "쉬는 날에 가장 편하게 보내는 시간은 언제인가요?",
        "최근 소소하게 즐거웠던 일이 있나요?",
    ),
    "lively": (
        "오늘 하루를 예능 제목으로 만든다면 뭐라고 할 건가요?",
        "동물 한 마리가 오늘 행사에 온다면 어떤 동물이 잘 어울릴까요?",
    ),
}
ALIASES = (
    "필름", "라디오", "우표", "별사탕", "카세트", "포스터", "엽서", "레몬",
    "종이별", "팝콘", "리본", "구름", "소다", "비눗방울", "무지개", "연필",
)
ALIAS_PREFIXES = ("파란", "노란", "보라", "초록", "분홍")
ROOM_CHARACTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_PLAYERS = 60
MAX_QUESTIONS = 2
HOST_ACTIONS = ("start", "close", "reveal", "extend", "recommend", "end")
DEMO_DURATION = 10
DEMO_RESULT_GRACE_MS = 20 * 60_000
DEMO_BOTS = ("구름토끼", "달빛여우")
DEMO_PRAISE = (
    "먼저 인사해 줘서 덕분에 금방 편해졌어요.",
    "다른 사람의 이야기를 끝까지 들어 주는 모습이 인상 깊었어요.",
)
DEMO_MANITTO_QUESTIONS = (
    "다음 모임에서 함께 해 보고 싶은 활동이 있나요?",
    "오늘 어떤 순간이 가장 즐거웠나요?",
)
DEMO_MANITTO_ANSWERS = (
    "같이 웃었던 순간이 제일 기억에 남아요.",
    "다음 모임에서도 편하게 인사를 나눠요!",
)
DEMO_IMPRESSIONS = (
    "밝게 인사해 줘서 반가웠어요. 쉬는 날에는 뭐 하는 걸 좋아하나요?",
    "오늘 분위기를 살려 줘서 즐거웠어요. 요즘 자주 듣는 노래가 있나요?",
)
DEMO_LOVE_REPLIES = (
    "쪽지를 보내 줘서 고마워요. 편하게 이야기할 수 있어서 좋아요!",
    "이야기를 들으니 다음 모임에서 다시 얘기해 보고 싶어요.",
    "오늘 이야기 즐거웠어요. 기억에 오래 남을 것 같아요!",
)


class GameError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@dataclass
class Player:
    id: str
    nickname: str
    real_name: str = ""

    def view(self):
        return {"id": self.id, "nickname": self.nickname}


@dataclass
class Question:
    id: str
    text: str
    answer: str | None = None

    def view(self):
        return {"id": self.id, "text": self.text, "answer": self.answer}


@dataclass
class Conversation:
    id: str
    sender: str
    recipient: str
    alias: str
    messages: list[str]
    message_senders: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.message_senders:
            self.message_senders = [self.sender] * len(self.messages)

    def includes(self, player):
        return player == self.sender or player == self.recipient

    def other(self, player):
        return self.recipient if player == self.sender else self.sender

    def can_reply(self, player):
        return self.includes(player)

    def is_eligible(self):
        return len(self.messages) > 1


@dataclass
class Room:
    code: str
    title: str
    mode: str
    duration: int
    phase: str = "lobby"
    deadline: int | None = None
    players: dict[str, Player] = field(default_factory=dict)
    targets: dict[str, str] = field(default_factory=dict)
    guardians: dict[str, str] = field(default_factory=dict)
    missions: dict[str, str] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    questions: dict[str, list[Question]] = field(default_factory=dict)
    threads: dict[str, Conversation] = field(default_factory=dict)
    impressions: dict[str, str] = field(default_factory=dict)
    selections: dict[str, str] = field(default_factory=dict)
    host_player: str | None = None
    demo_player: str | None = None

    def is_expired_demo(self, current_time):
        return self.demo_player is not None and current_time >= self.deadline + DEMO_RESULT_GRACE_MS


def now_ms():
    return time.time_ns() // 1_000_000


def read_text(value, label, max_length):
    if not isinstance(value, str) or not value.strip():
        raise GameError(f"{label}을(를) 입력해 주세요.")
    value = value.strip()
    if len(value) > max_length:
        raise GameError(f"{label}은(는) {max_length}자까지 입력할 수 있어요.")
    return value


def read_minutes(value, limit):
    if type(value) is not int or not 1 <= value <= limit:
        raise GameError(f"시간을 1분부터 {limit}분까지 정수로 입력해 주세요.")
    return value


def read_mode(value):
    if value not in ("manitto", "love"):
        raise GameError("일일 마니또 또는 러브 헬퍼를 선택해 주세요.")
    return value


def recommend_content(body, include_missions):
    event = str(body.get("type", "")).strip().casefold()
    mood = str(body.get("mood", "")).strip().casefold()
    themes = []
    if event == "team" or any(word in event for word in ("팀", "회사", "워크숍", "워크샵", "조직")):
        themes.append("team")
    elif event in ("friendship", "friends", "networking", "club") or any(
        word in event for word in ("친목", "동아리", "네트워킹", "친구")
    ):
        themes.append("friendship")
    if mood == "calm" or any(word in mood for word in ("차분", "조용", "편안")):
        themes.append("calm")
    elif mood in ("lively", "active", "fun", "upbeat") or any(
        word in mood for word in ("활기", "발랄", "신나", "유쾌")
    ):
        themes.append("lively")
    missions = []
    if include_missions:
        missions = [mission for theme in themes for mission in MISSION_SETS[theme]]
        missions.extend(random.sample(DEFAULT_MISSIONS, 6 - len(missions)))
    questions = [question for theme in themes for question in QUESTION_SETS[theme]]
    questions.extend(random.sample(DEFAULT_QUESTIONS, 4 - len(questions)))
    return {"ok": True, "missions": missions, "questions": questions}


class Game:
    def __init__(self):
        self._rooms = {}
        self._sessions = {}
        self._lock = Lock()

    def create(self, body):
        with self._lock:
            title = read_text(body.get("title"), "방 이름", 40)
            mode = read_mode(body.get("mode"))
            duration = read_minutes(body.get("duration"), 180)
            nickname = read_text(body.get("nickname", "방장"), "닉네임", 16)
            real_name = read_text(body.get("realName"), "실명", 32)
            room = self._new_room(title, mode, duration)
            host = self._add_player(room, nickname, real_name)
            room.host_player = host.id
            self._rooms[room.code] = room
            return self._add_session(room, host.id)

    def create_demo(self, body):
        with self._lock:
            mode = read_mode(body.get("mode"))
            title = "일일 마니또 체험" if mode == "manitto" else "러브 헬퍼 체험"
            current_time = now_ms()
            for room in list(self._rooms.values()):
                if room.is_expired_demo(current_time):
                    self._remove_room(room)

            room = self._new_room(title, mode, DEMO_DURATION)
            player = self._add_player(room, "체험 참가자")
            bots = [self._add_player(room, nickname) for nickname in DEMO_BOTS]
            room.demo_player = player.id
            self._start(room, {})
            self._seed_demo(room, bots)
            self._rooms[room.code] = room
            return self._add_session(room, player.id)

    def join(self, body):
        with self._lock:
            code = read_text(body.get("code"), "입장 코드", 6).upper()
            room = self._rooms.get(code)
            if room is None or room.demo_player is not None:
                raise GameError("입장 코드에 해당하는 방을 찾을 수 없어요.", 404)
            if room.phase != "lobby":
                raise GameError("이미 시작한 방이에요.", 409)
            nickname = read_text(body.get("nickname"), "닉네임", 16)
            real_name = read_text(body.get("realName"), "실명", 32)
            if any(player.nickname.casefold() == nickname.casefold() for player in room.players.values()):
                raise GameError("이 방에서 이미 사용 중인 닉네임이에요.", 409)
            if len(room.players) >= MAX_PLAYERS:
                raise GameError(f"이 방에는 {MAX_PLAYERS}명까지 입장할 수 있어요.", 409)
            player = self._add_player(room, nickname, real_name)
            return self._add_session(room, player.id)

    def room_info(self, body):
        with self._lock:
            code = read_text(body.get("code"), "입장 코드", 6).upper()
            room = self._rooms.get(code)
            if room is None or room.demo_player is not None:
                raise GameError("입장 코드에 해당하는 방을 찾을 수 없어요.", 404)
            return {"mode": room.mode}

    def state(self, token):
        with self._lock:
            room, player = self._session(token)
            is_host = player == room.host_player
            state = {
                "role": "host" if is_host else "participant",
                "code": room.code,
                "title": room.title,
                "mode": room.mode,
                "phase": room.phase,
                "duration": room.duration,
                "deadline": room.deadline,
                "me": {
                    **room.players[player].view(),
                    "realName": getattr(room.players[player], "real_name", "") or room.players[player].nickname,
                },
                "participants": [],
            }
            if room.demo_player is not None:
                state["demo"] = True
            if is_host or room.phase == "lobby" or room.mode == "love":
                state["participants"] = [
                    {**member.view(), **({"realName": member.real_name} if room.mode == "love" else {})}
                    for member in room.players.values()
                ]
            if is_host:
                state["progress"] = {"participantCount": len(room.players)}
                if room.mode == "manitto":
                    state["missions"] = list(DEFAULT_MISSIONS)
                    state["progress"]["notes"] = len(room.notes)
            if room.phase != "lobby":
                if room.mode == "manitto":
                    state["manitto"] = self._manitto_state(room, player)
                else:
                    state["love"] = self._love_state(room, player)
            return state

    def action(self, token, action, body):
        with self._lock:
            room, player = self._session(token)
            is_host = player == room.host_player
            solo = room.demo_player is not None and room.demo_player == player
            if action in ("demo_finish", "demo_end"):
                if not solo:
                    raise GameError("혼자 체험에서 이용할 수 있는 기능이에요.", 403)
                if action == "demo_end":
                    return self._host_action(room, "end", {})
                if room.phase == "active":
                    self._host_action(room, "close", {})
                return self._host_action(room, "reveal", {})
            if action in HOST_ACTIONS:
                if not is_host:
                    raise GameError("방장만 방을 관리할 수 있어요.", 403)
                return self._host_action(room, action, body)
            if action == "leave" and is_host:
                raise GameError("방장은 관리 화면에서 방을 종료할 수 있어요.", 403)
            if action == "leave" and room.phase == "lobby":
                del room.players[player]
                del self._sessions[token]
                return {"ok": True}
            if room.phase != "active":
                raise GameError("활동 중에만 이용할 수 있어요.", 409)
            if room.mode == "manitto":
                self._manitto_action(room, player, action, body)
                if solo and action == "question":
                    self._answer_demo_question(room, player)
            else:
                self._love_action(room, player, action, body)
                if solo and action in ("impression", "reply"):
                    thread_id = room.impressions[player] if action == "impression" else body["threadId"]
                    self._answer_demo_thread(room, player, thread_id)
            return {"ok": True}

    def _new_room(self, title, mode, duration):
        code = "".join(secrets.choice(ROOM_CHARACTERS) for _ in range(6))
        while code in self._rooms:
            code = "".join(secrets.choice(ROOM_CHARACTERS) for _ in range(6))
        return Room(code, title, mode, duration)

    @staticmethod
    def _add_player(room, nickname, real_name=None):
        player = Player(secrets.token_hex(8), nickname, real_name or nickname)
        room.players[player.id] = player
        return player

    def _add_session(self, room, player):
        token = secrets.token_urlsafe(32)
        self._sessions[token] = room, player
        return {"token": token, "code": room.code}

    def _session(self, token):
        session = self._sessions.get(token) if isinstance(token, str) else None
        if session is None:
            raise GameError("입장 정보가 만료되었어요. 다시 입장해 주세요.", 401)
        room, player = session
        current_time = now_ms()
        if room.is_expired_demo(current_time):
            self._remove_room(room)
            raise GameError("체험 시간이 끝났어요. 새 체험을 시작해 주세요.", 401)
        if room.phase == "active" and current_time >= room.deadline:
            room.phase = "closed"
        return room, player

    def _host_action(self, room, action, body):
        if action == "start" and room.phase == "lobby":
            self._start(room, body)
        elif action == "close" and room.phase in ("active", "closed"):
            room.phase = "closed"
        elif action == "reveal" and room.phase in ("closed", "revealed"):
            room.phase = "revealed"
        elif action == "extend" and room.phase == "active":
            room.deadline += read_minutes(body.get("minutes"), 180) * 60_000
        elif action == "recommend" and room.phase == "lobby":
            return recommend_content(body, include_missions=room.mode == "manitto")
        elif action == "end":
            self._remove_room(room)
        else:
            raise GameError("지금 단계에서 할 수 없는 작업이에요.", 409)
        return {"ok": True}

    def _remove_room(self, room):
        del self._rooms[room.code]
        expired_tokens = [token for token, (joined, _) in self._sessions.items() if joined is room]
        for token in expired_tokens:
            del self._sessions[token]

    def _seed_demo(self, room, bots):
        if room.mode == "manitto":
            for bot, note, question in zip(bots, DEMO_PRAISE, DEMO_MANITTO_QUESTIONS):
                self._manitto_action(room, bot.id, "note", {"text": note})
                self._manitto_action(room, bot.id, "question", {"text": question})
        else:
            for bot, impression in zip(bots, DEMO_IMPRESSIONS):
                self._love_action(room, bot.id, "impression", {"recipientId": room.demo_player, "text": impression})

    def _answer_demo_question(self, room, player):
        questions = room.questions[player]
        self._manitto_action(room, room.guardians[player], "answer", {
            "questionId": questions[-1].id,
            "text": DEMO_MANITTO_ANSWERS[len(questions) - 1],
        })

    def _answer_demo_thread(self, room, player, thread_id):
        conversation = room.threads[thread_id]
        bot = conversation.other(player)
        if conversation.can_reply(bot):
            round_index = (len(conversation.messages) - 1) // 2
            self._love_action(room, bot, "reply", {"threadId": thread_id, "text": DEMO_LOVE_REPLIES[round_index]})
        if conversation.is_eligible() and bot not in room.selections:
            self._love_action(room, bot, "select", {"threadId": thread_id})

    def _start(self, room, body):
        if len(room.players) < 2:
            raise GameError("참가자가 두 명 이상 모이면 시작할 수 있어요.", 409)
        if room.mode == "manitto":
            submitted_missions = body.get("missions", list(DEFAULT_MISSIONS))
            if not isinstance(submitted_missions, list) or not 1 <= len(submitted_missions) <= 20:
                raise GameError("미션을 1개 이상 20개 이하로 선택해 주세요.")
            missions = [read_text(mission, "미션", 160) for mission in submitted_missions]
            players = list(room.players)
            targets = players.copy()
            # 각 참가자가 다른 사람을 맡는 결과가 나올 때까지 배정 순서를 섞습니다.
            while any(player == target for player, target in zip(players, targets)):
                random.shuffle(targets)
            room.targets = dict(zip(players, targets))
            room.guardians = {target: sender for sender, target in room.targets.items()}
            room.missions = {player: random.choice(missions) for player in players}
        room.deadline = now_ms() + room.duration * 60_000
        room.phase = "active"

    def _manitto_state(self, room, player):
        target = room.targets[player]
        guardian = room.guardians[player]
        reveal = None
        if room.phase == "revealed":
            reveal = {
                "sender": {"nickname": room.players[guardian].nickname},
                "mission": room.missions[guardian],
                "note": room.notes.get(guardian),
            }
        return {
            "target": {
                "nickname": room.players[target].nickname,
                "realName": getattr(room.players[target], "real_name", "") or room.players[target].nickname,
            },
            "guessCandidates": [
                {"id": member.id, "nickname": member.nickname}
                for member in room.players.values()
                if member.id != player
            ],
            "mission": room.missions[player],
            "sentNote": room.notes.get(player),
            "receivedNote": room.notes.get(guardian),
            "asked": [question.view() for question in room.questions.get(player, ())],
            "incomingQuestions": [question.view() for question in room.questions.get(target, ())],
            "reveal": reveal,
        }

    def _manitto_action(self, room, player, action, body):
        if action == "note":
            if player in room.notes:
                raise GameError("이미 칭찬 쪽지를 보냈어요.", 409)
            room.notes[player] = read_text(body.get("text"), "칭찬 쪽지", 280)
        elif action == "question":
            if len(room.questions.get(player, ())) >= MAX_QUESTIONS:
                raise GameError("마니또에게 질문은 두 번까지 보낼 수 있어요.", 409)
            text = read_text(body.get("text"), "질문", 280)
            room.questions.setdefault(player, []).append(Question(secrets.token_hex(8), text))
        elif action == "answer":
            question_id = body.get("questionId")
            target_questions = room.questions.get(room.targets[player], ())
            question = next((item for item in target_questions if item.id == question_id), None)
            if question is None:
                raise GameError("받은 질문을 찾을 수 없어요.", 404)
            if question.answer is not None:
                raise GameError("이미 답장을 보낸 질문이에요.", 409)
            question.answer = read_text(body.get("text"), "답장", 280)
        else:
            raise GameError("이 활동에서 이용할 수 없는 기능이에요.", 403)

    def _love_state(self, room, player):
        threads = []
        for thread in room.threads.values():
            if not thread.includes(player):
                continue
            is_sender = player == thread.sender
            threads.append({
                "id": thread.id,
                "label": room.players[thread.other(player)].real_name if is_sender else room.players[thread.other(player)].nickname,
                "messageLabel": room.players[thread.other(player)].nickname,
                "selectionName": room.players[thread.other(player)].real_name if thread.is_eligible() else None,
                "role": "sender" if is_sender else "receiver",
                "messages": [
                    {"text": message, "mine": thread.message_senders[index] == player}
                    for index, message in enumerate(thread.messages)
                ],
                "canReply": room.phase == "active" and thread.can_reply(player),
                "eligible": thread.is_eligible(),
            })
        selected = room.selections.get(player)
        match = None
        if room.phase == "revealed" and selected:
            other = selected
            if room.selections.get(other) == player:
                match = {
                    "realName": room.players[other].real_name,
                    "nickname": room.players[other].nickname,
                }
        candidates = [
            {"id": member.id, "realName": member.real_name}
            for member in room.players.values()
            if member.id != player
        ]
        return {
            "sent": player in room.impressions,
            "threads": threads,
            "selected": selected,
            "match": match,
            "selectionCandidates": candidates,
            "impressionCandidates": [
                {"id": candidate["id"], "nickname": room.players[candidate["id"]].nickname, "realName": candidate["realName"]}
                for candidate in candidates
            ],
        }

    def _love_action(self, room, player, action, body):
        if action == "impression":
            self._send_impression(room, player, body)
            return
        if action not in ("reply", "select"):
            raise GameError("이 활동에서 이용할 수 없는 기능이에요.", 403)
        if action == "select":
            if ("playerId" in body and body["playerId"] in (None, "")) or ("threadId" in body and body["threadId"] is None):
                room.selections.pop(player, None)
                return
            target = body.get("playerId")
            if target is None and isinstance(body.get("threadId"), str):
                legacy_thread = room.threads.get(body["threadId"])
                if legacy_thread is None or not legacy_thread.includes(player):
                    raise GameError("내 대화 목록에서 쪽지를 찾을 수 없어요.", 404)
                target = legacy_thread.other(player)
            if not isinstance(target, str) or target == player or target not in room.players:
                raise GameError("최종 선택 상대를 선택해 주세요.", 404)
            room.selections[player] = target
            return
        thread_id = body.get("threadId")
        thread = room.threads.get(thread_id) if isinstance(thread_id, str) else None
        if thread is None or not thread.includes(player):
            raise GameError("내 대화 목록에서 쪽지를 찾을 수 없어요.", 404)
        if action == "reply":
            if not thread.can_reply(player):
                raise GameError("지금은 답장을 보낼 수 없어요.", 409)
            thread.messages.append(read_text(body.get("text"), "답장", 280))
            thread.message_senders.append(player)

    def _send_impression(self, room, player, body):
        if player in room.impressions:
            raise GameError("첫인상 쪽지는 한 명에게만 보낼 수 있어요.", 409)
        recipient = body.get("recipientId")
        if not isinstance(recipient, str) or recipient == player or recipient not in room.players:
            raise GameError("쪽지를 보낼 상대를 선택해 주세요.")
        text = read_text(body.get("text"), "첫인상 쪽지", 280)
        used_aliases = {thread.alias for thread in room.threads.values() if thread.recipient == recipient}
        preferred_aliases = [alias for alias in ALIASES if alias not in used_aliases]
        if not preferred_aliases:
            preferred_aliases = [
                f"{prefix} {alias}" for prefix in ALIAS_PREFIXES for alias in ALIASES
                if f"{prefix} {alias}" not in used_aliases
            ]
        thread_id = secrets.token_hex(8)
        room.threads[thread_id] = Conversation(thread_id, player, recipient, random.choice(preferred_aliases), [text])
        room.impressions[player] = thread_id
