/** The small building blocks every screen is made of. */

import { Image } from "expo-image";
import { useEffect, useState, type ReactNode } from "react";
import {
  ActivityIndicator, KeyboardAvoidingView, Modal, Pressable, ScrollView, Text as NativeText, TextInput, View,
  type StyleProp, type TextInputProps, type TextProps, type TextStyle, type ViewStyle,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { photoUri } from "../app/device";
import { imageUrl } from "../core/tmdb.ts";
import type { Colors } from "./appearance.ts";
import { useSession } from "./context.tsx";
import { DRAWINGS } from "./drawings.ts";
import { Icon, type IconName } from "./icons.tsx";
import { t } from "./i18n.ts";
import { RADIUS, SPACE, TOUCH, useTheme, type Palette } from "./theme.ts";

type Tone = "text" | "soft" | "muted" | "accent" | "danger" | "warning" | "onAccent";
const SIZES: { [size: string]: TextStyle } = {
  hero: { fontSize: 28, lineHeight: 34, fontWeight: "700", letterSpacing: -0.4 },
  title: { fontSize: 19, lineHeight: 25, fontWeight: "700", letterSpacing: -0.2 },
  strong: { fontSize: 15, lineHeight: 21, fontWeight: "600" },
  body: { fontSize: 15, lineHeight: 22 },
  small: { fontSize: 13, lineHeight: 18 },
};

const toneColor = (colors: Palette, tone: Tone): string =>
  ({
    text: colors.text, soft: colors.textSoft, muted: colors.textMuted, accent: colors.accent, danger: colors.danger,
    warning: colors.warning, onAccent: colors.accentText,
  })[tone];

export function Text({ size = "body", tone = "text", style, ...rest }: TextProps & { size?: keyof typeof SIZES; tone?: Tone }) {
  const colors = useTheme();
  return <NativeText {...rest} style={[SIZES[size], { color: toneColor(colors, tone) }, style]} />;
}

const pressed = (style: StyleProp<ViewStyle>) => ({ pressed: down }: { pressed: boolean }): StyleProp<ViewStyle> =>
  [style, down ? { opacity: 0.65 } : null];

interface ButtonProps {
  label: string;
  onPress: () => void;
  kind?: "main" | "plain" | "quiet" | "danger";
  icon?: IconName;
  busy?: boolean;
  disabled?: boolean;
  selected?: boolean;
  /** For labels that share one line with others. */
  small?: boolean;
  testID?: string;
  style?: StyleProp<ViewStyle>;
}

export function Button({ label, onPress, kind = "plain", icon, busy, disabled, selected, small, testID, style }: ButtonProps) {
  const colors = useTheme();
  const main = kind === "main" || selected === true;
  const color = main ? colors.accentText : kind === "danger" ? colors.danger : kind === "quiet" ? colors.accent : colors.text;
  const off = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(off), busy: Boolean(busy), ...(selected === undefined ? {} : { selected }) }}
      disabled={off}
      onPress={onPress}
      testID={testID}
      style={pressed([
        {
          minHeight: TOUCH, paddingHorizontal: 16, paddingVertical: 10, borderRadius: colors.round(RADIUS), flexDirection: "row",
          alignItems: "center", justifyContent: "center", gap: 8, opacity: disabled ? 0.45 : 1,
          backgroundColor: main ? colors.accent : kind === "quiet" ? "transparent" : colors.elevated,
        },
        style,
      ])}
    >
      {busy ? <ActivityIndicator size="small" color={color} /> : icon ? <Icon name={icon} color={color} size={20} /> : null}
      <NativeText {...(small ? { numberOfLines: 1, adjustsFontSizeToFit: true } : {})} style={[SIZES["strong"], small ? { fontSize: 13 } : null, { color, textAlign: "center", flexShrink: 1 }]}>{label}</NativeText>
    </Pressable>
  );
}

export function IconButton({ icon, label, onPress, color, filled, testID, selected, disabled }: {
  icon: IconName; label: string; onPress: () => void; color?: string; filled?: boolean; testID?: string; selected?: boolean; disabled?: boolean;
}) {
  const colors = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(disabled), ...(selected === undefined ? {} : { selected }) }}
      disabled={disabled}
      hitSlop={4}
      onPress={onPress}
      testID={testID}
      style={pressed({ width: TOUCH, height: TOUCH, alignItems: "center", justifyContent: "center", opacity: disabled ? 0.3 : 1 })}
    >
      <Icon name={icon} color={color ?? colors.textSoft} filled={filled ?? false} />
    </Pressable>
  );
}

/** Filled with a tick when watched, an empty ring when not. */
export function Ring({ on }: { on: boolean }) {
  const colors = useTheme();
  return (
    <View style={{ width: 28, height: 28, borderRadius: 14, borderWidth: 2, borderColor: on ? colors.accent : colors.textMuted, backgroundColor: on ? colors.accent : "transparent", alignItems: "center", justifyContent: "center" }}>
      {on ? <Icon name="check" color={colors.accentText} size={18} /> : null}
    </View>
  );
}

interface Choice<T> { items: { value: T; label: string }[]; value: T; onChange: (value: T) => void }

function Options<T extends string | number>({ items, value, onChange }: Choice<T>) {
  const colors = useTheme();
  return items.map((item) => {
    const on = item.value === value;
    return (
      <Pressable
        key={item.value}
        accessibilityRole="button"
        accessibilityState={{ selected: on }}
        onPress={() => onChange(item.value)}
        hitSlop={{ top: 6, bottom: 6 }}
        style={pressed({
          minHeight: 38, justifyContent: "center", paddingHorizontal: 15, borderRadius: colors.round(19), borderWidth: on ? Math.max(1, colors.line) : colors.line,
          borderColor: on ? colors.accent : colors.border, backgroundColor: on ? colors.accentSurface : "transparent",
        })}
      >
        <Text size="small" tone={on ? "accent" : "soft"} style={{ fontWeight: "600" }}>{item.label}</Text>
      </Pressable>
    );
  });
}

/** A row of choices of which one is on. */
export function Chips<T extends string>(props: Choice<T>) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8, paddingHorizontal: SPACE }} style={{ flexGrow: 0 }} keyboardShouldPersistTaps="handled">
      <Options {...props} />
    </ScrollView>
  );
}

/** The same choices, all visible at once. */
export function Choices<T extends string | number>(props: Choice<T>) {
  return <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}><Options {...props} /></View>;
}

export function SearchBox({ label, value, onChange, testID }: { label: string; value: string; onChange: (text: string) => void; testID: string }) {
  const colors = useTheme();
  return (
    <View style={{ marginHorizontal: SPACE, flexDirection: "row", alignItems: "center", backgroundColor: colors.panel, borderRadius: colors.round(RADIUS), borderWidth: colors.line, borderColor: colors.border, paddingLeft: 14 }}>
      <Icon name="search" color={colors.textMuted} size={20} />
      <TextInput
        testID={testID}
        accessibilityLabel={label}
        placeholder={label}
        placeholderTextColor={colors.textMuted}
        value={value}
        onChangeText={onChange}
        maxLength={200}
        autoCorrect={false}
        returnKeyType="search"
        style={{ flex: 1, minWidth: 0, minHeight: 50, paddingHorizontal: 12, fontSize: 16, color: colors.text }}
      />
      {value ? <IconButton icon="close" label={t("common.clear")} onPress={() => onChange("")} /> : null}
    </View>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const colors = useTheme();
  return <View style={[{ backgroundColor: colors.panel, borderWidth: colors.frame, borderColor: colors.border, borderRadius: colors.round(RADIUS + 2), padding: SPACE, gap: 12 }, style]}>{children}</View>;
}

/** A line that opens another screen or a choice. */
export function Row({ icon, title, detail, tone = "text", onPress, right, testID }: {
  icon?: IconName; title: string; detail?: string | undefined; tone?: Tone; onPress?: () => void; right?: ReactNode; testID?: string;
}) {
  const colors = useTheme();
  return (
    <Pressable
      accessibilityRole={onPress ? "button" : undefined}
      disabled={!onPress}
      onPress={onPress}
      testID={testID}
      style={pressed({ minHeight: 60, flexDirection: "row", alignItems: "center", gap: 14, paddingHorizontal: SPACE, paddingVertical: 10 })}
    >
      {icon ? <Icon name={icon} color={colors.textSoft} /> : null}
      <View style={{ flex: 1 }}>
        <Text size="strong" tone={tone}>{title}</Text>
        {detail ? <Text size="small" tone="muted">{detail}</Text> : null}
      </View>
      {right ?? (onPress ? <Icon name="next" color={colors.textMuted} size={20} /> : null)}
    </Pressable>
  );
}

export function Group({ children }: { children: ReactNode }) {
  const colors = useTheme();
  return <View style={{ backgroundColor: colors.panel, borderWidth: colors.frame, borderColor: colors.border, borderRadius: colors.round(RADIUS + 2), overflow: "hidden" }}>{children}</View>;
}

export function Field({ label, style, ...rest }: TextInputProps & { label: string }) {
  const colors = useTheme();
  const [focused, setFocused] = useState(false);
  return (
    <View style={{ gap: 6 }}>
      <Text size="small" tone="soft">{label}</Text>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={colors.textMuted}
        selectionColor={colors.accent}
        {...rest}
        onFocus={(event) => { setFocused(true); rest.onFocus?.(event); }}
        onBlur={(event) => { setFocused(false); rest.onBlur?.(event); }}
        style={[
          {
            minHeight: TOUCH, borderRadius: colors.round(RADIUS), borderWidth: focused ? Math.max(1, colors.line) : colors.line, borderColor: focused ? colors.accent : colors.border,
            backgroundColor: colors.elevated, color: colors.text, paddingHorizontal: 14, paddingVertical: 10, fontSize: 16,
          },
          style,
        ]}
      />
    </View>
  );
}

/** Poster from TMDb, or the title itself while there is none. */
export function Poster({ path, name, width, size = "w342" }: { path: string | null | undefined; name: string; width: number; size?: "w185" | "w342" }) {
  const colors = useTheme();
  const [failed, setFailed] = useState(false);
  const url = imageUrl(path, size);
  useEffect(() => setFailed(false), [url]);
  const box: ViewStyle = { width, height: Math.round(width * 1.5), borderRadius: colors.round(10), backgroundColor: colors.elevated, overflow: "hidden" };
  if (!url || failed) {
    return (
      <View style={[box, { padding: 8, justifyContent: "flex-end", borderWidth: 1, borderColor: colors.border }]}>
        <Text size="small" tone="soft" numberOfLines={4} accessible={false}>{name}</Text>
      </View>
    );
  }
  return (
    <View style={box}>
      <Image source={url} recyclingKey={url} cachePolicy="disk" contentFit="cover" transition={150} onError={() => setFailed(true)} accessible={false} style={{ flex: 1 }} />
    </View>
  );
}

export function Progress({ value, total }: { value: number; total: number }) {
  const colors = useTheme();
  const share = total > 0 ? Math.min(1, value / total) : 0;
  return (
    <View style={{ height: 4, borderRadius: 2, backgroundColor: colors.border, overflow: "hidden" }}>
      <View style={{ height: 4, width: `${share * 100}%`, backgroundColor: colors.accent }} />
    </View>
  );
}

export function Empty({ title, detail, children }: { title: string; detail?: string; children?: ReactNode }) {
  return (
    <View style={{ padding: 32, gap: 12, alignItems: "center" }}>
      <Text size="title" style={{ textAlign: "center" }}>{title}</Text>
      {detail ? <Text tone="soft" style={{ textAlign: "center" }}>{detail}</Text> : null}
      {children}
    </View>
  );
}

/** The layers of a drawn background, or the user's photo. */
export function Picture({ id, inks, photo, blur = 0, small = false }: { id: string; inks: Colors; photo?: string | null; blur?: number; small?: boolean }) {
  const fill = { position: "absolute", inset: 0 } as const;
  if (id === "photo") return photo ? <Image source={photoUri(photo)} contentFit="cover" blurRadius={blur} accessible={false} style={{ position: "absolute", inset: -2 * blur }} /> : null;
  return Object.entries(DRAWINGS[id]?.() ?? {}).map(([ink, [tall, little]]) => (
    <Image key={ink} source={small ? little : tall} tintColor={inks[ink] ?? null} contentFit="cover" contentPosition={small ? "center" : "top"} accessible={false} style={fill} />
  ));
}

/** The whole area of a screen, with the chosen background behind it. */
export function Screen({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const colors = useTheme();
  const { photo } = useSession().settings;
  const { background, blur } = colors.look;
  return (
    <View style={{ flex: 1, backgroundColor: colors.background }}>
      {background === "none" ? null : (
        <View pointerEvents="none" importantForAccessibility="no-hide-descendants" style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
          <Picture id={background} inks={colors.inks} photo={photo} blur={blur} />
          <View style={{ position: "absolute", inset: 0, backgroundColor: colors.background, opacity: colors.veil }} />
        </View>
      )}
      <View style={[{ flex: 1 }, style]}>{children}</View>
    </View>
  );
}

/** A scrolling page with its own heading, for everything behind "Daha". */
export function Page({ children, testID }: { children: ReactNode; testID?: string }) {
  const insets = useSafeAreaInsets();
  return (
    <Screen>
      <KeyboardAvoidingView behavior="padding" keyboardVerticalOffset={insets.top + 56} style={{ flex: 1 }}>
        <ScrollView testID={testID} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: SPACE, gap: SPACE, paddingBottom: insets.bottom + 32, width: "100%", maxWidth: 640, alignSelf: "center" }}>
          {children}
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

/** A sheet that rises from the bottom edge. */
/** `footer` stays in sight while the rest scrolls. */
export function Sheet({ open, title, onClose, children, footer }: {
  open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode;
}) {
  const colors = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={open} transparent animationType="fade" onRequestClose={onClose} statusBarTranslucent navigationBarTranslucent>
      <KeyboardAvoidingView behavior="padding" style={{ flex: 1, justifyContent: "flex-end" }}>
        <Pressable accessibilityLabel={t("common.close")} onPress={onClose} style={{ position: "absolute", inset: 0, backgroundColor: "rgba(4, 8, 14, 0.6)" }} />
        <View style={{ backgroundColor: colors.surface, borderTopLeftRadius: colors.round(22), borderTopRightRadius: colors.round(22), maxHeight: "80%", paddingBottom: insets.bottom + 12, width: "100%", maxWidth: 640, alignSelf: "center" }}>
          <View style={{ flexDirection: "row", alignItems: "center", paddingLeft: 20, paddingRight: 8, paddingTop: 8 }}>
            <Text size="title" style={{ flex: 1 }}>{title}</Text>
            <IconButton icon="close" label={t("common.close")} onPress={onClose} />
          </View>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingBottom: 8 }} style={{ flexShrink: 1 }}>{children}</ScrollView>
          {footer ? <View style={{ flexDirection: "row", gap: 10, paddingHorizontal: 20, paddingTop: 10 }}>{footer}</View> : null}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

/** A question whose answer cannot be taken back by accident. */
export function Confirm({ open, title, detail, action, danger, onClose, onAccept }: {
  open: boolean; title: string; detail: string; action: string; danger?: boolean; onClose: () => void; onAccept: () => void;
}) {
  return (
    <Sheet open={open} title={title} onClose={onClose}>
      <View style={{ paddingHorizontal: 20, gap: 16 }}>
        <Text tone="soft">{detail}</Text>
        <View style={{ flexDirection: "row", gap: 10 }}>
          <Button label={t("common.cancel")} onPress={onClose} style={{ flex: 1 }} />
          <Button label={action} kind={danger ? "danger" : "main"} testID="confirm" onPress={() => { onClose(); onAccept(); }} style={{ flex: 1 }} />
        </View>
      </View>
    </Sheet>
  );
}

/** One short message at the bottom; it leaves by itself. */
export function NoticeBar() {
  const session = useSession();
  const colors = useTheme();
  const insets = useSafeAreaInsets();
  const { notice } = session.status;
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => session.dismissNotice(), 4000);
    return () => clearTimeout(timer);
  }, [notice, session]);
  if (!notice) return null;
  return (
    <View pointerEvents="box-none" style={{ position: "absolute", left: 12, right: 12, bottom: insets.bottom + 72, alignItems: "center" }}>
      <Pressable accessibilityRole="alert" onPress={() => session.dismissNotice()} style={{ backgroundColor: colors.text, borderRadius: colors.round(RADIUS), paddingHorizontal: 18, paddingVertical: 13, maxWidth: 560 }}>
        <NativeText style={[SIZES["body"], { color: colors.background }]}>{t(notice.key, notice.values)}</NativeText>
      </Pressable>
    </View>
  );
}
