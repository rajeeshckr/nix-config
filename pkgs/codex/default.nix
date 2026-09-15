# Official musl *package* (CLI + code-mode-host + bundled rg/bwrap).
# nixpkgs 25.11 is 0.92 and unstable is 0.146; the Codex IDE refuses both
# ("Update your CLI version") and also needs `codex-code-mode-host` beside `codex`.
{
  lib,
  stdenvNoCC,
  fetchurl,
}:
stdenvNoCC.mkDerivation rec {
  pname = "codex";
  version = "0.153.4";

  src = fetchurl {
    url = "https://github.com/openai/codex/releases/download/rust-v${version}/codex-package-x86_64-unknown-linux-musl.tar.gz";
    hash = "sha256-qCIYfhokIMYcWSZyG/vYeHAe2VVHybsNTeRJiha6GCE=";
  };

  sourceRoot = ".";

  dontConfigure = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    mkdir -p $out
    cp -a bin $out/
    cp -a codex-path $out/
    cp -a codex-resources $out/
    cp -a codex-package.json $out/
    runHook postInstall
  '';

  meta = {
    description = "OpenAI Codex CLI";
    homepage = "https://github.com/openai/codex";
    license = lib.licenses.asl20;
    mainProgram = "codex";
    platforms = ["x86_64-linux"];
  };
}
