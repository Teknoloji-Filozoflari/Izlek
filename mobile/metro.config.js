const { getDefaultConfig } = require("expo/metro-config");
const path = require("node:path");

const config = getDefaultConfig(__dirname);
// The texts, awards and backgrounds are the desktop's own files.
config.watchFolders = ["i18n/locales", "resources/appearance", "resources/awards"].map((name) => path.resolve(__dirname, "../src/izlek", name));

module.exports = config;
