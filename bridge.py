#!/usr/bin/env python3
"""RTSP-to-NDI camera bridge. Python 3.9+, FFmpeg and official NDI SDK."""
import argparse, socket, struct
import control
import production, tally, multiview
import relay
import capacity
import base64
import ctypes
import fcntl
import getpass
import hmac
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import threading
import time
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "ptz-studio" / "cameras.json"
LIB = ROOT / "libbridge.so"
ID = re.compile(r"^[a-zA-Z0-9_-]{1,48}$")
MAX_CAMERAS = 32


def validated(data):
    if not isinstance(data, dict):
        raise ValueError("Ogiltig kamerakonfiguration.")
    name = str(data.get("name", "")).strip()
    if not name or len(name.encode("utf-8")) > 180 or re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
        raise ValueError("Ange ett giltigt NDI-namn (max 180 byte).")
    url = str(data.get("url", "")).strip()
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("rtsp", "rtsps") or not parsed.hostname or len(url) > 4096 or any(ord(c) < 33 for c in url):
            raise ValueError()
        _ = parsed.port
    except ValueError:
        raise ValueError("Ange en giltig rtsp:// eller rtsps://-adress. URL-koda specialtecken.")
    transport = data.get("transport", "tcp")
    if transport not in ("tcp", "udp"):
        raise ValueError("Transport måste vara TCP eller UDP.")
    resolution = data.get("resolution", "auto")
    if resolution not in ("auto", "1280x720", "1920x1080", "3840x2160"):
        raise ValueError("Ogiltig upplösning.")
    fps = str(data.get("fps", "auto"))
    if fps not in ("auto", "25", "30", "50", "60", "30000/1001", "60000/1001"):
        raise ValueError("Ogiltig bildfrekvens.")
    for key in ("audio", "enabled"):
        if key in data and not isinstance(data[key], bool):
            raise ValueError("Ogiltigt val för " + key)
    slot = data.get("ptz", 0)
    if type(slot) is not int or not 0 <= slot <= MAX_CAMERAS:
        raise ValueError("IRIZ-kanal måste vara 0–32.")
    mode = data.get("relay", "off")
    if mode not in ("off","copy",*relay.PROFILES) or (mode!="off" and not slot):
        raise ValueError("Välj en IRIZ-kanal för RTSP-proxyn.")
    substream=data.get("substream","") if mode!="off" else ""
    if not isinstance(substream,str): raise ValueError("Ogiltig delström")
    relay.proxy_source(url,substream)
    gpu=data.get('gpu','cpu')
    feed=data.get('feed','auto')
    standby=data.get('standby',False)
    if gpu not in relay.DECODERS or type(standby)!=bool or feed not in ('auto','main','shared','640x360','1280x720'):
        raise ValueError('Kontrollera videoprofilen.')
    if feed=='shared' and mode=='off': raise ValueError('Delad bild kräver en aktiv IRIZ-proxy.')
    if feed in ('640x360','1280x720'): relay.proxy_source(url,feed)
    step=data.get("focus_step",0)
    if type(step)!=int or step not in (0,10,40,100,-10,-40,-100):
        raise ValueError("Ogiltigt fokussteg")
    vmix=data.get("vmix",0)
    if type(vmix)!=int or not 0<=vmix<=1000:
        raise ValueError("Ogiltigt vMix-ingångsnummer")
    return dict(**control.settings(data),feed=feed,gpu=gpu,standby=standby,substream=substream,vmix=vmix,focus_step=step,relay=mode, ptz=slot, name=name, url=url, transport=transport, resolution=resolution,
                fps=fps, audio=data.get("audio", True), enabled=data.get("enabled", False))


def load_config(path):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or len(data) > MAX_CAMERAS:
        raise ValueError("Ogiltig konfigurationsfil.")
    result = {}
    seen = set()
    for key, value in data.items():
        if not ID.fullmatch(key):
            raise ValueError("Ogiltigt kamera-ID.")
        c = validated({"enabled":True,**value})
        if c["name"].casefold() in seen:
            raise ValueError("Dubbla NDI-namn i konfigurationen.")
        seen.add(c["name"].casefold())
        result[key] = c
    return result


def save_config(path, data):
    if not path.name.endswith(".capacity.json") and path.is_file():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass  # Keep the last readable backup during recovery.
        else:
            if previous != data:
                _write_json(path.with_name(path.name + ".bak"), previous)
    _write_json(path, data)


def _write_json(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".cameras-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class NDI:
    def __init__(self):
        try:
            self.lib = ctypes.CDLL(str(LIB))
        except OSError:
            raise RuntimeError("NDI-biblioteket saknas eller kan inte laddas. Kör bash install-ndi.sh --help.")
        p = ctypes.c_void_p
        i = ctypes.c_int
        for name, args, rest in (
            ("bridge_init", [], i), ("bridge_shutdown", [], None),
            ("bridge_create", [ctypes.c_char_p], p), ("bridge_destroy", [p], None),
            ("bridge_video", [p, p, i, i, i, i], i),
            ("bridge_audio", [p, p, i], i),
        ):
            fn = getattr(self.lib, name)
            fn.argtypes, fn.restype = args, rest
        if not self.lib.bridge_init():
            raise RuntimeError("NDI SDK kunde inte initieras (kontrollera SDK och CPU).")

    def receivers(self,sender):
        fn=getattr(self.lib,'NDIlib_send_get_no_connections',None)
        if fn is None: return None
        fn.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
        fn.restype=ctypes.c_int
        return fn(sender,0)

    def close(self):
        self.lib.bridge_shutdown()


def doctor():
    for command in ("ffmpeg", "ffprobe"):
        if not shutil.which(command):
            raise RuntimeError(command + " saknas i PATH.")
    ndi = NDI()
    sender = ndi.lib.bridge_create(b"RTSP bridge diagnostic")
    if not sender:
        ndi.close()
        raise RuntimeError("NDI-sändaren kunde inte skapas.")
    ndi.lib.bridge_destroy(sender)
    ndi.close()
    print("OK: FFmpeg, FFprobe, NDI SDK och skapande av NDI-sändare.")


def input_options(config):
    if urlsplit(config["url"]).scheme in ("rtsp", "rtsps"):
        return ["-rtsp_transport", config["transport"], "-timeout", "6000000"]
    return []  # internal fixture tests only


def probe(config):
    command = ["ffprobe", "-v", "error", *input_options(config),
               "-show_entries", "stream=codec_type,width,height,avg_frame_rate,r_frame_rate,sample_aspect_ratio",
               "-of", "json", config["url"]]
    try:
        result = sp.run(command, capture_output=True, timeout=15, check=True)
        streams = json.loads(result.stdout)["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        w, h = int(video["width"]), int(video["height"])
        if w <= 0 or h <= 0:
            raise ValueError()
    except (sp.SubprocessError, OSError, StopIteration, KeyError, ValueError):
        raise RuntimeError("Kan inte läsa RTSP-videon. Kontrollera adress, nätverk och inloggning.")
    if config["resolution"] != "auto":
        w, h = map(int, config["resolution"].split("x"))
    else:
        w, h = (w + 1) // 2 * 2, (h + 1) // 2 * 2
    if w > 3840 or h > 2160 or w < 2 or h < 2:
        raise RuntimeError("Upplösningen stöds inte i Auto; välj en fast upplösning upp till 4K.")
    rate = None
    for value in ([config["fps"]] if config["fps"] != "auto" else
                  [video.get("avg_frame_rate"), video.get("r_frame_rate"), "25"]):
        try:
            f = Fraction(value).limit_denominator(1001)
            if 1 <= f <= 120:
                rate = f
                break
        except (ValueError, TypeError, ZeroDivisionError):
            pass
    if rate is None:
        rate = Fraction(25)
    audio = config["audio"] and any(s["codec_type"] == "audio" for s in streams)
    return w, h, rate, audio


def ffmpeg_command(config, w, h, rate, audio_fd=None):
    f = f"{rate.numerator}/{rate.denominator}"
    vf = (f"bwdif=mode=send_frame:deint=interlaced,"
          f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={f}")
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
           *input_options(config), "-i", config["url"],
           "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", vf,
           "-c:v", "rawvideo", "-pix_fmt", "uyvy422", "-threads:v", "1",
           "-f", "rawvideo", "pipe:1"]
    if audio_fd is not None:
        cmd += ["-map", "0:a:0", "-vn", "-sn", "-dn", "-ac", "2", "-ar", "48000",
                "-c:a", "pcm_f32le", "-f", "f32le", f"pipe:{audio_fd}"]
    return relay.accelerated(cmd,config.get("gpu","cpu"))


def read_exact(file, buf):
    view = memoryview(buf)
    offset = 0
    while offset < len(view):
        n = file.readinto(view[offset:])
        if not n:
            return False
        offset += n
    return True


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


class FrameTap:
    """One local reader, bounded to one pending frame. Never wait on NDI's thread."""
    def __init__(self,path,w,h,rate=25):
        self.rate=float(rate)
        self.target=25
        self.credit=0
        self.ready=threading.Event()
        self.pending=None
        self.active=False
        self.server=socket.socket(socket.AF_UNIX)
        self.server.bind(path)
        self.server.listen(1)
        threading.Thread(target=self.send,args=(w,h),daemon=True).start()

    def offer(self,buf):
        if not self.active: return
        self.credit+=min(self.rate,self.target)
        if self.credit<self.rate: return
        self.credit-=self.rate
        if not self.ready.is_set():
            self.pending=bytes(buf)
            self.ready.set()

    def send(self,w,h):
        while True:
            try: conn,_=self.server.accept()
            except OSError: return
            with conn:
                try:
                    conn.settimeout(2)
                    request=conn.recv(1)
                    if not request or request[0] not in (15,25,30): continue
                    self.target=request[0]
                    self.credit=0
                    conn.sendall(struct.pack('!II',w,h))
                    self.ready.clear()
                    self.active=True
                    while self.ready.wait(3):
                        frame=self.pending
                        self.ready.clear()
                        conn.sendall(frame)
                except OSError: pass
                finally: self.active=False

def worker(config,tap_path=None):
    ndi = NDI()
    sender = ndi.lib.bridge_create(config["name"].encode())
    if not sender:
        ndi.close()
        raise RuntimeError("NDI-källan kunde inte skapas.")
    try:
        if config.get('standby'):
            os.nice(4)
        while True:
            while config.get('standby') and ndi.receivers(sender)==0:
                emit(state='idle',message='NDI vilar · väntar på mottagare',actual_fps=None,frames=0)
                time.sleep(1)
            emit(state="connecting",message="Ansluter till RTSP…")
            send_camera(config,tap_path,ndi,sender)
    finally:
        ndi.lib.bridge_destroy(sender)
        ndi.close()


def send_camera(config,tap_path,ndi,sender):
    w,h,rate,audio=probe(config)
    tap=None
    proc = None
    audio_thread = None
    audio_error = threading.Event()
    ar = aw = None
    try:
        if audio:
            ar, aw = os.pipe()
        proc = sp.Popen(ffmpeg_command(config, w, h, rate, aw),
                        stdout=sp.PIPE, stderr=sp.DEVNULL, stdin=sp.DEVNULL,
                        pass_fds=(aw,) if aw is not None else (), bufsize=0)
        if aw is not None:
            os.close(aw)
            aw = None

        def send_audio():
            try:
                # 20 ms of PCM at 48 kHz, stereo float32.
                buf = bytearray(960 * 2 * 4)
                cbuf = (ctypes.c_ubyte * len(buf)).from_buffer(buf)
                with os.fdopen(ar, "rb", buffering=0) as af:
                    while read_exact(af, buf):
                        if not ndi.lib.bridge_audio(sender, cbuf, 960):
                            audio_error.set()
                            return
            except (OSError, ValueError):
                audio_error.set()

        if audio:
            audio_thread = threading.Thread(target=send_audio, daemon=True)
            audio_thread.start()
        tap=None
        if tap_path:
            try: tap=FrameTap(tap_path,w,h,rate)
            except OSError: pass
        buf = bytearray(w * h * 2)
        cbuf = (ctypes.c_ubyte * len(buf)).from_buffer(buf)
        total = count = 0
        since = last_reader = time.monotonic()
        while read_exact(proc.stdout, buf):
            if audio_error.is_set():
                raise RuntimeError("Ljudströmmen kunde inte skickas.")
            if not ndi.lib.bridge_video(sender, cbuf, w, h, rate.numerator, rate.denominator):
                raise RuntimeError("Videobilden kunde inte skickas till NDI.")
            if tap: tap.offer(buf)
            total += 1
            count += 1
            now = time.monotonic()
            if total == 1 or now - since >= 2:
                if config.get('standby'):
                    if ndi.receivers(sender)!=0: last_reader=now
                    elif now-last_reader>=8: return
                fps_actual = None if total == 1 else round(count / (now - since), 1)
                emit(state="live", message="Skickar NDI", width=w, height=h,
                     target_fps=str(rate), actual_fps=fps_actual, audio=audio, frames=total)
                since, count = now, 0
        raise RuntimeError("RTSP-strömmen avbröts.")
    finally:
        if proc:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if proc.stdout:
                proc.stdout.close()
        if aw is not None:
            os.close(aw)
        if audio_thread:
            audio_thread.join(timeout=2)
            if audio_thread.is_alive():
                # Do not destroy a sender while another thread is inside SDK.
                os._exit(1)
        elif ar is not None:
            os.close(ar)
        if tap:
            try: tap.server.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            tap.server.close()
            Path(tap_path).unlink(missing_ok=True)


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=2)
    except sp.TimeoutExpired:
        pass
    # Worker early exit can leave FFmpeg in its process group.
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


class Stream:
    def __init__(self, config):
        self.pid=None
        self.tap_path=None
        self.config = config
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.info = {"state": "starting", "message": "Startar…", "retries": 0}
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def status(self):
        with self.lock:
            return dict(self.info)

    def set(self, **kw):
        with self.lock:
            self.info.update(kw)

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=5)
        return not self.thread.is_alive()

    def loop(self):
        retries = 0
        while not self.stop_event.is_set():
            proc = None
            self.set(state="connecting", message="Ansluter till RTSP…",
                     retries=retries, actual_fps=None, width=None, height=None, audio=None, frames=0)
            last = time.monotonic()
            live_since = None
            directory=None
            reason = "Anslutningen avbröts."
            try:
                directory=tempfile.TemporaryDirectory(prefix="ptz-",dir="/tmp")
                self.tap_path=directory.name+"/video"
                proc = sp.Popen([sys.executable, str(ROOT / "bridge.py"), "_worker", self.tap_path],
                                stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL,
                                start_new_session=True, bufsize=0)
                self.pid=proc.pid
                proc.stdin.write(json.dumps(self.config).encode())
                proc.stdin.close()
                with selectors.DefaultSelector() as sel:
                    sel.register(proc.stdout, selectors.EVENT_READ)
                    pending = b""
                    while not self.stop_event.is_set():
                        events = sel.select(0.35)
                        if events:
                            data = os.read(proc.stdout.fileno(), 65536)
                            if not data:
                                break
                            pending += data
                            if len(pending) > 65536:
                                break
                            while b"\n" in pending:
                                line, pending = pending.split(b"\n", 1)
                                try:
                                    item = json.loads(line)
                                except ValueError:
                                    continue
                                last = time.monotonic()
                                if item.get("state") == "error":
                                    reason = item.get("message", reason)
                                else:
                                    self.set(**item)
                                    if item.get("state") == "live" and live_since is None:
                                        live_since = last
                        if time.monotonic() - last > 32:
                            reason = "Ingen videobild inom 32 sekunder."
                            break
            except (OSError, ValueError):
                reason = "Konverteringsprocessen kunde inte starta."
            finally:
                if proc:
                    kill_group(proc)
                    if proc.stdout:
                        proc.stdout.close()
                    if proc.stdin and not proc.stdin.closed:
                        proc.stdin.close()
            self.pid=None
            self.tap_path=None
            if directory: directory.cleanup()
            if self.stop_event.is_set():
                break
            if live_since is not None and time.monotonic() - live_since > 20:
                retries = 0
            retries += 1
            delay = min(3 * 2 ** min(retries - 1, 4), 30)
            self.set(state="retrying", message=f"{reason} Nytt försök om {delay} s.",
                     retries=retries, actual_fps=None)
            self.stop_event.wait(delay)
        self.set(state="stopped", message="Stoppad", actual_fps=None)


def ndi_available():
    if not LIB.is_file():
        return False
    try:
        # Keep SDK errors, including native crashes, outside the web server.
        result = sp.run([sys.executable, str(ROOT / "bridge.py"), "doctor"],
                        stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=15)
        return result.returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


NDI_OFF = "NDI är avstängt. Kör bash install-ndi.sh --help för installation."


class Manager:
    def __init__(self, path, bind=None, controller="192.168.2.119"):
        self.netfile = path.with_suffix(".network.json")
        self.choice = json.loads(self.netfile.read_text())["bind"] if self.netfile.exists() else (bind or "auto")
        bind = relay.local_ip(controller) if self.choice == "auto" else control.address(self.choice)
        self.bind, self.controller = bind, controller
        self.listeners = {}
        self.path = path
        self.capacity=capacity.Test(path.with_suffix(".capacity.json"),save_config)
        self.lock = threading.RLock()
        self.cameras = load_config(path)
        self.ndi_ready = ndi_available()
        if not self.ndi_ready:
            for camera in self.cameras.values():
                camera["enabled"] = False
        control.check(self.cameras)
        self.vmfile=path.with_suffix(".vmix.json")
        self.monitor=production.Monitor()
        self.monitor.gpu_status={}
        self.gpu_pending=set()
        if self.vmfile.exists():
            self.monitor.host=json.loads(self.vmfile.read_text())["host"]
        self.tally=tally.Hub(path.with_suffix(".tally.json"),self.monitor,self.cameras,save_config)
        self.proxy = relay.Relay(controller)
        self.accessfile=path.with_suffix(".rtsp.json")
        if self.accessfile.exists():
            self.proxy.policy=relay.access(json.loads(self.accessfile.read_text()),{})
        self.gridfile=path.with_suffix(".grid.json")
        self.gridcfg={**multiview.DEFAULT,**(json.loads(self.gridfile.read_text()) if self.gridfile.exists() else {})}
        if not self.ndi_ready:
            self.gridcfg["ndi"] = False
        self.grid=None
        self.streams = {}
        self.monitor.streams=self.streams
        self.restart_grid()
        for key, config in self.cameras.items():
            if config["ptz"]:
                self.listeners[key] = control.Listener(config, bind, controller)
            if config["enabled"]:
                self.streams[key] = Stream(config)

    def check_gpu(self):
        for mode in {c.get("gpu","cpu") for c in self.cameras.values()}-{"cpu"}-self.gpu_pending:
            def check(option):
                flags=relay.decoder(option)
                self.monitor.gpu_status[option]=' '.join(flags[1::2]) if flags else 'CPU · GPU-test misslyckades'
            self.gpu_pending.add(mode)
            threading.Thread(target=check,args=(mode,),daemon=True).start()

    def restart_grid(self):
        self.check_gpu()
        if self.grid: self.grid.close()
        self.monitor.proxy=self.proxy
        self.proxy.sleep_grid=self.gridcfg.get('sleep',False)
        self.proxy.multiview=self.gridcfg["rtsp"] and multiview.Image is not None
        self.proxy.sync(self.cameras)
        transport="udp" if self.proxy.policy["output"]=="udp" else "tcp"
        self.monitor.frame=self.tally.frame
        self.grid=multiview.Grid(self.gridcfg,self.cameras,self.monitor,transport)

    def set_grid(self,data):
        with self.lock:
            if not self.ndi_ready and isinstance(data, dict) and data.get("ndi"):
                raise ValueError(NDI_OFF)
            cfg=multiview.validate(data,self.cameras)
            if cfg!=self.gridcfg:
                save_config(self.gridfile,cfg)
                self.gridcfg=cfg
                self.restart_grid()

    def set_access(self,data):
        with self.lock:
            policy=relay.access(data,self.proxy.policy)
            save_config(self.accessfile,policy)
            if policy!=self.proxy.policy:
                self.proxy.close()
                self.proxy.policy=policy
                self.restart_grid()

    def network(self):
        with self.lock:
            return dict(access={k:v for k,v in self.proxy.policy.items() if k!='password'},
                        has_password=bool(self.proxy.policy['password']),addresses=control.interfaces(), choice=self.choice, active=self.bind,
                        auto=relay.local_ip(self.controller), controller=self.controller)

    def set_network(self, choice):
        with self.lock:
            if choice != "auto" and choice not in control.interfaces():
                raise ValueError("Adressen finns inte på servern. Uppdatera listan.")
            bind = relay.local_ip(self.controller) if choice=="auto" else choice
            if bind == "0.0.0.0":
                raise ValueError("Ingen väg till IRIZ. Välj en lokal adress.")
            save_config(self.netfile, {"bind":choice})
            self.choice = choice
            if bind == self.bind:
                return
            for listener in self.listeners.values():
                listener.w.stop.set()
            for listener in self.listeners.values():
                listener.stop()
            self.bind = bind
            self.listeners = {key: control.Listener(cfg, bind, self.controller)
                              for key,cfg in self.cameras.items() if cfg["ptz"]}

    def list(self):
        with self.lock:
            result = []
            for key, cfg in self.cameras.items():
                safe = {k: v for k, v in cfg.items() if k not in ("url","control_secret")}
                safe["ndi_ready"] = self.ndi_ready
                safe["audio_enabled"] = safe.pop("audio")
                safe["id"] = key
                if cfg.get('gpu','cpu')!='cpu':
                    safe['decoder']=self.monitor.gpu_status.get(cfg['gpu'],'Kontrollerar…')
                safe["lamp"]=self.tally.public(key)
                safe["source_host"] = urlsplit(cfg["url"]).hostname
                safe.update(self.streams[key].status() if key in self.streams else
                            {"state": "stopped", "message": "Stoppad", "retries": 0})
                if cfg["relay"] != "off":
                    host = self.bind if self.bind != "0.0.0.0" else relay.local_ip(self.controller)
                    counts=self.proxy.counts
                    route='cam'+str(cfg['ptz'])
                    safe['sessions']=self.proxy.sessions.get(route,[]) if counts is not None else []
                    progress=self.proxy.progress.get(route)
                    if progress and time.monotonic()-progress[0]<4:
                        safe['proxy_fps'],safe['proxy_speed']=progress[2:]
                        safe.update(self.proxy.quality.get(route,{}))
                    safe['last_session']=self.proxy.history.get(route)
                    safe['readers']=counts.get('cam'+str(cfg['ptz']),0) if counts is not None else None
                    safe.update(proxy_url=f"rtsp://{host}:8554/cam{cfg['ptz']}", proxy_state=self.proxy.state)
                listener = self.listeners.get(key)
                safe.update(bind=self.bind, controller=self.controller)
                if listener:
                    w = listener.w
                    safe["visca_feedback"]=getattr(w,"feedback",{})
                    safe["wb_result"]=getattr(w,"wb_result","")
                    safe.update(ptz_state=w.status, ptz_last=w.last, ptz_error=w.error)
                result.append(safe)
            return result

    def change(self, action, key, data=None):
        with self.lock:
            if not isinstance(key, str) or not ID.fullmatch(key):
                raise ValueError("Ogiltigt kamera-ID.")
            new = dict(self.cameras)
            if action == "add":
                if key in new:
                    raise ValueError("Kamera-ID används redan.")
                if len(new) >= MAX_CAMERAS:
                    raise ValueError("För många kameror.")
                new[key] = validated(data)
            elif key not in new:
                raise ValueError("Kameran finns inte.")
            elif action == "edit":
                if not isinstance(data, dict):
                    raise ValueError("Ogiltig konfigurering.")
                patch = dict(data)
                if not patch.get("url"):
                    patch.pop("url", None)
                new[key] = validated(control.merge(new[key],patch))
            elif action == "delete":
                del new[key]
            elif action in ("start", "stop"):
                new[key] = {**new[key], "enabled": action == "start"}
            else:
                raise ValueError("Okänd åtgärd.")
            if not self.ndi_ready and key in new and new[key]["enabled"]:
                if action == "start":
                    raise ValueError(NDI_OFF)
                new[key]["enabled"] = False
            if len({c["name"].casefold() for c in new.values()}) != len(new):
                raise ValueError("NDI-namnet används redan.")
            if self.gridcfg['ndi'] and any(c['name'].casefold()==multiview.NAME.casefold() for c in new.values()):
                raise ValueError('NDI-namnet för multivyn är upptaget')
            if new == self.cameras:
                return
            control.check(new)
            before, after = self.cameras.get(key), new.get(key)
            ptz_change = control.signature(before) != control.signature(after)
            def video(row):
                return {k:v for k,v in row.items() if k not in ("ptz","relay","feed","substream","focus_step","vmix","protocol","control_host","control_user","control_port","control_secret","profile")} if row else None
            video_change = video(before) != video(after)
            old = self.streams.get(key) if video_change else None
            if old and not old.stop():
                raise RuntimeError("Kameraprocessen stoppas; försök igen.")
            if old:
                self.streams.pop(key, None)
            try:
                save_config(self.path, new)
            except OSError:
                previous = self.cameras.get(key)
                if old and previous and previous["enabled"]:
                    self.streams[key] = Stream(previous)
                raise
            self.cameras = new
            self.check_gpu()
            self.tally.sync(new)
            if key in self.gridcfg["slots"] and any((before or {}).get(k)!=(after or {}).get(k) for k in ("url","name","transport","vmix","feed","ptz","relay","substream","gpu")):
                if not after:
                    self.gridcfg["slots"]=["" if k==key else k for k in self.gridcfg["slots"]]
                    save_config(self.gridfile,self.gridcfg)
                self.restart_grid()
            else:
                self.proxy.sync(new)
            if ptz_change:
                listener = self.listeners.pop(key, None)
                if listener:
                    listener.stop()
                if after and after["ptz"]:
                    self.listeners[key] = control.Listener(after, self.bind, self.controller)
            if video_change and key in new and new[key]["enabled"]:
                self.streams[key] = Stream(new[key])

    def close(self):
        self.capacity.close()
        with self.lock:
            for listener in self.listeners.values():
                listener.w.stop.set()
            self.grid.close()
            self.tally.close()
            self.monitor.stop.set()
            self.proxy.close()
            for stream in self.streams.values():
                stream.stop_event.set()
            for listener in self.listeners.values():
                listener.stop()
            for stream in self.streams.values():
                stream.stop()


class Handler(BaseHTTPRequestHandler):
    server_version = "CameraBridge/1.0"
    def log_message(self, *_):
        pass  # do not log requests or RTSP credentials

    def reply(self, status, body, mime="application/json", headers=None):
        raw = json.dumps(body, ensure_ascii=False).encode() if mime == "application/json" else body
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def authorize(self):
        password = self.server.password
        if password:
            expected = "Basic " + base64.b64encode(("bridge:" + password).encode()).decode()
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected.encode()):
                self.reply(401, {"error": "Inloggning krävs."},
                           headers={"WWW-Authenticate": 'Basic realm="Camera Bridge", charset="UTF-8"'})
                return False
        else:
            host = self.headers.get("Host", "").lower()
            allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.server.server_port == 80:
                allowed |= {"127.0.0.1", "localhost"}
            if host not in allowed:
                self.reply(403, {"error": "Endast lokal åtkomst."})
                return False
        return True

    def do_GET(self):
        if not self.authorize():
            return
        if self.path in ("/","/classic"):
            page = (ROOT / "dashboard.html").read_bytes()
            if self.server.manager.ndi_ready:
                page = page.replace(b"const ndiReady=false;", b"const ndiReady=true;")
            self.reply(200, page, "text/html; charset=utf-8")
        elif self.path == "/api/grid":
            m=self.server.manager
            with m.lock:
                g=m.grid
                addr=m.bind if m.bind!="0.0.0.0" else relay.local_ip(m.controller)
                self.reply(200,dict(cfg=m.gridcfg,ndi_ready=m.ndi_ready,ready=multiview.Image is not None,status=g.status.copy(),
                                    live=[k for k,owner in g.owners.items() if time.monotonic()-g.frames.get(owner,(-10,))[0]<2],
                                    errors=g.errors.copy(),rates=g.rates.copy(),routes=g.routes.copy(),skipped=g.skipped.copy(),gaps=g.gaps.copy(),overruns=g.overruns,url=f"rtsp://{addr}:8554/multiview"))
        elif self.path.startswith("/multiview.mjpg"):
            g=self.server.manager.grid
            if not g.active or not g.c['web']: return self.reply(404,{})
            self.send_response(200)
            self.send_header("Content-Type","multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.connection.settimeout(3)
            seq=0
            try:
                while not g.stop.is_set():
                    g.view_until=time.monotonic()+2
                    pair=g.jpeg
                    if not pair or pair[0]==seq:
                        with g.ready:
                            g.ready.wait_for(lambda: g.jpeg is not pair or g.stop.is_set(),.5)
                        continue
                    seq,jpeg=pair
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "+str(len(jpeg)).encode()+b"\r\n\r\n")
                    self.wfile.write(jpeg)
                    self.wfile.write(b"\r\n")
            except OSError: pass
        elif self.path == "/api/capacity":
            self.reply(200,self.server.manager.capacity.snapshot())
        elif self.path == "/api/production":
            m=self.server.manager
            mix=m.tally.mix
            self.reply(200,dict(**m.monitor.sample(),costs=m.monitor.performance(m),timings=m.grid.timings.copy(),budget=round(1000/m.grid.c["fps"],1),mix={k:v for k,v in mix.config.items() if k!='password'},connections=mix.status,
                catalog=dict(mix.catalog,vmix=m.monitor.inputs),
                frames={k:m.tally.frame(k,r) for k,r in list(m.cameras.items())}))
        elif self.path == "/api/network":
            self.reply(200, self.server.manager.network())
        elif self.path == "/api/cameras":
            self.reply(200, self.server.manager.list())
        else:
            self.reply(404, {"error": "Sidan finns inte."})

    def do_POST(self):
        if not self.authorize():
            return
        if self.path != "/api/change":
            return self.reply(404, {"error": "Sidan finns inte."})
        if self.headers.get("X-Bridge-Request") != "1" or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(403, {"error": "Ogiltig förfrågan."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                raise ValueError("Ogiltig storlek.")
            self.connection.settimeout(10)
            req = json.loads(self.rfile.read(length))
            if not isinstance(req, dict):
                raise ValueError("Ogiltig förfrågan.")
            if req.get("action") in ("benchmark","cancel-benchmark"):
                test=self.server.manager.capacity
                if req["action"]=="benchmark": test.start(req)
                else: test.cancel()
                return self.reply(200,test.snapshot())
            if req.get("action")=="grid":
                self.server.manager.set_grid(req)
                return self.reply(200,{"ok":True})
            if req.get("action") in ("mixers","lamp-config","lamp"):
                m=self.server.manager
                with m.lock:
                    if req["action"]!="lamp":
                        m.tally.settings(req,m.cameras)
                        return self.reply(200,{"ok":True})
                    lamp=m.tally.lamps[req["id"]]
                if req["mode"] not in ("read","on","off","auto","test","follow"):
                    raise ValueError("Felaktigt läge")
                try:
                    lamp.manual(req["mode"])
                except Exception as exc:
                    lamp.status=tally.error(exc)
                    return self.reply(502,{"error":lamp.status})
                return self.reply(200,{"ok":True})
            if req.get("action")=="camera-control":
                manager=self.server.manager
                with manager.lock:
                    cfg=manager.cameras[req["id"]]
                    if cfg["protocol"]!="axis" or not cfg["ptz"] or req.get("ip")!=control.credentials(cfg)[0]:
                        raise ValueError("Kontrollera Axis-kanalen")
                    gate=manager.listeners[req["id"]].w
                try: result=control.camera_command(cfg,req,gate)
                except Exception:
                    if req.get("cmd") in ("capture","set-capture"):
                        return self.reply(502,{"error":"Formatet kunde inte bekräftas. Vänta och läs om kameran före nästa byte. Kontrollera behörighet och eventuellt omstartsbehov."})
                    message="WDR saknas eller kunde inte bekräftas" if req.get("cmd") in ("wdr","ON","OFF") else "Kontrollera kamerans gränser, preset och behörigheter"
                    return self.reply(502,{"error":message})
                return self.reply(200,result)
            if req.get("action") == "focus-status":
                manager=self.server.manager
                with manager.lock:
                    cfg=manager.cameras[req["id"]]
                    if not cfg["ptz"] or cfg["protocol"]!="axis":
                        raise ValueError("Fokus kräver Axis")
                    ip,user,password=control.credentials(cfg)
                try:
                    pos=control.iriz.Axis(control.base(cfg),user,password,None).ptz(query="position")
                except Exception:
                    return self.reply(502, {"error":"Kunde inte läsa fokus från Axis."})
                return self.reply(200, {key:pos.get(key,"?") for key in ("focus","autofocus","zoom")})
            if req.get("action")=="vmix":
                host=control.address(req["host"]) if req["host"] else ""
                m=self.server.manager
                with m.lock:
                    save_config(m.vmfile,dict(host=host))
                    m.monitor.states=""
                    m.monitor.message="Ansluter" if host else "Av"
                    m.monitor.inputs=[]
                    m.monitor.host=host
                return self.reply(200,{"ok":True})
            if req.get("action") == "access":
                self.server.manager.set_access(req)
                return self.reply(200, {"ok": True})
            if req.get("action") == "network":
                self.server.manager.set_network(req["bind"])
                return self.reply(200, {"ok": True})
            if req.get("action") == "read-url":
                manager = self.server.manager
                with manager.lock:
                    url = manager.cameras[req["id"]]["url"]
                return self.reply(200, {"url": url})
            self.server.manager.change(req.get("action"), req.get("id"), req.get("camera"))
            self.reply(200, {"ok": True})
        except (ValueError, TypeError, KeyError, TimeoutError) as exc:
            self.reply(400, {"error": str(exc) if isinstance(exc, ValueError) else "Ogiltig förfrågan."})
        except (OSError, RuntimeError):
            self.reply(500, {"error": "Ändringen kunde inte sparas eller kameran stoppas."})


def serve(args):
    password = ""
    if args.password_file:
        password = Path(args.password_file).read_text().rstrip("\r\n")
        if len(password) < 12:
            raise ValueError("Använd ett webblösenord på minst 12 tecken.")
    if args.host not in ("127.0.0.1", "localhost") and not password:
        raise ValueError("Nätverksåtkomst kräver --password-file; använd helst SSH-tunnel.")
    path = Path(args.config).expanduser()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lockfile = os.open(str(path) + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("En annan server använder redan konfigurationen.")
        manager = Manager(path, args.bind, args.controller)
        server = None
        try:
            server = ThreadingHTTPServer((args.host, args.port), Handler)
            server.manager, server.password = manager, password
            server.timeout = 0.4
            done = threading.Event()
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: done.set())
            print(f"Webbgränssnitt: http://{args.host}:{server.server_port}", flush=True)
            while not done.is_set():
                server.handle_request()
        finally:
            if server:
                server.server_close()
            manager.close()
    finally:
        os.close(lockfile)


def api(args, action=None, **data):
    base = args.server.rstrip("/")
    if urlsplit(base).scheme not in ("http", "https"):
        raise ValueError("Ange en http:// eller https://-server.")
    headers = {}
    password = os.environ.get("BRIDGE_PASSWORD")
    if password is None and args.password_file:
        password = Path(args.password_file).read_text().rstrip("\r\n")
    if password:
        headers["Authorization"] = "Basic " + base64.b64encode(("bridge:" + password).encode()).decode()
    if action:
        headers.update({"Content-Type": "application/json", "X-Bridge-Request": "1"})
        req = Request(base + "/api/change", data=json.dumps(dict(action=action, **data)).encode(), headers=headers)
    else:
        req = Request(base + "/api/cameras", headers=headers)
    try:
        with urlopen(req, timeout=15) as result:
            return json.load(result)
    except HTTPError as exc:
        try:
            reason = json.load(exc).get("error", "HTTP-fel")
        except ValueError:
            reason = "HTTP-fel"
        raise RuntimeError(reason)
    except URLError:
        raise RuntimeError("Kan inte nå webbservern. Starta rtsp-ndi serve först.")


def camera_args(parser, edit=False):
    if not edit:
        parser.add_argument("name")
    else:
        parser.add_argument("--name")
    parser.add_argument("--url", help="RTSP-adress; utelämna vid add/run för dold inmatning")
    parser.add_argument("--transport", choices=["tcp", "udp"], default=None if edit else "tcp")
    parser.add_argument("--resolution", choices=["auto", "1280x720", "1920x1080", "3840x2160"], default=None if edit else "auto")
    parser.add_argument("--fps", choices=["auto", "25", "30", "50", "60", "30000/1001", "60000/1001"], default=None if edit else "auto")
    parser.add_argument("--audio", action=argparse.BooleanOptionalAction, default=None if edit else True)


def camera_from_args(args, edit=False):
    c = {k: getattr(args, k) for k in ("name", "url", "transport", "resolution", "fps", "audio")
         if getattr(args, k) is not None}
    if not edit and not c.get("url"):
        c["url"] = getpass.getpass("RTSP-adress (dold inmatning): ")
    return c if edit else validated(c)


def foreground(args):
    c = camera_from_args(args)
    doctor()
    stream = Stream(c)
    done = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: done.set())
    try:
        old = None
        while not done.wait(0.5):
            status = stream.status()
            msg = status.get("message")
            if msg != old:
                print(msg, flush=True)
                old = msg
    finally:
        stream.stop()


def main():
    parser = argparse.ArgumentParser(description="Konvertera RTSP-kameror till NDI High Bandwidth.")
    sub = parser.add_subparsers(dest="command", required=True)
    web = sub.add_parser("serve", help="Webbserver och kameraövervakning")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8080)
    web.add_argument("--bind", type=control.address, default=None)
    web.add_argument("--controller", type=control.address, default="192.168.2.119")
    web.add_argument("--config", default=str(CONFIG))
    web.add_argument("--password-file")
    sub.add_parser("doctor", help="Kontrollera FFmpeg och NDI SDK")
    run = sub.add_parser("run", help="Kör en kamera direkt i terminalen")
    camera_args(run)
    parents = argparse.ArgumentParser(add_help=False)
    parents.add_argument("--server", default="http://127.0.0.1:8080")
    parents.add_argument("--password-file")
    add = sub.add_parser("add", parents=[parents], help="Lägg till kamera i servern")
    camera_args(add)
    add.add_argument("--id", required=True)
    add.add_argument("--disabled", action="store_true")
    edit = sub.add_parser("edit", parents=[parents], help="Ändra kamera")
    edit.add_argument("id")
    camera_args(edit, True)
    for action in ("start", "stop", "delete"):
        p = sub.add_parser(action, parents=[parents])
        p.add_argument("id")
    ls = sub.add_parser("list", parents=[parents], help="Visa kameror")
    ls.add_argument("--json", action="store_true")
    if len(sys.argv) > 1 and sys.argv[1] == "_worker":
        try:
            worker(validated(json.load(sys.stdin)),sys.argv[2] if len(sys.argv)>2 else None)
        except RuntimeError as exc:
            emit(state="error", message=str(exc))
        except Exception:
            emit(state="error", message="Internt konverteringsfel.")
        return 1
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            doctor()
        elif args.command == "serve":
            serve(args)
        elif args.command == "run":
            foreground(args)
        elif args.command == "list":
            cameras = api(args)
            if args.json:
                print(json.dumps(cameras, ensure_ascii=False, indent=2))
            else:
                for c in cameras:
                    res = f'{c.get("width")}x{c.get("height")}' if c.get("width") else "–"
                    print(f'{c["id"]:16} {c["name"]:24} {c["state"]:10} {res:10} {c["message"]}')
                if not cameras:
                    print("Inga kameror.")
        elif args.command == "add":
            c = camera_from_args(args)
            c["enabled"] = not args.disabled
            api(args, "add", id=args.id, camera=c)
            print("Kamera tillagd.")
        elif args.command == "edit":
            api(args, "edit", id=args.id, camera=camera_from_args(args, True))
            print("Kamera ändrad.")
        else:
            api(args, args.command, id=args.id)
            print("OK.")
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Fel: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
