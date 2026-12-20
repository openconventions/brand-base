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
            (pkgs.python3.withPackages (ps: [ ps.jsonschema ]))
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
          ];
        };
      });
      formatter = forAll (pkgs: pkgs.nixfmt);
    };
}
