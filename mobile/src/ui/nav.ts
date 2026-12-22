import { useNavigation, type NavigationProp } from "@react-navigation/native";

import type { MediaKind } from "../core/records.ts";

export type Screens = {
  Tabs: undefined;
  Title: { kind: MediaKind; id: number };
  Lists: undefined;
  List: { id: string };
  Server: undefined;
  Conflicts: undefined;
  Token: undefined;
  Backup: undefined;
  Settings: undefined;
  About: undefined;
};

export const useNav = (): NavigationProp<Screens> => useNavigation<NavigationProp<Screens>>();
