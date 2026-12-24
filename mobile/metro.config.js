const { getDefaultConfig } = require("expo/metro-config");
const path = require("node:path");

const config = getDefaultConfig(__dirname);
// The texts and awards are the desktop's own files.
config.watchFolders = ["i18n/locales", "resources/awards"].map((name) => path.resolve(__dirname, "../src/izlek", name));

module.exports = config;
