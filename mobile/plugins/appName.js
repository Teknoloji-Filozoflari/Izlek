/**
 * Show "İzlek" under the icon. Expo also derives Kotlin package names from the
 * app's name, and JavaScript writes a lower-case "İ" as two characters there,
 * so `name` itself has to stay plain.
 */
const { AndroidConfig, withStringsXml } = require("expo/config-plugins");

module.exports = (config) =>
  withStringsXml(config, (result) => {
    result.modResults = AndroidConfig.Strings.setStringItem(
      [{ $: { name: "app_name" }, _: "İzlek" }],
      result.modResults,
    );
    return result;
  });
