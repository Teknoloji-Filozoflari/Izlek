import Svg, { Circle, Path, Rect } from "react-native-svg";

const SHAPES = {
  tv: <><Rect x="3" y="5" width="18" height="14" rx="2" /><Path d="M8 22h8M9 2l3 3 3-3" /></>,
  movie: <><Rect x="3" y="4" width="18" height="16" rx="2" /><Path d="M7 4v16M17 4v16M3 9h4m-4 6h4m10-6h4m-4 6h4" /></>,
  search: <><Circle cx="10.5" cy="10.5" r="6.5" /><Path d="m16 16 5 5" /></>,
  calendar: <><Rect x="4" y="5.5" width="16" height="14.5" rx="2.5" /><Path d="M4 10h16M8.5 3.5v4M15.5 3.5v4M8 13.5h2M8 16.5h2M14 13.5h2" /></>,
  menu: <Path d="M4 6h16M4 12h16M4 18h16" />,
  list: <Path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" />,
  check: <Path d="m5 12.5 4.5 4.5L19 7.5" />,
  undo: <Path d="M8 5 4 9l4 4M4 9h10a5.5 5.5 0 0 1 0 11h-4" />,
  star: <Path d="m12 4 2.5 5.1 5.6.8-4 4 .9 5.6-5-2.7-5 2.7.9-5.6-4-4 5.6-.8L12 4Z" />,
  minus: <Path d="M5 12h14" />,
  trophy: <Path d="M8 4h8v6a4 4 0 0 1-8 0V4ZM8 6H4.5v1.5A3.5 3.5 0 0 0 8 11M16 6h3.5v1.5A3.5 3.5 0 0 1 16 11M12 14v4M8.5 20h7M10 18h4" />,
  plus: <Path d="M12 5v14M5 12h14" />,
  heart: <Path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.1a4.3 4.3 0 0 1 7.5 2.7C19.5 15.4 12 20 12 20Z" />,
  play: <Path d="M8 5.5v13l10.5-6.5L8 5.5Z" />,
  down: <Path d="m6 9 6 6 6-6" />,
  up: <Path d="m6 15 6-6 6 6" />,
  next: <Path d="m9 6 6 6-6 6" />,
  back: <Path d="M15 5l-7 7 7 7" />,
  close: <Path d="M6 6l12 12M18 6 6 18" />,
  server: <><Rect x="4" y="4" width="16" height="7" rx="2" /><Rect x="4" y="13" width="16" height="7" rx="2" /><Path d="M8 7.5h.01M8 16.5h.01" /></>,
  key: <><Circle cx="8" cy="15" r="4" /><Path d="m11 12 8-8M16 7l3 3" /></>,
  file: <Path d="M7 3h7l5 5v13H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM14 3v5h5" />,
  gear: <><Circle cx="12" cy="12" r="3" /><Path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.2 2.2M16.2 16.2l2.2 2.2M18.4 5.6l-2.2 2.2M7.8 16.2l-2.2 2.2" /></>,
  info: <><Circle cx="12" cy="12" r="9" /><Path d="M12 11v5M12 8h.01" /></>,
  sort: <Path d="M4 7h12M4 12h8M4 17h5M17 13v7m0 0 3-3m-3 3-3-3" />,
  trash: <Path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />,
  pencil: <Path d="M4 20h4L19 9l-4-4L4 16v4Z" />,
};

export type IconName = keyof typeof SHAPES;

export function Icon({ name, color, size = 24, filled = false }: { name: IconName; color: string; size?: number; filled?: boolean }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill={filled ? color : "none"} stroke={color} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      {SHAPES[name]}
    </Svg>
  );
}
