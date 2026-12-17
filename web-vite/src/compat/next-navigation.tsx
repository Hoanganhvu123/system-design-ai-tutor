import { useMemo, useRef } from "react";
import {
  useLocation,
  useNavigate,
  useParams as useRouterParams,
  useSearchParams as useRouterSearchParams,
} from "react-router-dom";

export interface NavigateOptions {
  scroll?: boolean;
}

export interface AppRouterInstance {
  push: (href: string, options?: NavigateOptions) => void;
  replace: (href: string, options?: NavigateOptions) => void;
  back: () => void;
  forward: () => void;
  refresh: () => void;
  prefetch: (href: string) => void;
}

function normalizeTarget(href: string): { external: boolean; target: string } {
  if (/^(?:mailto:|tel:)/i.test(href)) {
    return { external: true, target: href };
  }
  if (/^https?:\/\//i.test(href)) {
    if (typeof window !== "undefined") {
      try {
        const parsed = new URL(href);
        if (parsed.origin === window.location.origin) {
          return {
            external: false,
            target: `${parsed.pathname}${parsed.search}${parsed.hash}`,
          };
        }
      } catch {
        return { external: true, target: href };
      }
    }
    return { external: true, target: href };
  }
  return { external: false, target: href };
}

export function useRouter(): AppRouterInstance {
  const navigate = useNavigate();
  const navigateRef = useRef(navigate);
  navigateRef.current = navigate;

  return useMemo<AppRouterInstance>(
    () => ({
      push: (href: string) => {
        const { external, target } = normalizeTarget(href);
        if (external) {
          window.location.assign(target);
          return;
        }
        navigateRef.current(target);
      },
      replace: (href: string) => {
        const { external, target } = normalizeTarget(href);
        if (external) {
          window.location.replace(target);
          return;
        }
        navigateRef.current(target, { replace: true });
      },
      back: () => {
        navigateRef.current(-1);
      },
      forward: () => {
        navigateRef.current(1);
      },
      refresh: () => {
        if (typeof window !== "undefined") {
          window.dispatchEvent(new CustomEvent("deeptutor:router-refresh"));
        }
      },
      prefetch: () => {
        // Vite loads route chunks on demand without Next RSC prefetching.
      },
    }),
    [],
  );
}

export function usePathname(): string {
  return useLocation().pathname;
}

export function useSearchParams(): URLSearchParams {
  const [searchParams] = useRouterSearchParams();
  return searchParams;
}

export function useParams<
  T extends Record<string, string | string[] | undefined> = Record<
    string,
    string | string[]
  >,
>(): T {
  return useRouterParams() as T;
}

export function redirect(url: string): never {
  if (typeof window !== "undefined") {
    window.location.replace(url);
  }
  throw new Error(`Redirecting to ${url}`);
}

export function permanentRedirect(url: string): never {
  return redirect(url);
}

export function notFound(): never {
  throw new Error("NEXT_NOT_FOUND");
}
