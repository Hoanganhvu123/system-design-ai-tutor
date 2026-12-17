import React, { Suspense, lazy } from "react";

export interface DynamicOptionsLoadingProps {
  error?: Error | null;
  isLoading?: boolean;
  pastDelay?: boolean;
  retry?: () => void;
  timedOut?: boolean;
}

export interface DynamicOptions<P = Record<string, unknown>> {
  loading?: (loadingProps: DynamicOptionsLoadingProps) => React.ReactNode;
  ssr?: boolean;
}

type LoaderComponent<P> =
  | React.ComponentType<P>
  | { default: React.ComponentType<P> };

export type Loader<P = Record<string, unknown>> =
  | (() => Promise<LoaderComponent<P>>)
  | Promise<LoaderComponent<P>>;

export default function dynamic<P extends object = Record<string, unknown>>(
  loader: Loader<P>,
  options?: DynamicOptions<P>,
): React.ComponentType<P> {
  const LazyComponent = lazy(async () => {
    const mod = typeof loader === "function" ? await loader() : await loader;
    if (mod && typeof mod === "object" && "default" in mod) {
      return { default: mod.default };
    }
    return { default: mod as React.ComponentType<P> };
  });

  const Loading = options?.loading;

  function DynamicWrapper(props: P) {
    const fallback = Loading
      ? Loading({ isLoading: true, pastDelay: true, error: null })
      : null;

    return (
      <Suspense fallback={fallback}>
        <LazyComponent {...props} />
      </Suspense>
    );
  }

  DynamicWrapper.displayName = "NextDynamicCompat";
  return DynamicWrapper;
}
