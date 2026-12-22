{
  description = "Development shell";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      # The systems the repository's tools are tested on (rule CODE-9); add the ones you use.
      systems = [
        "x86_64-linux"
        "aarch64-darwin"
      ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.git
            # Vendored releases: vendir sync, and their offline check (rule CODE-8).
            pkgs.vendir
            # jsonschema for handbook.py (apply, audit) and PyYAML for the checks of the kit that read
            # workflows (update-gate).
            (pkgs.python3.withPackages (ps: [
              ps.jsonschema
              ps.pyyaml
            ]))
            # The licence check: reuse lint, and reuse download for a missing text.
            pkgs.reuse
          ];
          # The Git hooks of the handbook release (rules GIT-1, GIT-2), once they are in this checkout.
          # Git shares the setting with every worktree of the repository and runs no hook, without a
          # word, when the folder is missing. So another path stays only while its folder is here or in
          # another worktree. A subshell in the root of the worktree, so nothing stops the shell.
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
    };
}
