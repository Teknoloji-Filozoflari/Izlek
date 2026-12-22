const { getDefaultConfig } = require("expo/metro-config");
const path = require("node:path");

const config = getDefaultConfig(__dirname);
// The texts are the desktop's own language files.
config.watchFolders = [path.resolve(__dirname, "../src/izlek/i18n/locales")];

module.exports = config;
