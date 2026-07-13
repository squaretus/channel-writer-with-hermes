import { useEffect, useState } from "react";

import { api } from "@/lib/api";

/** Модели провайдера: мгновенно из кэша БД (GET), затем освежаем в фоне (POST refresh — живой
 * запрос), если есть ключ или он не нужен. Возвращает список + флаг фонового обновления. */
export function useProviderModels(providerId: string, apiKeySet: boolean, needsKey: boolean) {
  const [models, setModels] = useState<{ id: string; free: boolean }[]>([]);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    let alive = true;
    api.providerModels(providerId).then((r) => alive && setModels(r.models)).catch(() => {});
    if (apiKeySet || !needsKey) {
      setRefreshing(true);
      api
        .refreshProviderModels(providerId)
        .then((r) => alive && setModels(r.models))
        .catch(() => {})
        .finally(() => alive && setRefreshing(false));
    }
    return () => {
      alive = false;
    };
  }, [providerId, apiKeySet, needsKey]);

  return { models, refreshing };
}
