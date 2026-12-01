import argparse
import io
import ipaddress
import json
import re
import socket
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from game import Game, GameError

try:
    import qrcode
except ImportError:
    qrcode = None


STATIC = Path(__file__).resolve().parent / "static"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def local_addresses():
    try:
        records = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    addresses = {ipaddress.IPv4Address(record[4][0]) for record in records}
    return sorted(str(address) for address in addresses if address.is_private
                  and not address.is_loopback and not address.is_link_local)


class EventServer(ThreadingHTTPServer):
    def __init__(self, host, port, public_url):
        super().__init__((host, port), EventHandler)
        self.game = Game()
        self.public_url = public_url
        self.addresses = local_addresses() if host == "0.0.0.0" else []
        if host not in {"0.0.0.0", "127.0.0.1", "localhost"}:
            self.addresses = [str(self.server_address[0])]

    def join_url(self, code, request_host):
        base = self.public_url
        if not base:
            port = self.server_address[1]
            try:
                host = urlsplit(f"//{request_host}").hostname
            except ValueError:
                host = None
            if host in self.addresses:
                base = f"http://{host}:{port}"
            elif self.addresses:
                base = f"http://{self.addresses[0]}:{port}"
            else:
                base = f"http://127.0.0.1:{port}"
        return f"{base}/?{urlencode({'code': code})}"


class EventHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # 행사 중 참가자 접속과 입장 코드를 터미널에 남기지 않습니다.
        return

    def send_data(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_data(status, body, "application/json; charset=utf-8")

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise GameError("요청을 읽을 수 없어요. 화면을 새로고침해 주세요.", 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 20_000:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError) as error:
            raise GameError("입력 내용을 다시 확인해 주세요.", 400) from error
        return body

    def token(self):
        scheme, _, token = self.headers.get("Authorization", "").partition(" ")
        return token if scheme.lower() == "bearer" else ""

    def do_GET(self):
        path = urlsplit(self.path)
        try:
            if path.path in ASSETS:
                filename, content_type = ASSETS[path.path]
                self.send_data(200, (STATIC / filename).read_bytes(), content_type)
            elif path.path == "/api/state":
                state = self.server.game.state(self.token())
                if state["role"] == "host":
                    state["joinUrl"] = self.server.join_url(state["code"], self.headers.get("Host", ""))
                self.send_json(200, state)
            elif path.path == "/api/qr":
                code = parse_qs(path.query).get("code", [""])[0].upper()
                if not re.fullmatch(r"[A-Z0-9]{6}", code):
                    raise GameError("입장 코드를 확인해 주세요.")
                if qrcode is None:
                    raise GameError("입장 코드를 사용해 주세요.", 404)
                buffer = io.BytesIO()
                address = self.server.join_url(code, self.headers.get("Host", ""))
                qrcode.make(address, box_size=5, border=4).save(buffer, format="PNG")
                self.send_data(200, buffer.getvalue(), "image/png")
            else:
                raise GameError("페이지를 찾을 수 없어요.", 404)
        except GameError as error:
            self.send_json(error.status, {"error": str(error)})

    def do_POST(self):
        try:
            path = urlsplit(self.path).path
            if path not in {"/api/rooms", "/api/room-info", "/api/join", "/api/action", "/api/demo"}:
                raise GameError("페이지를 찾을 수 없어요.", 404)
            body = self.read_json()
            if path == "/api/rooms":
                result = self.server.game.create(body)
            elif path == "/api/room-info":
                result = self.server.game.room_info(body)
            elif path == "/api/join":
                result = self.server.game.join(body)
            elif path == "/api/demo":
                result = self.server.game.create_demo(body)
            else:
                result = self.server.game.action(self.token(), body.pop("action", None), body)
            self.send_json(200, result)
        except GameError as error:
            self.send_json(error.status, {"error": str(error)})


def make_server(host="127.0.0.1", port=8000, public_url=None):
    return EventServer(host, port, public_url)


def main():
    parser = argparse.ArgumentParser(description="놀자GO! 행사 서버")
    parser.add_argument("--host", default="127.0.0.1", help="접속을 받을 주소")
    parser.add_argument("--port", type=int, default=8000, help="접속 번호")
    parser.add_argument("--public-url", help="참가자에게 공유할 주소. 같은 와이파이의 서버 주소를 입력하세요.")
    parser.add_argument("--open", action="store_true", help="서버를 켠 뒤 기본 브라우저에서 놀자GO! 열기")
    args = parser.parse_args()
    public_url = args.public_url
    if public_url:
        try:
            address = urlsplit(public_url)
            valid = (
                address.scheme in {"http", "https"}
                and address.hostname
                and address.path in {"", "/"}
                and not (address.username or address.password or address.query or address.fragment)
                and (address.port is None or address.port > 0)
            )
        except ValueError:
            valid = False
        if not valid:
            parser.error("공유 주소를 확인해 주세요. 예: http://192.168.0.10:8000")
        public_url = public_url.rstrip("/")
    with make_server(args.host, args.port, public_url) as server:
        port = server.server_address[1]
        localhost = f"http://127.0.0.1:{port}"
        print(f"놀자GO!  {localhost}", flush=True)
        for address in server.addresses:
            print(f"같은 와이파이에서 접속  http://{address}:{port}", flush=True)
        if public_url:
            print(f"공유 주소  {public_url}", flush=True)
        if args.open:
            open_host = server.server_address[0]
            open_url = localhost if open_host == "0.0.0.0" else f"http://{open_host}:{port}"
            if not webbrowser.open(open_url):
                print("브라우저를 자동으로 열지 못했어요. 위 주소로 접속해 주세요.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n놀자GO!를 종료했어요.")


if __name__ == "__main__":
    main()
