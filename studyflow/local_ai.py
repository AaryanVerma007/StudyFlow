"""On-demand local Qwen inference for the single-student Windows app."""

import atexit
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
from threading import Lock, Timer
import time

MODEL_NAME = "Qwen3 4B"
ROOT = Path(__file__).resolve().parents[1] / "local-ai"
MODEL = ROOT / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
BIN = ROOT / "ollama-0.40.26"
SERVER = BIN / "llama-server.exe"
IDLE_SECONDS = 300
HOST = "127.0.0.1"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Unavailable(RuntimeError):
    """A recoverable error with a student-facing message."""


def streamed_message(lines, emit):
    """Decode only the answer string from a streamed structured chat completion.

    A provider can split a JSON escape or a Unicode pair between any two tokens.
    Never render a partial escape, action identifier, or unverified source link.
    """
    raw, shown = "", ""
    start = re.compile(r'"answer"\s*:\s*"')
    chars = re.compile(r'(?:[^"\\]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*')
    for line in lines:
        if not line.startswith(b"data:"):
            continue
        payload = line[5:].strip()
        if payload == b"[DONE]":
            break
        packet = json.loads(payload)
        choices = packet.get("choices", [])
        if not choices:
            continue
        delta = choices[0].get("delta", {})
        if delta.get("refusal"):
            return {"refusal": True}
        raw += delta.get("content") or ""
        if len(raw) > 50000:
            raise ValueError("Oversize completion")
        match = start.search(raw)
        if match:
            fragment = chars.match(raw, match.end())[0]
            current = json.loads('"' + fragment + '"')
            if current and 0xD800 <= ord(current[-1]) <= 0xDBFF:
                current = current[:-1]
            if len(current) > len(shown):
                emit(current[len(shown) :])
                shown = current
    return {"content": raw}


def installed():
    try:
        return (
            os.name == "nt"
            and SERVER.is_file()
            and (BIN / "libllama.dll").is_file()
            and MODEL.stat().st_size == 2497281120
        )
    except OSError:
        return False


def environment():
    # The local child needs neither provider credentials nor database settings.
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("OPENAI_", "MONGO_", "LLAMA_", "GGML_", "OLLAMA_"))
    }
    env["PATH"] = os.pathsep.join([str(BIN / "vulkan"), str(BIN), env.get("PATH", "")])
    env["GGML_BACKEND_PATH"] = str(BIN / "vulkan" / "ggml-vulkan.dll")
    return env


def preferred_device(env):
    try:
        check = subprocess.run(
            [str(SERVER), "--list-devices"],
            cwd=BIN,
            env=env,
            capture_output=True,
            creationflags=HIDDEN,
            timeout=15,
        )
        devices = (check.stdout + check.stderr).decode("utf8", "replace")
        match = re.search(r"(Vulkan\d+): [^\r\n]*(?:NVIDIA|Radeon RX)", devices, re.I)
        if match:
            return match[1]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "none"


class LocalModel:
    def __init__(self):
        self.lock = Lock()
        self.process = self.timer = None
        self.port = self.token = self.device = None

    def _request(self, path, payload=None, timeout=2, emit=None):
        # Direct connection to our own loopback listener. No proxies or redirects.
        conn = HTTPConnection(HOST, self.port, timeout=timeout)
        try:
            body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
            conn.request(
                "POST" if body else "GET",
                path,
                body,
                {
                    "Authorization": "Bearer " + self.token,
                    "Content-Type": "application/json",
                },
            )
            response = conn.getresponse()
            if (
                emit
                and response.status == 200
                and "text/event-stream" in response.getheader("Content-Type", "")
            ):
                message = streamed_message(response, emit)
                return 200, json.dumps({"choices": [{"message": message}]})
            return response.status, response.read(400_000)
        finally:
            conn.close()

    def _stop(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        child, self.process = self.process, None
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                child.kill()

    def close(self):
        with self.lock:
            self._stop()

    def _expire(self, current):
        with self.lock:
            if self.timer is current:
                self._stop()

    def _start(self):
        if self.process and self.process.poll() is None:
            return
        env = environment()
        if self.device is None:
            self.device = preferred_device(env)
        for device in dict.fromkeys([self.device, "none"]):
            if device == "none":
                env.pop("GGML_BACKEND_PATH", None)
            with socket.socket() as sock:
                sock.bind((HOST, 0))
                self.port = sock.getsockname()[1]
            self.token = secrets.token_urlsafe(32)
            env["LLAMA_API_KEY"] = self.token
            args = [
                str(SERVER),
                "--offline",
                "--no-webui",
                "--host",
                HOST,
                "--port",
                str(self.port),
                "--model",
                str(MODEL),
                "--alias",
                "studyflow",
                "--threads",
                "6",
                "--parallel",
                "1",
                "--ctx-size",
                "12288",
                "--device",
                device,
                "--gpu-layers",
                "0" if device == "none" else "99",
                "--sleep-idle-seconds",
                str(IDLE_SECONDS),
                "--no-cache-prompt",
            ]
            self.process = subprocess.Popen(
                args,
                cwd=BIN,
                env=env,
                creationflags=HIDDEN,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            until = time.monotonic() + 60
            while self.process.poll() is None and time.monotonic() < until:
                try:
                    status, raw = self._request("/v1/models")
                    if status == 200 and any(m.get("id") == "studyflow" for m in json.loads(raw)["data"]):
                        self.device = device
                        return
                except (HTTPException, OSError, ValueError, KeyError):
                    pass
                time.sleep(0.2)
            self._stop()
        raise Unavailable("Local AI couldn’t start. Close other memory-heavy apps and try again.")

    def complete(self, payload, emit=None):
        if not self.lock.acquire(timeout=2):
            raise Unavailable("Local AI is answering another question. Try again in a moment.")
        try:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            self._start()
            status, raw = self._request("/v1/chat/completions", payload, timeout=120, emit=emit)
            if status != 200:
                raise Unavailable(
                    "Local AI couldn’t process this question. Try a shorter question or a new chat."
                )
            message = json.loads(raw)["choices"][0]["message"]
            result = json.loads(message["content"])
            if "intent" in payload["response_format"]["json_schema"]["schema"]["properties"]:
                if not isinstance(result, dict) or not isinstance(result.get("intent"), str):
                    raise ValueError
                return result
            if "items" in payload["response_format"]["json_schema"]["schema"]["properties"]:
                if not isinstance(result, dict) or not isinstance(result.get("items"), list):
                    raise ValueError("Incomplete practice set")
                return result
            if not (
                isinstance(result, dict)
                and isinstance(result.get("answer"), str)
                and result["answer"].strip()
                and all(isinstance(result.get(key), list) for key in ("sources", "actions"))
            ):
                raise ValueError("Incomplete response")
            return result
        except (HTTPException, OSError, subprocess.SubprocessError):
            self._stop()
            raise Unavailable(
                "Local AI stopped responding. Please try again or run Setup Free AI.bat."
            ) from None
        except (IndexError, KeyError, ValueError, TypeError):
            raise Unavailable(
                "The local model returned an incomplete answer. Please try a shorter question."
            ) from None
        finally:
            if self.process:
                timer = Timer(IDLE_SECONDS, lambda: self._expire(timer))
                self.timer = timer
                timer.daemon = True
                timer.start()
            self.lock.release()


engine = LocalModel()
atexit.register(engine.close)


def generate(instructions, context, schema, emit=None):
    # Escape special chat markers in imported material and user-provided text.
    prompt = json.dumps(context, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    practice = "items" in schema["properties"] or "intent" in schema["properties"]
    if not practice:
        instructions += "\nReturn JSON with answer (string), actions (array of available action IDs), and sources (array of excerpt IDs)."
    return engine.complete(
        {
            "model": "studyflow",
            "stream": bool(emit),
            "temperature": 0.35,
            "max_tokens": 1800 if practice else 900,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "study_advice", "strict": True, "schema": schema},
            },
        },
        emit,
    )


def batch(instructions, data, schema):
    """Retry a temporary local failure once. Never change providers."""
    try:
        return generate(instructions, data, schema)
    except Unavailable as exc:
        if "start" in str(exc) or "install" in str(exc):
            raise
        time.sleep(0.4)
        return generate(instructions, data, schema)
