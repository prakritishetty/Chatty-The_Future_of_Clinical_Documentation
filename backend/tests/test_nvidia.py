import io
import json
import wave
from datetime import date

import httpx
import numpy as np
import pytest
from PIL import Image

import ai_adapter
import audio_tools
import config


def _completion(content: str) -> dict:
    return {"choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


@pytest.fixture
def nvidia(monkeypatch):
    """Route every NVIDIA call to a fake server and record what was sent."""
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    monkeypatch.setenv("AI_PROVIDER", "nvidia")
    monkeypatch.setattr(ai_adapter, "POLL_SECONDS", 0)
    monkeypatch.setattr(ai_adapter, "RETRY_SECONDS", 0)
    sent: list[httpx.Request] = []
    replies: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        reply = replies.pop(0)
        return reply(request) if callable(reply) else reply

    monkeypatch.setattr(ai_adapter, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return sent, replies


def _body(request: httpx.Request) -> dict:
    return json.loads(request.content)


async def test_dictation_request_shape_polling_and_rules_check(nvidia):
    sent, replies = nvidia
    ai = {"intent": "note", "patient_name": "Ramesh Kumar", "teeth": [36, 99], "procedures": ["rct", "magic"],
          "note": {"treatment_done": "Access opening on 36"}, "billing": [{"label": "RCT", "amount": 6000, "status": "quoted"}]}
    replies += [
        httpx.Response(202, headers={"NVCF-REQID": "req-1"}),
        httpx.Response(202, headers={"NVCF-REQID": "req-1"}),
        httpx.Response(200, json=_completion("<think>hidden</think>" + json.dumps(ai))),
    ]
    out = await ai_adapter.analyze("Ramesh Kumar, access opening for RCT on 36, quoted 6000.", date(2026, 12, 1))
    assert out["engine"] == "ai+rules"
    assert out["teeth"] == [36] and out["procedures"] == ["rct"], "invalid teeth and unknown codes are dropped"
    first = sent[0]
    assert first.url == f"{config.NVIDIA_BASE_URL}/chat/completions"
    assert first.headers["authorization"] == "Bearer nvapi-test-key"
    body = _body(first)
    assert body["model"] == config.NVIDIA_TEXT_MODEL and body["stream"] is False
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["response_format"] == {"type": "json_object"}
    assert [r.url.path for r in sent[1:]] == ["/v1/status/req-1", "/v1/status/req-1"]


async def test_busy_and_strict_json_rejections_are_retried(nvidia):
    sent, replies = nvidia
    replies += [
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(400, json={"error": {"message": "response_format is not supported"}}),
        httpx.Response(200, json=_completion('```json\n{"en": "Hello Ramesh.", "kn": "ನಮಸ್ಕಾರ"}\n```')),
    ]
    out = await ai_adapter.patient_summary({}, ["rct"], [36], [], None, "kn", "Ramesh")
    assert out == {"en": "Hello Ramesh.", "kn": "ನಮಸ್ಕಾರ"}
    assert "response_format" in _body(sent[1]) and "response_format" not in _body(sent[2])


async def test_a_rejected_key_says_so(nvidia):
    _, replies = nvidia
    replies.append(httpx.Response(401, text="Unauthorized"))
    with pytest.raises(ai_adapter.AIError, match="rejected the API key"):
        await ai_adapter._chat([{"role": "user", "content": "hi"}])


async def test_diary_page_is_sent_as_an_image_and_cleaned(nvidia):
    sent, replies = nvidia
    page = {"page_date": "12/3/19", "legibility": "fair", "entries": [
        {"date": "", "name": "Ramesh", "phone": "", "text": "RCT 36 started", "teeth": [36, 99], "charged": 4500, "paid": "1500/-"},
    ]}
    replies.append(httpx.Response(200, json=_completion(json.dumps(page))))
    buf = io.BytesIO()
    Image.new("RGB", (3000, 4000), (240, 235, 220)).save(buf, "PNG")
    out = await ai_adapter.read_diary_page(buf.getvalue())
    assert out["page_date_written"] == "12/3/19"
    assert out["entries"][0]["teeth"] == [36] and out["entries"][0]["paid"] == 1500
    body = _body(sent[0])
    assert body["model"] == config.NVIDIA_VISION_MODEL
    image = body["messages"][0]["content"][1]["image_url"]
    assert image["url"].startswith("data:image/jpeg;base64,") and image["detail"] == "high"
    jpeg = Image.open(io.BytesIO(__import__("base64").b64decode(image["url"].split(",", 1)[1])))
    assert max(jpeg.size) == 2048, "big phone photos are shrunk before upload"


def _speech_wav(seconds: float = 2.0) -> bytes:
    t = np.arange(int(seconds * audio_tools.RATE)) / audio_tools.RATE
    return audio_tools.wav_bytes((np.sin(2 * np.pi * 220 * t) * 6000).astype(np.int16))


async def test_english_falls_back_to_nemotron_omni_when_whisper_is_unreachable(nvidia, monkeypatch):
    sent, replies = nvidia

    def whisper_down(wavs, language):
        raise RuntimeError("UNAVAILABLE: no route")

    monkeypatch.setattr(ai_adapter, "_riva_transcribe", whisper_down)
    replies.append(httpx.Response(200, json=_completion("Deep caries on 36.")))
    text = await ai_adapter.transcribe(_speech_wav(), "d.wav", "audio/wav", "en")
    assert text == "Deep caries on 36."
    body = _body(sent[0])
    assert body["model"] == config.NVIDIA_SPEECH_MODEL
    part = body["messages"][0]["content"][0]
    assert part["type"] == "input_audio" and part["input_audio"]["format"] == "wav"
    with wave.open(io.BytesIO(__import__("base64").b64decode(part["input_audio"]["data"]))) as w:
        assert (w.getframerate(), w.getnchannels()) == (16000, 1)


async def test_other_languages_do_not_silently_switch_to_an_english_model(nvidia, monkeypatch):
    def whisper_down(wavs, language):
        raise RuntimeError("UNAVAILABLE")

    monkeypatch.setattr(ai_adapter, "_riva_transcribe", whisper_down)
    with pytest.raises(ai_adapter.AIError, match="Speech-to-text failed"):
        await ai_adapter.transcribe(_speech_wav(), "d.wav", "audio/wav", "kn")


async def test_silence_is_never_sent(nvidia):
    silent = audio_tools.wav_bytes(np.zeros(audio_tools.RATE * 3, np.int16))
    with pytest.raises(ai_adapter.AIError, match="No speech"):
        await ai_adapter.transcribe(silent, "s.wav", "audio/wav", "en")


def test_whisper_function_is_found_by_name(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    monkeypatch.setattr(ai_adapter, "_function_ids", {})
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append((url, params, headers))
        return httpx.Response(200, json={"functions": [
            {"id": "old", "name": "ai-whisper-large-v3", "status": "INACTIVE"},
            {"id": "f-123", "name": "ai-whisper-large-v3", "status": "ACTIVE"},
            {"id": "other", "name": "ai-parakeet-ctc-1_1b-asr", "status": "ACTIVE"},
        ]}, request=httpx.Request("GET", url))

    monkeypatch.setattr(ai_adapter.httpx, "get", fake_get)
    assert ai_adapter._asr_function_id() == "f-123"
    assert ai_adapter._asr_function_id() == "f-123" and len(calls) == 1, "looked up once, then cached"
    assert calls[0][2]["Authorization"] == "Bearer nvapi-test-key"
