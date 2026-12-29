/** Colours, frames and background. Every choice takes effect at once and stays on this phone. */

import { useState, type ReactNode } from "react";
import { Pressable, View } from "react-native";

import { clearPhotos, pickPhoto } from "../../app/device";
import type { Theme } from "../../app/session.ts";
import { changedLook, cleanLook, colorOf, inksOf, oklch, paletteOf, RANGES, type Look } from "../appearance.ts";
import { useSession } from "../context.tsx";
import { language, t } from "../i18n.ts";
import { Button, Card, Choices, Page, Picture, Text } from "../parts.tsx";
import { OPTIONS, TOUCH, useTheme } from "../theme.ts";

const THEMES: Theme[] = ["system", "dark", "light"];
const HUES = Array.from({ length: 24 }, (_, at) => at * 15);
const VIVID = 20;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <Text size="title" accessibilityRole="header">{title}</Text>
      {children}
    </Card>
  );
}

/** A picture or colour to choose, with its name below it. */
function Tile({ name, on, paper, onPress, testID, children }: {
  name: string; on: boolean; paper: string; onPress: () => void; testID: string; children?: ReactNode;
}) {
  const colors = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={name} accessibilityState={{ selected: on }} onPress={onPress} testID={testID} style={{ width: 78, gap: 6 }}>
      <View style={{ height: 104, borderRadius: colors.round(12), borderWidth: on ? 3 : 1, borderColor: on ? colors.accent : colors.border, backgroundColor: paper, overflow: "hidden" }}>{children}</View>
      <Text size="small" tone={on ? "accent" : "soft"} numberOfLines={2} style={{ textAlign: "center", fontSize: 12, lineHeight: 16 }}>{name}</Text>
    </Pressable>
  );
}

/** A small panel, as it looks with these colours. */
function Sample({ surface, text, accent }: { surface: string; text?: string; accent?: string }) {
  return (
    <View style={{ position: "absolute", left: 9, right: 9, bottom: 12, height: 40, borderRadius: 6, backgroundColor: surface, padding: 8, gap: 7 }}>
      {text ? <View style={{ width: "80%", height: 5, borderRadius: 3, backgroundColor: text }} /> : null}
      {accent ? <View style={{ width: "50%", height: 6, borderRadius: 3, backgroundColor: accent }} /> : null}
    </View>
  );
}

function Slider({ label, value, top, step = 1, unit = "%", onChange, testID, track }: {
  label: string; value: number; top: number; step?: number; unit?: string; onChange: (value: number) => void; testID: string; track?: ReactNode;
}) {
  const colors = useTheme();
  const [width, setWidth] = useState(0);
  const set = (next: number) => {
    const rounded = Math.min(top, Math.max(0, Math.round(next / step) * step));
    if (rounded !== value) onChange(rounded);
  };
  const at = (x: number) => { if (width > KNOB) set(((x - KNOB / 2) / (width - KNOB)) * top); };
  const shown = unit === "%" ? (language() === "tr" ? `%${value}` : `${value}%`) : unit ? `${value} ${unit}` : "";
  return (
    <View>
      <View style={{ flexDirection: "row" }}>
        <Text size="small" tone="soft" style={{ flex: 1 }}>{label}</Text>
        <Text size="small" tone="soft">{shown}</Text>
      </View>
      <View
        testID={testID}
        accessible
        accessibilityRole="adjustable"
        accessibilityLabel={label}
        accessibilityValue={{ min: 0, max: top, now: value }}
        accessibilityActions={[{ name: "increment" }, { name: "decrement" }]}
        onAccessibilityAction={({ nativeEvent }) => set(value + (nativeEvent.actionName === "increment" ? 1 : -1) * Math.max(step, top / 10))}
        onLayout={({ nativeEvent }) => setWidth(nativeEvent.layout.width)}
        onStartShouldSetResponder={() => true}
        onMoveShouldSetResponder={() => true}
        onResponderTerminationRequest={() => false}
        onResponderGrant={({ nativeEvent }) => at(nativeEvent.locationX)}
        onResponderMove={({ nativeEvent }) => at(nativeEvent.locationX)}
        style={{ height: TOUCH, justifyContent: "center" }}
      >
        <View pointerEvents="none" style={{ height: track ? 12 : 6, borderRadius: 6, backgroundColor: colors.border, overflow: "hidden", flexDirection: "row" }}>
          {track ?? <View style={{ width: `${(value / top) * 100}%`, backgroundColor: colors.accent }} />}
        </View>
        <View pointerEvents="none" style={{ position: "absolute", left: (value / top) * Math.max(0, width - KNOB), width: KNOB, height: KNOB, borderRadius: KNOB / 2, backgroundColor: colors.accent, borderWidth: 3, borderColor: colors.surface }} />
      </View>
    </View>
  );
}
const KNOB = 26;

/** Hue and vividness; how light it is follows from what can be read. */
function OwnColor({ dark, value, onChange }: { dark: boolean; value: string; onChange: (color: string) => void }) {
  const light = dark ? 0.77 : 0.54;
  const [start] = useState(() => oklch(value));
  const [picked, setPicked] = useState({ hue: Math.round(start[2] / 5) * 5, vivid: Math.min(VIVID, Math.round(start[1] * 100)) });
  const set = (part: Partial<typeof picked>) => {
    const next = { ...picked, ...part };
    setPicked(next);
    onChange(colorOf(light, next.vivid / 100, next.hue));
  };
  const bar = (tints: string[]) => tints.map((color, at) => <View key={at} style={{ flex: 1, backgroundColor: color }} />);
  return (
    <View>
      <Slider label={t("appearance.hue")} testID="own-hue" value={picked.hue} top={355} step={5} unit="" onChange={(hue) => set({ hue })} track={bar(HUES.map((hue) => colorOf(light, 0.145, hue)))} />
      <Slider label={t("appearance.vivid")} testID="own-vivid" value={picked.vivid} top={VIVID} unit="" onChange={(vivid) => set({ vivid })} track={bar([0, 4, 8, 12, 16, 20].map((part) => colorOf(light, part / 100, picked.hue)))} />
    </View>
  );
}

export function LookScreen() {
  const session = useSession();
  const colors = useTheme();
  const [problem, setProblem] = useState(false);
  const [busy, setBusy] = useState(false);
  const { theme, photo } = session.settings;
  const { look, dark } = colors;
  const mode = dark ? "dark" : "light";
  const own = look.accent.startsWith("#");
  const same = (other: Look) => JSON.stringify(cleanLook(OPTIONS, other)) === JSON.stringify(cleanLook(OPTIONS, look));
  const change = (part: Partial<Look>) => session.setSettings({ look: changedLook(OPTIONS, look, part) });
  const row = (children: ReactNode) => <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>{children}</View>;

  const choosePhoto = async () => {
    setProblem(false);
    setBusy(true);
    try {
      const name = await pickPhoto();
      if (name === null) return;
      session.setSettings({ photo: name, look: changedLook(OPTIONS, look, { background: "photo" }) });
      clearPhotos(name);
    } catch {
      setProblem(true);
    } finally {
      setBusy(false);
    }
  };
  const removePhoto = () => {
    session.setSettings({ photo: null, ...(look.background === "photo" ? { look: { ...look, background: "none" } } : {}) });
    clearPhotos(null);
  };

  return (
    <Page testID="look">
      <Text size="small" tone="soft">{t("appearance.help")}</Text>
      <Card>
        <Choices<Theme> value={theme} onChange={(value) => session.setSettings({ theme: value })} items={THEMES.map((value) => ({ value, label: t(value === "system" ? "phone.system" : `phone.theme_${value}`) }))} />
      </Card>
      <Section title={t("appearance.presets")}>
        {row(OPTIONS.presets.map((preset) => {
          const full = cleanLook(OPTIONS, preset.look);
          const tint = paletteOf(OPTIONS, full, preset.mode ?? "dark");
          return (
            <Tile key={preset.id} testID={`preset-${preset.id}`} name={t(`appearance.preset_${preset.id}`)} on={same(full) && (preset.mode ?? mode) === mode} paper={tint["background"] ?? ""} onPress={() => session.setSettings({ look: full, ...(preset.mode ? { theme: preset.mode } : {}) })}>
              <Picture small id={full.background} inks={inksOf(tint, preset.mode ?? "dark")} />
              <Sample surface={tint["surface"] ?? ""} text={tint["text"] ?? ""} accent={tint["accent"] ?? ""} />
            </Tile>
          );
        }))}
      </Section>
      <Section title={t("appearance.accent")}>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 4 }}>
          {OPTIONS.accents.map(({ id }) => {
            const on = look.accent === id;
            return (
              <Pressable key={id} testID={`accent-${id}`} accessibilityRole="button" accessibilityLabel={t(`appearance.accent_${id}`)} accessibilityState={{ selected: on }} onPress={() => change({ accent: id })} style={{ width: TOUCH, height: TOUCH, borderRadius: TOUCH / 2, borderWidth: on ? 3 : 0, borderColor: colors.text, alignItems: "center", justifyContent: "center" }}>
                <View style={{ width: 34, height: 34, borderRadius: 17, backgroundColor: paletteOf(OPTIONS, { ...look, accent: id }, mode)["accent"] }} />
              </Pressable>
            );
          })}
        </View>
        <Button label={t("appearance.own_color")} selected={own} testID="accent-own" onPress={() => { if (!own) change({ accent: colors.accent }); }} />
        {own ? <OwnColor key={mode} dark={dark} value={look.accent} onChange={(accent) => change({ accent })} /> : null}
        <Text size="small" tone="muted">{t("appearance.accent_help")}</Text>
      </Section>
      <Section title={t("appearance.tone")}>
        {row(OPTIONS.tones.map(({ id }) => {
          const tint = paletteOf(OPTIONS, { ...look, tone: id }, mode);
          return <Tile key={id} testID={`tone-${id}`} name={t(`appearance.tone_${id}`)} on={look.tone === id} paper={tint["background"] ?? ""} onPress={() => change({ tone: id })}><Sample surface={tint["elevated"] ?? ""} /></Tile>;
        }))}
      </Section>
      <Section title={t("appearance.background")}>
        {row(
          <>
            <Tile testID="background-none" name={t("appearance.background_none")} on={look.background === "none"} paper={colors.background} onPress={() => change({ background: "none" })} />
            {OPTIONS.backgrounds.map(({ id }) => (
              <Tile key={id} testID={`background-${id}`} name={t(`appearance.background_${id}`)} on={look.background === id} paper={colors.background} onPress={() => change({ background: id })}>
                <Picture small id={id} inks={colors.inks} />
              </Tile>
            ))}
            {photo ? <Tile testID="background-photo" name={t("appearance.background_photo")} on={look.background === "photo"} paper={colors.background} onPress={() => change({ background: "photo" })}><Picture id="photo" inks={colors.inks} photo={photo} /></Tile> : null}
          </>,
        )}
        <Button label={t("appearance.pick_photo")} busy={busy} testID="pick-photo" onPress={() => void choosePhoto()} />
        {photo ? <Button label={t("appearance.remove_photo")} kind="danger" testID="remove-photo" onPress={removePhoto} /> : null}
        {problem ? <Text tone="danger" accessibilityRole="alert">{t("appearance.photo_failed")}</Text> : null}
        <Text size="small" tone="muted">{t("appearance.photo_help")}</Text>
        {look.background === "none" ? null : <Slider label={t("appearance.dim")} testID="look-dim" value={look.dim} top={RANGES.dim[1]} step={5} onChange={(dim) => change({ dim })} />}
        {look.background === "photo" ? <Slider label={t("appearance.blur")} testID="look-blur" value={look.blur} top={RANGES.blur[1]} step={2} unit="px" onChange={(blur) => change({ blur })} /> : null}
        {look.background === "none" ? null : <Slider label={t("appearance.clear")} testID="look-clear" value={look.clear} top={RANGES.clear[1]} step={5} onChange={(clear) => change({ clear })} />}
      </Section>
      <Section title={t("appearance.corners")}>
        <Choices value={look.corners} onChange={(corners) => change({ corners })} items={Object.keys(OPTIONS.corners).map((value) => ({ value, label: t(`appearance.corners_${value}`) }))} />
      </Section>
      <Section title={t("appearance.line")}>
        <Choices value={look.line} onChange={(line) => change({ line })} items={Object.keys(OPTIONS.lines).map((value) => ({ value, label: t(`appearance.line_${value}`) }))} />
      </Section>
      <Button label={t("appearance.reset")} testID="look-reset" onPress={() => session.setSettings({ look: null })} />
    </Page>
  );
}
