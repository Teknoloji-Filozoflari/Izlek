import { createBottomTabNavigator } from "@react-navigation/bottom-tabs";
import { DarkTheme, DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { Image } from "expo-image";
import { StatusBar } from "expo-status-bar";
import { setBackgroundColorAsync } from "expo-system-ui";
import { useEffect, useMemo, useState } from "react";
import { AppState, useColorScheme, View } from "react-native";
import { SafeAreaProvider, useSafeAreaInsets } from "react-native-safe-area-context";

import appJson from "../../app.json";
import { copies, deviceName, openDisk, secrets } from "../app/device";
import type { Snapshot } from "../core/awards.ts";
import { Session } from "../app/session.ts";
import { NewerDataError } from "../core/sql.ts";
import { Store } from "../core/store.ts";
import { cleanLook } from "./appearance.ts";
import { SessionContext, useSession } from "./context.tsx";
import { region, t, tmdbLanguage, chooseLanguage } from "./i18n.ts";
import { Icon, type IconName } from "./icons.tsx";
import type { Screens } from "./nav.ts";
import { Empty, NoticeBar } from "./parts.tsx";
import { AboutScreen } from "./screens/About.tsx";
import { AwardScreen, AwardsScreen } from "./screens/Awards.tsx";
import { BackupScreen } from "./screens/Backup.tsx";
import { ConflictsScreen } from "./screens/Conflicts.tsx";
import { LibraryScreen } from "./screens/Library.tsx";
import { ListScreen, ListsScreen } from "./screens/Lists.tsx";
import { MoreScreen } from "./screens/More.tsx";
import { LookScreen } from "./screens/Look.tsx";
import { PersonScreen } from "./screens/Person.tsx";
import { SearchScreen } from "./screens/Search.tsx";
import { ServerScreen } from "./screens/Server.tsx";
import { SettingsScreen } from "./screens/Settings.tsx";
import { TitleScreen } from "./screens/Title.tsx";
import { TokenScreen } from "./screens/Token.tsx";
import { UpcomingScreen } from "./screens/Upcoming.tsx";
import { DARK, OPTIONS, ThemeContext, themeOf, useTheme } from "./theme.ts";

const PICTURES_MS = 180 * 86_400_000;
const Tab = createBottomTabNavigator();
const Stack = createNativeStackNavigator<Screens>();

const Shows = () => <LibraryScreen kind="tv" />;
const Movies = () => <LibraryScreen kind="movie" />;

function Tabs() {
  const colors = useTheme();
  const session = useSession();
  const insets = useSafeAreaInsets();
  const attention = session.conflicts().length > 0 || session.status.server.deletion !== null ||
    session.status.server.needsPassword || session.status.token === "refused";
  const icon = (name: IconName) => ({ color }: { color: string }) => <Icon name={name} color={color} />;
  return (
    <Tab.Navigator
      screenOptions={{
        headerShown: false, freezeOnBlur: true, tabBarActiveTintColor: colors.accent, tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: { backgroundColor: colors.surface, borderTopColor: colors.border, height: 62 + insets.bottom, paddingTop: 4 },
        tabBarLabelStyle: { fontSize: 11, fontWeight: "600" }, tabBarAllowFontScaling: false,
      }}
    >
      <Tab.Screen name="Shows" component={Shows} options={{ title: t("nav.shows"), tabBarIcon: icon("tv"), tabBarButtonTestID: "tab-shows" }} />
      <Tab.Screen name="Movies" component={Movies} options={{ title: t("nav.movies"), tabBarIcon: icon("movie"), tabBarButtonTestID: "tab-movies" }} />
      <Tab.Screen name="Search" component={SearchScreen} options={{ title: t("phone.search"), tabBarIcon: icon("search"), tabBarButtonTestID: "tab-search" }} />
      <Tab.Screen name="Upcoming" component={UpcomingScreen} options={{ title: t("nav.upcoming"), tabBarIcon: icon("calendar"), tabBarButtonTestID: "tab-upcoming" }} />
      <Tab.Screen
        name="More"
        component={MoreScreen}
        options={{
          title: t("phone.more"), tabBarIcon: icon("menu"), tabBarButtonTestID: "tab-more",
          ...(attention ? { tabBarBadge: "!", tabBarBadgeStyle: { backgroundColor: colors.warning, color: colors.background } } : {}),
        }}
      />
    </Tab.Navigator>
  );
}

function Root() {
  const session = useSession();
  const system = useColorScheme();
  const { theme, language, look, photo } = session.settings;
  const dark = theme === "system" ? system !== "light" : theme === "dark";
  const colors = useMemo(() => {
    const chosen = cleanLook(OPTIONS, look);
    // The setting outlived the picture, as after clearing the app's files.
    return themeOf(chosen.background === "photo" && !photo ? { ...chosen, background: "none" } : chosen, dark);
  }, [look, photo, dark]);
  // Reading it here gives every screen below the new language at once.
  chooseLanguage(language);
  const navigation = useMemo(() => {
    const base = dark ? DarkTheme : DefaultTheme;
    return {
      ...base,
      colors: { ...base.colors, primary: colors.accent, background: colors.background, card: colors.background, text: colors.text, border: colors.border },
    };
  }, [dark, colors]);
  useEffect(() => {
    // Seen behind the app while the screen turns or the keyboard opens.
    void setBackgroundColorAsync(colors.background).catch(() => undefined);
  }, [colors]);
  useEffect(() => {
    // TMDb's pictures may be kept for at most six months.
    const { store } = session;
    const since = store.get<{ since: number }>("setting", "pictures")?.since;
    if (since !== undefined && Date.now() - since < PICTURES_MS) return;
    if (since !== undefined) void Image.clearDiskCache().catch(() => undefined);
    store.write((tx) => tx.set("setting", "pictures", { since: Date.now() }));
  }, [session]);
  useEffect(() => {
    void session.foreground();
    const watch = AppState.addEventListener("change", (state) => {
      if (state === "active") void session.foreground();
      else if (state === "background") void session.background();
    });
    return () => watch.remove();
  }, [session]);
  return (
    <ThemeContext.Provider value={colors}>
      <StatusBar style={dark ? "light" : "dark"} />
      <NavigationContainer theme={navigation} documentTitle={{ enabled: false }}>
        <Stack.Navigator screenOptions={{ headerShadowVisible: false, headerTitleStyle: { fontSize: 18, fontWeight: "700" }, headerBackButtonDisplayMode: "minimal" }}>
          <Stack.Screen name="Tabs" component={Tabs} options={{ headerShown: false }} />
          <Stack.Screen name="Title" component={TitleScreen} options={{ title: "" }} />
          <Stack.Screen name="Person" component={PersonScreen} options={({ route }) => ({ title: route.params.name })} />
          <Stack.Screen name="Awards" component={AwardsScreen} options={{ title: t("page.awards") }} />
          <Stack.Screen name="Award" component={AwardScreen} options={{ title: "" }} />
          <Stack.Screen name="Lists" component={ListsScreen} options={{ title: t("lists.title") }} />
          <Stack.Screen name="List" component={ListScreen} options={{ title: "" }} />
          <Stack.Screen name="Server" component={ServerScreen} options={{ title: t("server.title") }} />
          <Stack.Screen name="Conflicts" component={ConflictsScreen} options={{ title: t("server.conflicts_title") }} />
          <Stack.Screen name="Token" component={TokenScreen} options={{ title: t("token.heading") }} />
          <Stack.Screen name="Backup" component={BackupScreen} options={{ title: t("settings.data") }} />
          <Stack.Screen name="Settings" component={SettingsScreen} options={{ title: t("settings.title") }} />
          <Stack.Screen name="Look" component={LookScreen} options={{ title: t("appearance.title") }} />
          <Stack.Screen name="About" component={AboutScreen} options={{ title: t("settings.about") }} />
        </Stack.Navigator>
        <NoticeBar />
      </NavigationContainer>
    </ThemeContext.Provider>
  );
}

function start(): Session | "newer" | "broken" {
  try {
    return new Session({
      store: new Store(openDisk()), secrets, copies, version: appJson.expo.version, deviceName: deviceName(),
      region: region(), tmdbLanguage,
      awards: () => require("../../../src/izlek/resources/awards/awards.json") as Snapshot,
    });
  } catch (error) {
    // The library is left untouched for an updated app or a restart.
    return error instanceof NewerDataError ? "newer" : "broken";
  }
}

export function App() {
  const [session] = useState(start);
  if (typeof session === "string") {
    chooseLanguage("");
    return (
      <View style={{ flex: 1, justifyContent: "center", backgroundColor: DARK.background }}>
        <Empty title={t("app.name")} detail={t(session === "newer" ? "phone.newer_data" : "errors.local_data")} />
      </View>
    );
  }
  return (
    <SafeAreaProvider>
      <SessionContext.Provider value={session}>
        <Root />
      </SessionContext.Provider>
    </SafeAreaProvider>
  );
}
