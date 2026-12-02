import { useCallback, useEffect, useState, type DependencyList } from 'react';
import { ApiError, errorMessage } from '../api';

interface ApiState<T> {
  data: T | undefined;
  error: string | null;
  /** código do erro da API (ex.: NOT_FOUND), para as páginas decidirem o que mostrar */
  errorCode: string | null;
  loading: boolean;
}

/**
 * Busca dados da API ao montar e sempre que `deps` mudar.
 * `reload()` busca de novo; `setData` permite atualizar a tela sem nova requisição (ex.: após o WebSocket).
 */
export function useApi<T>(fetcher: () => Promise<T>, deps: DependencyList) {
  const [state, setState] = useState<ApiState<T>>({ data: undefined, error: null, errorCode: null, loading: true });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setState((s) => ({ ...s, loading: true, error: null, errorCode: null }));
    fetcher()
      .then((data) => !cancelled && setState({ data, error: null, errorCode: null, loading: false }))
      .catch((error) => {
        if (cancelled) return;
        const errorCode = error instanceof ApiError ? error.code : 'UNKNOWN';
        setState((s) => ({ ...s, error: errorMessage(error), errorCode, loading: false }));
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const setData = useCallback((update: (current: T | undefined) => T | undefined) => {
    setState((s) => ({ ...s, data: update(s.data) }));
  }, []);

  return { ...state, reload, setData };
}
