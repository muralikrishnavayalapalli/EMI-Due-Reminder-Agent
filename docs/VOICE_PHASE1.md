# Phase 1: Dependable Turn-Based Voice Loop

## Scope

This phase focuses only on Goals 3 and 4: a real browser voice conversation and dependable frontend/backend integration. The dashboard and broader customer journey (Goals 1 and 2) remain on hold.

Phase 1 is deliberately turn-based:
1. Browser requests microphone access and starts a call.
2. The browser speaks the opening greeting with its built-in speech synthesis.
3. The customer holds the talk button and records one utterance with MediaRecorder.
4. On release, the browser uploads the completed WebM recording to `POST /calls/{session_id}/voice`.
5. The backend sends that recording to Groq Whisper, normalizes the transcript, and calls the existing `handle_turn()` state-based conversation engine.
6. The browser displays the transcript/reply and speaks the reply using browser speech synthesis.
7. The customer can start another recorded turn in the same session.

## Deliberately out of scope

- Continuous PCM streaming or custom WebSocket audio transport
- Pre-roll and circular-buffer recovery
- Live barge-in / interrupt detection during agent speech
- React dashboard voice integration
- Dashboard or full customer journey expansion

The PCM WebSocket and audio-buffer modules remain in the repository for later evaluation; they are not part of this Phase 1 path.

## API behavior

- Unknown sessions return HTTP 404.
- Empty uploads return HTTP 422 before calling STT.
- Uploads larger than 5 MiB return HTTP 413.
- STT provider errors return HTTP 502.
- Non-empty recordings, including short recordings, are sent to STT rather than silently converted to an empty customer turn.
- Existing optional `interrupt_at` form metadata remains supported for compatibility, but Phase 1 UI does not claim live barge-in.

## Phase 1 acceptance checklist

### Automated backend checks

- [ ] Existing voice API tests pass.
- [ ] Empty audio is rejected without an STT call.
- [ ] A short, non-empty audio upload reaches the STT adapter.
- [ ] STT provider failure maps to HTTP 502.
- [ ] The voice response includes transcript, reply, state, ended/disposition, hold duration, and timing data.

### Browser/manual checks

- [ ] Start call, hear greeting, record one utterance, hear reply.
- [ ] Complete at least three consecutive voice turns without reloading or restarting.
- [ ] Test a short utterance, silence, and a normal-length utterance.
- [ ] Test unknown account and do-not-call account responses.
- [ ] Deny microphone permission and confirm a clear UI message.
- [ ] Test STT/provider failure and confirm the UI returns to a usable state.
- [ ] Confirm a terminal response ends the call and releases the microphone.
- [ ] Confirm the browser speech synthesis voice picker and preview work.

Automated tests do not substitute for browser microphone and speaker validation. Phase 1 should only be marked demo-ready after both checklists are completed and recorded.
