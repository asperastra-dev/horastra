"""
Runs llama.cpp's llama-server with a GGUF file for the desktop app.

The server starts when the assistant is opened, stops after a while without use to give
the video memory back, and never outlives the app.
"""
import asyncio
import logging
import os
import socket
import subprocess
import threading
import time
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from app.paths import DATA_DIR
from app.system_env import CLEAN_ENV

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
CONTEXT_SIZE = 16384  # Room for a busy schedule, a conversation and the answer
START_TIMEOUT = 300  # A large file on a slow disk
IDLE_TIMEOUT = 15 * 60
LOG_FILE = DATA_DIR / "llama-server.log"


class LlamaServerError(Exception):
    """The server cannot run, worded for the user."""


def check_files(server_path: str, model_path: str) -> None:
    if not server_path or not model_path:
        raise LlamaServerError("Choose llama-server and a model file in Settings > AI model")
    server = Path(server_path)
    if server.name.lower() not in ("llama-server.exe", "llama-server") or not server.is_file():
        raise LlamaServerError(f"llama-server is not found at {server_path}")
    if not model_path.lower().endswith(".gguf") or not Path(model_path).is_file():
        raise LlamaServerError(f"There is no GGUF model at {model_path}")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def _is_healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/health", timeout=2) as response:
            return response.status == 200
    except OSError:  # Answers 503 while the model is loading
        return False


def _last_error() -> str:
    lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    errors = [line for line in lines if "error" in line.lower() or "failed" in line.lower()]
    return (errors or lines or ["no output"])[-1].strip()[:300]


class LlamaServer:
    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._files: Optional[tuple[str, str]] = None
        self._port = 0
        self._users = 0
        self._idle_timer: Optional[threading.Timer] = None
        self._start_lock = asyncio.Lock()
        self._state_lock = threading.RLock()

    @asynccontextmanager
    async def use(self, server_path: str, model_path: str):
        """Start the server if needed and keep it running inside the block. Gives its URL."""
        with self._state_lock:
            self._users += 1
            self._cancel_idle_timer()
        try:
            async with self._start_lock:
                await self._ensure_running(server_path, model_path)
            yield f"http://{HOST}:{self._port}/v1"
        finally:
            with self._state_lock:
                self._users -= 1
                if self._users == 0 and self._process is not None:
                    self._idle_timer = threading.Timer(IDLE_TIMEOUT, self._stop_if_idle)
                    self._idle_timer.daemon = True
                    self._idle_timer.start()

    def stop(self) -> None:
        with self._state_lock:
            self._cancel_idle_timer()
            process, self._process, self._files = self._process, None, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()

    def _cancel_idle_timer(self) -> None:
        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None

    def _stop_if_idle(self) -> None:
        with self._state_lock:
            if self._users == 0:
                logger.info("Stopping llama-server: not used for a while")
                self.stop()

    async def _ensure_running(self, server_path: str, model_path: str) -> None:
        files = (server_path, model_path)
        if self._files == files and self._process is not None and self._process.poll() is None:
            return
        check_files(server_path, model_path)
        self.stop()

        self._port = _free_port()
        self._process = self._launch(server_path, model_path)
        try:
            deadline = time.monotonic() + START_TIMEOUT
            while not await asyncio.to_thread(_is_healthy, self._port):
                if self._process is None or self._process.poll() is not None:
                    raise LlamaServerError(f"The model did not start: {_last_error()}")
                if time.monotonic() > deadline:
                    raise LlamaServerError("The model did not start in time")
                await asyncio.sleep(0.3)
        except BaseException:  # Also when the user presses Stop
            self.stop()
            raise
        self._files = files

    def _launch(self, server_path: str, model_path: str) -> subprocess.Popen:
        # The number of layers on the GPU is left to llama-server, which fits it to free memory
        command = [
            server_path, "--model", model_path, "--alias", Path(model_path).stem,
            "--host", HOST, "--port", str(self._port),
            "--ctx-size", str(CONTEXT_SIZE), "--parallel", "1",
            "--reasoning", "off",  # Thinking takes minutes on a home computer
            "--offline",
        ]
        logger.info("Starting llama-server: %s", command)
        with open(LOG_FILE, "wb") as log:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=Path(server_path).parent,  # Its libraries are there
                env=CLEAN_ENV,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if os.name == "nt":
            from app.services.windows_job import tie_to_this_process

            tie_to_this_process(process)
        return process


llama_server = LlamaServer()
