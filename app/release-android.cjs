// 在 app 目录运行 node release-android.cjs <输出目录>，先加载本地签名环境变量。
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { ANDROID_HOME, IRONM_KEYSTORE_FILE, IRONM_KEYSTORE_PASSWORD, IRONM_KEY_ALIAS, IRONM_GRADLE_INIT } = process.env;
if (!ANDROID_HOME || !IRONM_KEYSTORE_FILE || !IRONM_KEYSTORE_PASSWORD || !IRONM_KEY_ALIAS || !process.argv[2]) {
  throw new Error('需要 Android SDK、发布签名环境变量和输出目录');
}
const out = path.resolve(process.argv[2]);
process.chdir(__dirname);
const original = fs.readFileSync('app.json', 'utf8');
const config = JSON.parse(original);
const app = config.expo;
app.version = app.version.replace(/\d+$/, (n) => String(Number(n) + 1));
app.android.versionCode = (app.android.versionCode ?? 1) + 1;
const dest = path.join(out, `IronM-Private-${app.version}-${app.android.versionCode}-arm64.apk`);
if (fs.existsSync(dest)) throw new Error(`发布包已存在：${dest}`);
const log = { stdio: 'inherit' };
const tools = path.join(ANDROID_HOME, 'build-tools', '37.0.0');
try {
  fs.writeFileSync('app.json', JSON.stringify(config, null, 2) + '\n');
  // Expo 会自动改写启动脚本，发布不应改变开发命令。
  const pkg = fs.readFileSync('package.json', 'utf8');
  try {
    execFileSync('node_modules/.bin/expo', ['prebuild', '--platform', 'android', '--no-install'], log);
  } finally {
    const current = fs.readFileSync('package.json', 'utf8');
    const restored = current.replace('"expo run:android"', '"expo start --android"').replace('"expo run:ios"', '"expo start --ios"');
    if (restored === pkg && current !== pkg) fs.writeFileSync('package.json', pkg);
  }
  const args = [':app:createBundleReleaseJsAndAssets', '--rerun', ':app:assembleRelease', '-PreactNativeArchitectures=arm64-v8a'];
  if (IRONM_GRADLE_INIT) args.push('--init-script', IRONM_GRADLE_INIT);
  execFileSync('./gradlew', args, { ...log, cwd: 'android' });
  const apk = 'android/app/build/outputs/apk/release/app-release.apk';
  execFileSync(path.join(tools, 'apksigner'), ['verify', apk], log);
  const info = execFileSync(path.join(tools, 'aapt'), ['dump', 'badging', apk], { encoding: 'utf8' });
  if (!info.includes(`package: name='${app.android.package}' versionCode='${app.android.versionCode}' versionName='${app.version}'`)) {
    throw new Error('APK 版本与 app.json 不一致');
  }
  fs.copyFileSync(apk, dest, fs.constants.COPYFILE_EXCL);
} catch (error) {
  // 失败时不消耗版本号。
  fs.writeFileSync('app.json', original);
  throw error;
}
console.log('APK:', dest);

// 新包保存后才清理旧版，清理失败也不能回滚已发布的版本号。
for (const entry of fs.readdirSync(out, { withFileTypes: true })) {
  const match = /^IronM-Private-\d+\.\d+\.\d+-(\d+)-arm64\.apk$/.exec(entry.name);
  if (entry.isFile() && match && Number(match[1]) < app.android.versionCode) {
    fs.unlinkSync(path.join(out, entry.name));
    console.log('Removed APK:', entry.name);
  }
}
