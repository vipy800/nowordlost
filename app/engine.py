"""识别引擎：faster-whisper 封装（懒加载 + 参数变更自动重载）。"""
from __future__ import annotations

import gc
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

from faster_whisper import WhisperModel  # noqa: E402


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word]


class EngineError(RuntimeError):
    pass


class Engine:
    """单例式模型持有者，避免每个文件重复加载模型。"""

    def __init__(self) -> None:
        self._model: WhisperModel | None = None
        self._key: tuple | None = None
        self._lock = threading.Lock()

    # ---------------- 模型加载 ----------------
    def ensure_model(self, model_path: str, device: str, compute_type: str,
                     cpu_threads: int = 0, log: Callable[[str], None] | None = None) -> WhisperModel:
        if not model_path or not Path(model_path).exists():
            raise EngineError("没有可用的模型，请先到「模型」页下载或指定模型目录")

        # CPU 上 float16 跑不了，直接纠正，避免换了机器就报「不支持 float16」
        if device == "cpu" and compute_type in ("float16", "int8_float16"):
            if log:
                log("CPU 不支持 float16，已自动改用 int8。")
            compute_type = "int8"

        key = (str(Path(model_path).resolve()), device, compute_type, cpu_threads)
        with self._lock:
            if self._model is not None and self._key == key:
                return self._model
            self._release()
            if log:
                log(f"加载模型：{Path(model_path).name}（{device} / {compute_type}）…")
            try:
                model = WhisperModel(
                    model_path,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads if cpu_threads > 0 else 0,
                    local_files_only=True,
                )
            except Exception as exc:  # GPU 不可用等
                if device == "cuda":
                    if log:
                        log(f"CUDA 初始化失败（{exc}），自动回退到 CPU。")
                    model = WhisperModel(
                        model_path,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=cpu_threads if cpu_threads > 0 else 0,
                        local_files_only=True,
                    )
                    key = (key[0], "cpu", "int8", cpu_threads)
                else:
                    raise EngineError(f"模型加载失败：{exc}") from exc
            self._model = model
            self._key = key
            if log:
                log("模型就绪。")
            return model

    def _release(self) -> None:
        if self._model is not None:
            self._model = None
            gc.collect()

    def release(self) -> None:
        with self._lock:
            self._release()

    # ---------------- 识别 ----------------
    def transcribe(self, audio_path: str, *, model_path: str, device: str,
                   compute_type: str, language: str = "auto", beam_size: int = 5,
                   vad_filter: bool = True, vad_min_silence_ms: int = 500,
                   condition_on_previous_text: bool = False, initial_prompt: str = "",
                   word_timestamps: bool = True, cpu_threads: int = 0,
                   log: Callable[[str], None] | None = None
                   ) -> tuple[Iterable[Segment], object]:
        model = self.ensure_model(model_path, device, compute_type, cpu_threads, log)
        lang = None if language in ("auto", "", None) else language
        try:
            segments, info = model.transcribe(
                str(audio_path),
                language=lang,
                beam_size=max(1, int(beam_size)),
                vad_filter=vad_filter,
                vad_parameters={"min_silence_duration_ms": int(vad_min_silence_ms)} if vad_filter else None,
                condition_on_previous_text=condition_on_previous_text,
                initial_prompt=initial_prompt or None,
                word_timestamps=word_timestamps,
            )
        except Exception as exc:
            raise EngineError(f"识别失败：{exc}") from exc

        def gen() -> Iterable[Segment]:
            for s in segments:
                words = [Word(w.start, w.end, w.word) for w in (s.words or [])]
                yield Segment(float(s.start), float(s.end), s.text.strip(), words)

        return gen(), info