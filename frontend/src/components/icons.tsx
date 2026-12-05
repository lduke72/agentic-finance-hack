import type { SVGProps } from "react";

/** Minimal line-icon set: 20x20, 1.6 stroke, rounded caps -- one consistent weight. */
function Icon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg
      width="20"
      height="20"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
    />
  );
}

export function SlidersIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <line x1="4" y1="5" x2="4" y2="15" />
      <circle cx="4" cy="8" r="1.6" />
      <line x1="10" y1="5" x2="10" y2="15" />
      <circle cx="10" cy="12" r="1.6" />
      <line x1="16" y1="5" x2="16" y2="15" />
      <circle cx="16" cy="6.5" r="1.6" />
    </Icon>
  );
}

export function LayersIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M10 3.5 3 7.5l7 4 7-4-7-4Z" />
      <path d="M3 12.5l7 4 7-4" />
    </Icon>
  );
}

export function AlertIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M10 3.5 2.5 16h15L10 3.5Z" />
      <line x1="10" y1="8.5" x2="10" y2="11.5" />
      <circle cx="10" cy="13.8" r="0.15" fill="currentColor" stroke="none" />
    </Icon>
  );
}

export function ShieldIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M10 2.5 16 4.5v4.8c0 3.6-2.5 6-6 8.2-3.5-2.2-6-4.6-6-8.2V4.5l6-2Z" />
    </Icon>
  );
}

export function CheckCircleIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <circle cx="10" cy="10" r="7" />
      <path d="M7 10.2l2 2 4-4.4" />
    </Icon>
  );
}

export function RefreshIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M15.5 8.5A5.5 5.5 0 0 0 5.6 6" />
      <path d="M4.5 11.5A5.5 5.5 0 0 0 14.4 14" />
      <path d="M5.3 3.5v2.8H8" />
      <path d="M14.7 16.5v-2.8H12" />
    </Icon>
  );
}

export function CompassIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <circle cx="10" cy="10" r="7" />
      <path d="M12.3 7.7 11 11l-3.3 1.3L9 9l3.3-1.3Z" />
    </Icon>
  );
}

export function UserQuestionIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <circle cx="10" cy="6.5" r="2.5" />
      <path d="M4.5 16c0-3 2.5-4.8 5.5-4.8" />
      <path d="M13.3 12.3c.3-.6.9-1 1.7-1 1 0 1.8.7 1.8 1.6 0 .7-.4 1.1-1 1.5-.5.3-.8.6-.8 1.1" />
      <circle cx="15" cy="16.6" r="0.15" fill="currentColor" stroke="none" />
    </Icon>
  );
}

export function TrendUpIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M3 13.5 8 8.5l3 3 6-6.5" />
      <path d="M13.5 5h3.5v3.5" />
    </Icon>
  );
}

export function BoltIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M11 2.5 4.5 11h4L9 17.5 15.5 9h-4l-0.5-6.5Z" />
    </Icon>
  );
}
