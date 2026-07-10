"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";

/**
 * URL ↔ открытая модалка деталки: `/feed` (список) ↔ `/feed/{id}` (открыт объект).
 *
 * Shallow-роутинг через нативные history.pushState/replaceState (Next их патчит,
 * usePathname обновляется синхронно) — БЕЗ навигации App Router, т.е. без ремоунта
 * страницы: список, SSE-стрим и скролл живут. Страница при этом лежит в optional
 * catch-all (`[[...id]]/page.tsx`), чтобы прямой заход/F5 на `/feed/{id}` резолвился.
 *
 * Использование: `const route = useDialogRoute("/feed")`; выбранный объект ДЕРИВИРУЕТСЯ
 * из списка (`route.param ? list.find(x => x.id === route.param) : null`) — локальный
 * стейт selected не нужен, модалка всегда показывает актуальный элемент.
 * Инвариант удаления: сначала `route.close()`, потом убирать объект из списка.
 */
export function useDialogRoute(base: string): {
  param: string | null;
  open: (id: string) => void;
  close: () => void;
} {
  const pathname = usePathname();
  // true, если текущую запись истории добавили мы (open) — тогда close = history.back()
  const pushedRef = useRef(false);

  let param: string | null = null;
  if (pathname !== base && pathname.startsWith(`${base}/`)) {
    const rest = pathname.slice(base.length + 1);
    // мусор с лишними сегментами не считаем валидной деталкой
    param = rest && !rest.includes("/") ? decodeURIComponent(rest) : null;
  }

  useEffect(() => {
    const onPop = () => {
      pushedRef.current = false;
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const open = useCallback(
    (id: string) => {
      window.history.pushState(null, "", `${base}/${encodeURIComponent(id)}`);
      pushedRef.current = true;
    },
    [base],
  );

  const close = useCallback(() => {
    if (pushedRef.current) {
      pushedRef.current = false;
      window.history.back(); // не плодим записи истории
    } else {
      window.history.replaceState(null, "", base); // прямой заход — не выкидываем с сайта
    }
  }, [base]);

  return { param, open, close };
}
