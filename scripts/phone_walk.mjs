/**
 * Walk through the phone app in a browser and take pictures of it.
 *
 *   (cd mobile && npm run web)
 *   node scripts/phone_walk.mjs PICTURE_FOLDER
 *
 * TMDb is replaced by invented answers; the server is the real one, started
 * here on a temporary folder. Needs Playwright and the `izlek_server` package.
 * The app under test is the browser build, so Android itself is checked by
 * `scripts/android_smoke.py`.
 */

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const root = resolve(import.meta.dirname, "..");
const pictures = resolve(process.argv[2] ?? join(tmpdir(), "izlek-phone"));
mkdirSync(pictures, { recursive: true });
const APP = "http://izlek.test";
const PORT = 18095;

// TMDb --------------------------------------------------------------------------

const day = (offset) => new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);
const SHOWS = [
  { id: 11, name: "Kuzey Feneri", original: "The North Light", seasons: 2, first: -400, hue: 200, genre: "Dram" },
  { id: 12, name: "Son İstasyon", original: "Last Station", seasons: 1, first: -40, hue: 20, genre: "Bilim Kurgu" },
  { id: 13, name: "Cam Şehir", original: "Glass City", seasons: 3, first: -900, hue: 280, genre: "Suç", ended: true },
  { id: 14, name: "Rüzgârın Kızı", original: "Rüzgârın Kızı", seasons: 1, first: 4, hue: 140, genre: "Dram" },
];
const MOVIES = [
  { id: 21, name: "Uzak Kıyılar", original: "Distant Shores", hue: 190, genre: "Macera" },
  { id: 22, name: "Gece Treni", original: "Night Train", hue: 340, genre: "Gerilim" },
  { id: 23, name: "Yarın Belki", original: "Maybe Tomorrow", hue: 45, genre: "Komedi" },
];
const PEOPLE = [["Ada Yalın", "Acting"], ["Mert Koray", "Acting"], ["Selin Uçar", "Acting"], ["Can Eren", "Acting"], ["Deniz Aral", "Directing"]]
  .map(([name, known_for_department], at) => ({ id: at + 1, name, known_for_department, profile_path: `/f${at}.jpg`, known_for: [{ name: "Kuzey Feneri" }, { title: "Uzak Kıyılar" }] }));
const card = (item, tv) => ({
  id: item.id, vote_average: 7.8, poster_path: `/p${item.id}.jpg`,
  ...(tv ? { original_name: item.original, name: item.name, first_air_date: day(item.first) }
    : { original_title: item.original, title: item.name, release_date: "2021-05-14" }),
});
const season = (show, number) => ({
  episodes: Array.from({ length: 8 }, (_, at) => ({
    id: at, episode_number: at + 1, name: ["Başlangıç", "Kıyıda", "Eski Harita", "Sessizlik", "İki Yol", "Fırtına", "Dönüş", "Işık"][at],
    air_date: day(show.first + (number - 1) * 350 + at * 7), runtime: 48, ...(at === 7 ? { episode_type: "finale" } : {}),
  })),
});
const detail = (item, tv, parts) => ({
  ...card(item, tv), backdrop_path: `/b${item.id}.jpg`, genres: [{ id: item.hue, name: item.genre }], status: item.ended ? "Ended" : "Returning Series",
  overview: "Küçük bir kıyı kasabasında yıllardır yanmayan fener bir gece yeniden yanar. Bekçinin kızı, ışığı kimin yaktığını bulmak için geri döner.",
  runtime: tv ? undefined : 118, created_by: [{ name: "Deniz Aral" }], videos: { results: [{ site: "YouTube", type: "Trailer", key: "abc_123", iso_639_1: "tr" }] },
  [tv ? "aggregate_credits" : "credits"]: {}, credits: {
    cast: ["Ada Yalın", "Mert Koray", "Selin Uçar", "Can Eren"].map((name, at) => ({ id: at + 1, name, character: ["Elif", "Yusuf", "Nehir", "Kaptan"][at], profile_path: `/f${at}.jpg` })),
    crew: [{ job: "Director", name: "Deniz Aral" }],
  },
  recommendations: { results: (tv ? SHOWS : MOVIES).filter((other) => other.id !== item.id).map((other) => card(other, tv)) },
  "watch/providers": { results: { TR: { link: "https://www.themoviedb.org", flatrate: [{ provider_name: "Örnek TV" }] } } },
  ...(tv ? {
    seasons: Array.from({ length: item.seasons }, (_, at) => ({ id: at, season_number: at + 1, episode_count: 8, name: `${at + 1}. Sezon` })),
    ...Object.fromEntries(parts.filter((part) => part.startsWith("season/") && Number(part.slice(7)) >= 1 && Number(part.slice(7)) <= item.seasons)
      .map((part) => [part, season(item, Number(part.slice(7)))])),
  } : {}),
});

let online = true;
async function tmdb(route) {
  if (!online) return route.abort();
  const url = new URL(route.request().url());
  const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
  if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
  const send = (json, status = 200) => route.fulfill({ status, headers: cors, json });
  if (route.request().headers()["authorization"] !== "Bearer sahte-token") return send({}, 401);
  const [, , first, second] = url.pathname.split("/");
  if (first === "authentication") return send({ success: true });
  if (first === "discover") {
    assert.equal(url.searchParams.get("sort_by"), "popularity.desc");
    const genre = url.searchParams.get("with_genres");
    const all = second === "tv" ? SHOWS : MOVIES;
    return send({ page: 1, total_pages: 1, results: (genre ? all.slice(0, 2) : all).map((item) => card(item, second === "tv")) });
  }
  if (first === "person") {
    const tv = url.pathname.endsWith("tv_credits");
    const all = (tv ? SHOWS : MOVIES).map((item) => card(item, tv));
    return send({ cast: all, crew: all.map((item) => ({ ...item, job: "Director" })) });
  }
  if (first === "search" && second === "person") {
    const words = url.searchParams.get("query").toLocaleLowerCase("tr");
    return send({ page: 1, total_pages: 1, results: PEOPLE.filter((person) => person.name.toLocaleLowerCase("tr").includes(words)) });
  }
  if (first === "search") {
    const words = url.searchParams.get("query").toLocaleLowerCase("tr");
    const all = (second === "tv" ? SHOWS : MOVIES).filter((item) => `${item.name} ${item.original}`.toLocaleLowerCase("tr").includes(words));
    return send({ page: 1, total_pages: 1, results: all.map((item) => card(item, second === "tv")) });
  }
  const item = (first === "tv" ? SHOWS : MOVIES).find((other) => other.id === Number(second));
  return item ? send(detail(item, first === "tv", (url.searchParams.get("append_to_response") ?? "").split(","))) : send({}, 404);
}

function image(route) {
  const [, kind, id] = /\/([pbf])(\d+)\.jpg/.exec(route.request().url());
  const hue = [...SHOWS, ...MOVIES].find((item) => item.id === Number(id))?.hue ?? Number(id) * 80;
  const [width, height] = kind === "b" ? [780, 439] : [342, 513];
  const body = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><defs><linearGradient id="g" x2="0.6" y2="1"><stop stop-color="hsl(${hue} 45% 52%)"/><stop offset="1" stop-color="hsl(${hue + 40} 50% 18%)"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#g)"/><circle cx="${width * 0.68}" cy="${height * 0.3}" r="${height * 0.11}" fill="hsl(${hue} 70% 82%)"/><path d="M0 ${height * 0.78} Q ${width * 0.3} ${height * 0.6} ${width * 0.6} ${height * 0.8} T ${width} ${height * 0.7} V ${height} H 0Z" fill="hsl(${hue + 40} 45% 11%)"/></svg>`;
  return route.fulfill({ contentType: "image/svg+xml", body });
}

/** Wikidata's four answers, enough for one ceremony. */
let wikidataUp = false;
function wikidata(route) {
  const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
  if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers });
  if (!wikidataUp) return route.fulfill({ status: 400, headers, body: "" });
  const query = decodeURIComponent(route.request().postData());
  const wd = "http://www.wikidata.org/entity/";
  const rows = query.includes("schema:about") ? [{ title: "Academy Awards", item: `${wd}Q19020` }]
    : query.includes("FILTER EXISTS") ? [{ award: `${wd}Q19020`, cat: `${wd}Q102427`, en: "Academy Award for Best Picture" }]
      : query.includes("pq:P585") ? MOVIES.map((item, at) => ({ cat: `${wd}Q102427`, subject: `${wd}Q${item.id}`, result: at ? "nominee" : "winner", time: "2024-01-01T00:00:00Z" }))
        : MOVIES.map((item) => ({ item: `${wd}Q${item.id}`, en: item.original, tr: item.name, title: item.original, movie: String(item.id) }));
  return route.fulfill({ headers, json: { results: { bindings: rows.map((row) => Object.fromEntries(Object.entries(row).map(([name, value]) => [name, { value }]))) } } });
}

// Server ------------------------------------------------------------------------

const python = existsSync(join(root, ".venv/bin/python")) ? join(root, ".venv/bin/python") : "python3";
const server = spawn(python, ["-c", `
import sys, uvicorn
from pathlib import Path
sys.path.insert(0, ${JSON.stringify(join(root, "server"))})
from izlek_server.app import create_app
from izlek_server.store import Store
store = Store(Path(sys.argv[1]) / "izlek.sqlite3")
uvicorn.run(create_app(store, "gizli-parola"), host="127.0.0.1", port=${PORT}, log_level="error")
`, mkdtempSync(join(tmpdir(), "izlek-walk-"))], { stdio: "inherit" });

let serverUp = true;
/** The app talks to a home address; a browser alone would refuse the answer. */
async function izlek(route) {
  const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*" };
  const request = route.request();
  if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
  if (!serverUp) return route.abort();
  const response = await fetch(request.url().replace("192.168.1.20:8095", `127.0.0.1:${PORT}`), {
    method: request.method(), body: request.postData() ?? undefined,
    headers: { "content-type": "application/json", authorization: request.headers()["authorization"] ?? "" },
  });
  return route.fulfill({ status: response.status, headers: cors, contentType: "application/json", body: await response.text() });
}

// The walk ----------------------------------------------------------------------

const browser = await chromium.launch();
const problems = [];

async function phone(scheme = "dark", size = { width: 393, height: 852 }) {
  const context = await browser.newContext({ viewport: size, deviceScaleFactor: 2, locale: "tr-TR", colorScheme: scheme, hasTouch: true });
  await context.route(`${APP}/**`, (route) => {
    const path = join(root, "mobile/dist", new URL(route.request().url()).pathname);
    return route.fulfill({ path: path.endsWith("/") || !existsSync(path) ? join(root, "mobile/dist/index.html") : path });
  });
  await context.route("https://api.themoviedb.org/**", tmdb);
  await context.route("https://image.tmdb.org/**", image);
  await context.route("https://query.wikidata.org/**", wikidata);
  await context.route("http://192.168.1.20:8095/**", izlek);
  const page = await context.newPage();
  page.setDefaultTimeout(6000);
  page.on("pageerror", (error) => problems.push(String(error)));
  page.on("console", (message) => {
    if (message.type() === "error" && !/Failed to load resource/.test(message.text())) problems.push(message.text());
  });
  await page.goto(`${APP}/`);
  const id = (name) => page.locator(`[data-testid="${name}"]:visible`).last();
  return {
    page, id,
    tap: (name) => id(name).click(),
    text: (words) => page.getByText(words, { exact: true }).locator("visible=true").last(),
    picture: async (name) => { await page.waitForTimeout(450); await page.screenshot({ path: join(pictures, `${name}.png`) }); },
    back: () => page.locator('[aria-label$="back"]:visible').last().click(),
  };
}

async function token(on) {
  await on.tap("open-token");
  await on.id("token").fill("yanlış");
  await on.text("Kaydet").click();
  await on.text("TMDb bu tokenı kabul etmedi. Uzun olan “Read Access Token” değerini kopyaladığından emin ol.").waitFor();
  await on.id("token").fill("sahte-token");
  await on.text("Kaydet").click();
  await on.id("token").waitFor({ state: "detached" });
}

async function connect(on) {
  await on.tap("tab-more");
  await on.tap("more-server");
  await on.id("server-address").fill("192.168.1.20");
  await on.id("server-password").fill("gizli-parola");
  await on.tap("server-connect");
  await on.id("server-state").filter({ hasText: /^Bağlı$/ }).waitFor();
}

try {
  const one = await phone();
  await one.text("Henüz dizi eklemedin").waitFor();
  await one.picture("01-bos");
  await token(one);

  await one.tap("tab-search");
  await one.id("result-14").waitFor();
  await one.picture("02-kesfet");
  await one.tap("filters");
  await one.page.getByRole("button", { name: "Dram", exact: true }).click();
  await one.tap("filter-min-more");
  await one.id("filter-year").fill("20");
  assert.equal(await one.id("filter-apply").isDisabled(), true);
  await one.id("filter-year").fill("");
  await one.picture("02-filtreler");
  await one.tap("filter-apply");
  await one.id("result-14").waitFor({ state: "detached" });
  await one.id("result-11").waitFor();
  await one.picture("02-filtreli");
  await one.tap("filters");
  await one.tap("filter-clear");
  await one.id("result-14").waitFor();
  await one.page.getByRole("button", { name: "Yönetmene göre" }).click();
  await one.id("search").fill("a");
  await one.text("Aramak için en az 2 karakter yazın.").waitFor();
  await one.id("search").fill("ar");
  await one.id("person-5").waitFor();
  await one.picture("02-kisiler");
  await one.tap("person-5");
  await one.id("result-11").waitFor();
  await one.picture("02-kisi");
  await one.back();
  await one.page.getByRole("button", { name: "Başlığa göre" }).click();
  for (const [words, ids] of [["north", [11]], ["last", [12]], ["glass", [13]], ["rüz", [14]]]) {
    await one.id("search").fill(words);
    for (const id of ids) await one.tap(`add-${id}`);
  }
  await one.id("search").fill("la");
  await one.id("result-12").waitFor();
  await one.picture("02-arama");
  await one.page.getByRole("button", { name: "Filmler" }).first().click();
  for (const [words, id] of [["dist", 21], ["night", 22], ["tomor", 23]]) {
    await one.id("search").fill(words);
    await one.tap(`add-${id}`);
  }

  await one.tap("tab-shows");
  await one.tap("card-tv:11");
  await one.id("progress").waitFor();
  await one.picture("03-dizi");
  await one.tap("season-1");
  await one.tap("episode-1-1");
  await one.id("progress").filter({ hasText: "1 / 16" }).waitFor();
  await one.tap("season-all-1");
  await one.id("progress").filter({ hasText: "8 / 16" }).waitFor();
  assert.equal(await one.id("season-mark-1").getAttribute("aria-checked"), "true");
  assert.equal(await one.id("season-mark-2").getAttribute("aria-checked"), "false");
  await one.tap("season-mark-2");
  await one.id("progress").filter({ hasText: "16 / 16" }).waitFor();
  await one.tap("season-mark-2");
  await one.id("progress").filter({ hasText: "8 / 16" }).waitFor();
  await one.tap("rate-9");
  await one.tap("favorite");
  await one.id("note").fill("Fener sahnesi harika.");
  await one.id("season-2").scrollIntoViewIfNeeded();
  await one.picture("04-bolumler");
  await one.id("season-1").evaluate((row) => row.scrollIntoView({ block: "center" }));
  await one.picture("04-sezon-acik");
  await one.tap("season-1");
  await one.picture("04-sezonlar");
  await one.back();
  await one.tap("card-tv:12");
  await one.id("progress").waitFor();
  await one.tap("season-1");
  await one.tap("episode-1-1");
  await one.back();
  await one.tap("card-tv:13");
  await one.tap("mark-show");
  await one.id("progress").filter({ hasText: "24 / 24" }).waitFor();
  assert.equal(await one.id("status-WATCHED").getAttribute("aria-selected") ?? "true", "true");
  await one.back();
  await one.id("next-11").waitFor();
  await one.picture("05-diziler");
  await one.tap("next-11");

  await one.tap("tab-movies");
  await one.tap("card-movie:21");
  await one.tap("status-WATCHED");
  await one.picture("06-film");
  await one.back();
  await one.picture("06-filmler");
  await one.tap("tab-upcoming");
  await one.picture("07-yaklasan");

  await one.tap("tab-more");
  await one.picture("08-daha");
  await one.tap("more-awards");
  await one.id("award-0").waitFor();
  await one.picture("16-oduller");
  await one.tap("awards-suggest");
  await one.picture("16-kararsizim");
  await one.tap("awards-filters");
  await one.picture("16-odul-filtre");
  await one.tap("choose-award");
  await one.picture("16-odul-sec");
  await one.tap("option-oscar");
  await one.tap("choose-category");
  await one.id("option-all").waitFor();
  await one.page.getByRole("button", { name: "Filtreler" }).last().click();
  await one.page.getByRole("button", { name: "Adaylar da" }).click();
  await one.tap("awards-done");
  await one.picture("16-oscar");
  await one.id("awards-search").fill("anora");
  await one.tap("award-0");
  await one.id("award-page").waitFor();
  await one.picture("16-odul");
  await one.tap("award-open");
  await one.text("Bu başlık TMDb’de bulunamadı.").waitFor();
  await one.back();
  await one.tap("awards-filters");
  await one.tap("awards-clear");
  await one.tap("awards-update");
  await one.id("awards-update-state").waitFor();
  await one.id("awards-update").waitFor();
  assert.ok((await one.id("awards-count").textContent()).length > 0);
  wikidataUp = true;
  await one.tap("awards-update");
  await one.id("awards-update-state").waitFor({ state: "detached", timeout: 15000 });
  await one.text("Uzak Kıyılar").waitFor();
  await one.tap("awards-filters");
  await one.tap("awards-data");
  await one.id("awards-update").waitFor();
  await one.picture("16-guncel");
  await one.page.getByRole("button", { name: "Filtreler" }).last().click();
  await one.tap("awards-done");
  await one.tap("award-0");
  await one.tap("award-add");
  await one.text("Kütüphanene eklendi").waitFor();
  await one.tap("award-open");
  await one.id("status-WATCHED").waitFor();
  await one.tap("cast-1");
  await one.id("person-page").waitFor();
  await one.tap("hide-saved");
  await one.id("result-21").waitFor({ state: "detached" });
  await one.tap("hide-saved");
  await one.id("result-21").waitFor();
  await one.back();
  await one.back();
  await one.back();
  await one.back();
  await one.tap("more-lists");
  await one.tap("new-list");
  await one.id("list-name").fill("Kış akşamları");
  await one.text("Kaydet").click();
  await one.text("Kış akşamları").waitFor();
  await one.back();
  await connect(one);
  await one.page.waitForTimeout(600);
  await one.picture("09-sunucu");

  // A second phone gets everything, in the light theme.
  const two = await phone("light");
  await token(two);
  await connect(two);
  await two.back();
  await two.tap("tab-shows");
  await two.tap("card-tv:11");
  await two.id("progress").filter({ hasText: "9 / 16" }).waitFor();
  assert.equal(await two.id("note").inputValue(), "Fener sahnesi harika.");
  await two.picture("10-ikinci-telefon");

  // Both write a note while the server is away: the user chooses.
  serverUp = false;
  await two.id("note").fill("İkinci telefondan.");
  await two.page.waitForTimeout(1000);
  await two.back();
  await one.back();
  await one.tap("tab-shows");
  await one.tap("card-tv:11");
  await one.id("note").fill("Birinci telefondan.");
  await one.page.waitForTimeout(1000);
  await one.back();
  const sync = async (on) => {
    await on.tap("tab-more");
    await on.tap("more-server");
    await on.tap("sync-now");
  };
  await sync(one);
  await one.page.getByText(/Sunucuya ulaşılamıyor/).first().waitFor();
  serverUp = true;
  await one.tap("sync-now");
  await one.page.getByText(/Sunucuya ulaşılamıyor/).first().waitFor({ state: "detached" });
  await sync(two);
  await two.text("1 kayıt seçimini bekliyor").click();
  await two.picture("11-hangisi");
  await two.text("Bu cihazdakini tut").click();
  await two.text("Seçim bekleyen kayıt kalmadı.").waitFor();
  await two.back();
  await two.tap("sync-now");
  await two.page.waitForTimeout(800);
  await one.tap("sync-now");
  await one.page.waitForTimeout(800);
  await one.back();
  await one.tap("tab-shows");
  await one.tap("card-tv:11");
  await one.page.waitForFunction(() => [...document.querySelectorAll('[data-testid="note"]')].some((field) => field.value === "İkinci telefondan."));
  await one.back();

  // Nothing is lost when the app starts again without a network.
  online = serverUp = false;
  await one.page.reload();
  await one.id("card-tv:11").waitFor();
  await one.tap("card-tv:11");
  await one.id("progress").filter({ hasText: "9 / 16" }).waitFor();
  await one.back();
  online = serverUp = true;

  // The whole app takes the chosen look; the user's own photo goes when asked.
  const chooseLook = async (name) => {
    await one.tap("tab-more");
    await one.tap("more-settings");
    await one.tap("settings-look");
    await one.tap(name);
  };
  for (const name of ["galaxy", "cinema", "day"]) {
    await chooseLook(`preset-${name}`);
    await one.picture(`13-${name}-ayar`);
    await one.back();
    await one.back();
    await one.tap("tab-shows");
    await one.picture(`13-${name}-diziler`);
    await one.tap("card-tv:11");
    await one.id("progress").waitFor();
    await one.picture(`13-${name}-dizi`);
    await one.back();
  }
  await chooseLook("accent-own");
  await one.id("own-hue").click({ position: { x: 200, y: 24 } });
  await one.tap("tone-ocean");
  const pick = async (file) => {
    const [chooser] = await Promise.all([one.page.waitForEvent("filechooser"), one.tap("pick-photo")]);
    await chooser.setFiles(file);
  };
  await pick(join(root, "README.md"));
  await one.text("Bu fotoğraf açılamadı. Başka bir dosya dene.").waitFor();
  await pick(join(root, "docs/screenshots/hero.png"));
  await one.id("background-photo").waitFor();
  assert.match(await one.id("look-dim").evaluate((bar) => bar.previousSibling.textContent), /%45$/);
  await one.id("look-blur").click({ position: { x: 100, y: 24 } });
  await one.id("look-clear").click({ position: { x: 300, y: 24 } });
  await one.picture("13-foto-ayar");
  await one.tap("remove-photo");
  await one.id("background-photo").waitFor({ state: "detached" });
  await one.tap("look-reset");
  await one.id("look-clear").waitFor({ state: "detached" });
  await one.id("own-hue").waitFor({ state: "detached" });
  await one.back();
  await one.back();

  // Every page in every language and in a narrow window.
  const small = await phone("dark", { width: 320, height: 640 });
  await token(small);
  await connect(small);
  await small.back();
  for (const code of ["ru", "uz", "kk", "tk", "es", "az", "en"]) {
    await small.tap("tab-more");
    await small.tap("more-settings");
    await small.tap(`language-${code}`);
    await small.tap("settings-look");
    if (code === "ru") await small.picture("12-rusca-gorunum");
    await small.back();
    await small.back();
    await small.tap("tab-shows");
    await small.page.waitForTimeout(150);
    if (code === "ru") await small.picture("12-rusca-diziler");
    await small.tap("tab-search");
    await small.id("result-14").waitFor();
    if (code === "ru") await small.picture("12-rusca-arama");
    await small.tap("filters");
    await small.id("filter-apply").waitFor();
    if (code === "ru") await small.picture("12-rusca-filtre");
    await small.tap("filter-clear");
    await small.tap("tab-more");
    await small.tap("more-awards");
    await small.tap("award-0");
    await small.id("award-page").waitFor();
    if (code === "ru") await small.picture("12-rusca-odul");
    await small.back();
    if (code === "ru") await small.picture("12-rusca-oduller");
    await small.back();
    await small.tap("tab-shows");
    await small.tap("card-tv:11");
    await small.id("progress").waitFor();
    if (code === "ru" || code === "uz") await small.picture(`13-${code}-dizi`);
    const wide = await small.page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    assert.ok(wide <= 0, `${code}: ${wide} px too wide`);
    await small.back();
  }
  for (const name of ["more-about", "more-backup", "more-server", "more-token"]) {
    await small.tap("tab-more");
    await small.tap(name);
    await small.picture(`14-${name}`);
    await small.back();
  }
  const wide = await phone("dark", { width: 852, height: 393 });
  await token(wide);
  await connect(wide);
  await wide.back();
  await wide.tap("tab-shows");
  await wide.id("card-tv:11").waitFor();
  await wide.picture("15-yatay");
  assert.deepEqual(problems, []);
  console.log(`Tamam: ${pictures}`);
} catch (error) {
  for (const [at, context] of browser.contexts().entries()) await context.pages()[0]?.screenshot({ path: join(pictures, `hata-${at}.png`) });
  console.error(problems.join("\n"));
  console.error(error);
  process.exitCode = 1;
} finally {
  await browser.close();
  server.kill();
}
