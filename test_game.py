import io
import json
import unittest
from http.client import HTTPResponse
from unittest.mock import patch
from urllib.parse import urlencode

from server import make_server


class 메모리연결:
    def __init__(self, data):
        self.incoming = io.BytesIO(data)
        self.outgoing = io.BytesIO()

    def makefile(self, *_args):
        return self.incoming

    def sendall(self, data):
        self.outgoing.write(data)


class 놀자게임검증(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server("127.0.0.1", 0)
        cls.addClassCleanup(cls.server.server_close)
        cls.address = f"127.0.0.1:{cls.server.server_port}"
        cls.url = f"http://{cls.address}"

    def request(self, path, *, token=None, body=None):
        # 실제 요청과 응답 형식을 사용하고 데이터는 테스트 안에서만 전달합니다.
        method = "GET" if body is None else "POST"
        headers = [f"{method} {path} HTTP/1.1", f"Host: {self.address}", "Connection: close"]
        data = b""
        if token is not None:
            headers.append(f"Authorization: Bearer {token}")
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers.extend(["Content-Type: application/json", f"Content-Length: {len(data)}"])
        request = 메모리연결(("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + data)
        self.server.RequestHandlerClass(request, ("127.0.0.1", 0), self.server)
        with HTTPResponse(메모리연결(request.outgoing.getvalue())) as response:
            response.begin()
            return response.status, response.headers.get_content_type(), response.read()

    def api(self, path, *, token=None, body=None, status=200):
        code, content_type, data = self.request(path, token=token, body=body)
        self.assertEqual(content_type, "application/json")
        result = json.loads(data)
        expected_codes = status if isinstance(status, tuple) else (status,)
        self.assertIn(code, expected_codes, result)
        if code >= 400:
            self.assertTrue(result.get("error"))
        return result

    def state(self, token, *, status=200):
        return self.api("/api/state", token=token, status=status)

    def action(self, token, action, *, status=200, **fields):
        return self.api("/api/action", token=token, body={"action": action, **fields}, status=status)

    def create(self, mode, duration=10, *, nickname=None):
        body = {"title": "구름섬 모임", "mode": mode, "duration": duration}
        if nickname is not None:
            body["nickname"] = nickname
        body["realName"] = f"{nickname or '방장'} 실명"
        return self.api(
            "/api/rooms",
            body=body,
            status=(200, 201),
        )

    def demo(self, mode):
        return self.api("/api/demo", body={"mode": mode}, status=(200, 201))

    def join(self, code, nickname):
        return self.api("/api/join", body={"code": code, "nickname": nickname, "realName": f"{nickname} 실명"}, status=(200, 201))

    def room(self, mode, nicknames, duration=10, *, host_nickname=None):
        room = self.create(mode, duration, nickname=host_nickname)
        players = {nickname: self.join(room["code"], nickname)["token"] for nickname in nicknames}
        return room, players

    def test_입장_권한과_방_종료(self):
        room = self.create("manitto")
        host = room["token"]
        self.assertRegex(room["code"], r"^[A-Z2-9]{6}$")
        host_state = self.state(host)
        self.assertEqual((host_state["phase"], host_state["role"]), ("lobby", "host"))
        self.assertEqual(host_state["me"]["nickname"], "방장")
        self.assertEqual(host_state["participants"], [host_state["me"]])
        self.assertEqual(host_state["progress"]["participantCount"], 1)
        self.state(None, status=401)
        self.api("/api/rooms", body=["방 정보 형식 오류"], status=400)
        self.api(
            "/api/rooms",
            body={"title": "구름섬 모임", "mode": "manitto", "duration": 10, "nickname": " "},
            status=400,
        )
        self.action(host, "start", status=409)
        self.action(host, "leave", status=403)
        self.api("/api/join", body={"code": room["code"], "nickname": "방장"}, status=400)
        self.api(
            "/api/join",
            body={"code": room["code"], "nickname": "방장", "realName": "중복 방장"},
            status=409,
        )

        first = self.join(room["code"], "솜구름")
        second = self.join(room["code"], "별푸딩")
        self.assertEqual(first["code"], room["code"])
        self.assertEqual(second["code"], room["code"])
        self.assertEqual(self.state(first["token"])["me"]["nickname"], "솜구름")
        departing = self.join(room["code"], "달씨앗")["token"]
        self.action(departing, "leave")
        self.state(departing, status=401)
        self.assertEqual(self.state(host)["progress"]["participantCount"], 3)
        self.assertNotIn("progress", self.state(first["token"]))
        self.assertNotIn("joinUrl", self.state(first["token"]))
        self.action(first["token"], "start", status=403)
        self.action(host, "start")
        self.api(
            "/api/join",
            body={"code": room["code"], "nickname": "달씨앗", "realName": "달씨앗 실명"},
            status=(400, 403, 409),
        )
        for action in ("close", "reveal", "end"):
            self.action(first["token"], action, status=403)
        self.action(host, "close")
        self.action(host, "reveal")
        self.action(host, "end")
        self.state(host, status=401)
        self.state(first["token"], status=401)
        self.state(second["token"], status=401)

    def test_마니또_미션과_질문과_정체_공개(self):
        reader = "달쿠키"
        room, guests = self.room("manitto", ["별젤리", "구름사탕", "반짝푸딩"], host_nickname=reader)
        host = room["token"]
        players = {reader: host, **guests}
        recommendations = self.action(host, "recommend", type="팀 모임", mood="차분함")
        self.assertTrue(recommendations["missions"])
        self.assertTrue(recommendations["questions"])
        mission = recommendations["missions"][0]
        self.action(host, "start", missions=[mission])
        self.assertIsInstance(self.state(host)["deadline"], int)

        assigned = {name: self.state(token)["manitto"]["target"]["nickname"] for name, token in players.items()}
        self.assertEqual(set(assigned.values()), set(players))
        for sender, recipient in assigned.items():
            with self.subTest(마니또=sender):
                self.assertNotEqual(sender, recipient)
                self.assertEqual(self.state(players[sender])["manitto"]["mission"], mission)
                self.action(players[sender], "note", text=f"{recipient}, 함께 웃어서 즐거웠어요!")

        reader_token = players[reader]
        sender = next(name for name, recipient in assigned.items() if recipient == reader)
        sender_token = players[sender]
        reader_state = self.state(reader_token)["manitto"]
        note = f"{reader}, 함께 웃어서 즐거웠어요!"
        self.assertEqual(reader_state["receivedNote"], note)
        self.assertIsNone(reader_state["reveal"])
        self.action(reader_token, "note", text="두 번째 쪽지", status=(400, 403, 409))

        self.action(reader_token, "question", text="오늘 즐거웠던 순간은?")
        self.action(reader_token, "question", text="또 하고 싶은 활동은?")
        self.action(reader_token, "question", text="세 번째 질문", status=(400, 403, 409))
        incoming = self.state(sender_token)["manitto"]["incomingQuestions"]
        self.assertEqual([question["text"] for question in incoming], ["오늘 즐거웠던 순간은?", "또 하고 싶은 활동은?"])
        self.assertNotIn("sender", incoming[0])
        self.action(sender_token, "answer", questionId=incoming[0]["id"], text="같이 퀴즈를 푼 순간!")
        asked = self.state(reader_token)["manitto"]["asked"]
        self.assertEqual([question["answer"] for question in asked], ["같이 퀴즈를 푼 순간!", None])

        target = assigned[reader]
        target_token = players[target]
        self.action(target_token, "question", text="내가 잘한 순간은?")
        question, = self.state(host)["manitto"]["incomingQuestions"]
        self.action(host, "answer", questionId=question["id"], text="친구를 먼저 챙긴 순간!")
        self.assertEqual(self.state(target_token)["manitto"]["asked"][0]["answer"], "친구를 먼저 챙긴 순간!")

        outsider = next(name for name in players if name not in (reader, target))
        outsider_guardian = next(name for name, recipient in assigned.items() if recipient == outsider)
        self.action(players[outsider], "question", text="다른 참가자의 질문")
        other_question, = self.state(players[outsider_guardian])["manitto"]["incomingQuestions"]
        self.assertEqual(other_question["text"], "다른 참가자의 질문")
        self.assertNotIn(other_question, self.state(host)["manitto"]["incomingQuestions"])
        self.action(host, "answer", questionId=other_question["id"], text="다른 참가자의 질문에 답장", status=404)

        self.action(host, "close")
        self.assertEqual(self.state(reader_token)["phase"], "closed")
        self.assertIsNone(self.state(reader_token)["manitto"]["reveal"])
        self.action(sender_token, "answer", questionId=incoming[1]["id"], text="마감 뒤 답장", status=(400, 403, 409))
        self.action(host, "reveal")
        reveal = self.state(reader_token)["manitto"]["reveal"]
        self.assertEqual(reveal["sender"]["nickname"], sender)
        self.assertEqual(reveal["mission"], mission)
        self.assertEqual(reveal["note"], note)

    def test_러브_헬퍼_별칭과_왕복_제한과_상호_선택(self):
        room, guests = self.room("love", ["달피리", "구름책", "밤잎"], host_nickname="별꼬리")
        host = room["token"]
        first, third, outsider = guests.values()
        recipient = host
        players = {"별꼬리": host, **guests}
        ids = {name: self.state(token)["me"]["id"] for name, token in players.items()}
        self.action(host, "start")
        self.action(first, "impression", recipientId=ids["별꼬리"], text="첫 번째 익명 쪽지")
        self.action(third, "impression", recipientId=ids["별꼬리"], text="또 다른 익명 쪽지")
        self.action(recipient, "impression", recipientId=ids["달피리"], text="서로 보낸 쪽지")
        self.action(outsider, "impression", recipientId=ids["밤잎"], text="나에게 보내기", status=(400, 403, 409))
        self.action(outsider, "impression", recipientId=ids["구름책"], text="두 일반 참가자만 주고받은 쪽지")
        self.action(first, "impression", recipientId=ids["구름책"], text="두 번째 첫인상 선택", status=(400, 403, 409))

        threads = self.state(recipient)["love"]["threads"]
        private_thread, = self.state(outsider)["love"]["threads"]
        self.assertNotIn(private_thread["id"], {thread["id"] for thread in threads})
        self.action(host, "reply", threadId=private_thread["id"], text="다른 사람의 대화에 답장", status=404)
        self.action(host, "select", threadId=private_thread["id"], status=404)
        received = {thread["messages"][0]["text"]: thread for thread in threads if thread["role"] == "receiver"}
        self.assertEqual(len(received), 2)
        aliases = {thread["label"] for thread in received.values()}
        self.assertEqual(len(aliases), 2)
        self.assertEqual(aliases, {self.state(first)["me"]["nickname"], self.state(third)["me"]["nickname"]})
        for thread in received.values():
            self.assertFalse(thread["eligible"])
            self.assertFalse(thread["messages"][0]["mine"])

        main = received["첫 번째 익명 쪽지"]["id"]
        other = received["또 다른 익명 쪽지"]["id"]
        reverse = next(thread["id"] for thread in threads if thread["role"] == "sender")
        first_thread = next(thread for thread in self.state(first)["love"]["threads"] if thread["id"] == main)
        self.assertEqual(first_thread["label"], "별꼬리")
        self.assertTrue(first_thread["messages"][0]["mine"])
        self.action(first, "select", threadId=main, status=(400, 403, 409))
        self.action(first, "reply", threadId=main, text="순서 전 답장", status=(400, 403, 409))
        self.action(outsider, "reply", threadId=main, text="다른 사람의 대화에 답장", status=(400, 403, 404, 409))

        for round_number in range(1, 4):
            self.action(recipient, "reply", threadId=main, text=f"받은 사람의 {round_number}번째 답장")
            self.action(first, "reply", threadId=main, text=f"보낸 사람의 {round_number}번째 답장")
        self.action(recipient, "reply", threadId=main, text="네 번째 왕복", status=(400, 403, 409))
        main_thread = next(thread for thread in self.state(recipient)["love"]["threads"] if thread["id"] == main)
        self.assertEqual(len(main_thread["messages"]), 1 + 2 * 3)
        self.assertFalse(main_thread["canReply"])
        self.assertTrue(main_thread["eligible"])

        self.action(recipient, "reply", threadId=other, text="별칭 두 번째 답장")
        self.action(first, "reply", threadId=reverse, text="반대 방향 쪽지에 답장")
        self.action(first, "select", threadId=reverse)
        self.action(recipient, "select", threadId=main)
        self.action(third, "select", threadId=other)
        self.action(third, "select", threadId=None)
        self.assertIsNone(self.state(third)["love"]["selected"])
        self.action(third, "select", threadId=other)
        self.assertIsNone(self.state(first)["love"]["match"])
        self.assertIsNone(self.state(host)["love"]["match"])
        self.assertNotIn("notes", self.state(host)["progress"])

        self.action(host, "close")
        self.assertIsNone(self.state(recipient)["love"]["match"])
        self.action(recipient, "select", threadId=None, status=(400, 403, 409))
        self.action(host, "reveal")
        self.assertEqual(self.state(first)["love"]["match"], {"nickname": "별꼬리"})
        self.assertEqual(self.state(recipient)["love"]["match"], {"nickname": "달피리"})
        self.assertIsNone(self.state(third)["love"]["match"])
        self.assertIsNone(self.state(outsider)["love"]["match"])
        after = self.state(recipient)["love"]["threads"]
        self.assertEqual(next(thread["label"] for thread in after if thread["id"] == other), received["또 다른 익명 쪽지"]["label"])

    def test_첫_화면과_선택적_qr_경로(self):
        status, content_type, data = self.request("/")
        self.assertEqual(status, 200)
        self.assertEqual(content_type, "text/html")
        self.assertIn("놀자GO!", data.decode("utf-8"))
        self.assertIn("혼자 체험하기", data.decode("utf-8"))
        for path, mime_type in (("/style.css", "text/css"), ("/app.js", "text/javascript")):
            with self.subTest(파일=path):
                status, content_type, data = self.request(path)
                self.assertEqual((status, content_type), (200, mime_type))
                self.assertTrue(data)
        room = self.create("manitto")
        url = self.state(room["token"])["joinUrl"]
        self.assertEqual(url, self.url + "/?" + urlencode({"code": room["code"]}))
        status, content_type, data = self.request("/api/qr?" + urlencode({"code": room["code"]}))
        if status != 200:
            self.assertIn(status, (404, 501, 503))
            self.skipTest("이 실행 환경에서 QR 이미지 생성 기능을 사용할 수 없습니다.")
        self.assertIn(content_type, ("image/png", "image/svg+xml"))
        self.assertTrue(data)

    def test_두_모드의_시간_연장과_자동_마감(self):
        for mode in ("manitto", "love"):
            with self.subTest(모드=mode):
                room, players = self.room(mode, ["시곗토끼"], duration=1)
                host = room["token"]
                player = players["시곗토끼"]
                self.assertEqual(self.state(host)["progress"]["participantCount"], 2)
                with patch("game.now_ms", return_value=10_000_000) as clock:
                    self.action(host, "start")
                    original_deadline = self.state(host)["deadline"]
                    self.assertEqual(original_deadline, 10_000_000 + 60_000)
                    self.action(host, "extend", minutes=2)
                    deadline = self.state(host)["deadline"]
                    self.assertEqual(deadline, original_deadline + 2 * 60_000)
                    clock.return_value = deadline - 1
                    self.assertEqual(self.state(player)["phase"], "active")
                    clock.return_value = deadline
                    self.assertEqual(self.state(player)["phase"], "closed")
                    if mode == "manitto":
                        self.action(player, "question", text="마감 뒤 질문", status=409)
                    else:
                        self.action(player, "select", threadId=None, status=409)
                    self.action(host, "reveal")
                    self.assertEqual(self.state(player)["phase"], "revealed")

    def test_혼자_체험하는_마니또의_쪽지와_질문과_공개(self):
        demo = self.demo("manitto")
        player = demo["token"]
        current = self.state(player)
        self.assertIs(current["demo"], True)
        self.assertEqual((current["mode"], current["role"], current["phase"]), ("manitto", "participant", "active"))
        game = current["manitto"]
        self.assertTrue(game["mission"])
        self.assertNotEqual(game["target"]["nickname"], current["me"]["nickname"])
        self.assertTrue(game["receivedNote"])
        self.assertIsNone(game["reveal"])
        self.assertEqual(len(game["incomingQuestions"]), 1)
        incoming_question = game["incomingQuestions"][0]
        self.assertIsNone(incoming_question["answer"])

        praise = "함께 이야기해서 즐거웠어요."
        self.action(player, "note", text=praise)
        answer = "같이 이야기하던 순간이 가장 재미있었어요."
        self.action(player, "answer", questionId=incoming_question["id"], text=answer)
        questions = ["즐거웠던 순간이 있었나요?", "다음에는 무엇을 같이 하고 싶나요?"]
        for question in questions:
            self.action(player, "question", text=question)
        self.action(player, "question", text="세 번째 질문", status=(400, 403, 409))
        game = self.state(player)["manitto"]
        self.assertEqual(game["sentNote"], praise)
        self.assertEqual(game["incomingQuestions"][0]["answer"], answer)
        self.assertEqual([row["text"] for row in game["asked"]], questions)
        self.assertTrue(all(row["answer"] for row in game["asked"]))

        self.action(player, "demo_finish")
        revealed = self.state(player)
        self.assertEqual(revealed["phase"], "revealed")
        result = revealed["manitto"]["reveal"]
        self.assertNotEqual(result["sender"]["nickname"], revealed["me"]["nickname"])
        self.assertEqual(result["note"], game["receivedNote"])
        self.assertTrue(result["mission"])
        self.action(player, "demo_end")
        self.state(player, status=401)

    def test_혼자_체험하는_러브_헬퍼의_익명_대화와_최종_선택(self):
        player = self.demo("love")["token"]
        current = self.state(player)
        self.assertIs(current["demo"], True)
        self.assertEqual((current["mode"], current["role"], current["phase"]), ("love", "participant", "active"))
        bots = [person for person in current["participants"] if person["id"] != current["me"]["id"]]
        self.assertEqual(len(bots), 2)
        inbox = [thread for thread in current["love"]["threads"] if thread["role"] == "receiver"]
        self.assertEqual(len(inbox), len(bots))
        self.assertEqual(len({thread["label"] for thread in inbox}), len(bots))
        self.assertEqual({thread["label"] for thread in inbox}, {person["nickname"] for person in bots})

        conversation_id = inbox[0]["id"]
        self.action(player, "select", threadId=conversation_id, status=(400, 403, 409))
        for round_number in range(1, 4):
            self.action(player, "reply", threadId=conversation_id, text=f"{round_number}번째 답장을 보내요.")
            conversation = next(
                thread for thread in self.state(player)["love"]["threads"]
                if thread["id"] == conversation_id
            )
            self.assertEqual(len(conversation["messages"]), 1 + 2 * round_number)
            self.assertTrue(conversation["messages"][-2]["mine"])
            self.assertFalse(conversation["messages"][-1]["mine"])
        self.action(player, "reply", threadId=conversation_id, text="네 번째 답장", status=(400, 403, 409))
        self.assertFalse(conversation["canReply"])

        self.action(player, "impression", recipientId=bots[0]["id"], text="먼저 인사해 줘서 반가웠어요.")
        outgoing = next(thread for thread in self.state(player)["love"]["threads"] if thread["role"] == "sender")
        self.assertEqual(outgoing["label"], bots[0]["nickname"])
        self.assertTrue(outgoing["eligible"])
        self.assertFalse(outgoing["messages"][-1]["mine"])
        self.action(player, "select", threadId=conversation_id)
        self.assertIsNone(self.state(player)["love"]["match"])
        self.action(player, "demo_finish")
        revealed = self.state(player)
        self.assertEqual(revealed["phase"], "revealed")
        self.assertIn(revealed["love"]["match"]["nickname"], [person["nickname"] for person in bots])
        self.action(player, "demo_end")

        player = self.demo("love")["token"]
        thread_id = self.state(player)["love"]["threads"][0]["id"]
        self.action(player, "reply", threadId=thread_id, text="반가워요.")
        self.action(player, "select", threadId=thread_id)
        self.action(player, "select", threadId=None)
        self.action(player, "demo_finish")
        result = self.state(player)["love"]
        self.assertIsNone(result["selected"])
        self.assertIsNone(result["match"])
        self.action(player, "demo_end")

    def test_혼자_체험_권한은_일반_방과_분리(self):
        self.api("/api/demo", body={"mode": "없는 모드"}, status=400)
        demo = self.demo("love")
        self.api(
            "/api/join", body={"code": demo["code"], "nickname": "달고래"}, status=(400, 403, 404, 409)
        )
        self.action(demo["token"], "close", status=(400, 403, 409))
        room, players = self.room("love", ["따뜻한구름", "반달젤리"])
        self.action(room["token"], "start")
        for token in (room["token"], *players.values()):
            with self.subTest(역할=self.state(token)["role"]):
                self.assertFalse(self.state(token).get("demo", False))
                self.action(token, "demo_finish", status=(400, 403, 409))
                self.action(token, "demo_end", status=(400, 403, 409))
                self.assertEqual(self.state(token)["phase"], "active")
        self.action(demo["token"], "demo_end")
        self.state(demo["token"], status=401)
        self.assertEqual(self.state(room["token"])["phase"], "active")
        self.action(room["token"], "end")

    def test_혼자_체험은_마감_후에도_결과를_볼_수_있고_이후_만료(self):
        started = 20_000_000
        with patch("game.now_ms", return_value=started) as clock:
            player = self.demo("manitto")["token"]
            deadline = self.state(player)["deadline"]
            self.assertEqual(deadline, started + 10 * 60_000)
            clock.return_value = deadline
            self.assertEqual(self.state(player)["phase"], "closed")
            self.action(player, "demo_finish")
            self.assertEqual(self.state(player)["phase"], "revealed")
            clock.return_value = started + 30 * 60_000 - 1
            self.assertEqual(self.state(player)["phase"], "revealed")
            clock.return_value += 1
            self.state(player, status=401)


    def test_manitto_guess_candidates_include_other_players_only(self):
        room, guests = self.room("manitto", ["Cloud", "Star"], host_nickname="Host")
        host = room["token"]
        self.action(host, "start", missions=["Say something kind"])

        state = self.state(host)
        self.assertEqual(state["me"]["realName"], "Host 실명")
        candidates = state["manitto"]["guessCandidates"]
        self.assertEqual(
            {candidate["nickname"] for candidate in candidates},
            {"Cloud", "Star"},
        )
        self.assertNotIn(state["me"]["id"], {candidate["id"] for candidate in candidates})

    def test_love_selection_can_be_cleared(self):
        room, guests = self.room("love", ["Guest"])
        host = room["token"]
        guest_id = self.state(guests["Guest"])["me"]["id"]
        self.action(host, "start")

        self.action(host, "select", playerId=guest_id)
        self.assertEqual(self.state(host)["love"]["selected"], guest_id)

        self.action(host, "select", playerId="")
        self.assertIsNone(self.state(host)["love"]["selected"])

        self.action(host, "select", playerId=guest_id)
        self.action(host, "select", playerId=None)
        self.assertIsNone(self.state(host)["love"]["selected"])

if __name__ == "__main__":
    unittest.main()
