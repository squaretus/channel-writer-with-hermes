"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";

export function useDialogRoute(base: string): {
  param: string | null;
  open: (id: string) => void;
  close: () => void;
} {
  const pathname = usePathname();

  const pushedRef = useRef(false);

  let param: string | null = null;
  if (pathname !== base && pathname.startsWith(`${base}/`)) {
    const rest = pathname.slice(base.length + 1);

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
      window.history.back();
    } else {
      window.history.replaceState(null, "", base);
    }
  }, [base]);

  return { param, open, close };
}
