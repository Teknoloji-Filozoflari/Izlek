import { createContext, useContext, useSyncExternalStore } from "react";

import type { Session } from "../app/session.ts";

export const SessionContext = createContext<Session | null>(null);

/** The session; the screen is drawn again after every change in it. */
export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("SessionContext is missing");
  useSyncExternalStore(session.subscribe, session.snapshot, session.snapshot);
  return session;
}
