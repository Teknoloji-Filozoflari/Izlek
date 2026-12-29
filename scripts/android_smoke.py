"""Try the built APK on a running emulator, with a real İzlek server.

    python scripts/android_smoke.py izlek.apk [picture folder]

The server runs here on a temporary folder; adb carries port 8095 of the emulator
to it. The emulator's own network sometimes never starts, so it is turned off. A
desktop library is synchronised through the same server. The app is reinstalled
and its data deleted, so never use a phone that is in use.
"""

from __future__ import annotations

import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "server")]

import uvicorn  # noqa: E402

from izlek.db.models import TrackingStatus  # noqa: E402
from izlek.sync.http import HttpTransport, connect  # noqa: E402
from izlek_server.app import create_app  # noqa: E402
from izlek_server.store import Store  # noqa: E402
from sync_support import Device  # noqa: E402

APP = "io.github.teknoloji_filozoflari.izlek"
PASSWORD = "gizli-parola"
PORT = 8095


def adb(*arguments: str, check: bool = True, timeout: float = 180) -> str:
    result = subprocess.run(
        ["adb", *arguments],
        capture_output=True, text=True, errors="replace", timeout=timeout,
    )
    if check and result.returncode:
        raise SystemExit(f"adb {' '.join(arguments)}\n{result.stdout}{result.stderr}")
    return result.stdout


def install(apk: Path) -> None:
    """Installing takes seconds, but on a fresh emulator it once hung for good."""
    try:
        adb("install", str(apk), timeout=90)
    except subprocess.TimeoutExpired:
        print("Kurulum takıldı, bir kez daha deneniyor", flush=True)
        adb("kill-server", check=False)
        adb("wait-for-device")
        adb("install", "-r", str(apk))


class Phone:
    def __init__(self, pictures: Path) -> None:
        self.pictures = pictures
        self.last = ""
        self.tapped = ""
        self.waited: set[str] = set()

    def nodes(self) -> list[ElementTree.Element]:
        """What is on the screen; empty while Android is still moving things."""
        adb("shell", "uiautomator", "dump", "/sdcard/window.xml", check=False)
        text = adb("exec-out", "cat", "/sdcard/window.xml", check=False)
        adb("shell", "rm", "-f", "/sdcard/window.xml")
        try:
            return list(ElementTree.fromstring(text[text.index("<") :]).iter("node"))
        except (ValueError, ElementTree.ParseError):
            return []

    def find(
        self, name: str, seconds: float = 40, scroll: bool = False
    ) -> ElementTree.Element:
        """An element by its test name, which Android sees as its resource id."""
        end = time.monotonic() + seconds
        covered = False
        looks = 0
        while time.monotonic() < end:
            nodes = self.nodes()
            shown = {
                node.get("resource-id"): node for node in reversed(nodes)
                if node.get("bounds") != "[0,0][0,0]"
            }
            if name in shown:
                return shown[name]
            if self.answer_system(nodes):
                covered, looks = True, 0
                continue
            # A system window can swallow the touch that should have led here. Its
            # target is then still there; while scrolling it may be a finished mark.
            if covered and not scroll and self.tapped in shown:
                looks += 1
                if looks == 2:
                    print(f"Pencere dokunuşu yuttu: {self.tapped}", flush=True)
                    self.press(shown[self.tapped])
                    covered = False
            if scroll:
                adb("shell", "input", "swipe", "500", "1200", "500", "700", "400")
        self.picture("bulunamadi")
        labels = (node.get("resource-id") or node.get("text") for node in self.nodes())
        seen = [label for label in labels if label]
        raise AssertionError(
            f"{name} ekranda yok; son dokunuş: {self.last}; görünenler: {seen}"
        )

    def answer_system(self, nodes: list[ElementTree.Element]) -> bool:
        """A slow emulator may ask what to do with one of its own apps: wait the
        first time, then close it, because a frozen one asks forever.

        The same question about İzlek itself is a fault.
        """
        shown = {node.get("resource-id"): node for node in nodes}
        close = shown.get("android:id/aerr_close")
        wait = shown.get("android:id/aerr_wait")
        if close is None and wait is None:
            return False
        heading = shown.get("android:id/alertTitle")
        title = heading.get("text", "") if heading is not None else ""
        print(f"Sistem penceresi: {title}", flush=True)
        assert "zlek" not in title, title  # Izlek or İzlek
        if wait is not None and (close is None or title not in self.waited):
            self.waited.add(title)
            self.press(wait)
        else:
            self.press(close)
        return True

    @staticmethod
    def press(node: ElementTree.Element) -> None:
        left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds", "")))
        adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))

    def tap(self, name: str, scroll: bool = False) -> None:
        node = self.find(name, scroll=scroll)
        while node.get("enabled") == "false":
            # Busy; one attempt at a silent server takes at most 30 seconds.
            time.sleep(1)
            node = self.find(name)
        self.press(node)
        self.last = f"{name} {node.get('bounds')}"
        self.tapped = name
        time.sleep(0.8)

    def tap_until(self, name: str, wanted: str) -> None:
        """Tap again once if nothing happened: an emulator that has just started
        can lose a touch (none of 100 were lost once it had settled)."""
        self.tap(name)
        end = time.monotonic() + 15
        while time.monotonic() < end:
            nodes = self.nodes()
            if any(node.get("resource-id") == wanted for node in nodes):
                return
            self.answer_system(nodes)
        print(f"Dokunuş kayboldu: {name}", flush=True)
        self.tap(name)
        self.find(wanted)

    def write(self, name: str, text: str) -> None:
        self.tap(name)
        adb("shell", "input", "text", text)
        time.sleep(0.5)

    def wait_text(self, name: str, wanted: str) -> None:
        end = time.monotonic() + 40
        text = ""
        while time.monotonic() < end:
            text = self.find(name).get("text", "")
            if wanted in text:
                return
        self.picture("beklenen-metin")
        raise AssertionError(f"{name}: {wanted!r} bekleniyordu, {text!r} var")

    def selected(self, name: str, scroll: bool = False) -> bool:
        return self.find(name, scroll=scroll).get("selected") == "true"

    def open(self) -> None:
        adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
        self.find("tab-more", 90)

    def kill(self) -> None:
        adb("shell", "am", "force-stop", APP)

    def back(self) -> None:
        adb("shell", "input", "keyevent", "4")
        time.sleep(0.8)

    def picture(self, name: str) -> None:
        self.pictures.mkdir(parents=True, exist_ok=True)
        shot = subprocess.run(
            ["adb", "exec-out", "screencap", "-p"], capture_output=True
        )
        (self.pictures / f"{name}.png").write_bytes(shot.stdout)


    def red_share(self) -> float:
        """How much of the screen is redder than it is green."""
        raw = subprocess.run(["adb", "exec-out", "screencap"], capture_output=True)
        width, height = struct.unpack("<II", raw.stdout[:8])
        pixels = raw.stdout[len(raw.stdout) - width * height * 4:]
        pairs = list(zip(pixels[::4 * 37], pixels[1::4 * 37], strict=True))
        return sum(red > green + 15 for red, green in pairs) / len(pairs)


def until(what: str, check, seconds: float = 40) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            print("Tamam:", what, flush=True)
            return
        time.sleep(1)
    raise AssertionError(what)


def serve(folder: Path) -> tuple[uvicorn.Server, threading.Thread]:
    store = Store(folder / "server.sqlite3")
    server = uvicorn.Server(uvicorn.Config(
        create_app(store, PASSWORD), host="127.0.0.1", port=PORT, log_level="warning"
    ))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit("Sunucu açılamadı")
        time.sleep(0.05)
    return server, thread


def online() -> bool:
    """Whether the emulator reaches the server here through adb."""
    adb("reverse", f"tcp:{PORT}", f"tcp:{PORT}", check=False)
    probe = f"echo | nc -w 2 127.0.0.1 {PORT} >/dev/null 2>&1 && echo acik"
    return "acik" in adb("shell", probe, check=False)


def walk(phone: Phone, desktop: Device, stop, start) -> None:
    phone.open()
    phone.picture("1-ilk-acilis")
    phone.tap_until("tab-more", "more-server")
    phone.tap("more-server")
    phone.write("server-address", f"127.0.0.1:{PORT}")
    phone.write("server-password", PASSWORD)
    adb("shell", "input", "keyevent", "111")
    phone.tap("server-connect", scroll=True)
    phone.wait_text("server-state", "Connected")
    phone.picture("2-sunucu")
    phone.back()
    phone.tap("tab-movies")
    phone.tap_until("card-movie:603", "status-WATCHED")
    print("Tamam: bilgisayardaki film telefona geldi", flush=True)

    # Without a TMDb token everything personal still works.
    phone.tap("status-WATCHED")
    phone.tap("rate-9", scroll=True)
    phone.picture("3-film")

    def arrived() -> bool:
        desktop.sync()
        row = desktop.row(603)
        return row.status == TrackingStatus.WATCHED and row.personal_rating == 9

    until("telefondaki işaret bilgisayara geldi", arrived)

    # The last mark survives when Android kills the app, also without a server.
    stop()
    phone.tap("favorite")
    phone.kill()
    phone.open()
    phone.tap("tab-movies")
    phone.tap_until("card-movie:603", "status-WATCHED")
    assert phone.selected("favorite") and phone.selected("status-WATCHED")
    print("Tamam: kapatılan uygulama son işareti korudu", flush=True)
    phone.back()

    adb("shell", "settings", "put", "system", "font_scale", "1.3")
    adb("shell", "settings", "put", "system", "accelerometer_rotation", "0")
    adb("shell", "settings", "put", "system", "user_rotation", "1")
    time.sleep(3)
    phone.find("tab-more")
    phone.picture("4-yatay-buyuk-yazi")
    adb("shell", "settings", "put", "system", "user_rotation", "0")
    adb("shell", "settings", "put", "system", "font_scale", "1.0")
    time.sleep(3)

    start()
    phone.tap("tab-more")
    phone.tap("more-server")
    phone.tap("sync-now")

    def favorite() -> bool:
        desktop.sync()
        return bool(desktop.row(603).favorite)

    until("çevrimdışı işaret sonradan gönderildi", favorite)
    phone.back()

    phone.tap("more-settings")
    phone.tap("language-tr", scroll=True)
    phone.back()

    # The drawn backgrounds are resources that shrinking the app could drop.
    phone.tap_until("more-settings", "settings-look")
    phone.tap_until("settings-look", "preset-cinema")
    phone.tap("preset-cinema")
    phone.picture("5-gorunum")
    phone.kill()
    phone.open()
    until("seçilen arka plan görünüyor", lambda: phone.red_share() > 0.2)
    phone.picture("5-sinema")
    phone.tap("tab-more")

    phone.tap("more-backup")
    phone.picture("5-yedek")
    phone.back()
    phone.tap("more-about")
    phone.picture("6-hakkinda")


def main() -> None:
    apk = Path(sys.argv[1])
    pictures = Path(sys.argv[2] if len(sys.argv) > 2 else "android-pictures")
    adb("uninstall", APP, check=False)
    install(apk)
    for radio in ("wifi", "data"):
        adb("shell", "svc", radio, "disable", check=False)
    adb("logcat", "-c")
    phone = Phone(pictures)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        running = [serve(folder)]

        def stop() -> None:
            server, thread = running.pop()
            server.should_exit = True
            thread.join(20)

        address = f"127.0.0.1:{PORT}"
        link = HttpTransport(address, connect(address, PASSWORD, "Masaüstü"))
        desktop = Device(folder / "desktop.sqlite3", link)
        desktop.title(603, name="Matrix")
        desktop.edit(603, status=TrackingStatus.PLANNED)
        desktop.sync()
        until("emülatör sunucuya ulaşıyor", online, 120)
        try:
            walk(phone, desktop, stop, lambda: running.append(serve(folder)))
        except BaseException:
            phone.picture("hata")
            print(adb("logcat", "-d", "-s", "ActivityManager:E", check=False)[-6000:])
            log = adb("logcat", "-d", "*:W", "ReactNativeJS:V", check=False)
            print(log[-12000:])
            raise
        finally:
            if running:
                stop()
    crashes = adb("logcat", "-d", "-b", "crash", check=False)
    assert APP not in crashes, crashes
    print("APK emülatörde baştan sona çalıştı")


if __name__ == "__main__":
    main()
