"""원본 웹 화면의 API 요청을 Streamlit의 Python Game으로 전달한다."""
import base64
from io import BytesIO
from urllib.parse import urlencode

import qrcode
from game import GameError


def dispatch(game, request, base_url):
    request_id = request.get("id")
    try:
        path = request.get("path")
        token = request.get("token")
        body = request.get("body")
        if path == "/api/state":
            result = game.state(token)
            if result["role"] == "host":
                result["joinUrl"] = base_url.rstrip("/") + "/?" + urlencode({"code": result["code"]})
                buffer = BytesIO()
                qrcode.make(result["joinUrl"], box_size=5, border=4).save(buffer, format="PNG")
                result["qrData"] = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
        else:
            if not isinstance(body, dict):
                raise GameError("입력 내용을 다시 확인해 주세요.")
            if path == "/api/rooms":
                result = game.create(body)
            elif path == "/api/room-info":
                result = game.room_info(body)
            elif path == "/api/join":
                result = game.join(body)
            elif path == "/api/demo":
                result = game.create_demo(body)
            elif path == "/api/action":
                result = game.action(token, body.get("action"), {k: v for k, v in body.items() if k != "action"})
            else:
                raise GameError("페이지를 찾을 수 없어요.", 404)
        return {"id": request_id, "status": 200, "body": result}
    except Exception as error:
        # Streamlit may reload game.py while this module still holds the
        # previous GameError class object. Handle that same exception class
        # across module reloads without hiding unrelated programming errors.
        if not isinstance(error, GameError) and error.__class__.__name__ != "GameError":
            raise
        return {"id": request_id, "status": getattr(error, "status", 400), "body": {"error": str(error)}}
