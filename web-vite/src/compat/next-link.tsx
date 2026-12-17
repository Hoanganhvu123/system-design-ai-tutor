import React, { forwardRef } from "react";
import { Link as RouterLink } from "react-router-dom";

export interface UrlObject {
  pathname?: string | null;
  query?: Record<string, string | number | boolean | null | undefined>;
  hash?: string | null;
}

export type LinkHref = string | UrlObject;

export interface NextLinkProps
  extends Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "href"> {
  href: LinkHref;
  as?: LinkHref;
  replace?: boolean;
  scroll?: boolean;
  shallow?: boolean;
  passHref?: boolean;
  prefetch?: boolean | null;
  locale?: string | false;
  legacyBehavior?: boolean;
}

function formatHref(href: LinkHref): string {
  if (typeof href === "string") return href;
  const pathname = href.pathname ?? "";
  const params = new URLSearchParams();
  if (href.query) {
    for (const [k, v] of Object.entries(href.query)) {
      if (v !== undefined && v !== null) params.set(k, String(v));
    }
  }
  const search = params.toString();
  const hash = href.hash
    ? href.hash.startsWith("#")
      ? href.hash
      : `#${href.hash}`
    : "";
  return `${pathname}${search ? `?${search}` : ""}${hash}`;
}

function toInternalTarget(raw: string): string | null {
  if (raw.startsWith("#")) return raw;
  if (raw.startsWith("/")) return raw;
  if (typeof window !== "undefined" && /^https?:\/\//i.test(raw)) {
    try {
      const parsed = new URL(raw, window.location.origin);
      if (parsed.origin === window.location.origin) {
        return `${parsed.pathname}${parsed.search}${parsed.hash}`;
      }
    } catch {
      return null;
    }
  }
  return null;
}

const Link = forwardRef<HTMLAnchorElement, NextLinkProps>(function Link(
  {
    href,
    as: _as,
    replace,
    scroll: _scroll,
    shallow: _shallow,
    passHref: _passHref,
    prefetch: _prefetch,
    locale: _locale,
    legacyBehavior: _legacyBehavior,
    target,
    ...rest
  },
  ref,
) {
  const formatted = formatHref(href);
  const internal = target === "_blank" ? null : toInternalTarget(formatted);

  if (internal !== null && !rest.download) {
    return (
      <RouterLink
        ref={ref}
        to={internal}
        replace={replace}
        target={target}
        {...rest}
      />
    );
  }

  return <a ref={ref} href={formatted} target={target} {...rest} />;
});

export default Link;
