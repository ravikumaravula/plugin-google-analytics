/// <reference path="../nousviz_widget_types.d.ts" />
import type { ButtonHTMLAttributes, ReactNode } from "react";

const { cn } = window.NousViz.widgets;

export function Card({ title, note, children }: { title?: string; note?: string; children: ReactNode }) {
  return (
    <section className="bg-card rounded-lg border border-border overflow-hidden">
      {title ? (
        <header className="p-4 border-b border-border">
          <h3 className="font-display text-sm text-foreground">{title}</h3>
          {note ? <p className="text-xs text-muted-foreground mt-1">{note}</p> : null}
        </header>
      ) : null}
      {children}
    </section>
  );
}

export function Button({ primary, className, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return <button type="button" {...props} className={cn(buttonStyle(primary), "disabled:opacity-50", className)} />;
}

export function LinkButton({ href, primary, children }: { href: string; primary?: boolean; children: ReactNode }) {
  return <a href={href} className={cn(buttonStyle(primary), "inline-block")}>{children}</a>;
}

function buttonStyle(primary?: boolean): string {
  return cn(
    "px-3 py-1.5 rounded-md text-xs whitespace-nowrap transition-colors",
    primary ? "bg-primary text-primary-foreground hover:bg-primary/90" : "bg-secondary text-foreground hover:bg-secondary/80",
  );
}

/** A message in place of content, with the way forward. */
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="bg-card rounded-lg border border-border p-8 text-center text-sm text-muted-foreground space-y-3">
      <p className="text-foreground">{title}</p>
      {children}
    </div>
  );
}

/** Pick one of a few values. */
export function Segmented<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly (readonly [T, string])[]; onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex items-center gap-1 rounded-md bg-secondary p-1">
      {options.map(([option, text]) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === value}
          onClick={() => onChange(option)}
          className={cn(
            "px-3 py-1 rounded-md text-xs whitespace-nowrap transition-colors",
            option === value ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
