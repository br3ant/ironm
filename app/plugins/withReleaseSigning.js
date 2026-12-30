// 发布签名只在 Gradle 构建时读取环境变量，避免把口令写进生成的工程。
const { withAppBuildGradle } = require("expo/config-plugins");

module.exports = (config) =>
  withAppBuildGradle(config, (c) => {
    if (!process.env.IRONM_KEYSTORE_FILE) return c;
    const release = `        release {
            storeFile file(System.getenv('IRONM_KEYSTORE_FILE'))
            storePassword System.getenv('IRONM_KEYSTORE_PASSWORD')
            keyAlias System.getenv('IRONM_KEY_ALIAS')
            keyPassword System.getenv('IRONM_KEYSTORE_PASSWORD')
        }`;
    let text = c.modResults.contents;
    for (const [from, to] of [
      ["    signingConfigs {\n", `    signingConfigs {\n${release}\n`],
      ["signed-apk-android.\n            signingConfig signingConfigs.debug", "signed-apk-android.\n            signingConfig signingConfigs.release"],
    ]) {
      if (text.includes(to)) continue;
      // 模板变了就停止，不能悄悄退回调试签名。
      if (!text.includes(from)) throw new Error("withReleaseSigning: build.gradle 和预期不一样，没能加上发布签名");
      text = text.replace(from, to);
    }
    c.modResults.contents = text;
    return c;
  });
