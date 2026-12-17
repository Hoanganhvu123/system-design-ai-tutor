import React, { forwardRef } from "react";

export interface StaticImageData {
  src: string;
  height?: number;
  width?: number;
  blurDataURL?: string;
}

export interface NextImageProps
  extends Omit<React.ImgHTMLAttributes<HTMLImageElement>, "src"> {
  src: string | StaticImageData;
  alt: string;
  width?: number | `${number}`;
  height?: number | `${number}`;
  fill?: boolean;
  quality?: number | `${number}`;
  priority?: boolean;
  placeholder?: "blur" | "empty" | `data:image/${string}`;
  blurDataURL?: string;
  unoptimized?: boolean;
  loader?: unknown;
  overrideSrc?: string;
  onLoadingComplete?: (img: HTMLImageElement) => void;
}

const Image = forwardRef<HTMLImageElement, NextImageProps>(function Image(
  {
    src,
    alt,
    width,
    height,
    fill,
    quality: _quality,
    priority,
    placeholder: _placeholder,
    blurDataURL: _blurDataURL,
    unoptimized: _unoptimized,
    loader: _loader,
    overrideSrc,
    onLoadingComplete: _onLoadingComplete,
    loading,
    style,
    ...rest
  },
  ref,
) {
  const resolvedSrc =
    overrideSrc ?? (typeof src === "string" ? src : src.src);
  const resolvedWidth =
    fill ? undefined : (width ?? (typeof src === "object" ? src.width : undefined));
  const resolvedHeight =
    fill ? undefined : (height ?? (typeof src === "object" ? src.height : undefined));

  const mergedStyle: React.CSSProperties | undefined = fill
    ? {
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        ...style,
      }
    : style;

  return (
    <img
      ref={ref}
      src={resolvedSrc}
      alt={alt}
      width={resolvedWidth}
      height={resolvedHeight}
      loading={priority ? "eager" : (loading ?? "lazy")}
      style={mergedStyle}
      {...rest}
    />
  );
});

export default Image;
