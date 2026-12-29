import { useNavigation, type NavigationProp } from "@react-navigation/native";

import type { MediaKind } from "../core/records.ts";
import type { Role } from "../core/tmdb.ts";

export type Screens = {
  Tabs: undefined;
  Title: { kind: MediaKind; id: number };
  Person: { id: number; name: string; role: Role; kind: MediaKind };
  Awards: undefined;
  Award: { id: string };
  Lists: undefined;
  List: { id: string };
  Server: undefined;
  Conflicts: undefined;
  Token: undefined;
  Backup: undefined;
  Settings: undefined;
  Look: undefined;
  About: undefined;
};

export const useNav = (): NavigationProp<Screens> => useNavigation<NavigationProp<Screens>>();
