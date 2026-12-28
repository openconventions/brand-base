{
  description = "Open Conventions: brand base";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
      ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.git
            pkgs.gh
            # Vendoring the release of common (vendir sync)
            pkgs.vendir
            (pkgs.python3.withPackages (ps: [
              ps.jsonschema
              ps.pyyaml
            ]))
            # The brand pipeline (tools/brand.py) renders PNG and PDF with rsvg-convert
            pkgs.librsvg
            # The check gate (scripts/check)
            pkgs.reuse
            pkgs.editorconfig-checker
            pkgs.markdownlint-cli2
            pkgs.lychee
            pkgs.typos
            pkgs.check-jsonschema
            pkgs.nixfmt
            pkgs.shellcheck
            pkgs.ruff
          ];
          # Points Git at .githooks when no hooks folder is set or the one that is set is gone.
          shellHook = ''
            (
              [ -d .githooks ] && [ "$(git rev-parse --show-toplevel 2>/dev/null)" -ef . ] || exit 0
              hooks="$(git config --local --type=path --get core.hooksPath)"
              if [ -n "$hooks" ]; then
                [ ! -d "$hooks" ] || exit 0
                while read -r key tree; do
                  if [ "$key" = worktree ] && (cd "$tree" && [ -d "$hooks" ]) 2>/dev/null; then
                    echo "The Git hooks do not run here: core.hooksPath is $hooks, which another worktree still uses." >&2
                    exit 0
                  fi
                done <<< "$(git worktree list --porcelain)"
              fi
              git config core.hooksPath .githooks
            ) || true
          '';
        };
      });
      formatter = forAll (pkgs: pkgs.nixfmt);
    };
}
