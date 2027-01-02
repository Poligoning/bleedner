import http.client, json, os, signal, socket, subprocess, tempfile, threading, time
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
LOCAL = "127.0.0.1"


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def free_port():
    while True:
        with socket.socket() as s:
            s.bind((LOCAL, 0))
            port = s.getsockname()[1]
        if port >= 1024 and port != 34873:
            return port


class Server:
    def __init__(s, where, script, *more, port=None):
        s.port = port or free_port()
        s.log = tempfile.TemporaryFile()
        s.p = subprocess.Popen([BLEEDNER, "sync", "--port", str(s.port), *more, script], cwd=where, stdin=subprocess.DEVNULL, stdout=s.log, stderr=s.log)
        end = time.monotonic() + 20
        while s.p.poll() is None:
            try:
                socket.create_connection((LOCAL, s.port), 1).close()
                return
            except OSError:
                if time.monotonic() > end:
                    raise
                time.sleep(0.02)
        raise AssertionError(s.said())

    def said(s):
        s.log.flush()
        return os.pread(s.log.fileno(), 1 << 20, 0).decode()

    def get(s, path, host=None, method="GET"):
        c = http.client.HTTPConnection(LOCAL, s.port, timeout=30)
        try:
            c.request(method, path, headers={"Host": host} if host else {})
            r = c.getresponse()
            return r.status, r.read(), {k.lower(): v for k, v in r.getheaders()}
        finally:
            c.close()

    def state(s):
        code, body, _ = s.get("/v1/state")
        assert code == 200, body
        return json.loads(body)

    def model(s, rev=None):
        code, body, _ = s.get("/v1/model" + ("" if rev is None else "?rev=%d" % rev))
        assert code == 200, (code, body[:300])
        return json.loads(body)

    def until(s, fine, seconds=30):
        end = time.monotonic() + seconds
        while True:
            state = s.state()
            if fine(state):
                return state
            if time.monotonic() > end:
                raise AssertionError("still %s\n%s" % (state, s.said()))
            time.sleep(0.05)

    def ready(s, rev=1):
        return s.until(lambda x: x["rev"] >= rev and not x["busy"])

    def raw(s, data, seconds=20):
        with socket.create_connection((LOCAL, s.port), seconds) as c:
            try:
                c.sendall(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return everything(c)

    def end(s, how=signal.SIGINT):
        if s.p.poll() is None:
            s.p.send_signal(how)
        try:
            return s.p.wait(20)
        finally:
            if s.p.poll() is None:
                s.p.kill()
                s.p.wait()


def everything(c):
    out = b""
    while True:
        try:
            got = c.recv(65536)
        except ConnectionResetError:
            return out
        if not got:
            return out
        out += got


def code_of(answer):
    return int(answer.split(b" ", 2)[1]) if answer else 0
