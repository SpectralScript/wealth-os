import * as React from "react";
import { Slot } from "@radix-ui/react-slot";

import { cn } from "@/lib/utils";

import { contentLayoutClasses, type ContentLayoutProps } from "./content-layout";

type CardProps = React.HTMLAttributes<HTMLDivElement> & {
  asChild?: boolean;
  density?: "default" | "compact" | "flush";
  variant?: "default" | "flat" | "inset";
};

const cardSurfaces = {
  default: "bg-card shadow-panel",
  flat: "bg-card",
  inset: "bg-muted/25",
} satisfies Record<NonNullable<CardProps["variant"]>, string>;

const Card = React.forwardRef<HTMLDivElement, CardProps>(
  ({ asChild, className, density = "default", variant = "default", ...props }, ref) => {
    const Component = asChild ? Slot : "div";
    return (
      <Component
        ref={ref}
        data-slot="card"
        data-density={density}
        data-variant={variant}
        className={cn(
          "flex min-w-0 flex-col rounded-lg border border-border text-card-foreground",
          cardSurfaces[variant],
          className,
        )}
        {...props}
      />
    );
  },
);
Card.displayName = "Card";

type CardHeaderProps = React.HTMLAttributes<HTMLDivElement> & { layout?: "section" | "toolbar" };

const CardHeader = React.forwardRef<HTMLDivElement, CardHeaderProps>(
  ({ className, layout, ...props }, ref) => (
    <div
      ref={ref}
      data-slot="card-header"
      data-layout={layout}
      className={cn(
        "flex min-w-0 flex-col gap-1.5",
        layout && "border-b border-border",
        layout === "toolbar" && "flex-row flex-wrap items-center justify-between gap-x-4 gap-y-2.5",
        className,
      )}
      {...props}
    />
  ),
);
CardHeader.displayName = "CardHeader";

type CardTitleProps = React.HTMLAttributes<HTMLHeadingElement> & {
  asChild?: boolean;
};

const CardTitle = React.forwardRef<HTMLHeadingElement, CardTitleProps>(
  ({ asChild = false, className, ...props }, ref) => {
    const Component = asChild ? Slot : "h3";

    return (
      <Component
        ref={ref}
        className={cn("break-words text-base font-semibold leading-snug tracking-tight", className)}
        {...props}
      />
    );
  },
);
CardTitle.displayName = "CardTitle";

const CardDescription = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div
      ref={ref}
      className={cn("break-words text-sm leading-relaxed text-muted-foreground", className)}
      {...props}
    />
  ),
);
CardDescription.displayName = "CardDescription";

type CardHeadingProps = {
  title: React.ReactNode;
  level?: 2 | 3 | 4;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  layout?: CardHeaderProps["layout"];
  size?: "default" | "small" | "large";
};

function CardHeading({ title, level = 3, description, actions, layout, size }: CardHeadingProps) {
  const Heading = (`h${level}` as const);
  const text = <>
    <CardTitle asChild className={cn(size === "small" && "text-sm", size === "large" && "sm:text-lg")}>
      <Heading>{title}</Heading>
    </CardTitle>
    {description != null && <CardDescription>{description}</CardDescription>}
  </>;
  return <CardHeader layout={layout ?? (actions ? "toolbar" : undefined)}>
    {actions ? <div className="grid min-w-0 flex-1 basis-48 gap-1.5">{text}</div> : text}
    {actions}
  </CardHeader>;
}

type CardContentProps = React.HTMLAttributes<HTMLDivElement> & ContentLayoutProps;

const CardContent = React.forwardRef<HTMLDivElement, CardContentProps>(
  ({ className, layout, spacing = "default", ...props }, ref) => (
    <div
      ref={ref}
      data-slot="card-content"
      data-spacing={layout && spacing}
      className={cn(
        "min-w-0 flex-1",
        layout && contentLayoutClasses(layout, spacing),
        className,
      )}
      {...props}
    />
  ),
);
CardContent.displayName = "CardContent";

const CardFooter = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div
      ref={ref}
      data-slot="card-footer"
      className={cn("mt-auto flex min-w-0 flex-wrap items-center gap-2", className)}
      {...props}
    />
  ),
);
CardFooter.displayName = "CardFooter";

export { Card, CardContent, CardDescription, CardFooter, CardHeader, CardHeading, CardTitle };
