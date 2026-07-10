"use client";

import { useEffect, useRef, useState } from "react";

import type { Message } from "./types";

const BACKOFF = [1, 2, 4, 8, 15, 30];

/**
 * SSE-лайв через fetch-reader (паттерн blik `use-telemetry-stream`).
 * afterId — стабильный курсор на момент включения (не менять на каждое сообщение,
 * иначе реконнект-шторм). Сервер сам ведёт курсор внутри соединения.
 */
export function useMessageStream(
  enabled: boolean,
  afterId: string | null,
  onMessage: (m: Message) => void,
) {
  const onMsgRef = useRef(onMessage);
  onMsgRef.current = onMessage;
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!enabled) {
      setConnected(false);
      return;
    }
    const abort = new AbortController();
    let stopped = false;
    let attempt = 0;

    async function run() {
      while (!stopped) {
        try {
          const url = `/api/v1/admin/messages/stream${afterId ? `?after=${afterId}` : ""}`;
          const res = await fetch(url, {
            signal: abort.signal,
            headers: { Accept: "text/event-stream" },
          });
          if (!res.ok || !res.body) throw new Error(`sse ${res.status}`);
          setConnected(true);
          attempt = 0;

          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buf = "";
          while (!stopped) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            const parts = buf.split("\n\n");
            buf = parts.pop() ?? "";
            for (const part of parts) {
              const lines = part.split("\n");
              const ev = lines.find((l) => l.startsWith("event:"))?.slice(6).trim();
              const data = lines.find((l) => l.startsWith("data:"))?.slice(5).trim();
              if (ev === "message" && data) {
                try {
                  onMsgRef.current(JSON.parse(data) as Message);
                } catch {
                  /* игнор битого кадра */
                }
              }
            }
          }
        } catch {
          if (stopped) break;
        }
        setConnected(false);
        if (stopped) break;
        const wait = BACKOFF[Math.min(attempt, BACKOFF.length - 1)];
        attempt += 1;
        await new Promise((r) => setTimeout(r, wait * 1000));
      }
    }

    run();
    return () => {
      stopped = true;
      abort.abort();
    };
  }, [enabled, afterId]);

  return { connected };
}
