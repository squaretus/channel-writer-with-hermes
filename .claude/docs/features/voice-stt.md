# Voice STT (speech-to-text for the Hermes bot)

## Goal
Let the owner send Telegram voice messages to the Hermes bot and have them transcribed. Hermes 0.18
transcribes natively; we wire its STT to our admin-managed `speech` providers through the backend
proxy (architecture A — consistent with chat). This is the first real consumer of the `speech`
provider category (previously UI-only groundwork). Scope is STT only; bot answers in text, TTS is out.

## Scope
- backend: `services/transcription.py` (new), `services/llm_proxy.py`, `api/llm_proxy_router.py`,
  `services/quota_monitor.py`, `api/v1/admin_llm.py`, `config.py`, asset `services/assets/stt_sample.m4a`
- hermes: `entrypoint.sh` STT section, `.env.example`
- frontend: `components/model/ProviderTest.tsx`

## Changes
- Added: `build_transcription_data(provider)` + `transcribe_audio(client, provider, audio, filename,
  content_type)` — multipart POST to OpenAI-compatible `/audio/transcriptions` (auth headers only, no
  JSON Content-Type; model/file are protected keys). Modeled on `services/embeddings.py`.
- Added: `proxy_transcription(audio, filename, content_type, agent_alias)` in `llm_proxy.py` — resolves
  the physical agent from the multipart `model`, picks only its assigned speech chain, failovers, updates quota + writes a `source=proxy`
  usage row with **null tokens**; empty chain → 503, all failing → 502. `_ordered_candidates` gained a
  `category` param (chat default).
- Added: route `POST /llmproxy/v1/audio/transcriptions` (multipart UploadFile, cap
  `settings.proxy_audio_max_bytes` ~26 MB → 413; other form fields ignored).
- Added: `config.proxy_audio_max_bytes`.
- Added: `run_speech_test(client, provider, now)` in `quota_monitor.py` — tests a speech provider with
  built-in `stt_sample.m4a`, returns recognized text (`kind="speech"`) + quota via `parse_probe`;
  `test_provider` got a `category=="speech"` branch. Removed the old 422 for speech in the admin test route.
- Added: hermes `entrypoint.sh` STT section (`STT_ENABLED` default true) — `stt.provider=openai`,
  `STT_OPENAI_BASE_URL=$PROXY_URL`; `VOICE_TOOLS_OPENAI_KEY` reuses that physical instance's MCP
  credential. The generated STT model is `custom/<physical instance>` and must match the credential,
  so the proxy applies the same agent access policy. `.env.example`:
  `STT_ENABLED`.
- Modified: `ProviderTest.tsx` renders recognized text for `kind="speech"`.

## Risks
- Speech quota can only be refreshed via the test button — there is no light audio-less probe, so the
  auto-retry worker (`due_for_retry`) and PATCH-model `check_provider` stay chat-only. A speech provider
  in cooldown won't self-heal in the background.
- ASR usage rows carry null tokens → /usage dashboard shows request/latency only for speech (expected).
- `VOICE_TOOLS_OPENAI_KEY` identifies the physical agent to the proxy; it is never forwarded to the
  speech provider. The real provider key/model still come from the admin registry.

## How to test
- [ ] Add a `speech` provider (e.g. groq whisper) in the admin Providers → Распознавание речи tab.
- [ ] Click "Проверить" → recognized text of `stt_sample.m4a` shown (кнопка = `run_speech_test`).
- [ ] With no speech provider connected, `POST /llmproxy/v1/audio/transcriptions` returns 503.
- [ ] Send a voice message to the Hermes bot → it acts on the transcribed text.
- [ ] Temporarily remove the agent from the provider card and verify that its transcription route
  returns 503 while the other assigned agent remains able to use the same provider.

## Related modules
- modules/llm-proxy.md (speech chain, proxy_transcription, run_speech_test)
- modules/hermes.md (STT entrypoint wiring)
